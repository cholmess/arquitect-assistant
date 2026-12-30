"""Experimental Edivetra Plus rectangular site scenario, not legal cabida.

All inputs are explicitly declared, unverified assumptions in local SI units.
No geospatial source, building design, normative rules, or existing cabida
calculator is consulted. Output geometry is a conceptual bounding diagram.
"""
from decimal import Decimal, localcontext
import math


FIELDS = frozenset({
    "width_m", "depth_m", "setback_left_m", "setback_right_m",
    "setback_front_m", "setback_back_m", "max_coverage_ratio",
    "max_floor_area_ratio", "floors", "floor_height_m", "max_height_m",
    "target_gross_m2",
})
LIMITATIONS = (
    "Escenario conceptual rectangular en coordenadas locales SI; no es un levantamiento "
    "catastral, polígono georreferenciado ni una lectura de CIP.",
    "Todos los parámetros son supuestos explícitos no verificados del usuario; "
    "cobertura, constructibilidad, altura y retiros no se validan contra OGUC, "
    "instrumentos territoriales ni normativa local.",
    "Se supone una huella rectangular idéntica en cada piso, sin sótanos ni "
    "exclusiones de superficie, centrada y proporcional al rectángulo disponible.",
    "Superficie bruta conceptual; no equivale a superficie vendible, útil, de "
    "terreno neto ni superficie computable según normativa.",
    "No se diseñan unidades, circulaciones, estacionamientos, accesos, "
    "estructura, instalaciones, evacuación ni seguridad.",
    "Los rectángulos son esquemáticos; los números de salida en punto flotante "
    "representan cálculos decimales con precisión limitada de visualización.",
    "No es certificación, aprobación, permiso, diseño profesional ni decisión de inversión.",
)


def _number(site, key, lo, hi):
    value = site[key]
    # JSON integers/floats only. A bool is an int subclass, intentionally rejected.
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError(f"{key}: se requiere un número finito explícito.")
    # Compare first to avoid conversion of arbitrary huge Python integer strings.
    if value < 0 or value > hi:
        raise ValueError(f"{key}: fuera del rango permitido.")
    v = Decimal(str(value))
    if v < lo or v > hi:
        raise ValueError(f"{key}: fuera del rango permitido.")
    return v


def _downward(v):
    # A displayed maximum may be entered back into the same scenario.
    # Do not serialize a limit to a decimal spelling greater than the exact
    # computed value. This is only representational rounding, not a clamp of
    # a requested target or of any declared assumption.
    f = float(v)
    return math.nextafter(f, 0.0) if Decimal(str(f)) > v else f


def _rect(x, y, width, depth):
    return {"x": float(x), "y": float(y), "width": _downward(width), "depth": _downward(depth)}


def _visible(rect):
    # A positive value whose translated endpoint is indistinguishable from
    # the origin in JSON floating-point coordinates is not a usable diagram.
    return (rect["width"] > 0 and rect["depth"] > 0
            and rect["x"] + rect["width"] > rect["x"]
            and rect["y"] + rect["depth"] > rect["y"])


def evaluate_envelope(site: dict) -> dict:
    """Calculate one fixed-floor rectangular scenario; no guessed assumptions.

    Malformed/out-of-bound input raises ValueError. A valid but impossible
    scenario returns blocked, preserving all explicit assumptions and no
    proposed footprint. A requested area is never silently reduced.
    """
    if type(site) is not dict or set(site) != FIELDS:
        raise ValueError("Se requieren exactamente los 12 supuestos del escenario.")
    if type(site["floors"]) is not int or not 1 <= site["floors"] <= 200:
        raise ValueError("floors: se requiere un entero explícito entre 1 y 200.")
    with localcontext() as ctx:
        ctx.prec = 50
        zero = Decimal(0)
        minimum = Decimal("0.001")
        bounds = Decimal(10000)
        width = _number(site, "width_m", minimum, bounds)
        depth = _number(site, "depth_m", minimum, bounds)
        left, right, front, back = [
            _number(site, f"setback_{side}_m", zero, bounds)
            for side in ("left", "right", "front", "back")
        ]
        cov = _number(site, "max_coverage_ratio", zero, Decimal(1))
        far = _number(site, "max_floor_area_ratio", zero, Decimal(1000))
        floor_height = _number(site, "floor_height_m", minimum, Decimal(1000))
        max_height = _number(site, "max_height_m", zero, bounds)
        floors = site["floors"]
        target = None if site["target_gross_m2"] is None else _number(
            site, "target_gross_m2", zero, Decimal("1e11")
        )
        if target is not None and target <= zero:
            raise ValueError("target_gross_m2: se requiere superficie positiva o null para máximo.")

        area = width * depth
        ew, ed = width - left - right, depth - front - back
        height = floor_height * floors
        coverage_limit = cov * area
        far_limit = far * area
        env = None
        env_area = zero
        reasons = []
        if ew <= zero or ed <= zero:
            reasons.append("setbacks_leave_no_positive_envelope")
        else:
            env_area = ew * ed
            env = _rect(left, front, ew, ed)
            if not _visible(env):
                reasons.append("envelope_below_coordinate_resolution")
                env = None
        if cov == zero:
            reasons.append("coverage_limit_zero")
        if far == zero:
            reasons.append("floor_area_ratio_limit_zero")
        if height > max_height:
            reasons.append("declared_floor_count_exceeds_height_limit")

        capacity = min(env_area * floors, coverage_limit * floors, far_limit)
        if height > max_height or env is None:
            capacity = zero
        if target is not None and target > capacity:
            reasons.append("target_exceeds_max_gross_area")
        desired = capacity if target is None else target
        footprint = None
        gross = None
        footprint_area = None
        if not reasons:
            # Positive capacity is a prerequisite; zero cannot be a building.
            # Proportional shrink is one deterministic choice, not a designed plan.
            share = desired / (env_area * floors)
            if share <= zero or share > 1:
                reasons.append("no_positive_footprint_capacity")
            else:
                factor = share.sqrt()
                fw = Decimal(str(_downward(ew * factor)))
                fd = Decimal(str(_downward(ed * factor)))
                # Guard the dimensional product even if sqrt rounded up at
                # the decimal context precision. Output dimensions remain
                # centered within the same declared envelope.
                if fw * fd > desired / floors:
                    fw = Decimal(str(math.nextafter(float(fw), 0.0)))
                fx, fy = left + (ew - fw) / 2, front + (ed - fd) / 2
                candidate = _rect(fx, fy, fw, fd)
                if not _visible(candidate):
                    reasons.append("footprint_below_coordinate_resolution")
                else:
                    footprint = candidate
                    gross = _downward(desired)
                    footprint_area = _downward(desired / floors)

        return {
            "status": "blocked" if reasons else "scenario_ready",
            "parcel_area_m2": float(area),
            "envelope_area_m2": float(env_area),
            "coverage_limit_m2": _downward(coverage_limit),
            "far_limit_m2": _downward(far_limit),
            "max_gross_floor_area_m2": _downward(capacity),
            "gross_floor_area_m2": gross,
            "footprint_area_m2": footprint_area,
            "floor_count": floors,
            "building_height_m": float(height),
            "rectangles": {
                "parcel": _rect(zero, zero, width, depth),
                "envelope": env,
                "footprint": footprint,
            },
            "assumptions": {k: site[k] for k in sorted(FIELDS)},
            "reasons": reasons,
            "limitations": list(LIMITATIONS),
        }
