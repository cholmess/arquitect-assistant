import pytest
from pydantic import ValidationError
from app.core.cabida_density_rules import DensityEquivalenceRequest, density_equivalence

EVIDENCE = {"reference": "Antecedente sintético identificado", "date": "2026-10-02"}


def request(**kwargs):
    return DensityEquivalenceRequest.model_validate({
        "rule_snapshot": "OGUC-2026-10-02", "applicable_snapshot_confirmed": True,
        "residential_dwelling_destination": True, "density_value": 280,
        "density_unit": "gross_habitants_per_ha", "density_evidence": EVIDENCE,
        "scenario": "base", "gross_density_area_m2": 2800, "gross_area_evidence": EVIDENCE,
        **kwargs,
    })


def test_versioned_base_arithmetic_is_exact_and_not_legal_limit():
    out = density_equivalence(request())
    assert out["equivalent_dwellings_per_ha"] == {"numerator": "100", "denominator": "1", "approximate": 100.0}
    assert out["unrounded_equivalent_dwelling_count"]["approximate"] == 28
    assert out["legal_dwelling_limit"] is None
    assert out["professional_approval"] is False


def test_legacy_prc_viv_ha_explicit_factor_four_before_divisor():
    out = density_equivalence(request(density_value=70, density_unit="prc_dwellings_per_ha"))
    assert out["normalized_gross_habitants_per_ha"]["approximate"] == 280
    assert out["equivalent_dwellings_per_ha"]["approximate"] == 100


@pytest.mark.parametrize("kind,measurement,limit", [
    ("existing_station", "public_pedestrian_route", 600),
    ("projected_station", "public_pedestrian_route", 600),
    ("existing_express_road", "project_access_to_road_axis", 200),
    ("existing_trunk_road", "project_access_to_road_axis", 100),
])
def test_exact_proximity_threshold(kind, measurement, limit):
    proof = {"kind": kind, "measurement": measurement, "distance_m": limit, "evidence": EVIDENCE}
    if kind == "projected_station":
        proof["awarded_contract"] = EVIDENCE
    out = density_equivalence(request(scenario="proximity", proximity=proof))
    assert out["equivalent_dwellings_per_ha"]["approximate"] == 200
    assert out["unrounded_equivalent_dwelling_count"]["approximate"] == 56
    proof["distance_m"] = limit + .001
    out = density_equivalence(request(scenario="proximity", proximity=proof))
    assert out["status"] == "INCOMPLETE"
    assert out["equivalent_dwellings_per_ha"] is None
    assert out["unrounded_equivalent_dwelling_count"] is None


def test_missing_adjudication_never_assumes_factor_1_4():
    out = density_equivalence(request(scenario="proximity", proximity={
        "kind":"projected_station", "measurement":"public_pedestrian_route", "distance_m":500, "evidence":EVIDENCE,
    }))
    assert out["status"] == "INCOMPLETE"
    assert out["inhabitants_per_dwelling"] is None
    assert "adjudicación" in out["blocker"]


@pytest.mark.parametrize("override", [
    {"rule_snapshot": "OGUC-2025"}, {"applicable_snapshot_confirmed": False},
    {"residential_dwelling_destination": False}, {"applicable_snapshot_confirmed": 1}, {"density_unit": "net_habitants_per_ha"},
    {"density_value": True}, {"gross_area_evidence": None},
    {"density_evidence": {"reference":" ", "date":"2026-10-02"}},
])
def test_unsupported_scope_fails_closed(override):
    with pytest.raises(ValidationError):
        request(**override)


def test_exact_fraction_not_rounded_and_area_optional():
    out = density_equivalence(request(density_value=100, gross_density_area_m2=999))
    assert out["equivalent_dwellings_per_ha"]["numerator"] == "250"
    assert out["equivalent_dwellings_per_ha"]["denominator"] == "7"
    assert out["unrounded_equivalent_dwelling_count"]["numerator"] == "999"
    assert out["unrounded_equivalent_dwelling_count"]["denominator"] == "280"
    out = density_equivalence(request(gross_density_area_m2=None, gross_area_evidence=None))
    assert out["unrounded_equivalent_dwelling_count"] is None


def test_public_http_entrypoint_and_missing_confirmations():
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as client:
        payload = request().model_dump(mode="json")
        response = client.post("/api/v1/calculate/density-equivalence", json=payload)
        assert response.status_code == 200
        assert response.json()["unrounded_equivalent_dwelling_count"]["approximate"] == 28
        del payload["applicable_snapshot_confirmed"]
        assert client.post("/api/v1/calculate/density-equivalence", json=payload).status_code == 422


@pytest.mark.parametrize("path", ["density-equivalence", "planar-cuts"])
def test_ambiguous_json_rejected_for_all_new_cabida_routes(path):
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as client:
        response=client.post("/api/v1/calculate/"+path, content='{"scope_confirmed":false,"scope_confirmed":true}', headers={"Content-Type":"application/json"})
        assert response.status_code==422
        assert "ambiguo" in response.json()["detail"]
        assert response.headers["cache-control"]=="no-store"
