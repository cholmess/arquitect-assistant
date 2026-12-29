"""Generate synthetic Office and native DXF files and validate both closure modes."""
import argparse
import copy
import ezdxf
import io
import json
from pathlib import Path
import sys
import zipfile

from docx import Document
from docx.shared import RGBColor
from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.release_closure import preview, export


def generate(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Equipos"
    sheet.append(["ID", "Modelo", "Unidad", "Nota"])
    sheet.append(["FX-01", "MX-A", "texto", "Conservar esta nota"])
    sheet.append(["FX-02", "MX-A", "texto", "Sin cambio"])
    sheet.freeze_panes = "B2"
    workbook.save(out / "demo-equipos.xlsx")

    doc = Document()
    doc.add_heading("Especificaciones técnicas · DEMO SINTÉTICA", 1)
    doc.add_paragraph("Este texto libre con MX-A no forma parte del registro de cambios.")
    table = doc.add_table(rows=3, cols=4)
    table.style = "Table Grid"
    for c, value in enumerate(["ID", "Modelo", "Unidad", "Nota"]):
        table.cell(0, c).text = value
    for r, values in enumerate([["P-01", "MX-A", "texto", "Conservar nota"], ["P-02", "MX-A", "texto", "Sin cambio"]], 1):
        for c, value in enumerate(values):
            table.cell(r, c).text = value
    run = table.cell(1, 1).paragraphs[0].runs[0]
    run.bold = True
    run.font.color.rgb = RGBColor.from_string("224488")
    doc.save(out / "demo-eett.docx")

    (out / "demo-presupuesto.csv").write_bytes(b"ID;Modelo;Unidad;Cantidad\nFX-01;MX-A;texto;2\nFX-02;MX-A;texto;1\n")
    config = {"contract": {"approved": True, "approved_by": "Profesional DEMO SINTÉTICA", "approval_ref": "DEMO-CO-42",
                           "changes": [{"id": "FX-01", "field": "modelo", "old": "MX-A", "new": "MX-B",
                                        "unit": "texto", "required_roles": ["schedule", "boq", "spec_register"]}]},
              "mappings": {
                  "demo-equipos.xlsx": {"role": "schedule", "worksheet": "Equipos", "header_row": 1, "id_column": "ID",
                                        "aliases": {}, "fields": {"modelo": {"value_column": "Modelo", "unit_column": "Unidad"}}},
                  "demo-presupuesto.csv": {"role": "boq", "delimiter": ";", "id_column": "ID",
                                            "aliases": {}, "fields": {"modelo": {"value_column": "Modelo", "unit_column": "Unidad"}}},
                  "demo-eett.docx": {"role": "spec_register", "table_index": 1, "header_row": 1, "id_column": "ID",
                                    "aliases": {"FX-01": "P-01"}, "fields": {"modelo": {"value_column": "Modelo", "unit_column": "Unidad"}}}
              }}
    (out / "configuration.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files = [(name, (out / name).read_bytes()) for name in config["mappings"]]
    contract, mappings = config["contract"], config["mappings"]
    report = preview(files, contract, mappings)
    assert not report["blockers"], report["blockers"]
    assert len(report["proposals"]) == 3
    confirmation = {"preview_sha256": report["preview_sha256"], "approved_proposal_ids": [p["proposal_id"] for p in report["proposals"]]}
    closure = export(files, contract, mappings, confirmation)
    with zipfile.ZipFile(io.BytesIO(closure)) as z:
        assert load_workbook(io.BytesIO(z.read("copies/demo-equipos.xlsx")))["Equipos"]["B2"].value == "MX-B"
        word = Document(io.BytesIO(z.read("copies/demo-eett.docx")))
        assert word.tables[0].cell(1, 1).text == "MX-B"
        assert word.tables[0].cell(1, 1).paragraphs[0].runs[0].bold
        assert word.tables[0].cell(2, 1).text == "MX-A"
        assert "MX-A" in word.paragraphs[1].text
        assert b"FX-01;MX-B;texto;2" in z.read("copies/demo-presupuesto.csv")
    cad=ezdxf.new("R2018");cad.units=4
    block=cad.blocks.new("DEMO_EQUIPMENT")
    block.add_lwpolyline([(0,0),(60,0),(60,40),(0,40)],close=True)
    for tag,xy in [("ID",(5,30)),("MODEL",(5,18)),("UNIT",(5,6))]:
        block.add_attdef(tag,insert=xy,height=4)
    for identifier,x in [("FX-01",10),("FX-02",100)]:
        cad.modelspace().add_blockref(block.name,(x,10)).add_auto_attribs({"ID":identifier,"MODEL":"MX-A","UNIT":"texto"})
    native_path=out/"demo-equipos.dxf";cad.saveas(native_path)
    mixed_contract,mixed_mappings=copy.deepcopy(contract),copy.deepcopy(mappings)
    mixed_contract["changes"][0]["required_roles"].append("native_dxf")
    mixed_mappings[native_path.name]={"role":"native_dxf","layout":"Model","block":block.name,"id_tag":"ID","aliases":{},
                                      "fields":{"modelo":{"attribute_tag":"MODEL","unit_tag":"UNIT"}}}
    mixed_files=files+[(native_path.name,native_path.read_bytes())]
    report_mixed=preview(mixed_files,mixed_contract,mixed_mappings)
    assert not report_mixed["blockers"] and len(report_mixed["proposals"])==4
    result=export(mixed_files,mixed_contract,mixed_mappings,{"preview_sha256":report_mixed["preview_sha256"],
                  "approved_proposal_ids":[p["proposal_id"] for p in report_mixed["proposals"]]})
    from app.core.release_ledger import closure_contents
    receipt,verified=closure_contents(result)
    assert receipt["status"]=="verified_declared_mixed_closure" and not verified["blockers"] and not verified["proposals"]
    print(json.dumps({"synthetic": True, "artifacts": len(files), "changes": len(report["proposals"]),
                      "blockers": len(report["blockers"]), "verified": True,
                      "mixed_native_dxf":{"artifacts":len(mixed_files),"changes":len(report_mixed["proposals"]),"exact_source_copy_proof":True}}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "frontend" / "public" / "examples" / "release-office-demo")
    generate(parser.parse_args().out)
