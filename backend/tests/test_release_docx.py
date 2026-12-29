"""Actual independently generated DOCX EETT tables and safe narrow closure."""
import io
import json
import zipfile

import pytest
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import RGBColor
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from openpyxl import Workbook as OfficeWorkbook, load_workbook
from xml.sax.saxutils import escape

from app.core.release_closure import preview, export, sha
from app.core.release_docx import DocxTable, MAIN


def docx_fixture(case=None):
    doc = Document()
    doc.add_heading("Especificaciones técnicas independientes", 1)
    doc.add_paragraph("Texto libre de contexto: MX-A no debe reemplazarse aquí.")
    first = doc.add_table(rows=1, cols=2)
    first.cell(0, 0).text = "Tabla ajena"
    first.cell(0, 1).text = "MX-A"
    table = doc.add_table(rows=4, cols=4)
    table.style = "Table Grid"
    for i, text in enumerate(["Encabezado 1", "Encabezado 2", "Encabezado 3", "Encabezado 4"]):
        table.cell(0, i).text = text
    for i, text in enumerate(["ID", "Modelo", "Unidad", "Nota"]):
        table.cell(1, i).text = text
    table.cell(2, 0).text = "P-01"
    p = table.cell(2, 1).paragraphs[0]
    target = p.add_run("MX-" if case == "multi_run" else "MX-A")
    target.bold = True
    target.italic = True
    target.font.color.rgb = RGBColor.from_string("AA2200")
    if case == "multi_run":
        p.add_run("A")
    if case == "field_cell":
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        p._p.append(field)
    table.cell(2, 2).text = "texto"
    table.cell(2, 3).text = "Nota no modificada"
    table.cell(2, 3).add_paragraph("Más notas con MX-A")
    table.cell(3, 0).text = "P-01" if case == "duplicate" else "P-02"
    table.cell(3, 1).text = "MX-A"
    table.cell(3, 2).text = "texto"
    table.cell(3, 3).text = "Otra fila"
    if case == "merge":
        table.cell(2, 1).merge(table.cell(3, 1))
    if case == "nested":
        table.cell(2, 3).add_table(rows=1, cols=1)
    if case == "field_elsewhere":
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        doc.add_paragraph()._p.append(field)
    if case == "revision":
        ins = OxmlElement("w:ins")
        ins.set(qn("w:id"), "1")
        doc.add_paragraph()._p.append(ins)
    if case == "protection":
        protect = OxmlElement("w:documentProtection")
        protect.set(qn("w:enforcement"), "1")
        doc.settings.element.append(protect)
    if case == "external":
        doc.part.relate_to("https://example.invalid", RT.HYPERLINK, is_external=True)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def inputs(blob=None, replacement="MX-B"):
    if blob is None:
        blob = docx_fixture()
    ws = OfficeWorkbook()
    ws.active.title = "Equipos"
    ws.active.append(["ID", "Modelo"])
    ws.active.append(["FX-01", "MX-A"])
    ws.active.append(["FX-02", "MX-A"])
    excel = io.BytesIO()
    ws.save(excel)
    files = [("eett.docx", blob), ("equipos.xlsx", excel.getvalue()), ("boq.csv", b"ID,Value,Unit\nFX-01,MX-A,texto\n")]
    contract = {"approved": True, "approved_by": "Profesional prueba", "approval_ref": "EETT-01",
                "changes": [{"id": "FX-01", "field": "model", "old": "MX-A", "new": replacement, "unit": "texto",
                             "required_roles": ["schedule", "boq", "spec_register"]}]}
    mappings = {
        "eett.docx": {"role": "spec_register", "table_index": 2, "header_row": 2, "id_column": "ID",
                       "aliases": {"FX-01": "P-01"}, "fields": {"model": {"value_column": "Modelo", "unit_column": "Unidad"}}},
        "equipos.xlsx": {"role": "schedule", "worksheet": "Equipos", "header_row": 1, "id_column": "ID",
                          "aliases": {}, "fields": {"model": {"value_column": "Modelo", "fixed_unit": "texto"}}},
        "boq.csv": {"role": "boq", "delimiter": ",", "id_column": "ID", "aliases": {},
                    "fields": {"model": {"value_column": "Value", "unit_column": "Unit"}}},
    }
    return files, contract, mappings


def confirmation(report):
    return {"preview_sha256": report["preview_sha256"], "approved_proposal_ids": [p["proposal_id"] for p in report["proposals"]]}


def parts(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return {n: z.read(n) for n in z.namelist()}


def test_mixed_three_artifacts_native_docx_exact_text_span_and_formatting():
    original = docx_fixture()
    files, contract, mappings = inputs(original, replacement="MX-B <&>")
    report = preview(files, contract, mappings)
    assert not report["blockers"], report["blockers"]
    assert len(report["proposals"]) == 3
    candidate = next(p for p in report["proposals"] if p["file"] == "eett.docx")
    assert (candidate["table_index"], candidate["table_row"], candidate["cell_column"], candidate["cell_reference"]) == (2, 3, 2, "T2:R3C2")
    result = export(files, contract, mappings, confirmation(report))
    with zipfile.ZipFile(io.BytesIO(result)) as z:
        updated = z.read("copies/eett.docx")
        evidence = json.loads(z.read("closure-evidence.json"))
        assert evidence["outputs"]["eett.docx"]["sha256"] == sha(updated)
        assert not evidence["verification"]["proposals"]
        assert load_workbook(io.BytesIO(z.read("copies/equipos.xlsx")))["Equipos"]["B2"].value == "MX-B <&>"
        assert b"FX-01,MX-B <&>,texto" in z.read("copies/boq.csv")
    before, after = parts(original), parts(updated)
    assert set(before) == set(after)
    assert {name for name in before if before[name] != after[name]} == {MAIN}
    table = DocxTable(original, 2, 2)
    a, b = table.spans[table.cell(1, 1).text_index]
    assert after[MAIN] == before[MAIN][:a] + escape("MX-B <&>").encode() + before[MAIN][b:]
    read = Document(io.BytesIO(updated))
    target = read.tables[1].cell(2, 1).paragraphs[0].runs[0]
    assert target.text == "MX-B <&>"
    assert target.bold and target.italic and str(target.font.color.rgb) == "AA2200"
    assert read.tables[1].cell(2, 3).text == "Nota no modificada\nMás notas con MX-A"
    assert read.tables[1].cell(3, 1).text == "MX-A"
    assert read.tables[0].cell(0, 1).text == "MX-A"
    assert read.paragraphs[1].text == "Texto libre de contexto: MX-A no debe reemplazarse aquí."


@pytest.mark.parametrize("case,reason", [
    ("multi_run", "docx_read_only_instruction"),
    ("field_cell", "docx_ambiguous_target_cell"),
    ("field_elsewhere", "docx_document_read_only"),
    ("revision", "docx_document_read_only"),
    ("protection", "docx_document_read_only"),
    ("merge", "invalid_docx_or_schema"),
    ("nested", "invalid_docx_or_schema"),
    ("duplicate", "duplicate_id"),
    ("external", "invalid_docx_or_schema"),
])
def test_complex_or_untrusted_docx_is_blocked(case, reason):
    files, contract, mappings = inputs(docx_fixture(case))
    report = preview(files, contract, mappings)
    assert reason in {b["reason"] for b in report["blockers"]}, report
    if case in ("multi_run", "field_elsewhere", "revision", "protection"):
        instruction = next(c for c in report["coverage"] if c["file"] == "eett.docx")
        assert instruction["status"] == "docx_read_only_instruction"
        assert instruction["cell_reference"] == "T2:R3C2" and instruction["observed"] == "MX-A"
    with pytest.raises(ValueError, match="bloqueada"):
        export(files, contract, mappings, confirmation(report))


@pytest.mark.parametrize("member", ["word/vbaProject.bin", "word/embeddings/embeddedObject.bin", "../escape.xml"])
def test_active_or_unsafe_word_package_rejected(member):
    original = docx_fixture()
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
        for i in src.infolist():
            dst.writestr(i, src.read(i))
        dst.writestr(member, b"unsafe")
    files, contract, mappings = inputs(out.getvalue())
    report = preview(files, contract, mappings)
    assert "invalid_docx_or_schema" in {b["reason"] for b in report["blockers"]}


def test_explicit_table_required_no_free_text_replacement():
    files, contract, mappings = inputs()
    mappings["eett.docx"]["table_index"] = 1
    assert "invalid_docx_or_schema" in {b["reason"] for b in preview(files, contract, mappings)["blockers"]}


def test_real_multipart_docx_mixed_closure():
    from fastapi.testclient import TestClient
    from main import app
    files, contract, mappings = inputs()
    multipart = [("files", (n, b, "application/octet-stream")) for n, b in files]
    config = {"contract": json.dumps(contract), "mappings": json.dumps(mappings)}
    client = TestClient(app)
    response = client.post("/api/v1/release-closure/preview", files=multipart, data=config)
    assert response.status_code == 200, response.text
    assert not response.json()["blockers"], response.json()
    response = client.post("/api/v1/release-closure/export", files=multipart,
                           data={**config, "confirmation": json.dumps(confirmation(response.json()))})
    assert response.status_code == 200, response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert Document(io.BytesIO(z.read("copies/eett.docx"))).tables[1].cell(2, 1).text == "MX-B"


def rewrite_parts(blob, edits):
    """Rewrite synthetic test members, optionally rename a related part."""
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blob)) as source, zipfile.ZipFile(out,"w") as dest:
        for info in source.infolist():
            name,data=edits.get(info.filename,lambda b:(info.filename,b))(source.read(info))
            dest.writestr(name,data)
    return out.getvalue()


@pytest.mark.parametrize("case",["hidden_run","hidden_style","content_control","bookmark_range","comment_range","actual_comment","alternate_header_field"])
def test_document_visibility_and_related_dependencies_fail_closed(case):
    from docx.enum.style import WD_STYLE_TYPE
    doc=Document(io.BytesIO(docx_fixture()))
    run=doc.tables[1].cell(2,1).paragraphs[0].runs[0]
    if case=="hidden_run":
        run.font.hidden=True
    elif case=="hidden_style":
        style=doc.styles.add_style("HiddenStyle",WD_STYLE_TYPE.CHARACTER)
        style.font.hidden=True
        run.style=style
    elif case=="content_control":
        control=OxmlElement("w:sdt")
        control.append(OxmlElement("w:sdtPr"))
        control.append(OxmlElement("w:sdtContent"))
        doc.add_paragraph()._p.append(control)
    elif case=="actual_comment":
        doc.add_comment(doc.paragraphs[1].runs[0],text="Review source model reference",author="Reviewer")
    elif case in ("bookmark_range","comment_range"):
        start=OxmlElement("w:bookmarkStart" if case=="bookmark_range" else "w:commentRangeStart")
        end=OxmlElement("w:bookmarkEnd" if case=="bookmark_range" else "w:commentRangeEnd")
        start.set(qn("w:id"),"99");end.set(qn("w:id"),"99")
        if case=="bookmark_range":
            start.set(qn("w:name"),"EquipmentSpan")
        doc.paragraphs[1]._p.append(start)
        doc.add_paragraph()._p.append(end)
    else:
        field=OxmlElement("w:fldSimple");field.set(qn("w:instr"),"PAGE")
        doc.sections[0].header.paragraphs[0]._p.append(field)
    out=io.BytesIO();doc.save(out);blob=out.getvalue()
    if case=="alternate_header_field":
        blob=rewrite_parts(blob,{
            "word/header1.xml":lambda b:("word/oddHeader.xml",b),
            "word/_rels/document.xml.rels":lambda b:("word/_rels/document.xml.rels",b.replace(b"header1.xml",b"oddHeader.xml")),
            "[Content_Types].xml":lambda b:("[Content_Types].xml",b.replace(b"header1.xml",b"oddHeader.xml")),
        })
    files,contract,mappings=inputs(blob)
    r=preview(files,contract,mappings)
    assert "docx_document_read_only" in {b["reason"] for b in r["blockers"]}, r
    with pytest.raises(ValueError,match="bloqueada"):
        export(files,contract,mappings,confirmation(r))


@pytest.mark.parametrize("case",["duplicate_body","malformed_theme","duplicate_content_type","wrong_relationship_type","missing_header_relationship","utf16_entity"])
def test_word_package_ambiguity_and_malformed_inactive_parts_fail_closed(case):
    if case=="missing_header_relationship":
        doc=Document(io.BytesIO(docx_fixture()))
        ref=OxmlElement("w:headerReference");ref.set(qn("w:type"),"default");ref.set(qn("r:id"),"missing")
        doc.sections[0]._sectPr.append(ref)
        out=io.BytesIO();doc.save(out);source=out.getvalue()
    else:
        source=docx_fixture()
    edits={}
    if case=="duplicate_body":
        edits[MAIN]=lambda b:(MAIN,b.replace(b"</w:document>",b"<w:body/></w:document>"))
    elif case=="malformed_theme":
        edits["word/theme/theme1.xml"]=lambda b:("word/theme/theme1.xml",b"<broken>")
    elif case=="utf16_entity":
        edits["word/theme/theme1.xml"]=lambda b:("word/theme/theme1.xml",'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "injected">]><a>&x;</a>'.encode("utf-16-le"))
    elif case=="duplicate_content_type":
        edits["[Content_Types].xml"]=lambda b:("[Content_Types].xml",b.replace(b"</Types>",b'<Override PartName="/word/document.xml" ContentType="application/xml"/></Types>'))
    elif case=="wrong_relationship_type":
        edits["word/_rels/document.xml.rels"]=lambda b:("word/_rels/document.xml.rels",b.replace(b'/relationships/settings"',b'/relationships/theme"'))
    blob=rewrite_parts(source,edits) if edits else source
    files,contract,mappings=inputs(blob)
    assert "invalid_docx_or_schema" in {b["reason"] for b in preview(files,contract,mappings)["blockers"]}


def test_only_literal_target_text_span_can_be_patched():
    original=docx_fixture()
    book=DocxTable(original,2,2)
    a,b=book.spans[book.cell(1,1).text_index]
    assert parts(original)[MAIN][a:b]==b"MX-A"
    blob=rewrite_parts(original,{MAIN:lambda data:(MAIN,data[:a]+b"MX-<!-- preserved annotation -->A"+data[b:])})
    files,contract,mappings=inputs(blob)
    r=preview(files,contract,mappings)
    assert any(x.get("cell_reason")=="unsupported_word_text_markup" for x in r["blockers"])
    with pytest.raises(ValueError,match="repetida"):
        book.patch([(1,1,"MX-B"),(1,1,"MX-C")])


def test_static_header_remains_byte_identical_and_stale_approval_rejected():
    doc=Document(io.BytesIO(docx_fixture()))
    doc.sections[0].header.paragraphs[0].text="Static header, MX-A"
    out=io.BytesIO();doc.save(out);source=out.getvalue()
    files,contract,mappings=inputs(source)
    r=preview(files,contract,mappings)
    assert not r["blockers"],r
    result=export(files,contract,mappings,confirmation(r))
    with zipfile.ZipFile(io.BytesIO(result)) as z:
        copy=z.read("copies/eett.docx")
    assert parts(copy)["word/header1.xml"]==parts(source)["word/header1.xml"]
    # Alter only a non-target part; same target still cannot reuse approval.
    changed=rewrite_parts(source,{"word/header1.xml":lambda b:("word/header1.xml",b.replace(b"Static header",b"Changed header"))})
    changed_files=[(name,changed if name=="eett.docx" else data) for name,data in files]
    with pytest.raises(ValueError):
        export(changed_files,contract,mappings,confirmation(r))
