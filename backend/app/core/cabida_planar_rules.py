"""Geometric cuts for the narrow flat/rectangular isolated-building scenario.

OGUC 2.6.3, snapshot 2026-10-02. No legal zoning verification. Angles,
front alignment, neighbor facade status and local setbacks are declared.
"""
import math
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.cabida_density_rules import Evidence, SOURCE, SNAPSHOT

Distance = Annotated[float, Field(strict=True, ge=0, le=10_000, allow_inf_nan=False)]
Dimension = Annotated[float, Field(strict=True, gt=0, le=10_000, allow_inf_nan=False)]
Angle = Annotated[float, Field(strict=True, ge=1, lt=90, allow_inf_nan=False)]


class NeighborFace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    openings: Literal["with_openings", "without_openings"]
    declared_angle_deg: Angle
    local_min_setback_m: Distance


class PlanarCutsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_snapshot: Literal["OGUC-2026-10-02"]
    # These are affirmative declarations for the narrow scope. Do not infer
    # exclusions from absence of data or default to the most lenient scenario.
    scope_confirmed: Literal[True]
    scenario_type: Literal["flat_rectangular_isolated_single_ordinary_street"]
    parcel_width_m: Dimension
    parcel_depth_m: Dimension
    height_cuts_m: Annotated[list[Dimension], Field(min_length=1, max_length=30)]
    front_setback_m: Distance
    width_between_official_lines_m: Annotated[float, Field(strict=True, gt=0, le=100, allow_inf_nan=False)]
    front_angle_deg: Angle
    left: NeighborFace
    right: NeighborFace
    rear: NeighborFace
    parcel_evidence: Evidence
    restriction_evidence: Evidence

    @field_validator("scope_confirmed", mode="before")
    @classmethod
    def exact_confirmation(cls, value):
        if value is not True:
            raise ValueError("Confirma explícitamente los supuestos del escenario plano, rectangular y aislado.")
        return value

    @field_validator("height_cuts_m")
    @classmethod
    def ordered_cuts(cls, values):
        if any(b <= a for a, b in zip(values, values[1:])):
            raise ValueError("Las cotas de altura deben ser estrictamente crecientes.")
        return values


def _distance(z: float, openings: str) -> float:
    if z <= 3.5:
        return 3 if openings == "with_openings" else 1.4
    if z <= 7:
        return 3 if openings == "with_openings" else 2.5
    return 4


def _rasante(z: float, degrees: float) -> float:
    return z / math.tan(math.radians(degrees))


def _neighbor(z: float, face: NeighborFace) -> dict:
    components = {"oguc_minimum_distance_m": _distance(z, face.openings),
                  "declared_local_minimum_m": face.local_min_setback_m,
                  "declared_angle_setback_m": _rasante(z, face.declared_angle_deg)}
    return {**components, "applied_m": max(components.values())}


def planar_cuts(req: PlanarCutsRequest) -> dict:
    rows = []
    for height in req.height_cuts_m:
        faces = {name: _neighbor(height, getattr(req, name)) for name in ("left", "right", "rear")}
        # In scope: one ordinary street with both official lines and coplanar
        # natural terrain; rise starts at their midpoint, not parcel frontage.
        front_angle_distance = max(0, _rasante(height, req.front_angle_deg)
                                   - req.width_between_official_lines_m / 2)
        front = max(req.front_setback_m, front_angle_distance)
        x0 = faces["left"]["applied_m"]
        x1 = req.parcel_width_m - faces["right"]["applied_m"]
        y0 = front
        y1 = req.parcel_depth_m - faces["rear"]["applied_m"]
        width, depth = max(0, x1 - x0), max(0, y1 - y0)
        rows.append({
            "height_m": height, "neighbors": faces,
            "front": {"declared_antejardin_m": req.front_setback_m,
                      "angle_from_street_midpoint_m": front_angle_distance, "applied_m": front},
            "rectangular_slice_area_m2": width * depth,
            "slice_polygon_m": [[x0,y0],[x1,y0],[x1,y1],[x0,y1]] if width > 0 and depth > 0 else None,
        })
    return {
        "status": "CONDITIONAL_GEOMETRY_ONLY",
        "rule_snapshot": SNAPSHOT,
        "article": "OGUC art. 2.6.3",
        "source": SOURCE, "cuts": rows,
        "declared_inputs": req.model_dump(mode="json"),
        "professional_approval": False,
        "zoning_compliance_verified": False,
        "limitations": [
            "Cortes geométricos aproximados con suelo natural horizontal y mismo nivel de las líneas oficiales, predio rectangular, un frente ordinario y tres deslindes vecinos.",
            "El operador confirma agrupamiento aislado sin régimen especial, ángulos aplicables, alineación y mínimos locales; no se verifican esos antecedentes ni su aplicabilidad.",
            "Cada fachada vecinal se modela uniformemente con o sin vanos; no se modelan adosamientos, medianeros compartidos, pendientes, ochavos, servidumbres, áreas de riesgo, sombras alternativas ni otros regímenes.",
            "Cada corte es independiente: no se valida un edificio, altura máxima, volumen del 90%, pisos, constructibilidad, ocupación, estabilidad, diseño o área computable.",
            "No usar las coordenadas aproximadas como planos ni como una tolerancia de cumplimiento.",
        ],
    }
