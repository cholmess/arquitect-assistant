"""Conditional declared building envelope, not a planning-law rules engine.

Every combined bound uses explicit data and evidence for declared constraints.
Integer-mm shoelace areas, local polygon predicates, and exact rational arithmetic
avoid selection or rounding of unstated constraints. No geometry is repaired,
optimized, or inferred from a generic zone. No external resource is accessed.
"""
import hashlib
import json
import math
from fractions import Fraction

from shapely.errors import GEOSException
from shapely.geometry import Polygon

from app.models.cabida_geometry import (
    CabidaEnvelopeBounds, CabidaEnvelopeMissing, CabidaEnvelopeRequest,
    CabidaEnvelopeResult,
)

AREA_POLYGONS = {
    "gross_parcel_area_m2": "parcel_polygon_m",
    "net_parcel_area_m2": "net_parcel_polygon_m",
    "first_floor_buildable_area_m2": "first_floor_buildable_polygon_m",
    "upper_floor_buildable_area_m2": "upper_floor_buildable_polygon_m",
}
APPLICABILITY_FIELDS = ("max_floors", "max_height_m", "constructibility_coefficient",
                        "max_occupation_first_pct", "max_occupation_upper_pct")
NO_LIMIT = object()
PARENTS = {
    "net_parcel_polygon_m": "parcel_polygon_m",
    "first_floor_buildable_polygon_m": "net_parcel_polygon_m",
    "upper_floor_buildable_polygon_m": "net_parcel_polygon_m",
}
LIMITATIONS = [
    "Cotas aritméticas condicionadas a declaraciones; no son cabida legal, permiso, máximo urbanístico ni anteproyecto validado.",
    "Las áreas bruta y neta del predio y sus bases de cómputo se suministran expresamente; no se infieren de un CIP, uso de suelo o clasificación de zona.",
    "Las áreas edificables por nivel deben representar una envolvente ya delimitada por el operador, con los retiros, rasantes, antejardines, afectaciones y demás restricciones pertinentes. El motor no las deduce ni certifica. Los polígonos locales sólo se contrastan por consistencia geométrica; no son levantamiento ni catastro autenticado.",
    "Una declaración de ausencia de límite específico requiere referencia y fecha. No autentica que una regla legal no aplique, ni exime de otras restricciones. No se copia el coeficiente de ocupación de primer piso a pisos superiores.",
    "Los límites de huella de primer piso y pisos superiores son independientes; la suma es una cota superior de superficie, no una implantación geométrica construible, verificación de apoyo estructural, acceso o continuidad de circulación.",
    "La altura se obtiene del prefijo de pisos solicitados que cabe en metros y en el límite de pisos declarado, incluyendo la altura adicional; no son pisos permitidos legalmente. No se modelan sótanos, pendientes ni elementos especiales.",
    "La fracción computable y la fracción neta habitacional son supuestos explícitos de escenario; no sustituyen una determinación de superficies OGUC, áreas útiles, circulaciones ni exclusiones aplicables.",
    "Sólo se usa densidad expresada directamente en viviendas por hectárea sobre un área bruta de densidad independiente y declarada, o máximo directo de viviendas. No se equipara esa área al predio bruto o neto, no se deducen franjas y no se convierten habitantes por hectárea ni factores de ocupación.",
    "El máximo de viviendas es una cota teórica condicionada; no diseña unidades, estacionamientos, circulación, accesibilidad, habitabilidad, evacuación, estructura, instalaciones ni seguridad.",
    "Referencia y fecha son evidencia declarada; no se verifica vigencia, autenticidad, exactitud ni completitud del CIP o del instrumento territorial. El hash sólo identifica estos datos de entrada.",
]


def _fraction(value) -> Fraction:
    return Fraction(str(value))


def _number(value: Fraction | int) -> float | int:
    if isinstance(value, int):
        return value
    try:
        f = float(value)
    except OverflowError as exc:
        raise ValueError("Magnitud calculada fuera de la representación numérica del escenario.") from exc
    if not math.isfinite(f):
        raise ValueError("Magnitud calculada fuera de la representación numérica del escenario.")
    # The serialized decimal must never state a maximum above the exact value.
    if Fraction(str(f)) > value:
        f = math.nextafter(f, 0.0)
    if value and f == 0:
        raise ValueError("Magnitud positiva calculada inferior a la resolución de representación.")
    return f


def _polygon(raw, field):
    points = []
    for point in raw:
        xy = tuple(_fraction(v) * 1000 for v in point)
        if any(v.denominator != 1 for v in xy):
            raise ValueError(f"{field}: coordenadas locales en cuadrícula exacta de milímetros.")
        points.append(tuple(int(v) for v in xy))
    if len(points) != len(set(points)):
        raise ValueError(f"{field}: vértices duplicados o cierre explícito no admitido.")
    twice = abs(sum(x * v - y * u for (x, y), (u, v) in zip(points, points[1:] + points[:1])))
    if twice == 0:
        raise ValueError(f"{field}: área poligonal nula.")
    try:
        poly = Polygon(points)
        if not poly.is_valid or not poly.is_simple or poly.is_empty or poly.minimum_clearance < 1 - 1e-9:
            raise ValueError(f"{field}: polígono inválido o degenerado; no se repara automáticamente.")
        if abs(poly.area - twice / 2) > max(1e-6, twice * 1e-14):
            raise ValueError(f"{field}: área geométrica no reproducida.")
    except GEOSException as exc:
        raise ValueError(f"{field}: geometría local no resoluble.") from exc
    return poly, Fraction(twice, 2_000_000)


class _Declarations:
    def __init__(self, request: CabidaEnvelopeRequest):
        self.request = request
        self.missing: dict[tuple[str, str], CabidaEnvelopeMissing] = {}
        self.raw_areas: dict[str, Fraction | None] = {}
        self.polygons = {}
        self.geometry_checks: dict[str, str] = {}
        self.active: list[str] = []
        self.bounds: dict[str, Fraction | int] = {}
        for field in request.not_applicable:
            self._require_evidence(field)

        for area, polygon in AREA_POLYGONS.items():
            explicit = getattr(request, area)
            explicit = None if explicit is None else _fraction(explicit)
            raw = getattr(request, polygon)
            if raw is None:
                self.raw_areas[area] = explicit
                self.geometry_checks[polygon] = "NOT_DECLARED"
                continue
            poly, exact = _polygon(raw, polygon)
            if exact > 100_000_000:
                raise ValueError(f"{polygon}: superficie fuera del límite del escenario.")
            if explicit is not None and explicit != exact:
                raise ValueError(f"{area}: contradice el área exacta del polígono declarado.")
            self.polygons[polygon] = poly
            self.raw_areas[area] = exact
            self.geometry_checks[polygon] = "VALID_LOCAL_POLYGON"
            self._require_evidence(polygon)

        for child, parent in PARENTS.items():
            if child not in self.polygons:
                continue
            if parent not in self.polygons:
                self.geometry_checks[child] = "MISSING_PARENT_POLYGON"
                self._missing(parent, "MISSING_PARENT_GEOMETRY",
                              f"Declara {parent} para contrastar la contención del polígono {child}.")
                continue
            try:
                if not self.polygons[parent].covers(self.polygons[child]):
                    raise ValueError(f"{child}: se extiende fuera de {parent}; no se recorta automáticamente.")
            except GEOSException as exc:
                raise ValueError(f"{child}: contención geométrica local no resoluble.") from exc
            self.geometry_checks[child] = "CONTAINED_IN_DECLARED_PARENT"

        gross = self.raw_areas["gross_parcel_area_m2"]
        net = self.raw_areas["net_parcel_area_m2"]
        if gross is not None and net is not None and net > gross:
            raise ValueError("net_parcel_area_m2: superficie neta tras afectaciones supera la superficie bruta declarada.")
        for field in ("first_floor_buildable_area_m2", "upper_floor_buildable_area_m2"):
            area = self.raw_areas[field]
            if ((net is not None and area is not None and area > net)
                    or (gross is not None and area is not None and area > gross)):
                raise ValueError(f"{field}: superficie de envolvente supera la superficie de predio declarada.")

    def _missing(self, field, code, reason):
        self.missing[(field, code)] = CabidaEnvelopeMissing(field=field, code=code, reason=reason)

    def _require_evidence(self, field):
        if field not in self.request.evidence:
            self._missing(field, "MISSING_EVIDENCE", f"Falta referencia y fecha declaradas para {field}.")
            return False
        return True

    def fact(self, field, *, required=True):
        """Require a sourced fact; distinguish explicit zero from null."""
        if field in self.request.not_applicable:
            return NO_LIMIT if field in self.request.evidence else None
        value = getattr(self.request, field)
        if value is None:
            if required:
                self._missing(field, "MISSING_VALUE", f"Falta declarar {field}.")
            return None
        if not required:
            return value if field in self.request.evidence else None
        return value if self._require_evidence(field) else None

    def assumption(self, field, *, required=True):
        value = getattr(self.request, field)
        if value is None and required:
            self._missing(field, "MISSING_VALUE", f"Falta el supuesto explícito {field}.")
        return value

    def area(self, field, *, required=True):
        value = self.raw_areas[field]
        polygon = AREA_POLYGONS[field]
        if value is None:
            if required:
                self._missing(field, "MISSING_VALUE", f"Declara {field} o su polígono local {polygon}.")
            return None
        if polygon in self.polygons:
            # Exact polygon area supersedes an identical numeric duplicate;
            # still require the polygon's own declaration and parent chain.
            return value if polygon in self.request.evidence and self.geometry_checks[polygon] != "MISSING_PARENT_POLYGON" else None
        if not required:
            return value if field in self.request.evidence else None
        return value if self._require_evidence(field) else None

    def basis(self, field, gross, net, *, required=True):
        basis = self.fact(field, required=required)
        return gross if basis == "gross_parcel" else net if basis == "net_parcel" else None

    def set_bound(self, field, value):
        if value is not None:
            self.bounds[field] = value
        return value

    def mark_active(self, key):
        if key not in self.active:
            self.active.append(key)

    def footprint(self, level, buildable, basis_area, net, percent):
        # A declared occupancy cap is independently useful even if we lack
        # a geometry witness. It is not itself a buildable footprint.
        occupancy_cap = None
        if percent is not NO_LIMIT and percent is not None and basis_area is not None:
            occupancy_cap = self.set_bound(f"{level}_floor_occupation_limit_m2",
                                           basis_area * _fraction(percent) / 100)
        if buildable is None or net is None or percent is None or (percent is not NO_LIMIT and occupancy_cap is None):
            return None
        constraints = {
            f"{level}_declared_buildable_area": buildable,
            f"{level}_net_parcel_area": net,
        }
        if occupancy_cap is not None:
            constraints[f"{level}_occupation"] = occupancy_cap
        minimum = min(constraints.values())
        for name, value in constraints.items():
            if value == minimum:
                self.mark_active(name)
        return self.set_bound(f"{level}_floor_footprint_limit_m2", minimum)

    def height(self):
        height_limit = self.fact("max_height_m")
        floor_limit = self.fact("max_floors")
        floor_heights = self.assumption("floor_heights_m")
        extra = self.assumption("additional_height_m")
        if any(v is None for v in (height_limit, floor_limit, floor_heights, extra)):
            return None
        height_limit = NO_LIMIT if height_limit is NO_LIMIT else _fraction(height_limit)
        extra = _fraction(extra)
        allowed_by_count = len(floor_heights) if floor_limit is NO_LIMIT else min(floor_limit, len(floor_heights))
        count = 0
        prefix = Fraction(0)
        for h in floor_heights[:allowed_by_count]:
            h = _fraction(h)
            if height_limit is not NO_LIMIT and prefix + h + extra > height_limit:
                self.mark_active("declared_max_height")
                break
            count += 1
            prefix += h
        if floor_limit is not NO_LIMIT and floor_limit <= len(floor_heights) and count == floor_limit:
            self.mark_active("declared_max_floors")
        # No modeled building has zero height; extra height is only applied
        # once to a nonempty modeled prefix.
        modeled = prefix + extra if count else Fraction(0)
        if count and height_limit is not NO_LIMIT and modeled == height_limit:
            self.mark_active("declared_max_height")
        self.set_bound("height_modeled_floor_count", count)
        self.set_bound("modeled_height_m", modeled)
        return count

    def density(self):
        rate = self.request.density_limit_dwellings_per_ha
        direct = self.request.density_limit_max_dwellings
        if rate is None and direct is None:
            self._missing("density_limit_dwellings_per_ha", "MISSING_VALUE",
                          "Declara una densidad en viviendas/ha con su base, o un máximo directo de viviendas; no se convierten habitantes/ha.")
            return None
        caps = {}
        if rate is not None:
            rate = self.fact("density_limit_dwellings_per_ha")
            basis = self.fact("density_basis")
            area = self.fact("gross_density_area_m2")
            area = None if area is None else _fraction(area)
            self.set_bound("gross_density_area_m2", area)
            if rate is not None and basis == "gross_density_area" and area is not None:
                caps["density_dwellings_per_ha"] = (area * _fraction(rate)) // 10_000
        if direct is not None:
            direct = self.fact("density_limit_max_dwellings")
            if direct is not None:
                caps["density_declared_max_dwellings"] = direct
        if len(caps) != int(self.request.density_limit_dwellings_per_ha is not None) + int(self.request.density_limit_max_dwellings is not None):
            return None
        minimum = min(caps.values())
        for name, value in caps.items():
            if value == minimum:
                self.mark_active(name)
        return self.set_bound("density_dwelling_limit", minimum)


def evaluate_cabida_envelope(request: CabidaEnvelopeRequest) -> CabidaEnvelopeResult:
    d = _Declarations(request)
    gross = d.set_bound("gross_parcel_area_m2", d.area("gross_parcel_area_m2"))
    net = d.set_bound("net_parcel_area_m2", d.area("net_parcel_area_m2"))
    coefficient = d.fact("constructibility_coefficient")
    constructibility_basis = d.basis("constructibility_basis", gross, net,
                                     required="constructibility_coefficient" not in request.not_applicable)
    computable = d.assumption("computable_fraction")
    computable = None if computable is None else _fraction(computable)
    count = d.height()
    needs_upper = count > 1 if count is not None else (
        request.floor_heights_m is None or len(request.floor_heights_m) > 1)
    occupation_basis = d.basis("occupation_basis", gross, net,
                               required=("max_occupation_first_pct" not in request.not_applicable or
                                         needs_upper and "max_occupation_upper_pct" not in request.not_applicable))
    first = d.footprint("first", d.area("first_floor_buildable_area_m2"), occupation_basis, net,
                        d.fact("max_occupation_first_pct"))
    upper = d.footprint("upper", d.area("upper_floor_buildable_area_m2", required=needs_upper),
                        occupation_basis, net, d.fact("max_occupation_upper_pct", required=needs_upper))

    far = None
    if coefficient is not NO_LIMIT and coefficient is not None and constructibility_basis is not None:
        far = d.set_bound("constructibility_limit_computable_m2", constructibility_basis * _fraction(coefficient))
    gross_far = None
    if far is not None and computable is not None:
        gross_far = d.set_bound("gross_constructibility_cap_m2", far / computable)
    footprint_total = None
    if count is not None and first is not None and (count <= 1 or upper is not None):
        # No aboveground building can start with an explicitly zero first-floor
        # footprint. The independent upper areas are bounds, not a structural
        # witness that a particular building can be realized.
        if not count or not first:
            footprint_total = Fraction(0)
            if not count:
                d.mark_active("no_modeled_floors")
            if not first:
                d.mark_active("no_first_floor_footprint")
        else:
            footprint_total = first + (upper * (count - 1) if count > 1 else Fraction(0))
        d.set_bound("footprint_sum_upper_bound_m2", footprint_total)

    geometry_complete = (not d.missing and (gross_far is not None or coefficient is NO_LIMIT)
                         and footprint_total is not None and computable is not None)
    gross_bound = None
    if geometry_complete:
        gross_bound = d.set_bound("gross_upper_bound_m2",
                                  footprint_total if coefficient is NO_LIMIT else min(gross_far, footprint_total))
        d.set_bound("computable_upper_bound_m2", gross_bound * computable)
        if gross_far is not None and gross_bound == gross_far:
            d.mark_active("constructibility")
        if gross_bound == footprint_total:
            d.mark_active("sum_of_modeled_floor_footprints")

    housing_status = "NOT_APPLICABLE"
    if request.use_category in ("residencial", "mixto"):
        density = d.density()
        net_fraction = d.assumption("housing_net_fraction")
        target = d.assumption("target_dwelling_area_m2")
        housing_status = "INSUFFICIENT_DATA"
        if gross_bound is not None and net_fraction is not None:
            net_housing = d.set_bound("housing_net_area_upper_bound_m2", gross_bound * _fraction(net_fraction))
            if target is not None and density is not None and not d.missing:
                quotient = d.set_bound("dwelling_area_quotient", net_housing // _fraction(target))
                units = d.set_bound("dwelling_upper_bound", min(quotient, density))
                if units == quotient:
                    d.mark_active("housing_net_area_division")
                if units == density:
                    d.mark_active("density")
                housing_status = "BOUNDED_SCENARIO"

    required_polygons = {"parcel_polygon_m", "net_parcel_polygon_m", "first_floor_buildable_polygon_m"}
    if needs_upper:
        required_polygons.add("upper_floor_buildable_polygon_m")
    all_polygons = required_polygons.issubset(d.polygons)
    geometry_verified = all_polygons and all(
        d.geometry_checks[p] in ("VALID_LOCAL_POLYGON", "CONTAINED_IN_DECLARED_PARENT")
        and p in request.evidence for p in d.polygons)
    geometry_basis = ("DECLARED_POLYGONS" if all_polygons else
                      "MIXED_DECLARED_GEOMETRY" if d.polygons else "DECLARED_AREAS")
    requested_count = None if request.floor_heights_m is None else len(request.floor_heights_m)
    requested_height = None
    if request.floor_heights_m is not None and request.additional_height_m is not None:
        requested_height = float(sum(map(_fraction, request.floor_heights_m), _fraction(request.additional_height_m)))
    canonical = request.model_dump(mode="json", exclude_none=True)
    digest = hashlib.sha256(json.dumps(canonical, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    values = {field: _number(value) for field, value in d.bounds.items()}
    applicability = {field: ("UNKNOWN" if field not in request.evidence else
                             "NO_SPECIFIC_LIMIT_DECLARED" if field in request.not_applicable else
                             "DECLARED_LIMIT" if getattr(request, field) is not None else "UNKNOWN")
                     for field in APPLICABILITY_FIELDS}
    return CabidaEnvelopeResult(
        status="BOUNDED_SCENARIO" if geometry_complete and housing_status != "INSUFFICIENT_DATA" else "INSUFFICIENT_DATA",
        geometry_status="BOUNDED_SCENARIO" if geometry_complete else "INSUFFICIENT_DATA",
        housing_status=housing_status,
        missing_inputs=list(d.missing.values()), bounds=CabidaEnvelopeBounds(**values),
        exact_bounds={field: str(value) for field, value in d.bounds.items()},
        scenario_sha256=digest, requested_floor_count=requested_count, requested_height_m=requested_height,
        active_constraints=d.active, polygon_geometry_verified=geometry_verified,
        geometry_checks=d.geometry_checks, geometry_basis=geometry_basis, applicability=applicability,
        assumptions=request.model_dump(mode="json", exclude={"evidence"}, exclude_none=True),
        input_evidence={field: evidence for field, evidence in request.evidence.items()
                        if getattr(request, field) is not None or field in request.not_applicable},
        limitations=list(LIMITATIONS),
    )
