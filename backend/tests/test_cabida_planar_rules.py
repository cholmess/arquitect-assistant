import pytest
from pydantic import ValidationError

from app.core.cabida_planar_rules import PlanarCutsRequest, planar_cuts

EVIDENCE = {"reference":"Ejemplo matemático explícito", "date":"2026-10-02"}
FACE = {"openings":"without_openings","declared_angle_deg":70,"local_min_setback_m":0}


def request(**kwargs):
    return PlanarCutsRequest.model_validate({
        "rule_snapshot":"OGUC-2026-10-02", "scope_confirmed":True,
        "scenario_type":"flat_rectangular_isolated_single_ordinary_street",
        "parcel_width_m":30, "parcel_depth_m":40, "height_cuts_m":[3.5,6,7,9],
        "front_setback_m":5, "width_between_official_lines_m":20, "front_angle_deg":70,
        "left":FACE, "right":FACE, "rear":FACE,
        "parcel_evidence":EVIDENCE,"restriction_evidence":EVIDENCE, **kwargs,
    })


def test_independent_oguc_reference_cuts():
    result = planar_cuts(request())
    assert [r["neighbors"]["left"]["oguc_minimum_distance_m"] for r in result["cuts"]] == [1.4,2.5,2.5,4]
    assert result["cuts"][1]["rectangular_slice_area_m2"] == pytest.approx(812.5)
    assert result["cuts"][3]["rectangular_slice_area_m2"] == pytest.approx(682)
    assert result["zoning_compliance_verified"] is False


def test_openings_stricter_local_setback_and_angle_can_all_bind():
    result = planar_cuts(request(height_cuts_m=[3.5,7,9],
                                left={**FACE,"openings":"with_openings"},
                                right={**FACE,"local_min_setback_m":5},
                                rear={**FACE,"declared_angle_deg":40}))
    last = result["cuts"][-1]
    assert result["cuts"][0]["neighbors"]["left"]["applied_m"] == 3
    assert last["neighbors"]["right"]["applied_m"] == 5
    assert last["neighbors"]["rear"]["applied_m"] > 10


def test_street_rasante_origin_midpoint_not_front_lot_line():
    result = planar_cuts(request(front_setback_m=0,width_between_official_lines_m=4,front_angle_deg=45,height_cuts_m=[9]))
    assert result["cuts"][0]["front"]["applied_m"] == pytest.approx(7)


def test_narrow_parcel_zero_slice_without_inverted_polygon():
    out = planar_cuts(request(parcel_width_m=3,height_cuts_m=[9]))
    assert out["cuts"][0]["rectangular_slice_area_m2"] == 0
    assert out["cuts"][0]["slice_polygon_m"] is None


@pytest.mark.parametrize("overrides", [
    {"scope_confirmed":False},{"scope_confirmed":1},{"scenario_type":"sloped"},
    {"height_cuts_m":[3,2]}, {"width_between_official_lines_m":101},
    {"left":{**FACE,"openings":"unknown"}},{"right":{**FACE,"declared_angle_deg":90}},
])
def test_unsupported_scenarios_fail_closed(overrides):
    with pytest.raises(ValidationError):
        request(**overrides)


def test_api_entrypoint():
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as client:
        response=client.post("/api/v1/calculate/planar-cuts",json=request().model_dump(mode="json"))
        assert response.status_code==200
        assert response.json()["cuts"][3]["rectangular_slice_area_m2"]==682
