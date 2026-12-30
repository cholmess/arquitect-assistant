from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError

from app.api.cabida_geometry import router as declared_envelope_router
from app.core.oguc_calculator import OGUCCalculator, OGUCParameters
from app.models.certificate import CertificateData, CalculationResult, CertificateInputField, InputSource

router = APIRouter()


class CalculationRequest(BaseModel):
    certificate_data: CertificateData
    floors: int = Field(gt=0, strict=True)
    zone_type: str
    floor_height_m: float = Field(gt=0, strict=True, allow_inf_nan=False)
    min_dwelling_area: Optional[float] = Field(default=None, gt=0, strict=True, allow_inf_nan=False)
    input_sources: Dict[CertificateInputField, InputSource] = Field(default_factory=dict)


CERTIFICATE_FIELDS = {
    "superficie_terreno": "superficie del terreno",
    "altura_maxima": "altura máxima",
    "coeficiente_constructibilidad": "coeficiente de constructibilidad",
    "porcentaje_ocupacion": "porcentaje de ocupación",
}


def certificate_issues(certificate_data: CertificateData):
    issues = []
    for field, label in CERTIFICATE_FIELDS.items():
        value = getattr(certificate_data, field)
        if value is None:
            issues.append((field, f"Falta {label}; declara el dato confirmado del certificado."))
        elif value <= 0 or (field == "porcentaje_ocupacion" and value > 100):
            issues.append((field, f"Valor inválido de {label}; se requiere un valor positivo{' de hasta 100%' if field == 'porcentaje_ocupacion' else ''}."))
    return issues


def build_params(request: CalculationRequest) -> OGUCParameters:
    issues = certificate_issues(request.certificate_data)
    if issues:
        raise HTTPException(status_code=400, detail=" ".join(message for _, message in issues))
    certificate = request.certificate_data
    return OGUCParameters(
        surface_area=certificate.superficie_terreno,
        floors=request.floors,
        max_height=certificate.altura_maxima,
        constructibility_coef=certificate.coeficiente_constructibilidad,
        occupation_percentage=certificate.porcentaje_ocupacion,
        zone_type=request.zone_type,
        floor_height_m=request.floor_height_m,
        min_dwelling_area=request.min_dwelling_area,
        source_zone=certificate.zona,
        input_sources=request.input_sources,
    )


@router.post("/cabida", response_model=CalculationResult)
async def calculate_cabida(request: CalculationRequest):
    """Return a numerical scenario, never an authoritative legal approval."""
    try:
        return OGUCCalculator().calculate_cabida(build_params(request))
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=" ".join(err["msg"] for err in exc.errors())) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quick-calculate", response_model=Dict[str, Any])
async def quick_calculate(
    surface_area: float,
    floors: int,
    zone_type: str,
    constructibility_coef: float,
    occupation_percentage: float,
    max_height: float,
    floor_height_m: float,
    min_dwelling_area: Optional[float] = None,
):
    """Calculate only from explicit scenario parameters."""
    try:
        params = OGUCParameters(
            surface_area=surface_area,
            floors=floors,
            max_height=max_height,
            constructibility_coef=constructibility_coef,
            occupation_percentage=occupation_percentage,
            zone_type=zone_type,
            floor_height_m=floor_height_m,
            min_dwelling_area=min_dwelling_area,
        )
        return {
            "success": True,
            "result": OGUCCalculator().calculate_cabida(params).model_dump(),
            "parameters": params.model_dump(),
        }
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=" ".join(err["msg"] for err in exc.errors())) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/zone-restrictions/{zone_type}")
async def get_zone_restrictions(zone_type: str):
    """The category alone does not identify applicable numerical restrictions."""
    try:
        return {"zone_type": zone_type.strip().lower(), "restrictions": OGUCCalculator().get_zone_restrictions(zone_type)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


router.include_router(declared_envelope_router)
