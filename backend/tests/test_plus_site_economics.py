"""Pure hypothetical CLP scenario arithmetic; no outside market assumptions."""
import json
from decimal import localcontext
import pytest
from app.core.plus_site_economics import evaluate_economics


def scenario(**overrides):
    return {
        "label": "Base", "net_leasable_ratio": .8, "occupancy_ratio": .9,
        "rent_clp_m2_month": 10_000, "land_cost_clp": 100_000_000,
        "build_cost_clp_m2_gross": 500_000, "soft_cost_ratio": .1,
        "contingency_ratio": .1, "operating_cost_ratio_of_effective_rent": .2,
        "hurdle_yield_ratio": .1, **overrides,
    }


def test_exact_arithmetic_and_explicit_hurdle():
    row = scenario()
    report = evaluate_economics(1000, [row]); r = report["scenarios"][0]
    assert report["status"] == r["status"] == "evaluated"
    assert report["currency"] == "CLP" and not report["reasons"]
    assert r["gross_floor_area_m2"] == 1000
    assert r["net_leasable_area_m2"] == 800
    assert r["potential_rent_clp_annual"] == 96_000_000
    assert r["effective_rent_clp_annual"] == 86_400_000
    assert r["operating_cost_clp_annual"] == 17_280_000
    assert r["noi_clp_annual"] == 69_120_000
    assert r["land_cost_clp"] == 100_000_000
    assert r["hard_cost_clp"] == 500_000_000
    assert r["soft_cost_clp"] == 50_000_000
    assert r["contingency_cost_clp"] == 55_000_000
    assert r["total_investment_clp"] == 705_000_000
    assert r["yield_on_cost_ratio"] == .09804255
    assert r["occupancy_hurdle_ratio"] == .91796875
    assert r["occupancy_hurdle_status"] == "feasible"
    assert r["assumptions"] == {k: v for k, v in row.items() if k != "label"}
    assert json.loads(json.dumps(report, allow_nan=False)) == report


def test_three_explicit_scenario_sensitivity_and_infeasible_hurdle():
    rows = [scenario(label="Conservador", occupancy_ratio=.5, hurdle_yield_ratio=.2),
            scenario(label="Base", hurdle_yield_ratio=None),
            scenario(label="Optimista", occupancy_ratio=1, rent_clp_m2_month=12_000)]
    a,b,c=evaluate_economics(1000, rows)["scenarios"]
    assert [r["label"] for r in (a,b,c)] == [r["label"] for r in rows]
    assert a["noi_clp_annual"] < b["noi_clp_annual"] < c["noi_clp_annual"]
    assert a["yield_on_cost_ratio"] < b["yield_on_cost_ratio"] < c["yield_on_cost_ratio"]
    assert a["occupancy_hurdle_ratio"] > 1 and a["occupancy_hurdle_status"] == "infeasible_under_assumptions"
    assert b["occupancy_hurdle_ratio"] is None and b["occupancy_hurdle_status"] == "not_requested"
    assert a["total_investment_clp"] == b["total_investment_clp"] == c["total_investment_clp"]


@pytest.mark.parametrize("overrides,reason", [
    ({"rent_clp_m2_month":0},"zero_potential_rent"),
    ({"net_leasable_ratio":0},"zero_net_leasable_area"),
    ({"occupancy_ratio":0},"zero_effective_rent"),
    ({"operating_cost_ratio_of_effective_rent":1},"zero_net_operating_income"),
    ({"build_cost_clp_m2_gross":0},"zero_hard_build_cost"),
])
def test_zero_revenue_cost_blocks_explicitly(overrides,reason):
    report=evaluate_economics(1000,[scenario(**overrides)]); r=report["scenarios"][0]
    assert report["status"]==r["status"]=="blocked" and reason in r["reasons"]
    if r["noi_clp_annual"] == 0:
        assert r["yield_on_cost_ratio"] == 0


def test_zero_total_undefined_and_partial_report():
    report=evaluate_economics(1000,[scenario(label="Sin costo",land_cost_clp=0,build_cost_clp_m2_gross=0),scenario()]); a,b=report["scenarios"]
    assert report["status"]=="partially_blocked" and b["status"]=="evaluated"
    assert a["total_investment_clp"]==0 and a["yield_on_cost_ratio"] is None
    assert a["occupancy_hurdle_status"]=="undefined" and a["occupancy_hurdle_ratio"] is None
    assert evaluate_economics(0,[scenario()])["status"]=="blocked"


def test_optional_hurdle_absent_zero_and_explicit_zero_land():
    r=scenario(); del r["hurdle_yield_ratio"]
    assert evaluate_economics(1000,[r])["scenarios"][0]["occupancy_hurdle_status"]=="not_requested"
    r.update(hurdle_yield_ratio=0,land_cost_clp=0)
    a=evaluate_economics(1000,[r])["scenarios"][0]
    assert a["occupancy_hurdle_ratio"]==0 and a["status"]=="evaluated"
    assert a["total_investment_clp"]==605_000_000


@pytest.mark.parametrize("key,value", [
    ("label"," "),("label","x\n"),("label",True),("label","x"*81),
    ("rent_clp_m2_month",True),("rent_clp_m2_month",-1),("rent_clp_m2_month",float("nan")),
    ("rent_clp_m2_month",float("inf")),("rent_clp_m2_month",1_000_000_001),
    ("net_leasable_ratio",1.0001),("occupancy_ratio",-0.1),("soft_cost_ratio","0.1"),
    ("contingency_ratio",1.1),("operating_cost_ratio_of_effective_rent",None),
    ("hurdle_yield_ratio",False),("hurdle_yield_ratio",1.1),("hurdle_yield_ratio",1e-20),
    ("land_cost_clp",10**100),("build_cost_clp_m2_gross",-.01),("build_cost_clp_m2_gross",1e-8),
])
def test_invalid_values_rejected(key,value):
    with pytest.raises(ValueError):evaluate_economics(1000,[scenario(**{key:value})])


@pytest.mark.parametrize("gross", [True,"1000",None,-1,float("inf"),float("nan"),10**50,1e-20])
def test_gross_bounds(gross):
    with pytest.raises(ValueError):evaluate_economics(gross,[scenario()])


def test_missing_extra_duplicate_and_scenario_count():
    for key in scenario():
        if key=="hurdle_yield_ratio":continue
        row=scenario(); del row[key]
        with pytest.raises(ValueError):evaluate_economics(1000,[row])
    for rows in ([],[scenario()]*4,[scenario(),scenario(label="BASE")],[scenario(purchase=True)],{},None,[None]):
        with pytest.raises(ValueError):evaluate_economics(1000,rows)


def test_precision_stable_no_rounding_intermediate_and_safe_output():
    row=scenario(net_leasable_ratio=.3333333333333333,occupancy_ratio=.7777777777777778)
    a=evaluate_economics(1000.123456789,[row])
    with localcontext() as ctx:
        ctx.prec=3
        b=evaluate_economics(1000.123456789,[row])
    assert a==b and a["scenarios"][0]["gross_floor_area_m2"]==1000.123457
    assert a["scenarios"][0]["assumptions"]["net_leasable_ratio"]==row["net_leasable_ratio"]
    with pytest.raises(ValueError,match="safe JSON"):
        evaluate_economics(10_000_000,[scenario(net_leasable_ratio=1,rent_clp_m2_month=1_000_000_000)])
    a["limitations"].append("mutated")
    assert "mutated" not in evaluate_economics(1000,[scenario()])["limitations"]


def test_tiny_positive_displayed_bases_block_no_zero_denominator_yield():
    r=evaluate_economics(.000001,[scenario(net_leasable_ratio=.00000001,rent_clp_m2_month=.01,land_cost_clp=0,build_cost_clp_m2_gross=.01)])["scenarios"][0]
    assert r["status"]=="blocked" and r["total_investment_clp"]==0
    assert r["yield_on_cost_ratio"] is None and r["occupancy_hurdle_status"]=="undefined"
    assert "positive_economic_basis_below_display_precision" in r["reasons"]
