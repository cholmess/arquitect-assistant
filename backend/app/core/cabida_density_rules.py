"""Explicit, versioned arithmetic under OGUC art. 2.1.22 (2026-10-02).

This computes numerical equivalences, not the applicable rule, permitted
dwelling count, or validity of the operator's cited evidence. No network or
parcel geocoding; no automated proximity assumptions, retrospective selection,
or legal rounding. See docs/CABIDAS_REGULATORY_BASIS.md.
"""
from datetime import date
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator

SNAPSHOT = "OGUC-2026-10-02"
ARTICLE = "OGUC art. 2.1.22; D.S. 68, D.O. 02-10-2026"
SOURCE = "https://www.bcn.cl/leychile/navegar?idNorma=8201&idVersion=2026-10-02"
POSITIVE = Annotated[float, Field(strict=True, gt=0, le=1_000_000_000, allow_inf_nan=False)]
DISTANCE = Annotated[float, Field(strict=True, ge=0, le=1_000_000, allow_inf_nan=False)]


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: Annotated[str, Field(min_length=1, max_length=512)]
    date: date

    @model_validator(mode="after")
    def reference_not_blank(self):
        if not self.reference.strip():
            raise ValueError("Identifica el antecedente de fuente.")
        return self


class Proximity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["existing_station", "projected_station", "existing_express_road", "existing_trunk_road"]
    distance_m: DISTANCE
    measurement: Literal["public_pedestrian_route", "project_access_to_road_axis"]
    evidence: Evidence
    awarded_contract: Evidence | None = None

    @model_validator(mode="after")
    def correct_measurement(self):
        station = self.kind in ("existing_station", "projected_station")
        if station != (self.measurement == "public_pedestrian_route"):
            raise ValueError("La estación requiere recorrido peatonal público; la vía requiere acceso a eje.")
        if self.kind != "projected_station" and self.awarded_contract is not None:
            raise ValueError("Adjudicación sólo corresponde a estación proyectada.")
        return self


class DensityEquivalenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_snapshot: Literal["OGUC-2026-10-02"]
    applicable_snapshot_confirmed: Literal[True]
    residential_dwelling_destination: Literal[True]
    # A historic or net density must not be silently translated. A PRC
    # expressed in dwellings/ha has its own express conversion in DS 68.
    density_unit: Literal["gross_habitants_per_ha", "prc_dwellings_per_ha"]
    density_value: POSITIVE
    density_evidence: Evidence
    scenario: Literal["base", "proximity"]
    proximity: Proximity | None = None
    gross_density_area_m2: POSITIVE | None = None
    gross_area_evidence: Evidence | None = None

    @field_validator("applicable_snapshot_confirmed", "residential_dwelling_destination", mode="before")
    @classmethod
    def exact_confirmation(cls, value):
        if value is not True:
            raise ValueError("Confirmación explícita requerida.")
        return value

    @model_validator(mode="after")
    def evidence_required(self):
        if (self.gross_density_area_m2 is None) != (self.gross_area_evidence is None):
            raise ValueError("La superficie bruta de densidad requiere fuente explícita.")
        if self.scenario == "base" and self.proximity is not None:
            raise ValueError("Selecciona escenario de proximidad para incorporar esa evidencia.")
        return self


def rational(value: Fraction) -> dict:
    """Keep the exact fraction; numeric display is explicitly approximate."""
    return {"numerator": str(value.numerator), "denominator": str(value.denominator),
            "approximate": float(value)}


def density_equivalence(req: DensityEquivalenceRequest) -> dict:
    source_density = Fraction(str(req.density_value))
    inhabitants = source_density * (4 if req.density_unit == "prc_dwellings_per_ha" else 1)
    divisor = Fraction(14, 5)
    blocker = None
    if req.scenario == "proximity":
        p = req.proximity
        if p is None:
            blocker = "Falta antecedente de proximidad."
        elif p.distance_m > {"existing_station": 600, "projected_station": 600,
                              "existing_express_road": 200, "existing_trunk_road": 100}[p.kind]:
            blocker = "Distancia declarada fuera del umbral correspondiente."
        elif p.kind == "projected_station" and p.awarded_contract is None:
            blocker = "Estación proyectada requiere antecedente de adjudicación."
        else:
            divisor = Fraction(7, 5)
    eq = None if blocker else inhabitants / divisor
    raw_total = (eq * Fraction(str(req.gross_density_area_m2)) / 10_000
                 if eq is not None and req.gross_density_area_m2 is not None else None)
    return {
        "rule_snapshot": SNAPSHOT,
        "article": ARTICLE,
        "source": SOURCE,
        "scenario": req.scenario,
        "status": "INCOMPLETE" if blocker else "CONDITIONAL_EQUIVALENCE",
        "blocker": blocker,
        "normalized_gross_habitants_per_ha": rational(inhabitants),
        "inhabitants_per_dwelling": None if blocker else rational(divisor),
        "equivalent_dwellings_per_ha": rational(eq) if eq is not None else None,
        "unrounded_equivalent_dwelling_count": rational(raw_total) if raw_total is not None else None,
        "declared_inputs": req.model_dump(mode="json"),
        "legal_dwelling_limit": None,
        "professional_approval": False,
        "limitations": [
            "Regla de fecha fija seleccionada y confirmada por el operador; no se determina la norma aplicable ni su vigencia para este trámite.",
            "Sólo destino vivienda. No se interpreta densidad neta, regímenes anteriores, transitorios, incentivos ni zonas múltiples.",
            "La proximidad y la superficie bruta de densidad se declaran con referencia, no se verifican ni geocodifican.",
            "Se devuelve el cociente exacto sin redondeo administrativo; no es el máximo legal de viviendas.",
        ],
    }
