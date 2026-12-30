"""Experimental local polygon feasibility scenario; no surveyed/legal parcel."""
from decimal import Decimal, localcontext
import math

from shapely.geometry import Polygon
from shapely.errors import GEOSException

from app.core.plus_site_envelope import _number, _downward

SCHEMA="plus-local-polygon-envelope/v1"
FIELDS={"parcel_vertices_m","footprint_vertices_m","setback_m","max_coverage_ratio",
        "max_floor_area_ratio","floors","floor_height_m","max_height_m"}
# Source grid is integer millimetres. Use GEOS in millimetres too so input
# coordinates are exactly representable; no snap, repair, or rounding.
MAX_VERTICES=100
MAX_COORD_MM=10_000_000
MIN_CLEARANCE_MM=1
GUARD_MM=0.01
ARC_QUAD_SEGS=16
MAX_INSET_VERTICES=10000
LIMITATIONS=[
    "Escenario conceptual local SI a partir de dos polígonos expresamente declarados; no catastro, georreferenciación, imagen satelital, levantamiento ni CIP.",
    "Vértices de entrada en una cuadrícula exacta de milímetros. Áreas de terreno y huella por fórmula poligonal entera; área de retiro aproximada conservadoramente.",
    "Retiro uniforme euclidiano y margen numérico adicional estricto. No se incluye contacto con el límite interior; pueden rechazarse propuestas factibles cercanas al límite o retiros que dividen la envolvente.",
    "Supuestos de cobertura, constructibilidad, altura y retiro no verificados; no validación OGUC, normativa local, ni reglas de cómputo de superficies.",
    "Huella propuesta idéntica en cada piso declarado, sin sótanos ni exclusiones. No se optimiza, mueve, repara o diseña la geometría. Superficie bruta conceptual no equivale a superficie vendible o útil.",
    "No se diseñan unidades, estacionamientos, circulación, estructura, instalaciones, evacuación ni seguridad. No es aprobación, permiso, certificación, decisión de inversión ni diseño profesional.",
]


def _ring(raw,label):
    if not isinstance(raw,list) or not 3<=len(raw)<=MAX_VERTICES:
        raise ValueError(f"{label}: se requieren 3–100 vértices sin cierre repetido.")
    points=[]
    for point in raw:
        if not isinstance(point,list) or len(point)!=2:
            raise ValueError(f"{label}: cada vértice debe tener exactamente dos coordenadas locales.")
        xy=[]
        for v in point:
            if type(v) not in (int,float) or (type(v) is float and not math.isfinite(v)) or abs(v)>10000:
                raise ValueError(f"{label}: coordenada finita fuera del límite local.")
            mm=Decimal(str(v))*1000
            if mm!=mm.to_integral_value() or abs(mm)>MAX_COORD_MM:
                raise ValueError(f"{label}: se requiere cuadrícula de milímetros.")
            xy.append(int(mm))
        points.append(tuple(xy))
    if len(set(points))!=len(points):
        raise ValueError(f"{label}: vértice duplicado o cierre explícito.")
    # Exact twice signed area; all integers, no orientation or translation error.
    twice=sum(x*v-y*u for (x,y),(u,v) in zip(points,points[1:]+points[:1]))
    if twice==0:raise ValueError(f"{label}: área nula.")
    # Canonical orientation + starting point for deterministic output.
    if twice<0:points.reverse()
    start=min(range(len(points)),key=points.__getitem__)
    points=points[start:]+points[:start]
    try:
        poly=Polygon(points)
        if (not poly.is_valid or not poly.is_simple or poly.is_empty
                or poly.minimum_clearance<MIN_CLEARANCE_MM-1e-9):
            raise ValueError(f"{label}: polígono inválido o casi degenerado.")
    except GEOSException as exc:
        raise ValueError(f"{label}: geometría no resoluble.") from exc
    # Twice area has units mm²; GEOS cross-check is independently computed.
    area=Decimal(abs(twice))/Decimal(2_000_000)
    if abs(poly.area-abs(twice)/2)>max(1e-6,abs(twice)*1e-14):
        raise ValueError(f"{label}: área no reproducida.")
    return poly,area,[[x/1000,y/1000] for x,y in points]


def _inset(parcel,setback):
    """Return conservative single polygon, or abstention reason; no repair."""
    required=float(setback*1000)
    # At reflex corners, round chords approximate the excluded circle from
    # inside. Circumscribe with radius inflation; independent distance against
    # actual boundary is a second guard. This may intentionally lose area.
    offset=(required+2*GUARD_MM)/math.cos(math.pi/(4*ARC_QUAD_SEGS))
    try:
        p=parcel.buffer(-offset,quad_segs=ARC_QUAD_SEGS,join_style="round")
        if p.is_empty:return None,"setback_leaves_no_conservative_envelope"
        if p.geom_type!="Polygon" or p.interiors:
            return None,"split_or_holed_inset_not_supported"
        if (not p.is_valid or not p.is_simple or p.area<=0
                or p.minimum_clearance<1e-6 or len(p.exterior.coords)-1>MAX_INSET_VERTICES
                or not parcel.contains(p) or parcel.boundary.distance(p)<required+GUARD_MM):
            return None,"conservative_inset_not_verified"
        # Reconstruct from actual output coordinates (metres) before using.
        # Do not claim geometry the serialized representation cannot reproduce.
        pts=list(p.exterior.coords)[:-1]
        cross=sum(x*v-y*u for (x,y),(u,v) in zip(pts,pts[1:]+pts[:1]))
        if cross<0:pts.reverse()
        start=min(range(len(pts)),key=pts.__getitem__)
        pts=pts[start:]+pts[:start]
        out=[[x/1000,y/1000] for x,y in pts]
        reconstructed=Polygon([(x*1000,y*1000) for x,y in out])
        if (not reconstructed.is_valid or not parcel.contains(reconstructed)
                or parcel.boundary.distance(reconstructed)<required+GUARD_MM):
            return None,"serialized_inset_not_verified"
        return (reconstructed,out),None
    except GEOSException:
        return None,"conservative_inset_not_verified"


def evaluate_polygon_envelope(site):
    """Evaluate one explicit footprint under declared limits; no optimization."""
    if type(site) is not dict or set(site)!=FIELDS:
        raise ValueError("Se requieren exactamente los ocho supuestos poligonales declarados.")
    if type(site["floors"]) is not int or not 1<=site["floors"]<=200:
        raise ValueError("floors: entero explícito entre 1 y 200.")
    with localcontext() as ctx:
        ctx.prec=50
        zero=Decimal(0);bounds=Decimal(10000)
        parcel,area,parcel_pts=_ring(site["parcel_vertices_m"],"parcel_vertices_m")
        proposed,footprint_area,proposed_pts=_ring(site["footprint_vertices_m"],"footprint_vertices_m")
        setback=_number(site,"setback_m",zero,bounds)
        if setback*1000!=(setback*1000).to_integral_value():
            raise ValueError("setback_m: se requiere cuadrícula de milímetros.")
        coverage=_number(site,"max_coverage_ratio",zero,Decimal(1))
        far=_number(site,"max_floor_area_ratio",zero,Decimal(1000))
        floor_height=_number(site,"floor_height_m",Decimal(".001"),Decimal(1000))
        max_height=_number(site,"max_height_m",zero,bounds)
        floors=site["floors"];height=floors*floor_height;gross=footprint_area*floors
        cov_limit=coverage*area;far_limit=far*area
        reasons=[];inset,error=_inset(parcel,setback)
        if error:reasons.append(error)
        if footprint_area>cov_limit:reasons.append("declared_footprint_exceeds_coverage")
        if gross>far_limit:reasons.append("declared_gross_exceeds_floor_area_ratio")
        if height>max_height:reasons.append("declared_floors_exceed_height")
        try:
            if not parcel.contains(proposed) or parcel.boundary.distance(proposed)<float(setback*1000)+GUARD_MM:
                reasons.append("footprint_outside_or_touching_setback")
            elif inset is not None and (not inset[0].contains(proposed) or inset[0].boundary.distance(proposed)<GUARD_MM):
                reasons.append("footprint_outside_or_touching_conservative_inset")
        except GEOSException:
            reasons.append("footprint_containment_not_verified")
        return {"schema":SCHEMA,"status":"blocked" if reasons else "scenario_ready",
                "parcel_area_m2":float(area),"proposed_footprint_area_m2":float(footprint_area),
                "proposed_gross_floor_area_m2":float(gross),
                "coverage_limit_m2":_downward(cov_limit),"far_limit_m2":_downward(far_limit),
                "conservative_envelope_area_m2":None if inset is None else inset[0].area/1e6,
                "gross_floor_area_m2":None if reasons else float(gross),
                "footprint_area_m2":None if reasons else float(footprint_area),
                "floor_count":floors,"building_height_m":float(height),
                "polygons":{"parcel":parcel_pts,"proposed_footprint":proposed_pts,
                            "conservative_envelope":None if inset is None else inset[1],
                            "accepted_footprint":None if reasons else proposed_pts},
                "assumptions":{**site,"parcel_vertices_m":[p[:] for p in parcel_pts],
                               "footprint_vertices_m":[p[:] for p in proposed_pts]},
                "exact_twice_area_mm2":{k:str(int(v*2_000_000)) for k,v in (
                    ("parcel",area),("proposed_footprint",footprint_area),("proposed_gross",gross))},
                "geometry_precision":{"input_grid_m":0.001,"strict_boundary_guard_m":GUARD_MM/1000,
                                      "buffer_radius_multiplier":1/math.cos(math.pi/(4*ARC_QUAD_SEGS))},
                "reasons":reasons,"limitations":LIMITATIONS[:]}
