import fitz
import httpx
import pytest
import pytest_asyncio

from main import app


@pytest_asyncio.fixture
async def async_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def payload(**changes):
    data = {
        "certificate_data": {
            "superficie_terreno": 500.0, "altura_maxima": 7.0,
            "coeficiente_constructibilidad": 2.0, "porcentaje_ocupacion": 60.0,
            "zona": "Z-04",
        },
        "floors": 5,
        "zone_type": "residencial",
        "floor_height_m": 3.0,
        "min_dwelling_area": 40.0,
    }
    data.update(changes)
    return data


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["superficie_terreno", "altura_maxima", "coeficiente_constructibilidad", "porcentaje_ocupacion"])
@pytest.mark.parametrize("value", [None, 0, -1])
async def test_calculation_does_not_default_missing_or_invalid_certificate_values(async_client, field, value):
    data = payload()
    data["certificate_data"][field] = value
    response = await async_client.post("/api/v1/calculate/cabida", json=data)
    assert response.status_code == 400, response.text
    assert "detail" in response.json()
    validation = await async_client.post("/api/v1/validate/compliance", json=data)
    assert validation.status_code == 200
    result = validation.json()
    assert not result["inputs_valid"] and not result["is_valid"]
    assert result["validation_score"] is None
    assert any(error["field"] == field and error["severity"] == "error" for error in result["errors"])


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [
    {"zone_type": "inventada"}, {"floors": -1}, {"floor_height_m": 0},
    {"min_dwelling_area": None}, {"min_dwelling_area": -4}, {"floors": True},
    {"input_sources": {"superficie_terreno": "verified"}},
    {"input_sources": {"inventado": "operator_declared"}},
])
async def test_reject_bad_scenario_inputs(async_client, change):
    response = await async_client.post("/api/v1/calculate/cabida", json=payload(**change))
    assert response.status_code in (400, 422), response.text


@pytest.mark.asyncio
async def test_calculate_and_validate_preliminary_bounds_and_receipt(async_client):
    data = payload(input_sources={"superficie_terreno": "operator_declared",
                                  "altura_maxima": "certificate_extracted"})
    response = await async_client.post("/api/v1/calculate/cabida", json=data)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["allowed_floors"] == 2
    assert result["max_building_surface"] == 600
    assert result["constructibility_limit_surface"] == 1000
    assert result["occupation_floor_limit_surface"] == 600
    assert result["constructibility_utilization"] == 60
    assert result["source_zone"] == "Z-04"
    assert result["input_sources"]["superficie_terreno"] == "operator_declared"
    assert result["input_sources"]["porcentaje_ocupacion"] == "unspecified"
    assert result["compliance_status"] == "ESTIMACION_PRELIMINAR"
    assert not result["professional_approval"]
    assert not result["zoning_compliance_verified"]
    assert any("en lugar de los 5 solicitados" in item for item in result["recommendations"])
    validation = await async_client.post("/api/v1/validate/compliance", json=data)
    assert validation.status_code == 200
    assert validation.json()["inputs_valid"] is True
    assert validation.json()["is_valid"] is False
    assert validation.json()["validation_score"] is None
    assert validation.json()["compliance_summary"]["status"] == "ESTIMACION_PRELIMINAR"


@pytest.mark.asyncio
async def test_quick_paths_require_explicit_values_and_are_not_approvals(async_client):
    query = dict(surface_area=500, floors=1, zone_type="comercial",
                 constructibility_coef=1.2, occupation_percentage=60,
                 max_height=23, floor_height_m=3)
    for route in ("/api/v1/calculate/quick-calculate", "/api/v1/validate/quick-validate"):
        response = await async_client.post(route, params={"surface_area": 500, "floors": 1})
        assert response.status_code == 422
        response = await async_client.post(route, params=query)
        assert response.status_code == 200, response.text
        value = response.json()
        result = value.get("result", value)
        assert result.get("compliance_status", result.get("status")) == "ESTIMACION_PRELIMINAR"
        assert not result["professional_approval"]
        assert not result["zoning_compliance_verified"]
        assert (await async_client.post(route, params={**query, "zone_type": "inventada"})).status_code == 400
    restrictions = (await async_client.get("/api/v1/calculate/zone-restrictions/residencial")).json()["restrictions"]
    assert restrictions["max_height"] is None
    assert (await async_client.get("/api/v1/calculate/zone-restrictions/inventada")).status_code == 400


@pytest.mark.asyncio
@pytest.mark.parametrize(("literal", "expected"), [("1.250", 1250), ("12.500", 12500), ("1.250,50", 1250.5), ("500", 500)])
async def test_real_upload_extracts_chilean_numbers_without_fake_assumptions(async_client, literal, expected):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((30, 30),
            f"CERTIFICADO DE INFORMACIONES PREVIAS\nMunicipalidad\nRol: 123-45\nSuperficie terreno: {literal} m2\nAltura máxima: 23,5 m\nCoeficiente de constructibilidad: 1,2\nPorcentaje de ocupación: 60,5 %")
        blob = doc.tobytes()
    response = await async_client.post("/api/v1/upload/certificate", files={"file": ("test.pdf", blob, "application/pdf")})
    assert response.status_code == 200, response.text
    value = response.json()
    assert value["parameters"] == {}
    data = value["certificate_data"]
    assert data["superficie_terreno"] == expected
    assert data["altura_maxima"] == 23.5
    assert data["coeficiente_constructibilidad"] == 1.2
    assert data["porcentaje_ocupacion"] == 60.5
    calculated = await async_client.post("/api/v1/calculate/cabida", json=payload(certificate_data=data))
    assert calculated.status_code == 200, calculated.text
    assert calculated.json()["total_surface"] == expected


@pytest.mark.asyncio
async def test_upload_rejects_unsupported_extension_with_400(async_client):
    response = await async_client.post("/api/v1/upload/certificate", files={"file": ("archivo.txt", b"contenido", "text/plain")})
    assert response.status_code == 400
    assert "formato de archivo no permitido" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_upload_ambiguous_non_surface_values_block_calculation(async_client):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((30, 30),
            "CERTIFICADO DE INFORMACIONES PREVIAS\nMunicipalidad\nRol: 123-45\n"
            "Superficie terreno: 1.250 m2\nAltura máxima: 12.500 m\n"
            "Coeficiente de constructibilidad: 1.250\nPorcentaje de ocupación: 60.000%")
        blob = doc.tobytes()
    response = await async_client.post("/api/v1/upload/certificate", files={"file": ("test.pdf", blob, "application/pdf")})
    assert response.status_code == 200
    cert = response.json()["certificate_data"]
    assert cert["superficie_terreno"] == 1250
    for field in ("altura_maxima", "coeficiente_constructibilidad", "porcentaje_ocupacion"):
        assert cert[field] is None
        assert "ambiguo" in cert["additional_data"]["numeric_extraction_issues"][field]
    calculation = await async_client.post("/api/v1/calculate/cabida", json=payload(certificate_data=cert))
    assert calculation.status_code == 400
