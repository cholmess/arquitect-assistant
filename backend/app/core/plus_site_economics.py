"""Explicit hypothetical site economics. No market data, design or financial advice."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
import math
import unicodedata


RATIOS = (
    "net_leasable_ratio", "occupancy_ratio", "soft_cost_ratio",
    "contingency_ratio", "operating_cost_ratio_of_effective_rent",
)
REQUIRED = frozenset(("label", *RATIOS, "rent_clp_m2_month", "land_cost_clp", "build_cost_clp_m2_gross"))
OPTIONAL = frozenset(("hurdle_yield_ratio",))
MAX_GROSS_M2 = 10_000_000
MAX_RATE_CLP = 1_000_000_000
MAX_LAND_CLP = 1_000_000_000_000_000
# Returned monetary integers remain exactly representable by browser JSON consumers.
MAX_SAFE_CLP = 9_007_199_254_740_991
LIMITATIONS = (
    "All inputs are explicit hypothetical assumptions in CLP; no actual prices, future rents, occupancy forecasts or market validation.",
    "Gross floor area is supplied by the caller; no developable area, zoning, surveyed site or design verification.",
    "Soft cost is based on hard build cost; contingency is based on hard plus soft cost; land is added separately.",
    "NOI is effective annual rental income less the declared operating cost ratio. Yield on cost is annual NOI divided by total investment; not ROI or IRR.",
    "No debt, tax, exit value, rent growth, timing, financing, purchase advice, professional approval or feasibility certification.",
    "Optional occupancy hurdle is a static arithmetic threshold, not predicted occupancy. An occupancy over 100% is infeasible under these assumptions.",
    "Calculations use decimal arithmetic before final rounding: area 6 decimal places, CLP whole pesos, ratios 8 decimal places, half up. Positive economic bases rounded to zero block evaluation; a total investment displayed as zero leaves yield undefined.",
    "Computational bounds are input/output safety limits, not market plausibility ranges.",
)


def _number(value, key, upper, minimum):
    # Reject strings, bools, non-JSON numeric types and huge integers before
    # Decimal conversion. Nonzero minima bound the ratios of very small inputs.
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError(f"{key}: expected a finite JSON number (not boolean)")
    if value < 0 or value > upper:
        raise ValueError(f"{key}: outside supported range 0..{upper}")
    d = Decimal(str(value))
    if d and d < minimum:
        raise ValueError(f"{key}: positive value must be at least {minimum}")
    return d


def _rounded(d, places):
    if d is None:
        return None
    result = d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    if abs(result) > MAX_SAFE_CLP:
        raise ValueError("Computed metric exceeds safe JSON numeric range")
    return int(result) if places == 0 else float(result)


def _label(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 80 or value != value.strip()
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise ValueError("label: expected nonempty trimmed text (1..80 characters, no controls)")
    return value


def _evaluate(gross, row):
    if type(row) is not dict or not REQUIRED <= row.keys() or row.keys() - REQUIRED - OPTIONAL:
        raise ValueError("Scenario must have exactly the required keys and optional hurdle_yield_ratio")
    label = _label(row["label"])
    minimum_ratio = Decimal("0.00000001")
    values = {key: _number(row[key], key, 1, minimum_ratio) for key in RATIOS}
    rent = _number(row["rent_clp_m2_month"], "rent_clp_m2_month", MAX_RATE_CLP, Decimal("0.01"))
    land = _number(row["land_cost_clp"], "land_cost_clp", MAX_LAND_CLP, Decimal("0.01"))
    build = _number(row["build_cost_clp_m2_gross"], "build_cost_clp_m2_gross", MAX_RATE_CLP, Decimal("0.01"))
    hurdle = row.get("hurdle_yield_ratio")
    if hurdle is not None:
        hurdle = _number(hurdle, "hurdle_yield_ratio", 1, minimum_ratio)

    net = gross * values["net_leasable_ratio"]
    potential = net * rent * 12
    effective = potential * values["occupancy_ratio"]
    operating = effective * values["operating_cost_ratio_of_effective_rent"]
    noi = effective - operating
    hard = gross * build
    soft = hard * values["soft_cost_ratio"]
    contingency = (hard + soft) * values["contingency_ratio"]
    total = land + hard + soft + contingency
    display_total = _rounded(total, 0)
    yield_on_cost = noi / total if display_total else None
    max_noi = potential * (1 - values["operating_cost_ratio_of_effective_rent"])

    reasons = []
    if not gross:
        reasons.append("zero_gross_floor_area")
    if not net:
        reasons.append("zero_net_leasable_area")
    if not potential:
        reasons.append("zero_potential_rent")
    if not effective:
        reasons.append("zero_effective_rent")
    if not noi:
        reasons.append("zero_net_operating_income")
    if not display_total:
        reasons.append("zero_total_investment_yield_undefined")
    if any(v > 0 and _rounded(v, n) == 0 for v, n in ((net, 6), (potential, 0), (effective, 0), (noi, 0), (hard, 0))):
        reasons.append("positive_economic_basis_below_display_precision")
    # A zero component may deliberately be specified (e.g. no land purchase
    # cost); no assumption is invented. All-zero build costs still need review.
    if not hard:
        reasons.append("zero_hard_build_cost")
    blocked = bool(reasons)
    required_occupancy = None
    hurdle_status = "not_requested"
    if hurdle is not None:
        if display_total and _rounded(max_noi, 0):
            required_occupancy = hurdle * total / max_noi
            hurdle_status = "feasible" if required_occupancy <= 1 else "infeasible_under_assumptions"
        else:
            hurdle_status = "undefined"
        if hurdle_status == "infeasible_under_assumptions":
            reasons.append("occupancy_hurdle_exceeds_100_percent")
        elif hurdle_status == "undefined":
            reasons.append("occupancy_hurdle_undefined")

    return {
        "label": label,
        "status": "blocked" if blocked else "evaluated",
        "assumptions": {**{k: row[k] for k in RATIOS},
                        "rent_clp_m2_month": row["rent_clp_m2_month"],
                        "land_cost_clp": row["land_cost_clp"],
                        "build_cost_clp_m2_gross": row["build_cost_clp_m2_gross"],
                        "hurdle_yield_ratio": row.get("hurdle_yield_ratio")},
        "gross_floor_area_m2": _rounded(gross, 6),
        "net_leasable_area_m2": _rounded(net, 6),
        "potential_rent_clp_annual": _rounded(potential, 0),
        "effective_rent_clp_annual": _rounded(effective, 0),
        "operating_cost_clp_annual": _rounded(operating, 0),
        "noi_clp_annual": _rounded(noi, 0),
        "land_cost_clp": _rounded(land, 0),
        "hard_cost_clp": _rounded(hard, 0),
        "soft_cost_clp": _rounded(soft, 0),
        "contingency_cost_clp": _rounded(contingency, 0),
        "total_investment_clp": display_total,
        "yield_on_cost_ratio": _rounded(yield_on_cost, 8),
        "occupancy_hurdle_ratio": _rounded(required_occupancy, 8),
        "occupancy_hurdle_status": hurdle_status,
        "reasons": reasons,
    }


def evaluate_economics(gross_floor_area_m2, scenarios: list[dict]) -> dict:
    """Evaluate 1–3 distinct named assumptions, in given order; never infer inputs.

    Input bounds: gross 0..10M m² (positive minimum 0.000001), unit
    CLP rates 0..1B, land total 0..1 quadrillion CLP (positive monetary
    minimum 0.01), all ratios 0..1 (positive minimum 1e-8). Computed
    metrics above the safe JSON range are rejected. ValueError denotes
    invalid input; blocked statuses denote arithmetic under zero bases.
    """
    if type(scenarios) is not list or not 1 <= len(scenarios) <= 3:
        raise ValueError("scenarios: expected a list of 1..3 explicitly named scenarios")
    with localcontext() as ctx:
        ctx.prec = 80
        gross = _number(gross_floor_area_m2, "gross_floor_area_m2", MAX_GROSS_M2, Decimal("0.000001"))
        results = [_evaluate(gross, row) for row in scenarios]
    labels = [unicodedata.normalize("NFC", row["label"]).casefold() for row in results]
    if len(set(labels)) != len(labels):
        raise ValueError("Scenario labels must be distinct")
    blocked = sum(row["status"] == "blocked" for row in results)
    return {
        "status": "blocked" if blocked == len(results) else "partially_blocked" if blocked else "evaluated",
        "currency": "CLP",
        "scenarios": results,
        "limitations": list(LIMITATIONS),
        "reasons": ["one_or_more_scenarios_have_zero_economic_bases"] if blocked else [],
    }
