"""Report routes exercise the real shared arithmetic and the actual PDF renderer.

Mount the production router at the production path; these tests don't require
unrelated OCR/IFC integrations. The synthetic resource references below are
guarded by mocks and must never be resolved.
"""
import builtins
import urllib.request

import fitz
import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from reportlab.lib import utils
from reportlab.platypus import paraparser

from app.api import reports
from app.core.report_generator import ReportGenerator

app = FastAPI()
app.include_router(reports.router, prefix="/api/v1/reports")
BASE = "/api/v1/reports/"


@pytest_asyncio.fixture
async def async_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def no_resource_access(monkeypatch):
    attempted = []

    def blocked(*args, **kwargs):
        attempted.append(args)
        raise AssertionError("A request-controlled PDF resource was accessed")

    # Image directives, hyperlinks and resource loads never need to resolve
    # anything here. Block the actual ReportLab parser image callback and
    # URL loader. Also protect the explicit synthetic-only path from file I/O.
    monkeypatch.setattr(paraparser, "ImageReader", blocked)
    monkeypatch.setattr(utils, "ImageReader", blocked)
    monkeypatch.setattr(urllib.request, "urlopen", blocked)
    if hasattr(utils, "urlopen"):
        monkeypatch.setattr(utils, "urlopen", blocked)
    original_open = builtins.open

    def safe_open(file, *args, **kwargs):
        if "edivetra-synthetic-only" in str(file):
            return blocked(file)
        return original_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", safe_open)
    yield
    assert attempted == []


def _sample_report_payload():
    return {
        "certificate_data": {
            "rol": "123-45",
            "comuna": "Santiago",
            "superficie_terreno": 500.0,
            "direccion": "Calle Falsa 123",
            "nombre_propietario": "Juan Perez",
            "uso_suelo": "Residencial",
            "zona": "Z1",
            "altura_maxima": 23.0,
            "coeficiente_constructibilidad": 1.2,
            "porcentaje_ocupacion": 60.0,
        },
        "parameters": {
            "floors": 3,
            "floor_height_m": 3.0,
            "zone_type": "residencial",
            "min_dwelling_area": 40.0,
            "input_sources": {
                "superficie_terreno": "certificate_extracted",
                "altura_maxima": "operator_declared",
            },
        },
    }


def _pdf_text(response):
    assert response.status_code == 200, response.text[:1000]
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    with fitz.open(stream=response.content, filetype="pdf") as document:
        assert all(not page.get_images() and not page.get_links() for page in document)
        return "\n".join(page.get_text() for page in document)


@pytest.mark.asyncio
async def test_preview_and_pdf_recalculate_preliminary_result(async_client, no_resource_access):
    payload = _sample_report_payload()
    preview = await async_client.post(BASE + "preview-report", json=payload)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["success"] and body["report_ready"]
    summary = body["preview"]["calculation_summary"]
    assert summary["compliance_status"] == "ESTIMACION_PRELIMINAR"
    assert summary["professional_approval"] is False
    assert summary["zoning_compliance_verified"] is False
    assert summary["max_building_surface"] == 600
    assert summary["allowed_floors"] == 3
    assert summary["dwelling_units_max"] == 15
    assert body["preview"]["certificate_authenticity_verified"] is False
    assert body["preview"]["parameters"]["max_height"] == 23
    assert body["preview"]["parameters"]["occupation_percentage"] == 60
    assert body["preview"]["parameters"]["input_sources"]["altura_maxima"] == "operator_declared"

    text = _pdf_text(await async_client.post(BASE + "generate-pdf", json=payload))
    assert "ESTIMACIÓN PRELIMINAR" in text
    assert "NO ES PERMISO" in text
    assert "600.0" in text and "23.0" in text and "60.0%" in text
    assert "extracción declarada" in text and "declarado por operador" in text
    assert "Artículo 2.6.3." not in text and "Artículo 4.1.2." not in text


@pytest.mark.asyncio
async def test_legacy_client_calculation_is_never_evidence(async_client, no_resource_access):
    payload = _sample_report_payload()
    payload["calculation_result"] = {
        "compliance_status": "APROBADO",
        "max_building_surface": 987654321,
        "recommendations": ['CLIENTE_NO_CONFIABLE <img src="https://example.invalid/edivetra-synthetic-only.png"/>'],
        "rejection_reasons": ['CLIENTE_NO_CONFIABLE <img src="/tmp/edivetra-synthetic-only.png"/>'],
        "professional_approval": True,
    }
    preview = await async_client.post(BASE + "preview-report", json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["preview"]["calculation_summary"]["max_building_surface"] == 600
    assert "CLIENTE_NO_CONFIABLE" not in preview.text
    text = _pdf_text(await async_client.post(BASE + "generate-pdf", json=payload))
    assert "987654321" not in text and "CLIENTE_NO_CONFIABLE" not in text
    assert "NO ES PERMISO" in text


@pytest.mark.asyncio
async def test_certificate_and_project_name_are_literal_not_markup(async_client, no_resource_access):
    payload = _sample_report_payload()
    payload["certificate_data"]["direccion"] = '<img src="https://example.invalid/edivetra-synthetic-only.png"/>'
    payload["certificate_data"]["nombre_propietario"] = '<a href="https://example.invalid/">Texto literal & propiedad</a>'
    response = await async_client.post(BASE + "generate-pdf", json=payload)
    text = _pdf_text(response)
    assert "<img" in text and "edivetra-synthetic-only.png" in text
    assert "Texto literal & propiedad" in text

    response = await async_client.post(BASE + "generate-summary", json={
        "calculations": [payload],
        "project_names": ['<img src="/tmp/edivetra-synthetic-only.png"/>'],
    })
    text = _pdf_text(response)
    assert "<img" in text and "/tmp/edivetra-synthetic-only.png" in text
    assert "NO ES PERMISO" in text


def test_renderer_escapes_even_server_calculator_messages(no_resource_access):
    # Defense in depth if the calculator starts incorporating exact user
    # identifiers in its own generated recommendations in the future.
    payload = _sample_report_payload()
    raw = ReportGenerator().generate_cabida_report(payload["certificate_data"], {
        "max_building_surface": 600.0,
        "recommendations": ['<img src="/tmp/edivetra-synthetic-only.png"/>'],
        "limitations": ['<a href="https://example.invalid/">Limite literal</a>'],
    }, payload["parameters"])
    with fitz.open(stream=raw, filetype="pdf") as document:
        text = "\n".join(page.get_text() for page in document)
        assert all(not page.get_images() and not page.get_links() for page in document)
    assert '<img' in text and "Limite literal" in text


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["preview-report", "generate-pdf"])
async def test_missing_certificate_limit_and_contradictory_override_fail_closed(async_client, endpoint):
    payload = _sample_report_payload()
    del payload["certificate_data"]["altura_maxima"]
    response = await async_client.post(BASE + endpoint, json=payload)
    assert response.status_code in (400, 422), response.text

    payload = _sample_report_payload()
    payload["parameters"]["max_height"] = 99
    response = await async_client.post(BASE + endpoint, json=payload)
    assert response.status_code == 422
    assert "contradictorio" in response.json()["detail"]

    payload["parameters"]["max_height"] = 23
    response = await async_client.post(BASE + endpoint, json=payload)
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_required_scenario_and_summary_inputs_cannot_be_fabricated(async_client):
    payload = _sample_report_payload()
    del payload["parameters"]["floor_height_m"]
    assert (await async_client.post(BASE + "generate-pdf", json=payload)).status_code == 422
    response = await async_client.post(BASE + "generate-summary", json={
        "calculations": [{"max_building_surface": 666, "compliance_status": "APROBADO"}]
    })
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_internal_pdf_errors_do_not_leak_paths(async_client, monkeypatch):
    def fail(*args):
        raise RuntimeError("INTERNAL_SYNTHETIC_DETAIL")

    monkeypatch.setattr(ReportGenerator, "generate_cabida_report", fail)
    response = await async_client.post(BASE + "generate-pdf", json=_sample_report_payload())
    assert response.status_code == 500
    assert "INTERNAL_SYNTHETIC_DETAIL" not in response.text


@pytest.mark.asyncio
async def test_nonresidential_has_no_dwelling_claim_and_preserves_small_inputs(async_client, no_resource_access):
    payload = _sample_report_payload()
    payload["parameters"]["zone_type"] = "industrial"
    del payload["parameters"]["min_dwelling_area"]
    payload["certificate_data"]["coeficiente_constructibilidad"] = 0.0000123
    preview = await async_client.post(BASE + "preview-report", json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["preview"]["calculation_summary"]["dwelling_units_max"] is None
    response = await async_client.post(BASE + "generate-pdf", json=payload)
    text = _pdf_text(response)
    assert "1.23e-05" in text or "0.0000123" in text
    assert "No aplica" in text
    with fitz.open(stream=response.content, filetype="pdf") as document:
        assert all("ESTIMACIÓN PRELIMINAR" in page.get_text() for page in document)


@pytest.mark.asyncio
async def test_preview_does_not_mark_invalid_pdf_text_ready(async_client):
    payload = _sample_report_payload()
    payload["certificate_data"]["direccion"] = "x" * 2049
    for endpoint in ("preview-report", "generate-pdf"):
        response = await async_client.post(BASE + endpoint, json=payload)
        assert response.status_code == 422


@pytest.mark.asyncio
async def test_declared_evidence_is_literal_bounded_and_carries_corrected_source(async_client, no_resource_access):
    payload = _sample_report_payload()
    payload["certificate_data"]["additional_data"] = {
        "document_sha256": "a" * 64,
        "extraction_scope": "Texto PDF declarado",
        "numeric_evidence": {
            "superficie_terreno": [{"page": 1, "method": "pdf_text", "literal": "Superficie: 500 m²", "status": "parsed", "value": 500}],
            "altura_maxima": [{"page": 2, "method": "pdf_text", "literal": '<img src="/tmp/edivetra-synthetic-only.png"/> Altura | 30', "status": "unresolved", "value": None, "candidate_value": 30, "candidate_unit": "m"}],
        },
        "evidence_omitted": {"coeficiente_constructibilidad": True},
        "raw_text": "NO_INCLUIR_OCR",
    }
    response = await async_client.post(BASE + "preview-report", json=payload)
    assert response.status_code == 200, response.text
    evidence = response.json()["preview"]["declared_numeric_evidence"]
    assert evidence["numeric_evidence"]["altura_maxima"][0]["candidate_value"] == 30
    assert "raw_text" not in evidence
    text = _pdf_text(await async_client.post(BASE + "generate-pdf", json=payload))
    assert "SHA-256 declarado, no verificado" in text
    assert "Pág. 2" in text and "Posible valor no confirmado" in text
    assert "<img" in text and "edivetra-synthetic-only.png" in text
    assert "Evidencia no incorporada por límite" in text and "NO_INCLUIR_OCR" not in text


@pytest.mark.asyncio
async def test_evidence_mismatch_and_oversized_records_are_rejected(async_client):
    payload = _sample_report_payload()
    row = {"page": 1, "method": "pdf_text", "literal": "Superficie: 123 m²", "status": "parsed", "value": 123}
    payload["certificate_data"]["additional_data"] = {"numeric_evidence": {"superficie_terreno": [row]}}
    response = await async_client.post(BASE + "generate-pdf", json=payload)
    assert response.status_code == 422
    assert "contradice" in response.json()["detail"]
    row["value"] = 500
    payload["certificate_data"]["additional_data"]["numeric_evidence"]["superficie_terreno"] = [row] * 13
    response = await async_client.post(BASE + "preview-report", json=payload)
    assert response.status_code == 422
