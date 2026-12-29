"""Actual synthetic OOXML workbooks and independent reread via openpyxl."""
import io
import json
import re
import zipfile

import pytest
from openpyxl import Workbook as OfficeWorkbook, load_workbook
from openpyxl.styles import Font
from openpyxl.worksheet.datavalidation import DataValidation

from app.core.release_closure import preview, export, sha
from app.core.release_xlsx import Workbook


def fixture(formula=False, merge=False, date=False, validation=False):
    wb = OfficeWorkbook()
    ws = wb.active
    ws.title = "Equipos"
    ws.append(["Título independiente"])
    ws.append(["ID", "Modelo", "Unidad", "Cantidad", "Nota"])
    ws.append(["P-1", "MX-A", "texto", 2, "Conservar, incluso <&>"])
    ws.append(["P-2", "MX-B", "texto", 7, "Otra fila"])
    ws["B3"].font = Font(bold=True, color="FF0044")
    ws["D3"].number_format = "0.00"
    ws.column_dimensions["E"].width = 27
    ws.freeze_panes = "B3"
    ws.merge_cells("A1:E1")
    if date:
        ws["D3"].number_format = "yyyy-mm-dd"
    if merge:
        ws.merge_cells("B3:B4")
    if validation:
        v = DataValidation(type="list", formula1='"MX-A,MX-B"')
        ws.add_data_validation(v)
        v.add("B3")
    other = wb.create_sheet("Notas")
    other["A1"] = "No modificar"
    other["A2"] = "=SUM(Equipos!D3:D4)" if formula else "Otro valor"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def inputs(blob=None, field="model", old="MX-A", new="MX-B", unit="texto"):
    if blob is None:
        blob = fixture()
    contract = {"approved": True, "approved_by": "Profesional prueba", "approval_ref": "EX-01",
                "changes": [{"id": "FX-01", "field": field, "old": old, "new": new, "unit": unit,
                             "required_roles": ["schedule", "boq"]}]}
    files = [("equipos.xlsx", blob), ("boq.csv", f"ID,Value,Unit\nFX-01,{old},{unit}\n".encode())]
    mappings = {
        "equipos.xlsx": {"role": "schedule", "worksheet": "Equipos", "header_row": 2,
                         "id_column": "ID", "aliases": {"FX-01": "P-1"},
                         "fields": {field: {"value_column": "Modelo" if field == "model" else "Cantidad", "fixed_unit": unit}}},
        "boq.csv": {"role": "boq", "delimiter": ",", "id_column": "ID", "aliases": {},
                    "fields": {field: {"value_column": "Value", "unit_column": "Unit"}}},
    }
    return files, contract, mappings


def confirmation(report):
    return {"preview_sha256": report["preview_sha256"],
            "approved_proposal_ids": [p["proposal_id"] for p in report["proposals"]]}


def edit_archive(blob, patches):
    mem = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blob)) as source, zipfile.ZipFile(mem, "w") as dest:
        for i in source.infolist():
            data = source.read(i)
            dest.writestr(i, patches.pop(i.filename, lambda x: x)(data))
        for name, f in patches.items():
            dest.writestr(name, f(b""))
    return mem.getvalue()


def parts(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return {name: z.read(name) for name in z.namelist()}


def extract_result(files, contract, mappings):
    report = preview(files, contract, mappings)
    assert not report["blockers"], report["blockers"]
    result = export(files, contract, mappings, confirmation(report))
    with zipfile.ZipFile(io.BytesIO(result)) as z:
        return report, z.read("copies/equipos.xlsx"), json.loads(z.read("closure-evidence.json"))


def test_mixed_native_xlsx_csv_byte_bound_and_independent_reread():
    original = fixture()
    files, contract, mappings = inputs(original)
    report, output, receipt = extract_result(files, contract, mappings)
    p = next(p for p in report["proposals"] if p["file"] == "equipos.xlsx")
    assert p["worksheet"] == "Equipos"
    assert p["cell_reference"] == "B3" and p["worksheet_row"] == 3
    source_parts, output_parts = parts(original), parts(output)
    assert set(source_parts) == set(output_parts)
    changed = {name for name in source_parts if source_parts[name] != output_parts[name]}
    assert changed == {"xl/worksheets/sheet1.xml"}
    book = Workbook(original, "Equipos", 2)
    a, b = book.spans["B3"]
    before, after = source_parts[book.path], output_parts[book.path]
    assert after == before[:a] + before[a:b].replace(b"MX-A", b"MX-B") + before[b:]
    wb = load_workbook(io.BytesIO(output))
    assert wb["Equipos"]["B3"].value == "MX-B"
    assert wb["Equipos"]["B3"].font.bold
    assert wb["Equipos"]["D3"].value == 2 and wb["Equipos"]["D3"].number_format == "0.00"
    assert wb["Equipos"]["E3"].value == "Conservar, incluso <&>"
    assert wb["Equipos"].freeze_panes == "B3"
    assert wb["Notas"]["A1"].value == "No modificar"
    assert receipt["outputs"]["equipos.xlsx"]["sha256"] == sha(output)
    assert receipt["verification"]["proposals"] == []


def test_numeric_scalar_keeps_style_and_exact_type():
    files, contract, mappings = inputs(field="quantity", old="2", new="3.5", unit="u")
    _, output, _ = extract_result(files, contract, mappings)
    wb = load_workbook(io.BytesIO(output))
    assert wb["Equipos"]["D3"].value == 3.5
    assert wb["Equipos"]["D3"].number_format == "0.00"


@pytest.mark.parametrize("case,reason", [
    ("formula", "xlsx_formula_workbook_read_only"),
    ("merge", "xlsx_ambiguous_target_cell"),
    ("date", "xlsx_ambiguous_target_cell"),
    ("validation", "xlsx_formula_workbook_read_only"),
])
def test_protected_native_conditions(case, reason):
    data = fixture(**{case: True})
    kwargs = {"field": "quantity", "old": "2", "new": "3", "unit": "u"} if case == "date" else {}
    files, contract, mappings = inputs(data, **kwargs)
    report = preview(files, contract, mappings)
    assert reason in {b["reason"] for b in report["blockers"]}, report
    if case == "formula":
        instruction = next(c for c in report["coverage"] if c["file"] == "equipos.xlsx")
        assert instruction["status"] == "xlsx_read_only_instruction"
        assert instruction["cell_reference"] == "B3" and instruction["observed"] == "MX-A"
    with pytest.raises(ValueError, match="bloqueada"):
        export(files, contract, mappings, confirmation(report))


def test_shared_string_pool_untouched_or_read_only():
    source = fixture()
    shared = (b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="1" uniqueCount="2">'
              b'<si><t>MX-A</t></si><si><t>MX-B</t></si></sst>')
    def sheet_xml(x):
        return re.sub(rb'(<c r="B3"[^>]*?)t="inlineStr"><is><t>MX-A</t></is></c>',
                      rb'\1t="s"><v>0</v></c>', x)
    def add_rel(x):
        return x.replace(b"</Relationships>", b'<Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="/xl/sharedStrings.xml" Id="shared1"/></Relationships>')
    def add_type(x):
        return x.replace(b"</Types>", b'<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')
    source = edit_archive(source, {"xl/worksheets/sheet1.xml": sheet_xml, "xl/_rels/workbook.xml.rels": add_rel,
                                   "[Content_Types].xml": add_type, "xl/sharedStrings.xml": lambda _: shared})
    assert load_workbook(io.BytesIO(source))["Equipos"]["B3"].value == "MX-A"
    files, contract, mappings = inputs(source)
    _, output, _ = extract_result(files, contract, mappings)
    assert parts(output)["xl/sharedStrings.xml"] == shared
    assert load_workbook(io.BytesIO(output))["Equipos"]["B3"].value == "MX-B"
    files, contract, mappings = inputs(source, new="MX-C")
    report = preview(files, contract, mappings)
    assert any(b.get("cell_reason") == "shared_replacement_not_unique_in_pool" for b in report["blockers"])


@pytest.mark.parametrize("path", ["xl/vbaProject.bin", "xl/externalLinks/externalLink1.xml", "../evil.xml"])
def test_active_or_unsafe_package_rejected(path):
    source = edit_archive(fixture(), {path: lambda _: b'<bad/>'})
    files, contract, mappings = inputs(source)
    assert "invalid_xlsx_or_schema" in {b["reason"] for b in preview(files, contract, mappings)["blockers"]}


def test_mapping_sheet_and_header_explicit():
    files, contract, mappings = inputs()
    mappings["equipos.xlsx"]["worksheet"] = "Otra"
    assert "invalid_xlsx_or_schema" in {b["reason"] for b in preview(files, contract, mappings)["blockers"]}
    mappings["equipos.xlsx"]["worksheet"] = "Equipos"
    mappings["equipos.xlsx"]["header_row"] = 1
    assert "invalid_xlsx_or_schema" in {b["reason"] for b in preview(files, contract, mappings)["blockers"]}


def test_formula_and_escape_injection_and_unsafe_numeric_replacement():
    files, contract, mappings = inputs(field="quantity", old="2", new="1234567891234567", unit="u")
    assert any(b.get("cell_reason") == "unsupported_numeric_replacement" for b in preview(files, contract, mappings)["blockers"])
    files, contract, mappings = inputs(new="_x000D_")
    assert any(b.get("cell_reason") == "unsupported_excel_escape" for b in preview(files, contract, mappings)["blockers"])
    files, contract, mappings = inputs(new="=SUM(A1)")
    with pytest.raises(ValueError):
        preview(files, contract, mappings)


def test_real_multipart_xlsx_preview_and_export():
    from fastapi.testclient import TestClient
    from main import app
    files, contract, mappings = inputs()
    request_files = [("files", (name, data, "application/octet-stream")) for name, data in files]
    form = {"contract": json.dumps(contract), "mappings": json.dumps(mappings)}
    client = TestClient(app)
    response = client.post("/api/v1/release-closure/preview", files=request_files, data=form)
    assert response.status_code == 200, response.text
    conf = confirmation(response.json())
    response = client.post("/api/v1/release-closure/export", files=request_files,
                           data={**form, "confirmation": json.dumps(conf)})
    assert response.status_code == 200, response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert load_workbook(io.BytesIO(z.read("copies/equipos.xlsx")))["Equipos"]["B3"].value == "MX-B"


@pytest.mark.parametrize("case", ["chart_cache", "defined_name", "conditional_format", "hidden_row", "hidden_col"])
def test_unresolved_hidden_and_cached_dependencies_block_native_write(case):
    from openpyxl.chart import BarChart, Reference
    from openpyxl.chart.data_source import NumData, NumVal
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.formatting.rule import FormulaRule
    wb = load_workbook(io.BytesIO(fixture()))
    ws = wb["Equipos"]
    kwargs = {}
    if case == "chart_cache":
        chart = BarChart()
        chart.add_data(Reference(ws, min_col=4, min_row=3, max_row=4))
        chart.series[0].val.numRef.numCache = NumData(ptCount=2, pt=[NumVal(idx=0,v=2), NumVal(idx=1,v=7)])
        ws.add_chart(chart, "G2")
        kwargs = {"field":"quantity","old":"2","new":"3","unit":"u"}
    elif case == "defined_name":
        wb.defined_names.add(DefinedName("SelectedEquipment",attr_text="Equipos!$B$3"))
    elif case == "conditional_format":
        ws.conditional_formatting.add("B3",FormulaRule(formula=['B3="MX-A"']))
    elif case == "hidden_row":
        ws.row_dimensions[3].hidden = True
    elif case == "hidden_col":
        ws.column_dimensions["B"].hidden = True
    out = io.BytesIO(); wb.save(out)
    if case == "chart_cache":
        chart_xml = parts(out.getvalue())["xl/charts/chart1.xml"]
        assert b"<numCache>" in chart_xml and b"<v>2</v>" in chart_xml
    files, contract, mappings = inputs(out.getvalue(), **kwargs)
    r = preview(files, contract, mappings)
    assert r["blockers"], case
    if case in ("chart_cache","defined_name","conditional_format"):
        assert "xlsx_formula_workbook_read_only" in {b["reason"] for b in r["blockers"]}
    with pytest.raises(ValueError,match="bloqueada"):
        export(files, contract, mappings, confirmation(r))


@pytest.mark.parametrize("case", ["duplicate_sheet_id","wrong_root_target","malformed_xml","external_RELS",
                                  "duplicate_content_type","utf16_entity","orphan_internal_relationship"])
def test_package_structure_and_inactive_xml_fail_closed(case):
    source = fixture()
    if case == "duplicate_sheet_id":
        patches = {"xl/workbook.xml":lambda x:x.replace(b'sheetId="2"',b'sheetId="1"')}
    elif case == "wrong_root_target":
        patches = {"_rels/.rels":lambda x:x.replace(b'Target="xl/workbook.xml"',b'Target="docProps/core.xml"').replace(b'Target="/xl/workbook.xml"',b'Target="docProps/core.xml"')}
    elif case == "malformed_xml":
        patches = {"xl/theme/theme1.xml":lambda x:b"<broken>"}
    elif case == "utf16_entity":
        patches = {"xl/theme/theme1.xml":lambda x:'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "injected">]><a>&x;</a>'.encode("utf-16-le")}
    elif case == "external_RELS":
        patches = {"xl/_rels/evil.RELS":lambda _:b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="x" Target="https://example.invalid/" TargetMode="External"/></Relationships>'}
    elif case == "orphan_internal_relationship":
        patches = {"xl/_rels/evil.xml.rels":lambda _:b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>'}
    else:
        patches = {"[Content_Types].xml":lambda x:x.replace(b"</Types>",b'<Override PartName="/xl/workbook.xml" ContentType="application/xml"/></Types>')}
    mutated = edit_archive(source, patches)
    assert mutated != source
    files, contract, mappings = inputs(mutated)
    assert "invalid_xlsx_or_schema" in {b["reason"] for b in preview(files,contract,mappings)["blockers"]}


def test_old_numeric_precision_and_direct_duplicate_cell_fail_closed():
    source = edit_archive(fixture(), {"xl/worksheets/sheet1.xml":lambda x:re.sub(rb'(<c r="D3"[^>]*><v>)2(</v></c>)',rb'\g<1>12345678901234567\2',x)})
    files, contract, mappings = inputs(source,field="quantity",old="12345678901234567",new="3",unit="u")
    r = preview(files,contract,mappings)
    assert any(b.get("cell_reason")=="unsupported_numeric_style_or_value" for b in r["blockers"])
    book=Workbook(fixture(),"Equipos",2)
    with pytest.raises(ValueError,match="repetida"):
        book.patch([(1,1,"MX-B"),(1,1,"MX-C")])


def test_zip_central_directory_checked_before_zipinfo_allocation(monkeypatch):
    from app.core.release_xlsx import read_package
    import struct
    blob=bytearray(fixture())
    end=blob.rfind(b"PK\x05\x06")
    struct.pack_into("<HH",blob,end+8,257,257)
    monkeypatch.setattr(zipfile,"ZipFile",lambda *_a,**_kw:pytest.fail("Unbounded ZipInfo allocation"))
    with pytest.raises(ValueError,match="Directorio"):
        read_package(bytes(blob))


def test_duplicate_coordinates_on_unselected_sheet_block():
    source=edit_archive(fixture(),{"xl/worksheets/sheet2.xml":lambda x:x.replace(b'<c r="A2"',b'<c r="A1"')})
    files,contract,mappings=inputs(source)
    assert "invalid_xlsx_or_schema" in {b["reason"] for b in preview(files,contract,mappings)["blockers"]}


def test_nonnumeric_inherited_style_blocks_numeric_patch():
    from app.core.release_xlsx import q
    from xml.etree import ElementTree as ET
    def change_style(x):
        root=ET.fromstring(x)
        root.find(q("cellStyleXfs"))[0].set("numFmtId","14")
        return ET.tostring(root,encoding="utf-8")
    source=edit_archive(fixture(),{"xl/styles.xml":change_style})
    files,contract,mappings=inputs(source,field="quantity",old="2",new="3",unit="u")
    assert any(b.get("cell_reason")=="unsupported_numeric_style_or_value" for b in preview(files,contract,mappings)["blockers"])

@pytest.mark.parametrize("case",["target_row_zero","target_column_zero","id_column_zero","default_zero_height","default_zero_width","invalid_hidden","overlapping_columns"])
def test_zero_or_ambiguous_layout_blocks_ordinary_native_closure(case):
    def mutate(b):
        if case=="target_row_zero":
            return b.replace(b'<row r="3">',b'<row r="3" ht="0" customHeight="1">')
        if case in ("target_column_zero","id_column_zero"):
            col=b"2" if case=="target_column_zero" else b"1"
            return b.replace(b"<cols>",b'<cols><col min="'+col+b'" max="'+col+b'" width="0" customWidth="1"/>')
        if case=="default_zero_height":return b.replace(b"<sheetFormatPr ",b'<sheetFormatPr zeroHeight="1" ')
        if case=="default_zero_width":return b.replace(b"<sheetFormatPr ",b'<sheetFormatPr defaultColWidth="0" ')
        if case=="invalid_hidden":return b.replace(b'<row r="3">',b'<row r="3" hidden="maybe">')
        return b.replace(b"<cols>",b'<cols><col min="4" max="5" width="0" customWidth="1"/>')
    original=fixture();changed=edit_archive(original,{"xl/worksheets/sheet1.xml":mutate})
    assert parts(changed)["xl/worksheets/sheet1.xml"]!=parts(original)["xl/worksheets/sheet1.xml"]
    if case=="target_row_zero":assert load_workbook(io.BytesIO(changed))["Equipos"].row_dimensions[3].height==0
    if case=="target_column_zero":assert load_workbook(io.BytesIO(changed))["Equipos"].column_dimensions["B"].width==0
    if case=="id_column_zero":assert load_workbook(io.BytesIO(changed))["Equipos"].column_dimensions["A"].width==0
    files,contract,mappings=inputs(changed);p=preview(files,contract,mappings)
    assert p["blockers"],case
    with pytest.raises(ValueError,match="bloqueada"):export(files,contract,mappings,confirmation(p))


def test_zero_dimension_outside_declared_id_value_unit_preserved():
    def mutate(b):
        return b.replace(b'<row r="1">',b'<row r="1" ht="0" customHeight="1">').replace(b'</cols>',b'<col min="6" max="6" width="0" customWidth="1"/></cols>')
    original=fixture();changed=edit_archive(original,{"xl/worksheets/sheet1.xml":mutate})
    ws=load_workbook(io.BytesIO(changed))["Equipos"]
    assert ws.column_dimensions["F"].width==0 and ws.row_dimensions[1].height==0
    files,contract,mappings=inputs(changed);_,result,_=extract_result(files,contract,mappings)
    out=load_workbook(io.BytesIO(result))["Equipos"]
    assert out["B3"].value=="MX-B" and out.column_dimensions["F"].width==0 and out.row_dimensions[1].height==0
