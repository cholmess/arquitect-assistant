from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ValidationError as PydanticValidationError

from app.api.calculate import CalculationRequest, build_params, certificate_issues
from app.core.oguc_calculator import OGUCCalculator, OGUCParameters
from app.models.certificate import ValidationError

router = APIRouter()
ValidationRequest = CalculationRequest


class ValidationResult(BaseModel):
    # This endpoint cannot establish regulatory validity from these data.
    is_valid: bool = False
    inputs_valid: bool
    validation_score: Optional[float] = None
    errors: List[ValidationError]
    warnings: List[ValidationError]
    recommendations: List[str]
    compliance_summary: Dict[str, Any]


def _not_verified() -> ValidationError:
    return ValidationError(field="compliance", message="Cumplimiento normativo no verificado. Se requiere revisión profesional.", severity="warning")


@router.post("/compliance", response_model=ValidationResult)
async def validate_compliance(request: ValidationRequest):
    """Check scenario inputs, not legal compliance."""
    errors = [ValidationError(field=field, message=message, severity="error")
              for field, message in certificate_issues(request.certificate_data)]
    warnings = [_not_verified()]
    for field, label in (("rol", "rol del predio"), ("comuna", "comuna"), ("zona", "zona del CIP")):
        if not getattr(request.certificate_data, field):
            warnings.append(ValidationError(field=field, message=f"No se confirmó {label}.", severity="warning"))
    result = None
    if not errors:
        try:
            result = OGUCCalculator().calculate_cabida(build_params(request))
        except PydanticValidationError as exc:
            errors.extend(ValidationError(field=".".join(map(str, err["loc"])) or "parameters", message=err["msg"], severity="error") for err in exc.errors())
        except HTTPException as exc:
            errors.append(ValidationError(field="parameters", message=str(exc.detail), severity="error"))
        except ValueError as exc:
            errors.append(ValidationError(field="parameters", message=str(exc), severity="error"))

    summary = {
        "status": result.compliance_status if result is not None else "DATOS_INSUFICIENTES_O_INVALIDOS",
        "professional_approval": False,
        "zoning_compliance_verified": False,
        "total_errors": len(errors),
        "total_warnings": len(warnings),
        "validation_score": None,
    }
    if result is not None:
        summary.update(max_building_surface=result.max_building_surface,
                       dwelling_units_max=result.dwelling_units_max,
                       constructibility_utilization=result.constructibility_utilization)
    return ValidationResult(
        inputs_valid=result is not None,
        errors=errors,
        warnings=warnings,
        recommendations=result.recommendations if result is not None else ["Corrige o confirma los datos antes de calcular."],
        compliance_summary=summary,
    )


@router.post("/quick-validate", response_model=Dict[str, Any])
async def quick_validate(
    surface_area: float,
    floors: int,
    zone_type: str,
    constructibility_coef: float,
    occupation_percentage: float,
    max_height: float,
    floor_height_m: float,
    min_dwelling_area: Optional[float] = None,
):
    """Validate explicit arithmetic inputs; no claim of regulatory validity."""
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
        result = OGUCCalculator().calculate_cabida(params)
        return {
            "is_valid": False,
            "inputs_valid": True,
            "status": result.compliance_status,
            "professional_approval": False,
            "zoning_compliance_verified": False,
            "rejection_reasons": [],
            "validation_score": None,
            "summary": {"max_building_surface": result.max_building_surface,
                        "dwelling_units_max": result.dwelling_units_max,
                        "allowed_floors": result.allowed_floors},
            "limitations": result.limitations,
        }
    except PydanticValidationError as exc:
        raise HTTPException(status_code=400, detail=" ".join(err["msg"] for err in exc.errors())) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
