"""Generate real, synthetic Office files and validate a three-artifact closure."""
import argparse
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
    print(json.dumps({"synthetic": True, "artifacts": len(files), "changes": len(report["proposals"]),
                      "blockers": len(report["blockers"]), "verified": True}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "frontend" / "public" / "examples" / "release-office-demo")
    generate(parser.parse_args().out)
