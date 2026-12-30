"""Preliminary reports derived from the same server-side calculation as the UI.

The client may send an old calculation_result for compatibility; it is never
rendered, trusted, or returned as evidence. The disclosed inputs are declarations,
not authenticated certificate contents or professional/municipal approvals.
"""
import io
import math
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.calculate import CalculationRequest, calculate_cabida
from app.core.report_generator import ReportGenerator, declared_numeric_evidence
from app.models.certificate import CertificateData

router = APIRouter()

SCENARIO_FIELDS = {"floors", "zone_type", "floor_height_m", "min_dwelling_area", "input_sources"}
CERTIFICATE_FIELDS = {
    "surface_area": "superficie_terreno",
    "max_height": "altura_maxima",
    "constructibility_coef": "coeficiente_constructibilidad",
    "occupation_percentage": "porcentaje_ocupacion",
}


class ReportRequest(BaseModel):
    certificate_data: CertificateData
    parameters: dict[str, Any]
    # Legacy requests can include the previous result. Never use it.
    calculation_result: dict[str, Any] | None = Field(default=None, exclude=True)


ProjectName = Annotated[str, Field(min_length=1, max_length=256)]


class SummaryReportRequest(BaseModel):
    calculations: list[ReportRequest] = Field(min_length=1, max_length=25)
    project_names: list[ProjectName] | None = Field(default=None, max_length=25)


def _calculation_request(request: ReportRequest) -> CalculationRequest:
    supplied = request.parameters
    if set(supplied) - SCENARIO_FIELDS - CERTIFICATE_FIELDS.keys():
        raise HTTPException(422, "Parámetro de informe no reconocido.")
    # Older UI parameter forms exposed controls for these values. Their source
    # of truth is the declared certificate. Matching redundancies are accepted;
    # nonempty contradictions are rejected, never silently substituted.
    for display_name, certificate_name in CERTIFICATE_FIELDS.items():
        value = supplied.get(display_name)
        if value is None or value == "":
            continue
        source = getattr(request.certificate_data, certificate_name)
        try:
            if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                raise ValueError
            number = float(value)
            if not math.isfinite(number) or source is None or number != source:
                raise ValueError
        except (ValueError, TypeError, OverflowError) as exc:
            raise HTTPException(422, f"{display_name}: valor contradictorio con los datos declarados del certificado.") from exc
    try:
        return CalculationRequest(
            certificate_data=request.certificate_data,
            **{key: supplied[key] for key in SCENARIO_FIELDS if key in supplied},
        )
    except ValidationError as exc:
        # Do not reflect arbitrary request contents in an error.
        raise HTTPException(422, "Parámetros de escenario inválidos o incompletos.") from exc


async def _report_inputs(request: ReportRequest):
    calculation_request = _calculation_request(request)
    # This is the same validated computation used by /calculate/cabida. No
    # network access, no supplied result, no legal inference added in reporting.
    result = await calculate_cabida(calculation_request)
    certificate = calculation_request.certificate_data.model_dump()
    try:
        ReportGenerator.validate_certificate_text(certificate)
        evidence = declared_numeric_evidence(certificate)
        # Do not print full OCR text or unrelated metadata. A claim of unchanged
        # extraction must not contradict the numeric fragment supplied alongside it.
        certificate["additional_data"] = evidence
        for field, rows in evidence.get("numeric_evidence", {}).items():
            if calculation_request.input_sources.get(field) == "certificate_extracted" and any(
                row["status"] != "parsed" or row["value"] != certificate[field] for row in rows
            ):
                raise HTTPException(422, "La procedencia de extracción declarada contradice la evidencia aportada.")
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(422, "Texto del certificado no representable en el informe.") from exc
    result_data = result.model_dump()
    parameters = {
        "floors": result_data["requested_floors"],
        "zone_type": result_data["zone_type"],
        "floor_height_m": result_data["floor_height_m"],
        "min_dwelling_area": result_data["min_dwelling_area"],
        "input_sources": result_data["input_sources"],
        **{param: certificate[key] for param, key in CERTIFICATE_FIELDS.items()},
    }
    return certificate, result_data, parameters


def _pdf_response(pdf_content: bytes, filename: str):
    return StreamingResponse(
        io.BytesIO(pdf_content),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


async def _render(renderer, *args):
    try:
        return await run_in_threadpool(renderer, *args)
    except ValueError as exc:
        raise HTTPException(422, "Datos del informe no representables.") from exc
    except Exception as exc:
        # Internal exception messages may include paths; never return them.
        raise HTTPException(500, "No fue posible generar el informe PDF.") from exc


@router.post("/generate-pdf")
async def generate_cabida_report(request: ReportRequest):
    """Render a recalculated preliminary estimate, not an approval."""
    certificate, result, parameters = await _report_inputs(request)
    pdf = await _render(ReportGenerator().generate_cabida_report, certificate, result, parameters)
    return _pdf_response(pdf, "informe_cabida_oguc.pdf")


@router.post("/generate-summary")
async def generate_summary_report(request: SummaryReportRequest):
    """Recompute every scenario; result-only legacy summaries are rejected."""
    if request.project_names is not None and len(request.project_names) != len(request.calculations):
        raise HTTPException(422, "Debe indicar un nombre para cada cálculo o ninguno.")
    rows = []
    for i, calculation in enumerate(request.calculations):
        certificate, result, parameters = await _report_inputs(calculation)
        rows.append({
            "project_name": request.project_names[i] if request.project_names is not None else f"Proyecto {i + 1}",
            "certificate_data": certificate,
            "calculation_result": result,
            "parameters": parameters,
        })
    pdf = await _render(ReportGenerator().generate_summary_report, rows)
    return _pdf_response(pdf, "resumen_calculos_cabida.pdf")


@router.get("/report-templates")
async def get_report_templates():
    return {
        "available_reports": {
            "cabida_report": {
                "name": "Estimación preliminar de cabida",
                "description": "Escenario recalculado a partir de datos declarados, sin verificar cumplimiento urbanístico",
                "sections": [
                    "Datos declarados del certificado",
                    "Parámetros efectivos del escenario",
                    "Cotas aritméticas estimadas",
                    "Limitaciones y revisión profesional",
                ],
            },
            "summary_report": {
                "name": "Resumen de estimaciones preliminares",
                "description": "Comparación de escenarios recalculados; requiere datos de certificado y parámetros por proyecto",
                "format": "Tabla resumen por proyecto",
            },
        },
        "output_formats": ["PDF"],
        "customization_options": {
            "include_legal_info": False,
            "include_recommendations": True,
            "company_logo": False,
            "custom_watermark": False,
        },
    }


@router.post("/preview-report")
async def preview_report_data(request: ReportRequest):
    """The preview and PDF use exactly the same calculation and provenance."""
    certificate, result, parameters = await _report_inputs(request)
    return {
        "success": True,
        "preview": {
            "certificate_info": {field: certificate[field] for field in ("rol", "direccion", "comuna", "superficie_terreno")},
            "declared_numeric_evidence": certificate["additional_data"],
            "calculation_summary": {field: value for field, value in result.items()
                                    if field not in ("rejection_reasons", "recommendations", "limitations")},
            "parameters": parameters,
            "rejection_reasons": result.get("rejection_reasons", []),
            "recommendations": result.get("recommendations", []),
            "limitations": result.get("limitations", []),
            "estimated_pages": None,  # Depends on rendering; no fabricated count.
            "certificate_authenticity_verified": False,
        },
        "report_ready": True,
    }
