"""Independent local polygon geometry and exact limit witnesses."""
import copy
import math
import random
from decimal import Decimal

import pytest
from shapely.geometry import Polygon, Point

from app.core.plus_polygon_envelope import evaluate_polygon_envelope as evaluate


def rect(x,y,w,h):
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]


def scenario(parcel=None,footprint=None,**kw):
    return {"parcel_vertices_m":parcel or rect(0,0,40,30),
            "footprint_vertices_m":footprint or rect(5,5,20,15),
            "setback_m":3,"max_coverage_ratio":0.5,"max_floor_area_ratio":1.0,
            "floors":2,"floor_height_m":3,"max_height_m":6,**kw}


def assert_geometry(result):
    p=result["polygons"]
    land=Polygon(p["parcel"]);inset=Polygon(p["conservative_envelope"])
    foot=Polygon(p["accepted_footprint"])
    setback=result["assumptions"]["setback_m"];guard=result["geometry_precision"]["strict_boundary_guard_m"]
    assert land.contains(inset) and land.boundary.distance(inset)>=setback+guard-1e-10
    assert inset.contains(foot) and inset.boundary.distance(foot)>=guard-1e-10
    assert land.boundary.distance(foot)>=setback+guard-1e-10
    assert math.isclose(land.area,result["parcel_area_m2"],abs_tol=1e-8)
    assert math.isclose(foot.area,result["footprint_area_m2"],abs_tol=1e-8)
    assert math.isclose(inset.area,result["conservative_envelope_area_m2"],abs_tol=1e-8)
    assert result["gross_floor_area_m2"]<=result["far_limit_m2"]+1e-10
    assert result["footprint_area_m2"]<=result["coverage_limit_m2"]+1e-10


def test_rectangle_exact_and_orientation_invariant():
    s=scenario();r=evaluate(s)
    assert r["status"]=="scenario_ready" and r["parcel_area_m2"]==1200 and r["footprint_area_m2"]==300
    assert r["gross_floor_area_m2"]==600 and r["building_height_m"]==6
    assert_geometry(r)
    for key in ("parcel_vertices_m","footprint_vertices_m"):
        s[key]=s[key][::-1];s[key]=s[key][2:]+s[key][:2]
    assert evaluate(s)==r


def test_actual_concave_l_shape_and_reflex_corner_conservative_inset():
    land=[[0,0],[30,0],[30,12],[12,12],[12,30],[0,30]]
    foot=[[3,3],[25,3],[25,8],[8,8],[8,25],[3,25]]
    s=scenario(land,foot,setback_m=2,max_coverage_ratio=1,max_floor_area_ratio=2)
    r=evaluate(s);assert r["status"]=="scenario_ready",r["reasons"];assert_geometry(r)
    assert r["parcel_area_m2"]==576 and r["footprint_area_m2"]==195
    # Independent analytic test along the concave reflex vertex: buffer
    # polygon must not intrude into the radius-2 disk around (12,12).
    assert Polygon(r["polygons"]["conservative_envelope"]).distance(Point(12,12))>2
    assert evaluate(scenario(land,rect(10,10,8,8),setback_m=2))["status"]=="blocked"
    z=evaluate({**s,"setback_m":0});assert z["status"]=="scenario_ready";assert_geometry(z)


def test_disconnected_inset_abstains_without_largest_component_selection():
    dumbbell=[[0,0],[10,0],[10,4],[20,4],[20,0],[30,0],[30,10],[20,10],[20,6],[10,6],[10,10],[0,10]]
    r=evaluate(scenario(dumbbell,rect(3,3,2,2),setback_m=2))
    assert r["status"]=="blocked" and "split_or_holed_inset_not_supported" in r["reasons"]
    assert r["polygons"]["conservative_envelope"] is None and r["polygons"]["accepted_footprint"] is None


@pytest.mark.parametrize("kw,reason",[
    ({"setback_m":20},"setback_leaves_no_conservative_envelope"),
    ({"max_coverage_ratio":.24999999},"declared_footprint_exceeds_coverage"),
    ({"max_floor_area_ratio":.49999999},"declared_gross_exceeds_floor_area_ratio"),
    ({"max_height_m":5.99999999},"declared_floors_exceed_height"),
    ({"footprint_vertices_m":rect(3,4,20,15)},"footprint_outside_or_touching_setback"),
    ({"footprint_vertices_m":rect(3.001,4,20,15)},"footprint_outside_or_touching_conservative_inset"),
    ({"footprint_vertices_m":rect(-1,4,20,15)},"footprint_outside_or_touching_setback"),
    ({"setback_m":0,"footprint_vertices_m":rect(0,4,20,15)},"footprint_outside_or_touching_setback"),
])
def test_valid_impossible_no_auto_repair_or_accepted_geometry(kw,reason):
    s=scenario(**kw);before=copy.deepcopy(s);r=evaluate(s)
    assert s==before and r["status"]=="blocked" and reason in r["reasons"]
    assert r["gross_floor_area_m2"] is None and r["footprint_area_m2"] is None
    assert r["polygons"]["accepted_footprint"] is None
    assert r["polygons"]["proposed_footprint"]==s["footprint_vertices_m"]


@pytest.mark.parametrize("bad",[
    [[0,0],[4,4],[0,4],[4,0]], # self intersection
    [[0,0],[4,0],[2,3],[0,0]], # closure/duplicate
    [[0,0],[4,0],[2,0]], # collinear/zero
    [[0,0],[4,0],[4,4],[0,4],[4,0]], # repeated
    [[0,0],[10,0.001],[9.999,0.001]], # near degenerate clearance
    [[0,0],[1.00001,0],[0,1]], # sub-mm
    [[0,0],[10001,0],[0,1]],
    [[0,0],[True,0],[0,1]],
    [[0,0],[float("nan"),0],[0,1]],
    [[0,0],[float("inf"),0],[0,1]],
    [[[0,0],[1,0],[0,1]],[[2,2],[3,2],[2,3]]], # multipolygon
    [[i,0] for i in range(101)], # cap
    [[0,0],[1,0],[0,1,2]],
])
def test_bad_ring_fails_closed_both_inputs(bad):
    for key in ("parcel_vertices_m","footprint_vertices_m"):
        with pytest.raises(ValueError):evaluate(scenario(**{key:bad}))


@pytest.mark.parametrize("key,val",[
    ("setback_m",.0001),("setback_m",-1),("floors",True),("floors",1.0),("floors",201),
    ("floor_height_m",0),("max_coverage_ratio",1.1),("max_floor_area_ratio",-1),
    ("max_height_m",float("inf")),("max_coverage_ratio",True),("unknown",0),
])
def test_invalid_assumption_rejects(key,val):
    s=scenario();s[key]=val
    with pytest.raises(ValueError):evaluate(s)


def test_signed_coordinates_exact_half_mm_area_and_declared_limits():
    land=[[-5,-5],[5,-5],[5,5],[-5,5]]
    foot=[[0,0],[1.001,0],[0,1.001]]
    r=evaluate(scenario(land,foot,setback_m=0,floors=1,floor_height_m=3,max_height_m=3))
    assert r["status"]=="scenario_ready",r["reasons"]
    assert Decimal(str(r["proposed_footprint_area_m2"]))==Decimal("0.5010005")
    assert_geometry(r)
    assert evaluate(scenario(land,foot,setback_m=0,max_coverage_ratio=.00501000499))["status"]=="blocked"


def test_random_valid_rectangles_translation_orientation_and_conservative_clearance():
    rng=random.Random(194)
    for _ in range(120):
        x,y=rng.randrange(-9000,9000),rng.randrange(-9000,9000)
        w,h=rng.randrange(10,80),rng.randrange(10,80)
        land=rect(x,y,w,h);foot=rect(x+3,y+3,w-6,h-6)
        s=scenario(land,foot,setback_m=1,max_coverage_ratio=1,max_floor_area_ratio=2)
        r=evaluate(s);assert r["status"]=="scenario_ready",r["reasons"];assert_geometry(r)
        s["parcel_vertices_m"].reverse();s["footprint_vertices_m"].reverse()
        assert evaluate(s)==r


def test_random_nonrectangular_convex_and_concave_source_rings():
    rng=random.Random(154)
    for _ in range(80):
        w=rng.randrange(25,100);h=rng.randrange(25,100);notch=rng.randrange(8,14)
        # Two genuine non-rectangle families, integer vertices and fixed
        # footprint independently inside bottom-left corner.
        shape=([[0,0],[w,0],[w-notch,h],[0,h]] if _%2 else
               [[0,0],[w,0],[w,notch],[notch,notch],[notch,h],[0,h]])
        r=evaluate(scenario(shape,rect(3,3,3,3),setback_m=1,max_coverage_ratio=1,max_floor_area_ratio=2))
        assert r["status"]=="scenario_ready",r["reasons"];assert_geometry(r)
        ints=[(x*1000,y*1000) for x,y in shape]
        exact=abs(sum(x*v-y*u for (x,y),(u,v) in zip(ints,ints[1:]+ints[:1])))
        assert r["exact_twice_area_mm2"]["parcel"]==str(exact)


def test_maximum_ring_and_large_coordinate_translation_bounded():
    land=[[round(9990+8*math.cos(t*2*math.pi/100),3),round(-9990+8*math.sin(t*2*math.pi/100),3)]
          for t in range(100)]
    r=evaluate(scenario(land,rect(9988,-9992,4,4),setback_m=1,max_coverage_ratio=1,max_floor_area_ratio=2))
    assert r["status"]=="scenario_ready",r["reasons"]
    assert len(r["polygons"]["parcel"])==100
    assert len(r["polygons"]["conservative_envelope"])<=10000
    assert_geometry(r)
