"""Experimental Edivetra Plus: only literal, operator-provided site screening.

No discovery, geospatial enrichment, market data, legal review, feasibility
analysis, prediction, scoring or ranking. The caller provides JSON-shaped
facts and criteria; this pure function does not read files or access services.
"""
from collections import Counter
from datetime import date
import math
import re
import unicodedata

SCHEMA = "plus-candidate-screen/v1"
MAX_CANDIDATES = 30
MAX_LAND_PRICE_CLP = 10**15  # integer CLP, inside exact interoperable JS range
MAX_AREA_M2 = 10**9
CANDIDATE_KEYS = frozenset((
    "id", "label", "commune", "latitude", "longitude", "area_m2",
    "availability", "zoning_status", "asking_land_price_clp",
    "source_status", "source_note", "source_date",
))
CRITERIA_KEYS = frozenset((
    "commune", "max_land_price_clp", "min_area_m2",
    "require_declared_available", "require_declared_zoning_reviewed",
))
AVAILABILITY = frozenset((
    "unknown", "operator_declared_available", "operator_declared_unavailable",
))
ZONING = frozenset((
    "unknown", "operator_declared_reviewed_compatible",
    "operator_declared_reviewed_incompatible",
))
SOURCE_STATUS = frozenset(("synthetic", "operator_declared"))
STATUSES = (
    "passes_declared_filters", "blocked_by_declared_constraint", "needs_information",
)
LIMITATIONS = [
    "Only supplied candidate facts and explicit filters are compared; input order is retained, not ranked.",
    "Source notes, dates, coordinates, size, prices, availability and zoning are unverified declarations; synthetic rows are fictional examples, not listings.",
    "Unknown required facts cannot pass their filter. Unknown availability and zoning remain explicit warnings even if not required.",
    "Neither an asking price nor a stated compatible zoning review establishes ownership, current availability, development rights, buildability, permitting or project feasibility.",
    "No satellite imagery, population, parcel, market, traffic, regulation or other external data was acquired or inferred; no valuation, ROI, professional approval or investment recommendation.",
]


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _exact(value, keys, message):
    _require(type(value) is dict and len(value) == len(keys) and value.keys() == keys, message)


def _text(value, maximum):
    return (type(value) is str and 0 < len(value) <= maximum and value == value.strip()
            and not any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in value))


def _number(value, low, high, *, positive=False):
    # Bound integer magnitude before float conversion; reject bool/nonfinite.
    return (type(value) in (int, float)
            and low <= value <= high
            and (type(value) is int or math.isfinite(value))
            and (not positive or value > 0))


def _price(value):
    return value is None or (type(value) is int and 0 <= value <= MAX_LAND_PRICE_CLP)


def _area(value):
    return value is None or _number(value, 0, MAX_AREA_M2, positive=True)


def _enum(value, allowed):
    return type(value) is str and value in allowed


def _date(value):
    if value is None:
        return True
    if type(value) is not str or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _commune(value):
    return value is None or _text(value, 100)


def _validate_criteria(criteria):
    _exact(criteria, CRITERIA_KEYS, "Criteria must contain exactly the declared filter keys.")
    _require(_commune(criteria["commune"]), "Invalid criterion commune.")
    _require(_price(criteria["max_land_price_clp"]), "Invalid maximum land price in integer CLP.")
    _require(_area(criteria["min_area_m2"]), "Invalid minimum area in square metres.")
    _require(type(criteria["require_declared_available"]) is bool
             and type(criteria["require_declared_zoning_reviewed"]) is bool,
             "Availability and zoning filter choices must be boolean.")


def _validate_candidate(candidate, index):
    message = f"Invalid declared candidate at input row {index + 1}."
    _exact(candidate, CANDIDATE_KEYS, message)
    c = candidate
    _require(type(c["id"]) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", c["id"]) is not None,
             message)
    _require(_text(c["label"], 160) and _commune(c["commune"]), message)
    lat, lon = c["latitude"], c["longitude"]
    _require((lat is None and lon is None) or
             (_number(lat, -90, 90) and _number(lon, -180, 180)), message)
    _require(_area(c["area_m2"]) and _price(c["asking_land_price_clp"]), message)
    _require(_enum(c["availability"], AVAILABILITY) and _enum(c["zoning_status"], ZONING)
             and _enum(c["source_status"], SOURCE_STATUS), message)
    _require(_text(c["source_note"], 500) and _date(c["source_date"]), message)


def _screen(c, criteria):
    blocked, missing, warnings, matched = [], [], [], []
    def compare(key, criterion, passes, reason, absent):
        if criterion is None:
            return
        actual = c[key]
        if actual is None:
            missing.append(absent)
        elif passes(actual, criterion):
            matched.append(key)
        else:
            blocked.append(reason)

    # No geocoder, aliases, accent stripping or fuzzy municipality matching.
    # Explicit literal NFC+casefold equivalence only; report preserves inputs.
    compare("commune", criteria["commune"],
            lambda a, b: unicodedata.normalize("NFC", a).casefold() == unicodedata.normalize("NFC", b).casefold(),
            "commune_mismatch", "commune_missing")
    compare("asking_land_price_clp", criteria["max_land_price_clp"],
            lambda a, b: a <= b, "asking_land_price_above_maximum", "asking_land_price_missing")
    compare("area_m2", criteria["min_area_m2"],
            lambda a, b: a >= b, "area_below_minimum", "area_missing")

    availability = c["availability"]
    if availability == "operator_declared_unavailable":
        blocked.append("declared_unavailable")
    elif availability == "unknown":
        warnings.append("availability_unknown")
        if criteria["require_declared_available"]:
            missing.append("availability_unknown")
    elif criteria["require_declared_available"]:
        matched.append("availability")

    zoning = c["zoning_status"]
    if zoning == "operator_declared_reviewed_incompatible":
        blocked.append("declared_zoning_incompatible")
    elif zoning == "unknown":
        warnings.append("zoning_review_unknown")
        if criteria["require_declared_zoning_reviewed"]:
            missing.append("zoning_review_unknown")
    elif criteria["require_declared_zoning_reviewed"]:
        matched.append("zoning_status")

    if c["latitude"] is None:
        warnings.append("coordinates_missing")
    if c["source_date"] is None:
        warnings.append("source_date_missing")
    warnings.append("synthetic_not_a_listing" if c["source_status"] == "synthetic" else "operator_facts_unverified")
    if not any((criteria["commune"] is not None, criteria["max_land_price_clp"] is not None,
                criteria["min_area_m2"] is not None, criteria["require_declared_available"],
                criteria["require_declared_zoning_reviewed"])):
        warnings.append("no_requested_filters")

    status = ("blocked_by_declared_constraint" if blocked else
              "needs_information" if missing else "passes_declared_filters")
    return {
        "candidate": dict(c),
        "status": status,
        "matched_filters": matched,
        "blocking_reasons": blocked,
        "missing_required_information": missing,
        "warnings": warnings,
    }


def screen_candidates(candidates: list, criteria: dict) -> dict:
    """Return a stable, non-ranked screening report; invalid inputs raise ValueError.

    No candidate data is changed, no missing values are imputed, and any
    invalid candidate rejects the whole request. Unknown, optional facts are
    preserved as warnings; known negative availability/zoning declarations
    still block even if a corresponding affirmative filter wasn't required.
    """
    _validate_criteria(criteria)
    _require(type(candidates) is list and len(candidates) <= MAX_CANDIDATES,
             "Supply at most 30 explicit candidates in a list.")
    seen = set()
    for i, candidate in enumerate(candidates):
        _validate_candidate(candidate, i)
        key = candidate["id"].casefold()
        _require(key not in seen, "Candidate IDs must be unique (case insensitive).")
        seen.add(key)
    rows = [_screen(candidate, criteria) for candidate in candidates]
    counts = Counter(row["status"] for row in rows)
    return {
        "schema": SCHEMA,
        "method": "explicit_declared_filters_only_input_order",
        "criteria": dict(criteria),
        "candidate_count": len(rows),
        "status_counts": {status: counts[status] for status in STATUSES},
        "synthetic_candidate_count": sum(c["source_status"] == "synthetic" for c in candidates),
        "operator_declared_candidate_count": sum(c["source_status"] == "operator_declared" for c in candidates),
        "candidates": rows,
        "source_verified": False,
        "availability_verified": False,
        "zoning_verified": False,
        "professional_approval": False,
        "ranked": False,
        "roi_estimated": False,
        "limitations": list(LIMITATIONS),
    }
