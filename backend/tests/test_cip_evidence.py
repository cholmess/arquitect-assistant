import hashlib

import fitz
import pytest

from app.core.pdf_processor import PDFProcessor, MAX_EVIDENCE_PER_FIELD, MAX_PAGES
from app.core.cip_execution import execute


def pdf_with_pages(*lines):
    with fitz.open() as doc:
        for text in lines:
            page = doc.new_page()
            page.insert_text((40, 40), text, fontsize=11)
        return doc.tobytes()


@pytest.mark.parametrize("bad", [
    "Coeficiente de constructibilidad: 2,0 salvo uso vivienda",
    "Coeficiente de constructibilidad: 2 / 4",
    "Coeficiente de constructibilidad: 1.250.5",
    "Coeficiente de constructibilidad:",
    "Coeficiente de constructibilidad: 3 500",
    "Coeficiente de constructibilidad: -2",
])
def test_valid_plus_unresolved_duplicate_abstains(bad):
    d = PDFProcessor().extract_certificate_data(
        "Coeficiente de constructibilidad: 2\n" + bad)
    assert d.coeficiente_constructibilidad is None
    evidence = d.additional_data["numeric_evidence"]["coeficiente_constructibilidad"]
    assert [entry["status"] for entry in evidence] == ["parsed", "unresolved"]
    assert evidence[1]["literal"] == bad


def test_evidence_page_source_digest_via_real_worker():
    blob = pdf_with_pages(
        "CERTIFICADO DE INFORMACIONES PREVIAS\nMunicipalidad\nRol: 1-2\nSuperficie terreno: 1.250 m2",
        "Altura máxima: 12 m\nCoeficiente de constructibilidad: 2\nCoeficiente de ocupación de suelo: 0,6",
    )
    data = execute("extract", blob, ".pdf")["certificate_data"]
    assert data["superficie_terreno"] == 1250
    assert data["porcentaje_ocupacion"] == 60
    assert data["additional_data"]["document_sha256"] == hashlib.sha256(blob).hexdigest()
    ev = data["additional_data"]["numeric_evidence"]
    assert ev["superficie_terreno"][0] == {
        "page": 1, "method": "pdf_text", "literal": "Superficie terreno: 1.250 m2",
        "status": "parsed", "value": 1250,
    }
    assert ev["porcentaje_ocupacion"][0]["page"] == 2
    assert ev["porcentaje_ocupacion"][0]["value"] == pytest.approx(60)
    assert execute("validate", blob, ".pdf")["preview_data"] == data


def test_never_read_across_pages_or_infer_actual_land_from_minimum():
    blob = pdf_with_pages(
        "CERTIFICADO DE INFORMACIONES PREVIAS\nMunicipalidad\nRol: 1-2\nSuperficie terreno:",
        "1.250 m2\nSuperficie predial mínima: 200 m2\nAltura máxima: 12 m",
    )
    d = PDFProcessor().process_file(blob, "cip.pdf")
    assert d.superficie_terreno is None
    assert d.additional_data["numeric_evidence"]["superficie_terreno"][0]["page"] == 1


def test_first_floor_coefficient_not_confused_with_upper_floor():
    parsed = PDFProcessor().extract_certificate_data(
        "Coeficiente de ocupación de los pisos superiores: 0,8\n"
        "Coeficiente de ocupación de suelo: 0,6\n"
        "Superficie predial mínima: 200 m2")
    assert parsed.porcentaje_ocupacion == 60
    assert parsed.superficie_terreno is None
    assert len(parsed.additional_data["numeric_evidence"]["porcentaje_ocupacion"]) == 1


def test_evidence_limit_abstains_not_first_value_wins():
    d = PDFProcessor().extract_certificate_data(
        "\n".join(["Superficie terreno: 100 m2"] * MAX_EVIDENCE_PER_FIELD
                  + ["Superficie terreno: 500 m2"]))
    assert d.superficie_terreno is None
    assert len(d.additional_data["numeric_evidence"]["superficie_terreno"]) == MAX_EVIDENCE_PER_FIELD


def table_fixture():
    # Independently authored synthetic 5.2-style table; reproduces the public
    # SERVIU Coquimbo numeric example, not the original private document.
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 30), "CERTIFICADO DE INFORMACIONES PREVIAS\nMunicipalidad\nRol: 1-2\nSuperficie predial mínima: 200 m2", fontsize=11)
        cols = [40, 160, 300, 440, 555]
        ys = [120, 165, 190, 235, 260]
        for x in cols:
            page.draw_line((x, ys[0]), (x, ys[-1]))
        for y in ys:
            page.draw_line((cols[0], y), (cols[-1], y))
        cells = [
            ["SUPERFICIE PREDIAL\nMÍNIMA", "DENSIDAD MÁXIMA", "ALTURA MÁXIMA EDIF.", "AGRUPAMIENTO"],
            ["200", "900", "30", "Aislado"],
            ["COEF. DE\nCONSTRUCTIBILIDAD", "COEF. DE\nOCUPACIÓN DE SUELO", "OCUPACIÓN PISOS\nSUPERIORES", "RASANTE"],
            ["4", "0.7", "No se Reglamenta", "OGUC"],
        ]
        for i,row in enumerate(cells):
            for j,text in enumerate(row):
                page.insert_text((cols[j]+5,ys[i]+12),text,fontsize=9)
        return doc.tobytes()


def test_real_pdf_table_candidates_never_autofill():
    blob = table_fixture()
    data = execute("extract", blob, ".pdf")["certificate_data"]
    assert data["superficie_terreno"] is None
    expected = {"altura_maxima": (30, "confirmar"), "coeficiente_constructibilidad": (4, "coeficiente"),
                "porcentaje_ocupacion": (70, "%")}
    for field, (value,unit) in expected.items():
        assert data[field] is None
        candidates = [e for e in data["additional_data"]["numeric_evidence"][field] if "candidate_value" in e]
        assert len(candidates) == 1
        assert candidates[0]["candidate_value"] == value
        assert candidates[0]["candidate_unit"] == unit
        assert candidates[0]["status"] == "unresolved"
        assert candidates[0]["page"] == 1
        assert candidates[0]["bbox"][0] == candidates[0]["value_bbox"][0]


def test_max_pages_rejected_before_extraction():
    blob = pdf_with_pages(*["Page"] * (MAX_PAGES + 1))
    with pytest.raises(ValueError, match="64 páginas"):
        PDFProcessor().process_file(blob, "cip.pdf")


def test_scanned_pdf_is_read_with_bounded_raster_ocr():
    from PIL import Image, ImageDraw, ImageFont
    from pathlib import Path
    import io
    import pytesseract
    if "spa" not in pytesseract.get_languages(config=""):
        pytest.skip("Spanish Tesseract language package not installed")
    font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not font_path.exists():
        pytest.skip("No deterministic test font installed")
    image = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(image).multiline_text(
        (20, 20), "CERTIFICADO DE INFORMACIONES PREVIAS\nMunicipalidad\nRol: 1-2\nSuperficie terreno: 500 m2",
        font=ImageFont.truetype(str(font_path), 34), fill="black", spacing=12)
    out = io.BytesIO()
    image.save(out, format="PNG")
    with fitz.open() as doc:
        page = doc.new_page(width=600, height=200)
        page.insert_image(page.rect, stream=out.getvalue())
        blob = doc.tobytes()
    data = PDFProcessor().process_file(blob, "scan.pdf")
    assert data.superficie_terreno == 500
    evidence = data.additional_data["numeric_evidence"]["superficie_terreno"][0]
    assert evidence["page"] == 1 and evidence["method"] == "ocr"


def test_ocr_table_row_headers_have_page_evidence_without_guessing_values():
    text = ("SUPERFICIE PREDIAL MÍNIMA DENSIDAD MÁXIMA ALTURA MÁXIMA EDIF. AGRUPAMIENTO\n"
            "200 900 30 AISLADA\n"
            "'COEF. DE CONSTRUCTIBILIDAD COEF. DE OCUPACIÓN DE SUELO ANTEJARDÍN\n"
            "4 0.7 5")
    d = PDFProcessor().extract_certificate_data(text, pages=[(2, "ocr", text)])
    assert d.superficie_terreno is None
    for field in ("altura_maxima", "coeficiente_constructibilidad", "porcentaje_ocupacion"):
        assert getattr(d, field) is None
        entries = d.additional_data["numeric_evidence"][field]
        assert len(entries) == 1 and entries[0]["page"] == 2
        assert entries[0]["status"] == "unresolved" and entries[0]["value"] is None


def test_contextual_conditional_note_blocks_otherwise_clear_numeric_declaration():
    d = PDFProcessor().extract_certificate_data(
        "Coeficiente de ocupación de suelo: 0.6\n"
        "(*) Permítase coeficiente de ocupación de suelo de hasta 1.0 sólo uso comercial.")
    assert d.porcentaje_ocupacion is None
    assert len(d.additional_data["numeric_evidence"]["porcentaje_ocupacion"]) == 2


def test_form_52_identity_labels_are_extracted_from_first_page_without_area_guessing():
    blob = pdf_with_pages(
        "Formulario 5.2\nCERTIFICADO DE INFORMACIONES PREVIAS\nDIRECCIÓN DE OBRAS - MUNICIPALIDAD DE :\n"
        "Comuna Demo\nA LA PROPIEDAD UBICADA EN CALLE\nCALLE DEMO\nROL S.I.I. N°\n597-67\n"
        "LE HA SIDO ASIGNADO EL N°\n901\nSuperficie predial mínima: 200 m2",
    )
    data = PDFProcessor().process_file(blob, "cip.pdf")
    assert data.rol == "597-67"
    assert data.comuna == "Comuna Demo"
    assert data.direccion == "CALLE DEMO 901"
    assert data.superficie_terreno is None
