import copy
import json
import pytest
from app.core import plus_candidate_screen as core


def candidate(**changes):
    return dict(id="A", label="Synthetic parcel A", commune="Las Condes",
                latitude=-33.4, longitude=-70.5, area_m2=1000,
                availability="operator_declared_available",
                zoning_status="operator_declared_reviewed_compatible",
                asking_land_price_clp=100_000_000, source_status="synthetic",
                source_note="Fictional training example", source_date=None, **{}) | changes


def criteria(**changes):
    return dict(commune="Las Condes", max_land_price_clp=100_000_000,
                min_area_m2=1000, require_declared_available=True,
                require_declared_zoning_reviewed=True) | changes


def test_order_bounds_and_counts_without_ranking():
    rows = [candidate(id="B", area_m2=999), candidate(id="A"),
            candidate(id="C", asking_land_price_clp=None),
            candidate(id="D", source_status="operator_declared", source_note="Operator note, not checked")]
    before = copy.deepcopy(rows)
    output = core.screen_candidates(rows, criteria())
    assert rows == before
    assert [r["candidate"]["id"] for r in output["candidates"]] == ["B", "A", "C", "D"]
    assert [r["status"] for r in output["candidates"]] == [
        "blocked_by_declared_constraint", "passes_declared_filters", "needs_information", "passes_declared_filters"]
    assert output["status_counts"] == dict(passes_declared_filters=2, blocked_by_declared_constraint=1, needs_information=1)
    assert output["synthetic_candidate_count"] == 3 and output["operator_declared_candidate_count"] == 1
    assert all(output[k] is False for k in (
        "source_verified", "availability_verified", "zoning_verified", "professional_approval", "ranked", "roi_estimated"))
    assert "synthetic_not_a_listing" in output["candidates"][1]["warnings"]
    assert "operator_facts_unverified" in output["candidates"][3]["warnings"]
    assert "asking_land_price_missing" in output["candidates"][2]["missing_required_information"]
    assert len(output["candidates"][1]["matched_filters"]) == 5
    output["candidates"][0]["candidate"]["label"] = "edited"
    assert rows == before
    json.dumps(output, allow_nan=False)


def test_known_incompatible_always_blocks_even_with_missing_and_optional():
    c = candidate(commune=None, asking_land_price_clp=None, area_m2=None,
                  availability="operator_declared_unavailable",
                  zoning_status="operator_declared_reviewed_incompatible")
    f = criteria(require_declared_available=False, require_declared_zoning_reviewed=False)
    row = core.screen_candidates([c], f)["candidates"][0]
    assert row["status"] == "blocked_by_declared_constraint"
    assert row["blocking_reasons"] == ["declared_unavailable", "declared_zoning_incompatible"]
    assert row["missing_required_information"] == ["commune_missing", "asking_land_price_missing", "area_missing"]


def test_unknown_required_never_passes_even_if_other_filters_match():
    c = candidate(availability="unknown", zoning_status="unknown", latitude=None, longitude=None)
    row = core.screen_candidates([c], criteria())["candidates"][0]
    assert row["status"] == "needs_information"
    assert set(row["missing_required_information"]) == {"availability_unknown", "zoning_review_unknown"}
    assert set(row["warnings"]) >= {"availability_unknown", "zoning_review_unknown", "coordinates_missing"}
    f = criteria(require_declared_available=False, require_declared_zoning_reviewed=False)
    optional = core.screen_candidates([c], f)["candidates"][0]
    assert optional["status"] == "passes_declared_filters"
    assert set(optional["warnings"]) >= {"availability_unknown", "zoning_review_unknown"}
    assert optional["missing_required_information"] == []


def test_zero_asking_price_is_literal_not_roi_and_no_requested_filter_warning():
    f = criteria(commune=None, max_land_price_clp=None, min_area_m2=None,
                 require_declared_available=False, require_declared_zoning_reviewed=False)
    row = core.screen_candidates([candidate(asking_land_price_clp=0, availability="unknown", zoning_status="unknown")], f)["candidates"][0]
    assert row["status"] == "passes_declared_filters"
    assert "no_requested_filters" in row["warnings"] and row["matched_filters"] == []
    assert core.screen_candidates([candidate(asking_land_price_clp=0)], criteria(max_land_price_clp=0))["candidates"][0]["status"] == "passes_declared_filters"
    assert core.screen_candidates([], f)["candidate_count"] == 0


@pytest.mark.parametrize("change", [
    {"latitude": 91}, {"longitude": -181}, {"latitude": True}, {"latitude": None},
    {"longitude": float("nan")}, {"latitude": float("-inf")}, {"latitude": 10**1000},
    {"area_m2": 0}, {"area_m2": -1}, {"area_m2": float("inf")}, {"area_m2": True},
    {"area_m2": 10**9 + 1}, {"asking_land_price_clp": 1.0}, {"asking_land_price_clp": True},
    {"asking_land_price_clp": -1}, {"asking_land_price_clp": 10**15+1},
    {"availability": "available"}, {"availability": []}, {"zoning_status": "verified"},
    {"source_status": "externally_verified"}, {"source_status": {}}, {"source_date": "2027-02-29"},
    {"source_date": "20261229"}, {"source_note": ""}, {"source_note": "x\nX"},
    {"source_note": "x"*501}, {"label": "X\u202e"}, {"id": "X\n"}, {"id": ".."},
    {"commune": " "}, {"source_url": "https://example.invalid"}, {"ranking": 1},
])
def test_strict_invalid_candidate_rejects_whole_screen(change):
    with pytest.raises(ValueError):
        core.screen_candidates([candidate(), candidate(id="B") | change], criteria())


@pytest.mark.parametrize("change", [
    {"max_land_price_clp": -1}, {"max_land_price_clp": 1.0}, {"max_land_price_clp": False},
    {"min_area_m2": 0}, {"min_area_m2": float("nan")}, {"min_area_m2": "1000"},
    {"require_declared_available": 1}, {"require_declared_zoning_reviewed": None},
    {"commune": ""}, {"weight": 1}, {"rank": True},
])
def test_invalid_criteria(change):
    with pytest.raises(ValueError):
        core.screen_candidates([candidate()], criteria(**change))


def test_exact_schema_bounds_duplicates_and_commune_literal():
    with pytest.raises(ValueError):
        core.screen_candidates([candidate(id="A"), candidate(id="a")], criteria())
    with pytest.raises(ValueError):
        core.screen_candidates([candidate(id=f"A{i}") for i in range(31)], criteria())
    assert core.screen_candidates([candidate(id=f"A{i}") for i in range(30)], criteria())["candidate_count"] == 30
    c = candidate(); c.pop("source_date")
    with pytest.raises(ValueError):
        core.screen_candidates([c], criteria())
    f = criteria(); f.pop("commune")
    with pytest.raises(ValueError):
        core.screen_candidates([candidate()], f)
    c = candidate(commune="Peñalolén", latitude=-90, longitude=180, area_m2=10**9, asking_land_price_clp=10**15, source_date="2024-02-29")
    f = criteria(commune="PEÑALOLÉN", max_land_price_clp=10**15, min_area_m2=10**9)
    assert core.screen_candidates([c], f)["candidates"][0]["status"] == "passes_declared_filters"
    assert core.screen_candidates([c], f | {"commune": "Penalolen"})["candidates"][0]["blocking_reasons"] == ["commune_mismatch"]
