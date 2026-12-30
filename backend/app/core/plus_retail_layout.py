"""Experimental fixed single-row retail program on a declared Plus footprint.

No optimization, inferred building use, alignment, parking capacity or code
check. All program dimensions/positions are explicit decimal-millimetre-grid
inputs. A result is a conceptual ground-floor fit test, not a floor plan.
"""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, localcontext

from app.core.plus_site_envelope import evaluate_envelope, _number


PROGRAM_FIELDS = frozenset({
    "unit_count", "unit_frontage_m", "unit_depth_m", "aisle_depth_m", "parking_rectangle",
})
PARKING_FIELDS = frozenset({"x_m", "y_m", "width_m", "depth_m"})
MM = Decimal(1000)
LIMITATIONS = (
    "Opción conceptual de una sola fila de recintos comerciales idénticos en la "
    "huella de planta baja; no es una distribución arquitectónica ni superficie útil o vendible.",
    "La orientación está fijada al eje local X o frente declarado, sin giro, "
    "optimización, cambios de cantidad/dimensiones ni opciones en pisos superiores.",
    "Se reserva una banda peatonal rectangular delante de la fila, dentro "
    "de la huella; no se comprueba circulación, accesibilidad, evacuación ni accesos.",
    "La posición de la fila se aproxima al centro en una malla de 1 mm dentro "
    "de la huella; las dimensiones declaradas no se redondean ni se reducen.",
    "El rectángulo opcional de estacionamiento es sólo el espacio que el operador "
    "ha declarado en el terreno, fuera de la huella de edificio. No se infieren "
    "plazas, rampas, accesos, maniobras, distancias de seguridad ni usos permitidos.",
    "El contacto de bordes sin solapamiento de área es sólo una relación "
    "geométrica y no certifica separación, seguridad o posibilidad constructiva.",
    "No se validan terreno real, CIP, OGUC, normativa, retiros aplicables al "
    "estacionamiento, estructura, instalaciones o aprobaciones.",
)


def _grid_mm(values, key, *, coordinate=False):
    v = _number(values, key, Decimal(0) if coordinate else Decimal("0.001"), Decimal(10000))
    mm = v * MM
    if mm != mm.to_integral_value():
        raise ValueError(f"{key}: se requiere una dimensión o coordenada explícita en malla de 1 mm.")
    return int(mm)


def _meters(mm):
    return float(Decimal(mm) / MM)


def _area_m2(width_mm, depth_mm):
    return float(Decimal(width_mm * depth_mm) / (MM * MM))


def _rect(x, y, w, d):
    return {"x": _meters(x), "y": _meters(y), "width": _meters(w), "depth": _meters(d)}


def _decimal_mm(rect):
    """Exact decimal spelling of the already evaluated conceptual rectangle."""
    return tuple(Decimal(str(rect[k])) * MM for k in ("x", "y", "width", "depth"))


def _inside(inner, outer):
    x, y, w, d = inner
    X, Y, W, D = outer
    return w > 0 and d > 0 and x >= X and y >= Y and x+w <= X+W and y+d <= Y+D


def _overlaps(a, b):
    x, y, w, d = a
    X, Y, W, D = b
    return x < X+W and X < x+w and y < Y+D and Y < y+d


def _center_grid(origin, span, required):
    """Nearest centered mm point among feasible positions; no dimensional change."""
    low = int(origin.to_integral_value(rounding=ROUND_CEILING))
    high = int((origin + span - required).to_integral_value(rounding=ROUND_FLOOR))
    if low > high:
        return None
    ideal = int((origin + (span-required)/2).to_integral_value(rounding=ROUND_HALF_EVEN))
    return min(max(ideal, low), high)


def evaluate_retail_layout(site: dict, program: dict) -> dict:
    """Independent mass re-evaluation + deterministic one-row program fit.

    Invalid input raises ValueError. Valid impossible combinations are blocked
    with all layout rectangles withheld. No parking choices are invented.
    """
    with localcontext() as ctx:
        ctx.prec = 50
        return _evaluate(site, program)


def _evaluate(site, program):
    if type(program) is not dict or set(program) != PROGRAM_FIELDS:
        raise ValueError("Se requieren exactamente los cinco supuestos del programa comercial.")
    count = program["unit_count"]
    if type(count) is not int or not 1 <= count <= 100:
        raise ValueError("unit_count: se requiere entero explícito entre 1 y 100.")
    frontage = _grid_mm(program, "unit_frontage_m")
    depth = _grid_mm(program, "unit_depth_m")
    aisle_depth = _grid_mm(program, "aisle_depth_m")
    parked = program["parking_rectangle"]
    parking = None
    if parked is not None:
        if type(parked) is not dict or set(parked) != PARKING_FIELDS:
            raise ValueError("parking_rectangle: se requieren x_m, y_m, width_m, depth_m o null.")
        parking = tuple(_grid_mm(parked, key, coordinate=key in ("x_m", "y_m"))
                        for key in ("x_m", "y_m", "width_m", "depth_m"))

    mass = evaluate_envelope(site)
    row_width = count * frontage
    row_depth = depth + aisle_depth
    unit_area = Decimal(frontage*depth)/(MM*MM)
    units_area = unit_area*count
    aisle_area = Decimal(row_width*aisle_depth)/(MM*MM)
    required = units_area+aisle_area
    reasons = []
    units = []
    aisle = None
    ground = None
    unused = None
    if mass["status"] != "scenario_ready":
        reasons.append("site_envelope_blocked")
    else:
        footprint = _decimal_mm(mass["rectangles"]["footprint"])
        parcel = _decimal_mm(mass["rectangles"]["parcel"])
        x, y, w, d = footprint
        ground = w*d/(MM*MM)
        if Decimal(row_width) > w:
            reasons.append("unit_row_exceeds_footprint_width")
        if Decimal(row_depth) > d:
            reasons.append("unit_depth_plus_aisle_exceeds_footprint_depth")
        if required > ground:
            reasons.append("program_exceeds_ground_footprint_area")
        if parking is not None:
            if not _inside(parking, parcel):
                reasons.append("parking_rectangle_outside_parcel")
            if _overlaps(parking, footprint):
                reasons.append("parking_rectangle_overlaps_building_footprint")
        if not reasons:
            startx = _center_grid(x, w, row_width)
            starty = _center_grid(y, d, row_depth)
            if startx is None or starty is None:
                reasons.append("program_has_no_millimetre_grid_placement")
            else:
                proposed_units = [(startx+i*frontage, starty+aisle_depth, frontage, depth)
                                  for i in range(count)]
                proposed_aisle = (startx, starty, row_width, aisle_depth)
                all_rects = [*proposed_units, proposed_aisle]
                # Bounded independent postcondition (max 101 rectangles).
                if (not all(_inside(r, footprint) for r in all_rects)
                        or any(_overlaps(a, b) for i, a in enumerate(all_rects) for b in all_rects[i+1:])
                        or parking is not None and any(_overlaps(r, parking) for r in all_rects)):
                    reasons.append("layout_geometry_unverified")
                else:
                    units = [{"unit_index": i, **_rect(*r)} for i, r in enumerate(proposed_units, 1)]
                    aisle = _rect(*proposed_aisle)
                    unused = float(ground - required)

    return {
        "status": "blocked" if reasons else "layout_ready",
        "site_envelope": mass,
        "program": {**program, "parking_rectangle": dict(parked) if parked is not None else None},
        "rectangles": {
            "units": units,
            "aisle": aisle,
            "parking": _rect(*parking) if not reasons and parking is not None else None,
        },
        "metrics": {
            "required_program_width_m": _meters(row_width),
            "required_program_depth_m": _meters(row_depth),
            "unit_area_m2": float(unit_area),
            "total_unit_area_m2": float(units_area),
            "aisle_area_m2": float(aisle_area),
            "required_program_area_m2": float(required),
            "ground_footprint_area_m2": float(ground) if ground is not None else None,
            "unassigned_ground_footprint_area_m2": unused,
            "declared_parking_rectangle_area_m2": _area_m2(parking[2], parking[3]) if parking is not None else None,
        },
        "reasons": reasons,
        "limitations": list(LIMITATIONS),
    }
