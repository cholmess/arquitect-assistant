"""Executable synthetic retail MEP pilot: Office closure + external sheets + ledger.

This illustrates document consistency and human review, not engineering design,
plan semantics, real customer data, professional approval, or measured ROI.
"""
import argparse
import csv
import io
import json
from pathlib import Path
import sys
import time
import zipfile

import ezdxf
import fitz
from docx import Document
from docx.shared import RGBColor
from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core import issue_gate, release_closure, release_ledger

DEMO = ROOT / "frontend" / "public" / "examples" / "retail-mep-pilot"
CID = "FX-LAV-01"
OLD = "GR-100"
NEW = "GR-200"
SHEETS = [("SAN-101", "C", "PLANTA"), ("SAN-601", "B", "DETALLE")]
PDF_NAME = "local-017-planos.pdf"
DXF_NAME = "local-017-planos.dxf"
CONFIG = {
    "pdf_code_box": [.68, .79, .99, .9], "pdf_revision_box": [.68, .90, .99, .99],
    "pdf_code_prefix": "SHEET", "pdf_revision_prefix": "REV",
    "dxf_block": "TITLE", "dxf_code_tag": "SHEET", "dxf_revision_tag": "REV",
}


def fresh_dir(path):
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise ValueError(f"No se sobrescribe una carpeta con contenido: {path}")
    path.mkdir(parents=True, exist_ok=True)


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def csv_bytes(headers, rows, delimiter=","):
    s = io.StringIO(newline="")
    writer = csv.writer(s, delimiter=delimiter, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return s.getvalue().encode("utf-8")


def pdf_bytes(stale_title=False, ambiguous_title=False):
    """Metadata geometry is a deliberately simple synthetic placeholder."""
    pdf = fitz.open()
    for i, (code, revision, layout) in enumerate(SHEETS):
        page = pdf.new_page(width=400, height=300)
        page.insert_text((20, 27), "DEMO SINTETICA - LOCAL 017 - " + layout, fontsize=11)
        page.insert_text((20, 42), "NO CONSTRUIR / NO ES DISENO DE INGENIERIA", fontsize=8)
        # An abstract stand-in for a drawing. The first page deliberately
        # retains an outdated callout even though its title revision is current.
        page.draw_rect(fitz.Rect(35, 65, 245, 205), color=(.3, .3, .3), width=.8)
        page.draw_line(fitz.Point(105, 65), fitz.Point(105, 205), width=.8)
        page.draw_circle(fitz.Point(160, 116), radius=12, width=.8)
        page.insert_text((38, 174), CID + " " + (OLD if i == 0 else NEW), fontsize=11)
        page.insert_text((15, 228), "Ilustracion abstracta, sin escala ni geometria tecnica", fontsize=8)
        page.insert_text((280, 260), "SHEET " + code, fontsize=10)
        page.insert_text((280, 282), "REV " + ("B" if stale_title and i == 0 else revision), fontsize=10)
        if ambiguous_title and i == 0:
            page.insert_text((280, 246), "SHEET OTRO", fontsize=8)
    data = pdf.tobytes(garbage=4, deflate=True)
    pdf.close()
    return data


def dxf_bytes(duplicate_title=False):
    doc = ezdxf.new("R2018")
    block = doc.blocks.new("TITLE")
    block.add_attdef("SHEET", (0, 0), height=3)
    block.add_attdef("REV", (0, 5), height=3)
    for i, (code, revision, label) in enumerate(SHEETS):
        layout = doc.layouts.new(label)
        layout.add_blockref("TITLE", (260, 15)).add_auto_attribs({"SHEET": code, "REV": revision})
        if duplicate_title and i == 0:
            layout.add_blockref("TITLE", (240, 50)).add_auto_attribs({"SHEET": code, "REV": revision})
        layout.add_lwpolyline([(30, 75), (220, 75), (220, 200), (30, 200)], close=True)
        layout.add_circle((150, 130), radius=12)
        layout.add_text("DEMO SINTETICA - NO CONSTRUIR", dxfattribs={"height": 4, "insert": (20, 230)})
        layout.add_text(CID + " " + (OLD if i == 0 else NEW), dxfattribs={"height": 4, "insert": (40, 90)})
    text = io.StringIO()
    doc.write(text)
    return text.getvalue().encode(doc.output_encoding)


def register_bytes(pdf, dxf):
    """Declared current revisions with actual inventory hashes."""
    return csv_bytes(
        ["sheet_id", "discipline", "sheet_revision", "pdf_sha256", "dxf_sha256"],
        [[code, "agua_potable", revision, release_closure.sha(pdf), release_closure.sha(dxf)]
         for code, revision, _ in SHEETS],
    )


def generate_inputs(path):
    fresh_dir(path)
    # Separate authoring formats, local IDs, file orders and unrelated content.
    # The identifier aliases are explicit declarations, not model inference.
    book = Workbook()
    ws = book.active
    ws.title = "Equipos"
    ws.append(["LOCAL 017 - CUADRO SINTETICO"])
    ws.append(["Codigo", "Modelo", "Unidad", "Cantidad", "Nota"])
    ws.append(["SAN-LAV-02", OLD, "texto", 1, "Fuera de alcance"])
    ws.append(["SAN-LAV-01", OLD, "texto", 2, "Conservar cantidad y nota"])
    ws.freeze_panes = "B3"
    book.save(path / "local017-equipos.xlsx")

    doc = Document()
    doc.add_heading("EETT SANITARIAS · LOCAL 017 · DEMO SINTÉTICA", 1)
    doc.add_paragraph("Texto libre no automatizado: " + OLD + ". No sustituye especificación profesional.")
    table = doc.add_table(rows=3, cols=4)
    table.style = "Table Grid"
    for r, row in enumerate([["ID EETT", "Modelo", "Unidad", "Nota"],
                             ["ET-LAV-01", OLD, "texto", "Conservar nota y formato"],
                             ["ET-LAV-02", OLD, "texto", "Fuera de alcance"]]):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    target = table.cell(1, 1).paragraphs[0].runs[0]
    target.bold = True
    target.font.color.rgb = RGBColor.from_string("224488")
    doc.save(path / "local017-eett.docx")

    (path / "local017-boq.csv").write_bytes(csv_bytes(
        ["Item", "ID equipo", "Modelo", "Unidad modelo", "Cantidad", "Nota"],
        [["6.1.2", "BOQ-LAV-02", OLD, "texto", 1, "Sin cambio"],
         ["6.1.1", "BOQ-LAV-01", OLD, "texto", 2, "Precio y cantidad no se recalculan"]],
        delimiter=";",
    ))
    config = {
        "contract": {"approved": True, "approved_by": "Profesional responsable DEMO", "approval_ref": "DEMO-LOCAL017-CO04",
                     "changes": [{"id": CID, "field": "modelo", "old": OLD, "new": NEW, "unit": "texto",
                                  "required_roles": ["schedule", "boq", "spec_register"]}]},
        "mappings": {
            "local017-equipos.xlsx": {"role": "schedule", "worksheet": "Equipos", "header_row": 2,
                                     "id_column": "Codigo", "aliases": {CID: "SAN-LAV-01"},
                                     "fields": {"modelo": {"value_column": "Modelo", "unit_column": "Unidad"}}},
            "local017-boq.csv": {"role": "boq", "delimiter": ";", "id_column": "ID equipo",
                                 "aliases": {CID: "BOQ-LAV-01"},
                                 "fields": {"modelo": {"value_column": "Modelo", "unit_column": "Unidad modelo"}}},
            "local017-eett.docx": {"role": "spec_register", "table_index": 1, "header_row": 1,
                                   "id_column": "ID EETT", "aliases": {CID: "ET-LAV-01"},
                                   "fields": {"modelo": {"value_column": "Modelo", "unit_column": "Unidad"}}}
        }
    }
    (path / "closure-config.json").write_bytes(json_bytes(config))
    pdf, dxf = pdf_bytes(), dxf_bytes()
    (path / PDF_NAME).write_bytes(pdf)
    (path / DXF_NAME).write_bytes(dxf)
    (path / "sheet-register.csv").write_bytes(register_bytes(pdf, dxf))
    (path / "sheet-bindings.csv").write_bytes(csv_bytes(
        ["sheet_id", "pdf_file", "pdf_page", "dxf_file", "dxf_layout"],
        [[code, PDF_NAME, i, DXF_NAME, layout] for i, (code, _, layout) in enumerate(SHEETS, 1)],
    ))
    (path / "gate-config.json").write_bytes(json_bytes(CONFIG))
    (path / "change-sheet-mapping.csv").write_bytes(csv_bytes(
        ["canonical_id", "field", "sheet_id", "sheet_revision"],
        [[CID, "modelo", code, revision] for code, revision, _ in SHEETS],
    ))
    with zipfile.ZipFile(path / "retail-mep-pilot.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for file in sorted(path.iterdir()):
            if file.name != "retail-mep-pilot.zip":
                z.write(file, arcname=file.name)



def confirm(report):
    return {"preview_sha256": report["preview_sha256"],
            "approved_proposal_ids": [p["proposal_id"] for p in report["proposals"]]}


def verify_outputs(archive):
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        book = load_workbook(io.BytesIO(z.read("copies/local017-equipos.xlsx")))
        sheet = book["Equipos"]
        assert sheet["B4"].value == NEW and sheet["B3"].value == OLD and sheet["D4"].value == 2
        doc = Document(io.BytesIO(z.read("copies/local017-eett.docx")))
        assert doc.tables[0].cell(1, 1).text == NEW and doc.tables[0].cell(2, 1).text == OLD
        assert doc.tables[0].cell(1, 1).paragraphs[0].runs[0].bold
        assert OLD in doc.paragraphs[1].text
        boq = list(csv.DictReader(io.StringIO(z.read("copies/local017-boq.csv").decode()), delimiter=";"))
        assert boq[0]["Modelo"] == OLD and boq[1]["Modelo"] == NEW and boq[1]["Cantidad"] == "2"
        receipt = json.loads(z.read("closure-evidence.json"))
        assert not receipt["verification"]["blockers"] and not receipt["verification"]["proposals"]
        assert all(r["status"] == "already_current" for r in receipt["verification"]["coverage"])
        return receipt


def run(inputs, out):
    fresh_dir(out)
    config = json.loads((inputs / "closure-config.json").read_bytes())
    contract, mappings = config["contract"], config["mappings"]
    files = [(name, (inputs / name).read_bytes()) for name in mappings]
    gate_config = json.loads((inputs / "gate-config.json").read_bytes())
    register = (inputs / "sheet-register.csv").read_bytes()
    bindings = (inputs / "sheet-bindings.csv").read_bytes()
    links = (inputs / "change-sheet-mapping.csv").read_bytes()
    sheets = [(PDF_NAME, (inputs / PDF_NAME).read_bytes()), (DXF_NAME, (inputs / DXF_NAME).read_bytes())]
    ms = {}

    start = time.perf_counter()
    review = release_closure.preview(files, contract, mappings)
    assert not review["blockers"] and len(review["proposals"]) == 3, review
    blob = release_closure.export(files, contract, mappings, confirm(review))
    ms["closure_preview_export"] = round((time.perf_counter() - start) * 1000, 1)
    receipt = verify_outputs(blob)

    start = time.perf_counter()
    gate = issue_gate.verify(register, bindings, sheets, gate_config)
    ms["metadata_gate"] = round((time.perf_counter() - start) * 1000, 1)
    assert gate["status"] == "document_metadata_verified" and gate["counts"]["metadata_verified"] == 2, gate

    start = time.perf_counter()
    result = release_ledger.build(blob, json_bytes(gate), register, links)
    ms["ledger_build"] = round((time.perf_counter() - start) * 1000, 1)
    manifest = result["manifest"]
    assert manifest["status"] == "human_drawing_review_required" and not manifest["professional_approval"]
    assert manifest["counts"] == {"changes": 1, "role_checks": 3, "sheet_links": 2,
                                   "metadata_matched_links": 2, "drawing_content_reviewed": 0, "blockers": 0}
    assert all(x["drawing_content_status"] == "not_reviewed" for x in manifest["cases"][0]["sheet_links"])
    checklist = list(csv.DictReader(io.StringIO(result["checklist_csv"])))
    assert len(checklist) == 2 and all(not row["human_decision"] and not row["human_evidence_ref"] for row in checklist)
    # Explicitly demonstrate a false inference we do NOT make: this generation
    # contains a planted outdated callout, outside the documentary metadata boxes.
    with fitz.open(stream=sheets[0][1], filetype="pdf") as p:
        assert CID + " " + OLD in p[0].get_text()
        assert CID + " " + NEW in p[1].get_text()
    # The preceding assertion is fixture knowledge, never a product check.

    # Negative cases: independently introduced document inconsistency, stale
    # link, and a fresh inventory with stale/ambiguous title metadata.
    altered = [(name, data.replace(b"BOQ-LAV-01;GR-100;", b"BOQ-LAV-01;GR-999;") if name.endswith(".csv") else data)
               for name, data in files]
    conflict = release_closure.preview(altered, contract, mappings)
    assert "conflicting_value" in {b["reason"] for b in conflict["blockers"]}, conflict
    try:
        release_closure.export(altered, contract, mappings, confirm(conflict))
    except ValueError:
        pass
    else:
        raise AssertionError("El BOQ conflictivo no puede emitir copias verificadas.")

    stale_links = links.replace(b"SAN-101,C", b"SAN-101,B")
    stale = release_ledger.build(blob, json_bytes(gate), register, stale_links)["manifest"]
    assert stale["status"] == "blocked"
    assert "stale_or_conflicting_sheet_revision" in {b["reason"] for b in stale["blockers"]}

    duplicate = links + (CID + ",modelo,SAN-101,B\n").encode()
    try:
        release_ledger.build(blob, json_bytes(gate), register, duplicate)
    except ValueError as exc:
        duplicate_error = str(exc)
        assert "duplicado" in duplicate_error
    else:
        raise AssertionError("No se debe admitir un vínculo duplicado/conflictivo.")

    bad_pdf = pdf_bytes(stale_title=True)
    bad_dxf = dxf_bytes(duplicate_title=True)
    # Fresh inventory hashes reflect the negative case files, but the expected
    # revisions remain unchanged. This tests metadata, not only a hash mismatch.
    bad_register = register_bytes(bad_pdf, bad_dxf)
    bad_gate = issue_gate.verify(bad_register, bindings, [(PDF_NAME, bad_pdf), (DXF_NAME, bad_dxf)], gate_config)
    assert bad_gate["status"] == "document_metadata_review_required"
    issues = {i["reason"] for s in bad_gate["sheets"] for i in s["issues"]}
    assert {"revision_mismatch", "ambiguous_titleblock"} <= issues, bad_gate
    blocked = release_ledger.build(blob, json_bytes(bad_gate), bad_register, links)["manifest"]
    assert blocked["status"] == "blocked" and "gate_package_review_required" in {b["reason"] for b in blocked["blockers"]}

    (out / "closure-preview.json").write_bytes(json_bytes(review))
    (out / "closure-verified.zip").write_bytes(blob)
    (out / "metadata-gate.json").write_bytes(json_bytes(gate))
    (out / "release-ledger.json").write_bytes(json_bytes(manifest))
    (out / "human-drawing-checklist.csv").write_text(result["checklist_csv"], encoding="utf-8")
    (out / "negative-conflicting-boq.json").write_bytes(json_bytes(conflict))
    (out / "negative-stale-link.json").write_bytes(json_bytes(stale))
    (out / "negative-metadata-gate.json").write_bytes(json_bytes(bad_gate))
    (out / "negative-metadata-ledger.json").write_bytes(json_bytes(blocked))

    summary = {
        "synthetic": True, "release_status": manifest["status"], "professional_approval": False,
        "artifact_formats": ["docx", "xlsx", "csv", "pdf", "dxf"],
        "source_bytes": sum(len(b) for _, b in files + sheets), "verified_tabular_cells": len(receipt["verification"]["coverage"]),
        "ledger_counts": manifest["counts"], "timings_ms": ms,
        "negative_cases": {
            "conflicting_boq": "blocked_no_export",
            "stale_sheet_mapping": "blocked",
            "duplicate_sheet_mapping": duplicate_error,
            "stale_pdf_and_ambiguous_dxf_titleblock": sorted(issues),
            "bad_gate_ledger": "blocked",
        },
        "planted_drawing_content_old_callout": "FX-LAV-01 GR-100 in SAN-101 page 1 / PLANTA. Gate checks metadata only; manual review still required.",
        "limitations": "No proof of design correctness, geometry equivalence, engineering approval, production quality, human labor saved or willingness to pay.",
    }
    (out / "benchmark.json").write_bytes(json_bytes(summary))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=DEMO, help="Synthetic fixture directory")
    parser.add_argument("--generate-inputs", action="store_true", help="Generate into a non-existent/empty inputs directory")
    parser.add_argument("--output", type=Path, required=True, help="Non-existent/empty output directory")
    args = parser.parse_args()
    if args.generate_inputs:
        generate_inputs(args.inputs)
    run(args.inputs, args.output)


if __name__ == "__main__":
    main()
