"""Bounded conceptual commercial fit test, no inferred layouts or parking."""
from decimal import Decimal, localcontext
import copy
import json
import random

import pytest

from app.core.plus_retail_layout import PROGRAM_FIELDS, evaluate_retail_layout


def site(**changes):
    return {
        "width_m": 20, "depth_m": 30,
        "setback_left_m": 2, "setback_right_m": 3,
        "setback_front_m": 4, "setback_back_m": 5,
        "max_coverage_ratio": 1, "max_floor_area_ratio": 10,
        "floors": 1, "floor_height_m": 3, "max_height_m": 9,
        "target_gross_m2": None, **changes,
    }


def program(**changes):
    return {"unit_count": 3, "unit_frontage_m": 4, "unit_depth_m": 8,
            "aisle_depth_m": 2, "parking_rectangle": None, **changes}


def rect(r):
    return tuple(Decimal(str(r[k])) for k in ("x", "y", "width", "depth"))


def inside(a, b):
    x, y, w, d = rect(a)
    X, Y, W, D = rect(b)
    return x >= X and y >= Y and x+w <= X+W and y+d <= Y+D


def overlap(a, b):
    x, y, w, d = rect(a)
    X, Y, W, D = rect(b)
    return max(x, X)<min(x+w, X+W) and max(y, Y)<min(y+d, Y+D)


def assert_layout(r):
    assert r["status"] == "layout_ready" and not r["reasons"]
    ground = r["site_envelope"]["rectangles"]["footprint"]
    units, aisle, parking = (r["rectangles"][k] for k in ("units", "aisle", "parking"))
    assert len(units) == r["program"]["unit_count"]
    assert [u["unit_index"] for u in units] == list(range(1, len(units)+1))
    all_rects = [*units, aisle]
    assert all(inside(a, ground) for a in all_rects)
    assert not any(overlap(a,b) for i,a in enumerate(all_rects) for b in all_rects[i+1:])
    for u in units:
        x, y, w, d = rect(u)
        assert w == Decimal(str(r["program"]["unit_frontage_m"]))
        assert d == Decimal(str(r["program"]["unit_depth_m"]))
        assert y == rect(aisle)[1] + rect(aisle)[3]
    assert all(rect(a)[0] + rect(a)[2] == rect(b)[0] for a,b in zip(units,units[1:]))
    assert rect(aisle)[0] == rect(units[0])[0]
    assert rect(aisle)[2] == len(units)*rect(units[0])[2]
    assert rect(aisle)[3] == Decimal(str(r["program"]["aisle_depth_m"]))
    assert all(v*1000 == (v*1000).to_integral_value() for a in all_rects for v in rect(a))
    if parking:
        assert inside(parking, r["site_envelope"]["rectangles"]["parcel"])
        assert not overlap(parking, ground)
        assert rect(parking) == tuple(Decimal(str(r["program"]["parking_rectangle"][k]))
                                      for k in ("x_m","y_m","width_m","depth_m"))
    else:
        assert r["program"]["parking_rectangle"] is None
    assert r["metrics"]["unassigned_ground_footprint_area_m2"] >= 0
    assert json.dumps(r, allow_nan=False)


def assert_blocked(r, reason):
    assert r["status"] == "blocked"
    assert reason in r["reasons"]
    assert r["rectangles"] == {"units": [], "aisle": None, "parking": None}
    assert r["metrics"]["unassigned_ground_footprint_area_m2"] is None
    assert json.dumps(r, allow_nan=False)


def test_explicit_ground_row_and_aisle_area_and_unchanged_assumptions():
    s, p = site(), program()
    before = copy.deepcopy((s,p))
    r = evaluate_retail_layout(s,p)
    assert (s,p) == before
    assert r["site_envelope"]["assumptions"] == s and r["program"] == p
    assert_layout(r)
    assert r["rectangles"]["aisle"] == {"x":3.5,"y":9.5,"width":12.0,"depth":2.0}
    assert r["metrics"] == {
        "required_program_width_m":12.0,"required_program_depth_m":10.0,
        "unit_area_m2":32.0,"total_unit_area_m2":96.0,"aisle_area_m2":24.0,
        "required_program_area_m2":120.0,"ground_footprint_area_m2":315.0,
        "unassigned_ground_footprint_area_m2":195.0,"declared_parking_rectangle_area_m2":None,
    }
    assert evaluate_retail_layout(s,p) == r
    with localcontext() as ctx:
        ctx.prec=4
        assert evaluate_retail_layout(s,p) == r


def test_parking_only_operator_rectangle_not_inferred_and_touch_not_overlap():
    p = program(parking_rectangle={"x_m":0,"y_m":4,"width_m":2,"depth_m":5})
    r = evaluate_retail_layout(site(),p)
    assert_layout(r)
    assert r["rectangles"]["parking"] == {"x":0.0,"y":4.0,"width":2.0,"depth":5.0}
    assert r["metrics"]["declared_parking_rectangle_area_m2"] == 10
    assert "parking_count" not in r["metrics"]
    assert any("No se infieren plazas" in s for s in r["limitations"])


def test_ground_area_does_not_multiply_by_floors():
    r = evaluate_retail_layout(site(floors=3),program(unit_count=5,unit_frontage_m=4))
    assert_blocked(r,"unit_row_exceeds_footprint_width")
    assert r["site_envelope"]["gross_floor_area_m2"] == 945
    assert r["metrics"]["ground_footprint_area_m2"] == 315


def test_area_fits_but_no_rotation_or_inferred_reduction():
    # Width 16 > available 15, depth 10 <21. Rotating could fit, but the
    # declared frontage alignment must not be changed automatically.
    r = evaluate_retail_layout(site(),program(unit_count=4,unit_frontage_m=4))
    assert_blocked(r,"unit_row_exceeds_footprint_width")
    assert r["metrics"]["required_program_area_m2"] < r["metrics"]["ground_footprint_area_m2"]
    assert r["program"]["unit_count"] == 4


@pytest.mark.parametrize("s,p,reason", [
    (site(max_height_m=2),program(),"site_envelope_blocked"),
    (site(target_gross_m2=80),program(),"program_exceeds_ground_footprint_area"),
    (site(),program(unit_depth_m=20,aisle_depth_m=2),"unit_depth_plus_aisle_exceeds_footprint_depth"),
    (site(),program(unit_count=100,unit_frontage_m=10000),"unit_row_exceeds_footprint_width"),
    (site(),program(parking_rectangle={"x_m":19,"y_m":0,"width_m":2,"depth_m":1}),"parking_rectangle_outside_parcel"),
    # Overlap with building, even though outside the actual unit/aisle row.
    (site(),program(parking_rectangle={"x_m":2,"y_m":4,"width_m":1,"depth_m":1}),"parking_rectangle_overlaps_building_footprint"),
    (site(width_m=10.001,setback_left_m=.0005,setback_right_m=.0005),
     program(unit_count=2,unit_frontage_m=5),"program_has_no_millimetre_grid_placement"),
])
def test_impossible_cases_withhold_whole_layout(s,p,reason):
    assert_blocked(evaluate_retail_layout(s,p),reason)


def test_exact_fit_no_grid_seam_overlap_and_submillimetre_refused():
    s=site(width_m=10.0,depth_m=5.0,setback_left_m=0,setback_right_m=0,
           setback_front_m=0,setback_back_m=0)
    r=evaluate_retail_layout(s,program(unit_count=100,unit_frontage_m=.1,unit_depth_m=4.999,aisle_depth_m=.001))
    assert_layout(r)
    assert r["metrics"]["unassigned_ground_footprint_area_m2"]==0
    with pytest.raises(ValueError,match="1 mm"):
        evaluate_retail_layout(s,program(unit_frontage_m=1.00001))
    with pytest.raises(ValueError,match="1 mm"):
        evaluate_retail_layout(s,program(parking_rectangle={"x_m":.0001,"y_m":0,"width_m":1,"depth_m":1}))


@pytest.mark.parametrize("key,value", [
    ("unit_count", True),("unit_count",1.0),("unit_count",0),("unit_count",101),
    ("unit_frontage_m",False),("unit_frontage_m",0),("unit_frontage_m",10001),
    ("unit_frontage_m",10**500),("unit_frontage_m",float("nan")),
    ("unit_depth_m",float("inf")),("unit_depth_m",-1),("unit_depth_m","2"),
    ("aisle_depth_m",0),("aisle_depth_m",0.0009),
    ("parking_rectangle",[]),("parking_rectangle",{"x_m":0,"y_m":0,"width_m":1}),
    ("parking_rectangle",{"x_m":-1,"y_m":0,"width_m":1,"depth_m":1}),
    ("parking_rectangle",{"x_m":0,"y_m":0,"width_m":0,"depth_m":1}),
    ("parking_rectangle",{"x_m":False,"y_m":0,"width_m":1,"depth_m":1}),
    ("parking_rectangle",{"x_m":0,"y_m":0,"width_m":1,"depth_m":1,"spaces":5}),
])
def test_invalid_program_value(key,value):
    with pytest.raises(ValueError):
        evaluate_retail_layout(site(), program(**{key:value}))


@pytest.mark.parametrize("key", sorted(PROGRAM_FIELDS))
def test_missing_program_field_never_defaulted(key):
    p=program()
    p.pop(key)
    with pytest.raises(ValueError):
        evaluate_retail_layout(site(),p)


def test_no_inferred_rotation_or_replayed_mass_claims():
    with pytest.raises(ValueError):
        evaluate_retail_layout(site(),program(rotation=90))
    with pytest.raises(ValueError):
        evaluate_retail_layout({"status":"scenario_ready"},program())


def test_fixed_seed_random_grid_layout_and_blocked_no_partial():
    rng=random.Random(62357)
    for _ in range(350):
        w,d=rng.randint(1000,100000),rng.randint(1000,100000)
        s=site(width_m=w/1000,depth_m=d/1000,setback_left_m=0,setback_right_m=0,
               setback_front_m=0,setback_back_m=0)
        n=rng.randint(1,min(100,w))
        unit_w=rng.randint(1,w//n)
        unit_d=rng.randint(1,d-1)
        aisle_d=rng.randint(1,d-unit_d)
        p=program(unit_count=n,unit_frontage_m=unit_w/1000,unit_depth_m=unit_d/1000,aisle_depth_m=aisle_d/1000)
        assert_layout(evaluate_retail_layout(s,p))
        p["unit_frontage_m"]=(w//n+1)/1000
        assert_blocked(evaluate_retail_layout(s,p),"unit_row_exceeds_footprint_width")


def test_retail_report_preserves_declared_source_and_parent_reference_not_verification():
    import json
    from app.core.plus_feasibility import retail_layout_raw, canonical, sha
    from test_plus_feasibility import sample, _http
    import asyncio
    # Same exact conceptual geometry/program, distinct source classifications
    # and declared parent references must not yield indistinguishable exports.
    geometry=sample()["geometry"]
    program={"unit_count":2,"unit_frontage_m":5,"unit_depth_m":8,"aisle_depth_m":2,"parking_rectangle":None}
    request={"schema":"edivetra-plus-retail-layout-request/v1","geometry":geometry,"program":program,
             "source_status":"synthetic","parent_scenario_sha256":"a"*64}
    raw=canonical(request);response=retail_layout_raw(raw);report=json.loads(response)
    assert report["request_sha256"]==sha(raw) and report["source_status"]=="synthetic"
    assert report["parent_scenario_sha256"]=="a"*64
    assert report["source_verified"] is report["parent_scenario_verified"] is False
    changed=retail_layout_raw(canonical({**request,"source_status":"operator_declared","parent_scenario_sha256":"b"*64}))
    other=json.loads(changed)
    assert other["layout"]==report["layout"] and changed!=response
    assert other["source_status"]=="operator_declared" and other["parent_scenario_sha256"]=="b"*64
    for key in ("source_status","parent_scenario_sha256"):
        missing=dict(request);del missing[key]
        with pytest.raises(ValueError):retail_layout_raw(canonical(missing))
    for bad in [{"source_status":"verified"},{"source_status":True},{"parent_scenario_sha256":"A"*64},
                {"parent_scenario_sha256":"x"},{"source_verified":True}]:
        with pytest.raises(ValueError):retail_layout_raw(canonical({**request,**bad}))
    route="/api/v1/plus-feasibility/retail-layout"
    assert asyncio.run(_http(False,"POST",route,json=request)).status_code==404
    delivered=asyncio.run(_http(True,"POST",route,content=raw,headers={"Content-Type":"application/json","Sec-Fetch-Site":"same-origin"}))
    assert delivered.status_code==200 and delivered.content==response and delivered.headers["x-plus-report-sha256"]==sha(response)
