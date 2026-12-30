"""Preliminary arithmetic envelope; not an OGUC determination or permit."""
from fractions import Fraction
from typing import Dict, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.certificate import CalculationResult, CertificateInputField, InputSource

ZoneType = Literal["residencial", "comercial", "industrial", "mixto"]
ZONE_TYPES = ("residencial", "comercial", "industrial", "mixto")
DWELLING_ZONES = {"residencial", "mixto"}
CERTIFICATE_INPUT_FIELDS = ("superficie_terreno", "altura_maxima", "coeficiente_constructibilidad", "porcentaje_ocupacion")

LIMITATIONS = [
    "Estimación preliminar condicionada a los datos declarados; no se verificó el CIP, el instrumento de planificación territorial ni el cumplimiento OGUC.",
    "Se supone una huella máxima uniforme por piso, sin retiros, rasantes, antejardines, distanciamientos, afectaciones, superficies excluidas ni restricciones adicionales.",
    "Los pisos modelados resultan de la altura máxima declarada y una altura por piso declarada; no son pisos legalmente autorizados ni incluyen ajustes por techumbre u otros elementos.",
    "La procedencia de cada dato es una declaración del operador o del cliente de la API; no autentica el documento ni confirma el valor.",
    "El tipo de zona es una categoría de escenario; no acredita el uso permitido del predio ni sustituye la zona y reglas específicas del CIP.",
    "La división por superficie objetivo de vivienda es un cociente bruto teórico; no acredita unidades permitidas, densidad, habitabilidad, circulaciones, estacionamientos ni superficies útiles.",
    "No constituye aprobación profesional, permiso municipal o recomendación de inversión."
]


class OGUCParameters(BaseModel):
    surface_area: float = Field(gt=0, allow_inf_nan=False)
    floors: int = Field(gt=0, strict=True)
    max_height: float = Field(gt=0, allow_inf_nan=False)
    constructibility_coef: float = Field(gt=0, allow_inf_nan=False)
    occupation_percentage: float = Field(gt=0, le=100, allow_inf_nan=False)
    zone_type: ZoneType
    floor_height_m: float = Field(gt=0, allow_inf_nan=False)
    min_dwelling_area: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    source_zone: Optional[str] = None
    input_sources: Dict[CertificateInputField, InputSource] = Field(default_factory=dict)

    @field_validator("surface_area", "max_height", "constructibility_coef", "occupation_percentage", "floor_height_m", "min_dwelling_area", mode="before")
    @classmethod
    def reject_boolean(cls, value):
        if isinstance(value, bool):
            raise ValueError("Se requiere un número explícito, no un booleano.")
        return value

    @field_validator("zone_type", mode="before")
    @classmethod
    def normalize_zone(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def check_dwelling_assumption(self):
        if self.zone_type in DWELLING_ZONES and self.min_dwelling_area is None:
            raise ValueError("Declara la superficie objetivo por vivienda para un escenario residencial o mixto.")
        return self


# Same canonical structure for the core and HTTP response.
CabidaCalculation = CalculationResult


def _as_float(value: Fraction) -> float:
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError("La magnitud calculada excede la representación numérica disponible.") from exc
    if value and number == 0:
        raise ValueError("La magnitud calculada es demasiado pequeña para representarla sin pérdida.")
    return number


class OGUCCalculator:
    def calculate_cabida(self, params: OGUCParameters) -> CabidaCalculation:
        """Apply only declared numerical bounds, using exact decimal ratios."""
        area = Fraction(str(params.surface_area))
        coef = Fraction(str(params.constructibility_coef))
        occupation = Fraction(str(params.occupation_percentage)) / 100
        height = Fraction(str(params.max_height))
        floor_height = Fraction(str(params.floor_height_m))
        modeled_floors = min(params.floors, height // floor_height)

        constructibility_limit = area * coef
        footprint_limit = area * occupation
        occupation_floor_limit = footprint_limit * modeled_floors
        max_building_surface = min(constructibility_limit, occupation_floor_limit)

        dwelling_units = None
        if params.zone_type in DWELLING_ZONES:
            dwelling_units = max_building_surface // Fraction(str(params.min_dwelling_area))

        recommendations = [
            "Contrasta los datos declarados con el CIP vigente, sus notas y el instrumento normativo aplicable; solicita revisión profesional."
        ]
        if modeled_floors < params.floors:
            recommendations.append(
                f"Con la altura por piso declarada y la altura máxima informada, el escenario modela {modeled_floors} pisos en lugar de los {params.floors} solicitados."
            )
        if not modeled_floors:
            recommendations.append("La altura declarada no alcanza para modelar un piso completo; revisa los supuestos.")
        if params.zone_type in DWELLING_ZONES:
            recommendations.append("El número de viviendas es sólo el cociente de superficie bruta por superficie objetivo declarada.")
        return CabidaCalculation(
            total_surface=params.surface_area,
            max_building_surface=_as_float(max_building_surface),
            max_occupation_surface=_as_float(footprint_limit),
            allowed_floors=modeled_floors,
            max_height=params.max_height,
            constructibility_utilization=_as_float(max_building_surface / constructibility_limit * 100),
            dwelling_units_max=dwelling_units,
            compliance_status="ESTIMACION_PRELIMINAR",
            requested_floors=params.floors,
            floor_height_m=params.floor_height_m,
            constructibility_limit_surface=_as_float(constructibility_limit),
            occupation_floor_limit_surface=_as_float(occupation_floor_limit),
            zone_type=params.zone_type,
            source_zone=params.source_zone,
            min_dwelling_area=params.min_dwelling_area,
            limitations=list(LIMITATIONS),
            input_sources={field: params.input_sources.get(field, "unspecified") for field in CERTIFICATE_INPUT_FIELDS},
            recommendations=recommendations,
        )

    def validate_dwelling_requirements(self, dwelling_area: float, min_required: float) -> bool:
        """Compare against an explicit scenario threshold, never a legal minimum."""
        return dwelling_area >= min_required

    def calculate_density(self, total_surface: float, building_surface: float) -> float:
        """Calculate the gross floor-area ratio expressed in percent."""
        return 0 if total_surface == 0 else (building_surface / total_surface) * 100

    def get_zone_restrictions(self, zone_type: str) -> Dict:
        """No generic numerical restrictions can be inferred from a use category."""
        if zone_type.strip().lower() not in ZONE_TYPES:
            raise ValueError("Tipo de zona no reconocido.")
        return {
            "max_height": None,
            "max_constructibility": None,
            "max_occupation": None,
            "zoning_compliance_verified": False,
            "message": "Consulta el CIP y el instrumento normativo del predio; no existen topes deducibles de esta categoría genérica."
        }
