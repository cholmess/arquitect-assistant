"""Experimental site scenario: deterministic arithmetic, no regulatory inference."""
import copy
import json
import math
import random

import pytest

from app.core.plus_site_envelope import FIELDS, evaluate_envelope


def site(**changes):
    return {
        "width_m": 20, "depth_m": 30,
        "setback_left_m": 2, "setback_right_m": 3,
        "setback_front_m": 4, "setback_back_m": 5,
        "max_coverage_ratio": 0.4, "max_floor_area_ratio": 1.5,
        "floors": 3, "floor_height_m": 3, "max_height_m": 10,
        "target_gross_m2": None, **changes,
    }


def assert_ready(result):
    assert result["status"] == "scenario_ready"
    assert result["reasons"] == []
    p, e, f = (result["rectangles"][k] for k in ("parcel", "envelope", "footprint"))
    assert all(r and set(r) == {"x", "y", "width", "depth"} for r in (p, e, f))
    assert f["width"] > 0 and f["depth"] > 0
    for outer, inner in ((p, e), (e, f)):
        for pos, dim in (("x", "width"), ("y", "depth")):
            tol = math.ulp(max(outer[pos] + outer[dim], 1)) * 4
            assert inner[pos] >= outer[pos] - tol
            assert inner[pos] + inner[dim] <= outer[pos] + outer[dim] + tol
            assert inner[dim] <= outer[dim] + tol
    assert f["x"] + f["width"] / 2 == pytest.approx(e["x"] + e["width"] / 2)
    assert f["y"] + f["depth"] / 2 == pytest.approx(e["y"] + e["depth"] / 2)
    assert f["width"] / f["depth"] == pytest.approx(e["width"] / e["depth"])
    assert result["footprint_area_m2"] == pytest.approx(f["width"] * f["depth"])
    assert result["gross_floor_area_m2"] == pytest.approx(result["footprint_area_m2"] * result["floor_count"])
    assert result["gross_floor_area_m2"] <= result["max_gross_floor_area_m2"]
    assert result["footprint_area_m2"] <= result["coverage_limit_m2"]
    assert result["gross_floor_area_m2"] <= result["far_limit_m2"]
    assert result["building_height_m"] <= result["assumptions"]["max_height_m"]
    assert json.dumps(result, allow_nan=False)


def test_coverage_limits_max_scenario_and_local_rectangle_axes():
    raw = site()
    original = copy.deepcopy(raw)
    r = evaluate_envelope(raw)
    assert raw == original and r["assumptions"] == original
    assert r["parcel_area_m2"] == 600
    assert r["envelope_area_m2"] == 315
    assert r["coverage_limit_m2"] == 240
    assert r["far_limit_m2"] == 900
    assert r["max_gross_floor_area_m2"] == r["gross_floor_area_m2"] == 720
    assert r["rectangles"]["envelope"] == {"x": 2.0, "y": 4.0, "width": 15.0, "depth": 21.0}
    assert r["floor_count"] == 3 and r["building_height_m"] == 9
    assert_ready(r)
    assert evaluate_envelope(raw) == r


def test_far_limits_envelope_and_requested_exact_smaller_area():
    r = evaluate_envelope(site(max_floor_area_ratio=0.5))
    assert r["max_gross_floor_area_m2"] == 300
    assert r["footprint_area_m2"] == 100
    assert_ready(r)
    r = evaluate_envelope(site(max_coverage_ratio=1, max_floor_area_ratio=10))
    assert r["max_gross_floor_area_m2"] == 945
    assert r["rectangles"]["envelope"] == r["rectangles"]["footprint"]
    assert_ready(r)
    target = 123.45
    r = evaluate_envelope(site(target_gross_m2=target))
    assert r["gross_floor_area_m2"] == target
    assert r["footprint_area_m2"] == pytest.approx(target/3)
    assert_ready(r)


@pytest.mark.parametrize("changes,reason", [
    ({"setback_left_m": 17, "setback_right_m": 3}, "setbacks_leave_no_positive_envelope"),
    ({"setback_front_m": 31}, "setbacks_leave_no_positive_envelope"),
    ({"max_coverage_ratio": 0}, "coverage_limit_zero"),
    ({"max_floor_area_ratio": 0}, "floor_area_ratio_limit_zero"),
    ({"floors": 4}, "declared_floor_count_exceeds_height_limit"),
    ({"target_gross_m2": 720.01}, "target_exceeds_max_gross_area"),
    ({"max_height_m": 0}, "declared_floor_count_exceeds_height_limit"),
    ({"max_coverage_ratio": 5e-324}, "footprint_below_coordinate_resolution"),
])
def test_valid_impossible_does_not_silently_clamp(changes, reason):
    r = evaluate_envelope(site(**changes))
    assert r["status"] == "blocked" and reason in r["reasons"]
    assert r["gross_floor_area_m2"] is None
    assert r["footprint_area_m2"] is None and r["rectangles"]["footprint"] is None
    assert r["floor_count"] == site(**changes)["floors"]
    assert r["assumptions"] == site(**changes)
    assert json.dumps(r, allow_nan=False)


def test_exact_height_and_maximum_are_admitted_but_any_excess_blocks():
    r = evaluate_envelope(site(max_height_m=9, target_gross_m2=720))
    assert_ready(r)
    assert r["gross_floor_area_m2"] == 720
    assert evaluate_envelope(site(max_height_m=8.999999999))["status"] == "blocked"
    assert evaluate_envelope(site(target_gross_m2=math.nextafter(720, math.inf)))["status"] == "blocked"


@pytest.mark.parametrize("key,value", [
    ("width_m", True), ("width_m", float("nan")), ("width_m", 0),
    ("width_m", 0.0009), ("depth_m", -1), ("depth_m", 10001),
    ("width_m", 10**500), ("setback_left_m", -0.1),
    ("setback_right_m", float("inf")), ("setback_front_m", "2"),
    ("setback_back_m", 10001), ("max_coverage_ratio", 1.0000001),
    ("max_coverage_ratio", False), ("max_floor_area_ratio", -0.01),
    ("max_floor_area_ratio", 1001), ("floors", 2.0), ("floors", True),
    ("floors", 0), ("floors", 201), ("floor_height_m", 0),
    ("floor_height_m", 1001), ("max_height_m", -1), ("max_height_m", 10001),
    ("target_gross_m2", False), ("target_gross_m2", 0), ("target_gross_m2", -1),
    ("target_gross_m2", float("-inf")), ("target_gross_m2", 100000000001),
])
def test_invalid_input_refused(key, value):
    with pytest.raises(ValueError, match=key):
        evaluate_envelope(site(**{key: value}))


@pytest.mark.parametrize("key", sorted(FIELDS))
def test_missing_assumption_never_defaulted(key):
    raw = site()
    raw.pop(key)
    with pytest.raises(ValueError, match="12 supuestos"):
        evaluate_envelope(raw)


@pytest.mark.parametrize("raw", [None, [], "", {"unexpected": 1}])
def test_invalid_top_level(raw):
    with pytest.raises(ValueError):
        evaluate_envelope(raw)


def test_extra_legal_or_geo_claim_not_accepted():
    with pytest.raises(ValueError):
        evaluate_envelope(site(oguc_compliant=True))
    with pytest.raises(ValueError):
        evaluate_envelope(site(latitude=-33.4))
    r = evaluate_envelope(site())
    assert any("no se validan contra OGUC" in s for s in r["limitations"])
    assert not any(k in r for k in ("approved", "compliant", "sellable_area_m2", "unit_count"))


def test_bounded_random_rectangles_preserve_all_constraints():
    rng = random.Random(852119)
    for _ in range(500):
        width, depth = [rng.uniform(0.1, 10000) for _ in range(2)]
        raw = site(
            width_m=width, depth_m=depth,
            setback_left_m=width*rng.uniform(0, 0.4), setback_right_m=width*rng.uniform(0, 0.4),
            setback_front_m=depth*rng.uniform(0, 0.4), setback_back_m=depth*rng.uniform(0, 0.4),
            max_coverage_ratio=rng.uniform(0.01, 1),
            max_floor_area_ratio=rng.uniform(0.01, 1000),
            floors=rng.randint(1, 200), floor_height_m=rng.uniform(0.1, 10), max_height_m=10000,
        )
        result = evaluate_envelope(raw)
        assert_ready(result)
        # The displayed maximum is itself a valid explicit target.
        rounded_max = result["max_gross_floor_area_m2"]
        explicit_max = evaluate_envelope({**raw, "target_gross_m2":rounded_max})
        assert_ready(explicit_max)
        assert explicit_max["gross_floor_area_m2"] == rounded_max
        # Half the available area fits; more than the maximum is a hard block.
        assert_ready(evaluate_envelope({**raw, "target_gross_m2":result["max_gross_floor_area_m2"]*0.5}))
        refused = evaluate_envelope({**raw, "target_gross_m2":result["max_gross_floor_area_m2"]*1.01})
        assert refused["status"] == "blocked"
        assert refused["rectangles"]["footprint"] is None
