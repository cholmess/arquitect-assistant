"""Adversarial and property checks for declared geometric/arithmetic constraints."""
import copy
import random
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.cabida_geometry import evaluate_cabida_envelope
from app.models.cabida_geometry import CabidaEnvelopeRequest

EVIDENCE = {"reference": "CIP sintético y antecedentes declarados, pág. 2", "date": "2026-12-30"}
FACTS = (
    "gross_parcel_area_m2", "net_parcel_area_m2", "first_floor_buildable_area_m2",
    "upper_floor_buildable_area_m2", "constructibility_coefficient", "constructibility_basis",
    "occupation_basis", "max_occupation_first_pct", "max_occupation_upper_pct", "max_height_m",
    "max_floors", "density_limit_dwellings_per_ha", "density_basis", "density_limit_max_dwellings", "gross_density_area_m2",
)


def full():
    return {
        "use_category": "residencial",
        "gross_parcel_area_m2": 1000, "net_parcel_area_m2": 800,
        "first_floor_buildable_area_m2": 350, "upper_floor_buildable_area_m2": 300,
        "constructibility_coefficient": 1.5, "constructibility_basis": "net_parcel",
        "occupation_basis": "net_parcel", "max_occupation_first_pct": 50,
        "max_occupation_upper_pct": 40,
        "max_height_m": 10, "max_floors": 4,
        "floor_heights_m": [3, 3, 3, 3], "additional_height_m": 1,
        "computable_fraction": .8,
        "density_limit_dwellings_per_ha": 150, "density_basis": "gross_density_area", "gross_density_area_m2": 800,
        "density_limit_max_dwellings": 11, "housing_net_fraction": .7,
        "target_dwelling_area_m2": 50,
        "evidence": {k: dict(EVIDENCE) for k in FACTS},
    }


def evaluate(raw):
    return evaluate_cabida_envelope(CabidaEnvelopeRequest.model_validate(raw))


def test_differentiates_gross_net_floor_occupancy_height_computable_and_housing_density():
    result = evaluate(full())
    b = result.bounds
    assert result.status == result.geometry_status == result.housing_status == "BOUNDED_SCENARIO"
    assert not result.professional_approval and not result.zoning_compliance_verified
    assert result.missing_inputs == []
    assert result.geometry_basis == "DECLARED_AREAS" and not result.polygon_geometry_verified
    assert b.gross_parcel_area_m2 == 1000 and b.net_parcel_area_m2 == 800
    assert b.first_floor_footprint_limit_m2 == 350 and b.upper_floor_footprint_limit_m2 == 300
    assert result.requested_floor_count == 4 and result.requested_height_m == 13
    assert b.height_modeled_floor_count == 3 and b.modeled_height_m == 10
    assert b.constructibility_limit_computable_m2 == 1200 and b.gross_constructibility_cap_m2 == 1500
    assert b.footprint_sum_upper_bound_m2 == b.gross_upper_bound_m2 == 950
    assert b.computable_upper_bound_m2 == 760
    assert b.housing_net_area_upper_bound_m2 == 665 and b.dwelling_area_quotient == 13
    assert b.density_dwelling_limit == b.dwelling_upper_bound == 11
    assert {"declared_max_height", "first_declared_buildable_area", "upper_declared_buildable_area",
            "sum_of_modeled_floor_footprints", "density"} <= set(result.active_constraints)
    assert result.exact_bounds["gross_upper_bound_m2"] == "950"
    assert result.input_evidence["density_limit_dwellings_per_ha"].date == EVIDENCE["date"]
    assert len(result.scenario_sha256) == 64
    assert result.scenario_sha256 == evaluate(copy.deepcopy(full())).scenario_sha256
    assert result.scenario_sha256 != evaluate({**full(), "max_height_m": 11}).scenario_sha256


@pytest.mark.parametrize("field", list(FACTS[:11]) + ["floor_heights_m", "additional_height_m", "computable_fraction"])
def test_missing_required_geometry_or_arithmetic_declaration_abstains(field):
    raw = full(); raw.pop(field)
    result = evaluate(raw)
    assert result.status == result.geometry_status == "INSUFFICIENT_DATA"
    assert result.bounds.gross_upper_bound_m2 is None
    assert result.bounds.computable_upper_bound_m2 is None and result.bounds.dwelling_upper_bound is None
    assert any(item.field == field and item.code == "MISSING_VALUE" for item in result.missing_inputs)


@pytest.mark.parametrize("field", FACTS[:11])
def test_numeric_value_without_reference_and_date_does_not_become_a_bound(field):
    raw = full(); raw["evidence"].pop(field)
    result = evaluate(raw)
    assert result.geometry_status == "INSUFFICIENT_DATA" and result.bounds.gross_upper_bound_m2 is None
    assert any(item.field == field and item.code == "MISSING_EVIDENCE" for item in result.missing_inputs)


def test_missing_density_or_housing_assumption_does_not_invent_units():
    raw = full(); raw.pop("density_limit_dwellings_per_ha"); raw.pop("density_limit_max_dwellings")
    result = evaluate(raw)
    assert result.status == result.housing_status == "INSUFFICIENT_DATA"
    assert result.geometry_status == "BOUNDED_SCENARIO" and result.bounds.gross_upper_bound_m2 == 950
    assert result.bounds.dwelling_upper_bound is None and result.bounds.dwelling_area_quotient is None
    for field in ("housing_net_fraction", "target_dwelling_area_m2", "density_basis", "gross_density_area_m2"):
        raw = full(); raw.pop(field)
        assert evaluate(raw).bounds.dwelling_upper_bound is None
    raw = full(); raw["evidence"].pop("density_limit_max_dwellings")
    assert evaluate(raw).bounds.dwelling_upper_bound is None
    raw = full(); raw["evidence"].pop("density_limit_dwellings_per_ha")
    assert evaluate(raw).bounds.dwelling_upper_bound is None


def test_direct_count_or_dwellings_per_ha_are_explicit_alternatives_and_never_inhabitant_conversion():
    raw = full(); raw.pop("density_limit_max_dwellings")
    assert evaluate(raw).bounds.density_dwelling_limit == 12
    raw["gross_density_area_m2"] = 1000
    assert evaluate(raw).bounds.density_dwelling_limit == 15
    raw["density_basis"] = "gross_parcel"
    with pytest.raises(ValidationError): evaluate(raw)
    raw = full(); raw.pop("density_limit_dwellings_per_ha"); raw.pop("density_basis")
    raw["density_limit_max_dwellings"] = 0
    assert evaluate(raw).bounds.dwelling_upper_bound == 0
    raw["density_limit_inhabitants_per_ha"] = 200
    with pytest.raises(ValidationError): evaluate(raw)


def test_explicit_constructibility_and_occupation_bases_change_only_relevant_constraints():
    raw = full(); raw["constructibility_coefficient"] = .4; raw["computable_fraction"] = .5
    net = evaluate(raw).bounds
    raw["constructibility_basis"] = "gross_parcel"
    gross = evaluate(raw).bounds
    assert net.constructibility_limit_computable_m2 == 320 and gross.constructibility_limit_computable_m2 == 400
    assert net.gross_upper_bound_m2 == 640 and gross.gross_upper_bound_m2 == 800
    raw = full(); raw["max_occupation_first_pct"] = 20; raw["max_occupation_upper_pct"] = 10
    net = evaluate(raw).bounds
    raw["occupation_basis"] = "gross_parcel"
    gross = evaluate(raw).bounds
    assert net.first_floor_footprint_limit_m2 == 160 and net.upper_floor_footprint_limit_m2 == 80
    assert net.gross_upper_bound_m2 == 320
    assert gross.first_floor_footprint_limit_m2 == 200 and gross.upper_floor_footprint_limit_m2 == 100
    assert gross.gross_upper_bound_m2 == 400


@pytest.mark.parametrize("field", ["constructibility_coefficient", "max_height_m", "max_floors", "max_occupation_first_pct", "first_floor_buildable_area_m2"])
def test_zero_fact_is_not_defaults_or_missing(field):
    raw = full(); raw[field] = 0
    result = evaluate(raw)
    assert result.status == "BOUNDED_SCENARIO" and result.bounds.gross_upper_bound_m2 == 0
    assert result.bounds.dwelling_upper_bound == 0


def test_nonresidential_has_no_housing_number_and_unused_upper_floor_limit_not_required():
    raw = full(); raw["use_category"] = "comercial"; raw["max_floors"] = 1
    for field in ("upper_floor_buildable_area_m2", "max_occupation_upper_pct", "density_basis",
                  "density_limit_dwellings_per_ha", "density_limit_max_dwellings", "housing_net_fraction", "target_dwelling_area_m2"):
        raw.pop(field)
    result = evaluate(raw)
    assert result.status == "BOUNDED_SCENARIO" and result.housing_status == "NOT_APPLICABLE"
    assert result.bounds.height_modeled_floor_count == 1 and result.bounds.gross_upper_bound_m2 == 350
    assert result.bounds.dwelling_upper_bound is None


def test_height_prefix_never_reorders_floors_or_ignores_extra_height():
    raw = full(); raw["floor_heights_m"] = [4, 5, 1]; raw["additional_height_m"] = 2; raw["max_height_m"] = 10
    bound = evaluate(raw).bounds
    assert bound.height_modeled_floor_count == 1 and bound.modeled_height_m == 6
    raw["additional_height_m"] = 11
    assert evaluate(raw).bounds.height_modeled_floor_count == 0
    assert evaluate(raw).bounds.modeled_height_m == 0


@pytest.mark.parametrize("field,value", [("net_parcel_area_m2", 1001), ("first_floor_buildable_area_m2", 801),
                                        ("upper_floor_buildable_area_m2", 801)])
def test_contradictory_area_is_rejected_not_silently_clamped(field, value):
    raw = full(); raw[field] = value
    with pytest.raises(ValueError, match=field): evaluate(raw)


def rectangle(w, h):
    return [[0, 0], [w, 0], [w, h], [0, h]]


def polygon_request():
    raw = full()
    # Explicit polygons use exact local metre coordinates and replace the areas.
    for name, area, poly in (
        ("parcel_polygon_m", "gross_parcel_area_m2", rectangle(40, 25)),
        ("net_parcel_polygon_m", "net_parcel_area_m2", rectangle(32, 25)),
        ("first_floor_buildable_polygon_m", "first_floor_buildable_area_m2", rectangle(14, 25)),
        ("upper_floor_buildable_polygon_m", "upper_floor_buildable_area_m2", rectangle(12, 25)),
    ):
        raw.pop(area)
        raw[name] = poly
        raw["evidence"][name] = dict(EVIDENCE)
    return raw


def test_exact_submitted_polygon_area_and_containment_only():
    raw = polygon_request(); result = evaluate(raw)
    assert result.status == "BOUNDED_SCENARIO" and result.polygon_geometry_verified
    assert result.geometry_basis == "DECLARED_POLYGONS"
    assert result.bounds.gross_upper_bound_m2 == 950
    assert result.exact_bounds["gross_parcel_area_m2"] == "1000"
    assert result.exact_bounds["net_parcel_area_m2"] == "800"
    assert result.geometry_checks["first_floor_buildable_polygon_m"] == "CONTAINED_IN_DECLARED_PARENT"
    for key in ("parcel_polygon_m", "net_parcel_polygon_m", "first_floor_buildable_polygon_m", "upper_floor_buildable_polygon_m"):
        raw[key] = list(reversed(raw[key][1:] + raw[key][:1]))
    assert evaluate(raw).exact_bounds == result.exact_bounds
    assert not result.professional_approval and not result.zoning_compliance_verified


def test_polygon_missing_parent_or_evidence_abstains():
    raw = polygon_request(); raw.pop("net_parcel_polygon_m")
    raw["net_parcel_area_m2"] = 800
    result = evaluate(raw)
    assert result.bounds.gross_upper_bound_m2 is None and not result.polygon_geometry_verified
    assert any(x.code == "MISSING_PARENT_GEOMETRY" and x.field == "net_parcel_polygon_m" for x in result.missing_inputs)
    raw = polygon_request(); raw["evidence"].pop("first_floor_buildable_polygon_m")
    assert evaluate(raw).bounds.gross_upper_bound_m2 is None


@pytest.mark.parametrize("polygon", [
    [[0, 0], [12, 12], [0, 12], [12, 0]],  # self-intersection
    [[0, 0], [1, 0], [1, 0], [0, 1]],  # repeated vertex
    [[0, 0], [1.0001, 0], [1, 1], [0, 1]],  # off the declared grid
    [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],  # repeated closing point
])
def test_invalid_polygons_reject_instead_of_repair(polygon):
    raw = polygon_request(); raw["first_floor_buildable_polygon_m"] = polygon
    with pytest.raises(ValueError, match="first_floor_buildable_polygon_m"): evaluate(raw)


def test_outside_concavity_rejects_even_with_vertices_in_parent_and_smaller_area():
    raw = polygon_request()
    raw["net_parcel_polygon_m"] = [[0, 0], [30, 0], [30, 25], [20, 25], [20, 5], [10, 5], [10, 25], [0, 25]]
    raw["first_floor_buildable_polygon_m"] = [[5, 10], [25, 10], [25, 11], [5, 11]]
    raw["upper_floor_buildable_polygon_m"] = rectangle(5, 5)
    with pytest.raises(ValueError, match="se extiende fuera"): evaluate(raw)
    raw = polygon_request(); raw["net_parcel_area_m2"] = 801
    with pytest.raises(ValueError, match="contradice el área exacta"): evaluate(raw)


@pytest.mark.parametrize("field,value", [("gross_parcel_area_m2", True), ("net_parcel_area_m2", -1),
                                        ("max_occupation_first_pct", 101), ("max_floors", 1.0),
                                        ("constructibility_coefficient", "1.5"), ("computable_fraction", 0),
                                        ("floor_heights_m", [0]), ("max_height_m", float("inf"))])
def test_invalid_numeric_inputs_are_not_silently_coerced(field, value):
    raw = full(); raw[field] = value
    with pytest.raises(ValidationError): evaluate(raw)


def test_evidence_date_reference_and_keys_are_validated():
    for update in ({"reference": "   "}, {"date": "2026-02-30"}, {"date": "2026-1-2"}):
        raw = full(); raw["evidence"]["max_height_m"].update(update)
        with pytest.raises(ValidationError): evaluate(raw)
    raw = full(); raw["evidence"]["made_up"] = dict(EVIDENCE)
    with pytest.raises(ValidationError): evaluate(raw)


def exact(value):
    return Fraction(str(value))


def oracle(raw):
    """Independent exact arithmetic witness for numeric declarations only."""
    net, gross = exact(raw["net_parcel_area_m2"]), exact(raw["gross_parcel_area_m2"])
    occupation_base = net if raw["occupation_basis"] == "net_parcel" else gross
    far_base = net if raw["constructibility_basis"] == "net_parcel" else gross
    prefix = [sum(map(exact, raw["floor_heights_m"][:i]), exact(raw["additional_height_m"]))
              for i in range(1, min(raw["max_floors"], len(raw["floor_heights_m"])) + 1)]
    n = sum(h <= exact(raw["max_height_m"]) for h in prefix)
    first = min(net, exact(raw["first_floor_buildable_area_m2"]), occupation_base * exact(raw["max_occupation_first_pct"]) / 100)
    upper = min(net, exact(raw["upper_floor_buildable_area_m2"]), occupation_base * exact(raw["max_occupation_upper_pct"]) / 100)
    footprint_sum = first + (n - 1) * upper if n and first else Fraction(0)
    far = far_base * exact(raw["constructibility_coefficient"])
    bound = min(footprint_sum, far / exact(raw["computable_fraction"]))
    density_base = exact(raw["gross_density_area_m2"])
    density = min(raw["density_limit_max_dwellings"], density_base * exact(raw["density_limit_dwellings_per_ha"]) // 10_000)
    units = min(density, bound * exact(raw["housing_net_fraction"]) // exact(raw["target_dwelling_area_m2"]))
    return n, bound, units


def test_random_exact_constraint_oracle_and_monotonicity():
    rng = random.Random(120312)
    for _ in range(600):
        net = rng.randint(1, 10000)
        raw = full()
        raw.update(net_parcel_area_m2=net, gross_parcel_area_m2=net + rng.randint(0, 1000),
                   first_floor_buildable_area_m2=rng.randint(0, net), upper_floor_buildable_area_m2=rng.randint(0, net),
                   max_occupation_first_pct=rng.randint(0, 1000) / 10, max_occupation_upper_pct=rng.randint(0, 1000) / 10,
                   constructibility_coefficient=rng.randint(0, 300) / 100,
                   occupation_basis=rng.choice(["gross_parcel", "net_parcel"]),
                   constructibility_basis=rng.choice(["gross_parcel", "net_parcel"]),
                   floor_heights_m=[rng.randint(10, 50) / 10 for _ in range(rng.randint(1, 10))],
                   additional_height_m=rng.randint(0, 20) / 10, max_height_m=rng.randint(0, 500) / 10,
                   max_floors=rng.randint(0, 10), computable_fraction=rng.randint(1, 100) / 100,
                   density_basis="gross_density_area", gross_density_area_m2=net + rng.randint(0, 10000),
                   density_limit_dwellings_per_ha=rng.randint(0, 500), density_limit_max_dwellings=rng.randint(0, 500),
                   housing_net_fraction=rng.randint(1, 100) / 100, target_dwelling_area_m2=rng.randint(1, 100))
        n, bound, units = oracle(raw)
        result = evaluate(raw)
        assert result.status == "BOUNDED_SCENARIO"
        assert result.bounds.height_modeled_floor_count == n
        assert Fraction(result.exact_bounds["gross_upper_bound_m2"]) == bound
        assert exact(result.bounds.gross_upper_bound_m2) <= bound
        assert result.bounds.dwelling_upper_bound == units
        relaxed = copy.deepcopy(raw)
        relaxed["max_height_m"] += 1
        relaxed["max_floors"] += 1
        relaxed["constructibility_coefficient"] += .1
        assert Fraction(evaluate(relaxed).exact_bounds["gross_upper_bound_m2"]) >= bound


def test_real_endpoint_schema_partial_response_and_malformed_request():
    from main import app
    client = TestClient(app)
    url = "/api/v1/calculate/cabida-envelope"
    response = client.post(url, json=full())
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["status"] == "BOUNDED_SCENARIO" and data["bounds"]["gross_upper_bound_m2"] == 950
    assert data["professional_approval"] is False and data["zoning_compliance_verified"] is False
    partial = client.post(url, json={"use_category": "residencial"})
    assert partial.status_code == 200 and partial.json()["bounds"]["gross_upper_bound_m2"] is None
    invalid = client.post(url, json={**full(), "net_parcel_area_m2": 1100})
    assert invalid.status_code == 422
    assert url in app.openapi()["paths"]
    assert "/api/v1/calculate/cabida" in app.openapi()["paths"]


def test_no_specific_upper_occupation_limit_uses_only_declared_upper_geometry_not_first_occupation():
    raw = full()
    raw["max_occupation_first_pct"] = 20  # first area cap 160
    raw.pop("max_occupation_upper_pct")
    raw["not_applicable"] = ["max_occupation_upper_pct", "max_floors"]
    raw.pop("max_floors")
    result = evaluate(raw)
    assert result.status == "BOUNDED_SCENARIO"
    assert result.bounds.first_floor_occupation_limit_m2 == 160
    assert result.bounds.upper_floor_occupation_limit_m2 is None
    assert result.bounds.upper_floor_footprint_limit_m2 == 300
    assert result.bounds.height_modeled_floor_count == 3
    assert result.bounds.gross_upper_bound_m2 == 760  # 160 + 2 × 300
    assert result.applicability["max_floors"] == result.applicability["max_occupation_upper_pct"] == "NO_SPECIFIC_LIMIT_DECLARED"
    assert not result.zoning_compliance_verified
    assert result.input_evidence["max_occupation_upper_pct"].date == EVIDENCE["date"]
    raw["evidence"].pop("max_occupation_upper_pct")
    result = evaluate(raw)
    assert result.applicability["max_occupation_upper_pct"] == "UNKNOWN"
    assert result.bounds.gross_upper_bound_m2 is None


def test_explicit_no_specific_limits_differ_from_unknown_and_must_not_conflict_with_values():
    raw = full()
    raw["not_applicable"] = ["max_height_m", "max_floors", "constructibility_coefficient",
                             "max_occupation_first_pct", "max_occupation_upper_pct"]
    for k in raw["not_applicable"]:
        raw.pop(k)
    raw.pop("constructibility_basis"); raw.pop("occupation_basis")
    result = evaluate(raw)
    assert result.status == "BOUNDED_SCENARIO"
    assert result.bounds.height_modeled_floor_count == 4 and result.bounds.modeled_height_m == 13
    assert result.bounds.gross_upper_bound_m2 == 1250
    assert result.bounds.constructibility_limit_computable_m2 is None
    assert result.bounds.first_floor_occupation_limit_m2 is None
    assert set(result.applicability.values()) == {"NO_SPECIFIC_LIMIT_DECLARED"}
    raw["max_floors"] = 0
    with pytest.raises(ValidationError, match="simultáneamente"): evaluate(raw)
    raw = full(); raw["not_applicable"] = ["density_limit_dwellings_per_ha"]
    with pytest.raises(ValidationError): evaluate(raw)


def test_coquimbo_plan_arithmetic_witness_only_conditional_caps_no_geometry_inference():
    # 35,403.28 m² is the supplied plan figure. This witness declares it as
    # a provisional net-base assumption solely to reproduce the arithmetic;
    # it does not establish affected land, density area, or legal interpretation.
    raw = {
        "use_category": "mixto", "net_parcel_area_m2": 35403.28,
        "constructibility_basis": "net_parcel", "constructibility_coefficient": 4,
        "occupation_basis": "net_parcel", "max_occupation_first_pct": 70,
        "not_applicable": ["max_occupation_upper_pct"], "max_height_m": 30,
        "evidence": {k: {"reference": "Caso Coquimbo declarado; base neta aritmética condicionada a confirmar", "date": "2026-12-30"} for k in (
            "net_parcel_area_m2", "constructibility_basis", "constructibility_coefficient", "occupation_basis",
            "max_occupation_first_pct", "max_occupation_upper_pct", "max_height_m")},
    }
    result = evaluate(raw)
    assert result.status == "INSUFFICIENT_DATA" and result.geometry_status == "INSUFFICIENT_DATA"
    assert result.bounds.first_floor_occupation_limit_m2 == 24782.296
    assert result.bounds.constructibility_limit_computable_m2 == 141613.12
    assert result.bounds.upper_floor_occupation_limit_m2 is None
    assert result.bounds.first_floor_footprint_limit_m2 is None
    assert result.bounds.gross_upper_bound_m2 is None and result.bounds.dwelling_upper_bound is None
    assert result.applicability["max_occupation_upper_pct"] == "NO_SPECIFIC_LIMIT_DECLARED"
    assert not result.polygon_geometry_verified and not result.professional_approval


def test_extreme_fraction_overflow_or_underflow_fails_closed_not_false_zero():
    raw = full(); raw["computable_fraction"] = 1e-310
    with pytest.raises(ValueError, match="representación"): evaluate(raw)
    raw = full(); raw["gross_parcel_area_m2"] = 1e-310; raw["net_parcel_area_m2"] = 1e-310
    raw["first_floor_buildable_area_m2"] = 1e-310; raw["upper_floor_buildable_area_m2"] = 1e-310
    raw["constructibility_coefficient"] = 1e-310
    with pytest.raises(ValueError, match="resolución"): evaluate(raw)


def test_endpoint_rejects_duplicate_constraints_and_evidence_nonfinite_deep_json_and_oversize():
    from main import app
    client = TestClient(app); url = "/api/v1/calculate/cabida-envelope"
    for raw in (
        b'{"use_category":"comercial","max_height_m":1,"max_height_m":100}',
        b'{"use_category":"comercial","evidence":{"max_height_m":{"reference":"one","reference":"two","date":"2026-12-30"}}}',
        b'{"use_category":"comercial","max_height_m":NaN}',
        b'{"use_category":"comercial","other":' + b'['*1500 + b'0' + b']'*1500 + b'}',
    ):
        r = client.post(url, content=raw, headers={"Content-Type": "application/json"})
        assert r.status_code == 422 and r.headers["cache-control"] == "no-store"
    assert client.post(url, content=b"{}" + b" "*131072, headers={"Content-Type":"application/json"}).status_code == 413
    assert client.post(url, content=b"{}", headers={"Content-Type":"text/plain"}).status_code == 415
    invalid = client.post(url, json={"use_category":"comercial", "max_height_m": True})
    assert invalid.status_code == 422 and invalid.headers["cache-control"] == "no-store"
    assert not any("input" in row for row in invalid.json()["detail"])
