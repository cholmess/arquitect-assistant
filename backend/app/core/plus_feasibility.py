"""Stateless experimental site feasibility composition; no commercial forecast."""
import hashlib
import csv
import io
from pathlib import Path
import json
import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation

from app.core.plus_site_envelope import evaluate_envelope
from app.core.plus_site_economics import evaluate_economics
from app.core.plus_candidate_screen import screen_candidates

SCHEMA="edivetra-plus-scenario/v1"
REPORT="edivetra-plus-report/v1"
MAX_BODY=32*1024
SITE_FIELDS={"label","latitude","longitude","lot_reference","source_status","source_note","planned_use","availability","zoning_status"}
LIMITATIONS=[
    "Factibilidad conceptual experimental a partir de dimensiones, restricciones y precios declarados; no se verificó un predio, titularidad, disponibilidad, CIP, planificación territorial u OGUC.",
    "No usa satélite, mapa, demanda, competencia, tráfico, arriendos ni ventas observadas. Las coordenadas declaradas son referencia y no georreferencian el rectángulo.",
    "Los cálculos de cabida y económicos son escenarios, no pronósticos, avalúo, recomendación de inversión ni diseño técnico. Requieren fuentes autorizadas y revisión profesional.",
    "No genera permisos, planos de construcción ni aprobación; no crea proyectos ni persiste datos. La relación posterior con un expediente debe ser explícitamente decidida.",
]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")


def _pairs(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError("JSON con claves duplicadas.")
        result[k]=v
    return result


def _constant(value):
    raise ValueError("JSON contiene un número no finito.")


def _exact_float(literal):
    # Geometry/economics validate Decimal(str(float)) and bounded scalar
    # assumptions downstream. Refuse raw JSON numbers that would silently
    # change before those checks (including sub-grid precision and underflow).
    # Numerically equal forms, e.g. 1.000 or 1e-3, remain admissible.
    try:
        if len(literal)>128:raise ValueError
        declared=Decimal(literal)
        value=float(literal)
        if not math.isfinite(value) or declared!=Decimal(str(value)):raise ValueError
    except (ValueError, OverflowError, InvalidOperation):
        raise ValueError("Número decimal no representable sin redondear la declaración JSON.") from None
    return value


def _text(value,field,maximum,nullable=False):
    if nullable and value is None:return None
    if (not isinstance(value,str) or not 1<=len(value)<=maximum
        or value!=value.strip() or any(unicodedata.category(c).startswith("C") for c in value)):
        raise ValueError(f"{field}: texto explícito, sin controles (máximo {maximum}).")
    return value


def _number(value,field,bound):
    if type(value) not in (int,float) or (type(value) is float and not math.isfinite(value)) or abs(value)>bound:
        raise ValueError(f"{field}: coordenada finita fuera de límites.")
    return value


def _site(site):
    if type(site) is not dict or set(site)!=SITE_FIELDS:raise ValueError("Sitio: campos explícitos exactos requeridos.")
    _text(site["label"],"Nombre de sitio",120)
    _text(site["source_note"],"Referencia de origen declarada",500)
    _text(site["lot_reference"],"Referencia de terreno",120,nullable=True)
    if (site["latitude"] is None)!=(site["longitude"] is None):
        raise ValueError("Declara latitud y longitud juntas, o deja ambas sin ubicación.")
    if site["latitude"] is not None:
        _number(site["latitude"],"latitud",90);_number(site["longitude"],"longitud",180)
    choices={"source_status":("synthetic","operator_declared"),
             "planned_use":("strip_center","retail_pad","other"),
             "availability":("unknown","operator_declared_available","operator_declared_unavailable"),
             "zoning_status":("unknown","operator_declared_reviewed","operator_declared_incompatible")}
    for key,allowed in choices.items():
        if type(site[key]) is not str or site[key] not in allowed:raise ValueError(f"{key}: declaración inadmitida.")
    return site


def decode_request(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_BODY:raise ValueError("Solicitud experimental fuera de 32 KiB.")
    return json.loads(raw.decode("utf-8","strict"),object_pairs_hook=_pairs,parse_constant=_constant,parse_float=_exact_float)


def evaluate_raw(raw:bytes)->bytes:
    request=decode_request(raw)
    if type(request) is not dict or set(request)!={"schema","site","geometry","financial_scenarios"} or request["schema"]!=SCHEMA:
        raise ValueError("Esquema de escenario experimental incorrecto.")
    site=_site(request["site"])
    geometry=evaluate_envelope(request["geometry"])
    economics=evaluate_economics(geometry["gross_floor_area_m2"] if geometry["status"]=="scenario_ready" else 0,
                                request["financial_scenarios"])
    reasons=[]
    if geometry["status"]!="scenario_ready":reasons.append("geometry_blocked")
    if not any(r["status"]=="evaluated" for r in economics["scenarios"]):reasons.append("economics_blocked")
    if site["availability"]=="operator_declared_unavailable":reasons.append("site_declared_unavailable")
    if site["zoning_status"]=="operator_declared_incompatible":reasons.append("site_declared_incompatible")
    report={"schema":REPORT,"status":"scenario_blocked" if reasons else "scenario_ready","site":site,
            "geometry":geometry,"economics":economics,"request_sha256":sha(raw),
            "site_evidence":{"availability_verified":False,"zoning_verified":False,
                             "site_geometry_georeferenced":False,"market_data_verified":False},
            "reasons":reasons,"limitations":LIMITATIONS,
            "professional_approval":False,"investment_recommendation":False,"zoning_compliance_verified":False}
    report["report_sha256"]=sha(canonical(report))
    result=canonical(report)
    if len(result)>MAX_BODY:raise ValueError("Informe experimental fuera del límite.")
    return result

POLYGON_SCHEMA="edivetra-plus-polygon-scenario/v1"
POLYGON_REPORT="edivetra-plus-polygon-report/v1"
POLYGON_LIMITATIONS=[
    "Factibilidad poligonal conceptual experimental a partir de geometría local, restricciones y precios declarados; no se verificó un predio, titularidad, disponibilidad, CIP, planificación territorial u OGUC.",
    "No usa satélite, mapa, demanda, competencia, tráfico, arriendos ni ventas observadas. Las coordenadas declaradas son referencia y no georreferencian los polígonos.",
    *LIMITATIONS[2:],
]

def polygon_scenario_raw(raw:bytes)->bytes:
    """Separate conceptual polygon scenario, with explicit footprint and no repair."""
    from app.core.plus_polygon_envelope import evaluate_polygon_envelope
    request=decode_request(raw)
    if type(request) is not dict or set(request)!={"schema","site","geometry","financial_scenarios"} or request["schema"]!=POLYGON_SCHEMA:
        raise ValueError("Esquema de escenario poligonal incorrecto.")
    site=_site(request["site"])
    geometry=evaluate_polygon_envelope(request["geometry"])
    economics=evaluate_economics(geometry["gross_floor_area_m2"] if geometry["status"]=="scenario_ready" else 0,
                                request["financial_scenarios"])
    reasons=[]
    if geometry["status"]!="scenario_ready":reasons.append("geometry_blocked")
    if not any(r["status"]=="evaluated" for r in economics["scenarios"]):reasons.append("economics_blocked")
    if site["availability"]=="operator_declared_unavailable":reasons.append("site_declared_unavailable")
    if site["zoning_status"]=="operator_declared_incompatible":reasons.append("site_declared_incompatible")
    report={"schema":POLYGON_REPORT,"status":"scenario_blocked" if reasons else "scenario_ready","site":site,
            "geometry":geometry,"economics":economics,"request_sha256":sha(raw),
            "site_evidence":{"availability_verified":False,"zoning_verified":False,
                             "site_geometry_georeferenced":False,"market_data_verified":False},
            "reasons":reasons,"limitations":POLYGON_LIMITATIONS,
            "professional_approval":False,"investment_recommendation":False,"zoning_compliance_verified":False}
    report["report_sha256"]=sha(canonical(report))
    result=canonical(report)
    if len(result)>512*1024:raise ValueError("Informe poligonal fuera del límite.")
    return result


def screen_raw(raw:bytes)->bytes:
    request=decode_request(raw)
    if type(request) is not dict or set(request)!={"schema","candidates","criteria"} or request["schema"]!="edivetra-plus-screen-request/v1":
        raise ValueError("Esquema de búsqueda declarada incorrecto.")
    result=screen_candidates(request["candidates"],request["criteria"])
    result["request_sha256"]=sha(raw)
    result["report_sha256"]=sha(canonical(result))
    encoded=canonical(result)
    if len(encoded)>64*1024:raise ValueError("Comparación excede límite de salida.")
    return encoded


_CONTEXT=Path(__file__).resolve().parents[3]/"examples"/"edivetra-plus-public"/"ine-censo2024"
_CONTEXT_SHA="7b28b36460692fef8db7a9225df594f6e7695de18b687a7c25d4527878896d5b"
_CONTEXT_MANIFEST_SHA="a533ef3d119f698de593937f897d41f4b2e71bc5b5807fbeb6445e628bf71329"


def context_raw()->bytes:
    """Fixed attributed public aggregate sample, not live market/site data."""
    sample=_CONTEXT/"comunas_sample.csv"
    manifest=_CONTEXT/"manifest.json"
    if not sample.is_file() or not manifest.is_file():
        raise FileNotFoundError("No se instaló la muestra territorial pública.")
    with sample.open("rb") as fd:raw=fd.read(382)
    if len(raw)!=381 or sha(raw)!=_CONTEXT_SHA:
        raise ValueError("Muestra territorial no coincide.")
    with manifest.open("rb") as fd:metadata=fd.read(4097)
    if len(metadata)>4096 or sha(metadata)!=_CONTEXT_MANIFEST_SHA:
        raise ValueError("Manifiesto público local no coincide.")
    m=json.loads(metadata.decode("utf-8"),object_pairs_hook=_pairs)
    if (m.get("sha256")!=_CONTEXT_SHA or m.get("license")!="CC-BY-SA-4.0"
        or m.get("not_a_site_candidate_dataset") is not True or m.get("geography")!="commune-level aggregate only; no geometry or parcel IDs"):
        raise ValueError("Manifiesto de procedencia no coincide.")
    rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
    if len(rows)!=6 or len({r["comuna"] for r in rows})!=6:raise ValueError("Muestra censal no coincide.")
    data=[{"commune":r["comuna"],"region":r["region"],"census_year":int(r["census_year"]),
           "resident_population_count":int(r["poblacion_censada"])} for r in rows]
    result={"schema":"edivetra-plus-public-context/v1","source":m,"communes":data,
            "ranked":False,"land_inventory":False,"sales_prediction":False,"actual_site_geometry":False,
            "limitations":["Conteos de residentes por comuna; no equivalen a población de área de influencia, ventas, afluencia ni disponibilidad de terrenos.",
                           "Muestra transcrita de una fuente pública oficial. No incluye parcelas ni captura de imágenes satelitales. No consulta datos en tiempo real."]}
    result["report_sha256"]=sha(canonical(result))
    return canonical(result)


def transit_raw(raw:bytes)->bytes:
    """Only an explicit coordinate pair against the pinned local public sample."""
    from app.core.plus_transit_reference import distances_to_sample
    request=decode_request(raw)
    if (type(request) is not dict or set(request)!={"schema","latitude","longitude"}
            or request["schema"]!="edivetra-plus-transit-request/v1"):
        raise ValueError("Esquema de referencia territorial incorrecto.")
    return canonical({"schema":"edivetra-plus-transit-report/v1","request_sha256":sha(raw),
                      "reference":distances_to_sample(request["latitude"],request["longitude"])})


def retail_layout_raw(raw:bytes)->bytes:
    """A separately chosen bounded row layout, not architectural/technical design."""
    from app.core.plus_retail_layout import evaluate_retail_layout
    request=decode_request(raw)
    if (type(request) is not dict or set(request)!={"schema","source_status","parent_scenario_sha256","geometry","program"}
            or request["schema"]!="edivetra-plus-retail-layout-request/v1"
            or request["source_status"] not in ("synthetic","operator_declared")
            or type(request["parent_scenario_sha256"]) is not str
            or re.fullmatch(r"[a-f0-9]{64}",request["parent_scenario_sha256"]) is None):
        raise ValueError("Esquema de distribución conceptual incorrecto.")
    # The parent SHA and source status are explicit declarations only. We
    # independently recompute this geometry; no previous report was supplied
    # or authenticated, and no real site or source material was verified.
    return canonical({"schema":"edivetra-plus-retail-layout-report/v1","request_sha256":sha(raw),
                      "source_status":request["source_status"],"parent_scenario_sha256":request["parent_scenario_sha256"],
                      "source_verified":False,"parent_scenario_verified":False,
                      "layout":evaluate_retail_layout(request["geometry"],request["program"])})


def retail_concept_export_raw(raw:bytes)->bytes:
    """Explicit conceptual-only native pair; source and parent are declarations."""
    from app.core.plus_retail_concept import export_retail_concept
    request=decode_request(raw)
    if (type(request) is not dict or set(request)!={"schema","source_status","parent_scenario_sha256","geometry","program"}
            or request["schema"]!="edivetra-plus-retail-concept-export-request/v1"):
        raise ValueError("Esquema de exportación conceptual incorrecto.")
    return export_retail_concept(request["geometry"],request["program"],request["source_status"],request["parent_scenario_sha256"])
