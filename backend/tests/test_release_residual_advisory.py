import io
import json
import zipfile

import pytest

from app.core import release_residual_advisory as advisory
from app.core.release_closure import digest, export, preview
from test_release_closure import confirm


def fixture(old="10", new="12"):
    contract = {"approved": True, "approved_by": "Equipo", "approval_ref": "OC-1",
                "changes": [{"id": "E-01", "field": "potencia", "old": old, "new": new,
                             "unit": "kW", "required_roles": ["schedule"]}]}
    mapping = {"x.csv": {"role": "schedule", "delimiter": ";", "id_column": "ID", "aliases": {},
                          "fields": {"potencia": {"value_column": "Potencia", "fixed_unit": "kW"}}}}
    data = (f'ID;Potencia;Notas;Otro\r\nE-01;"{old}";"Equipo {old} kW; comentario confidencial";'
            f'{old}\r\nE-02;110;"110 y 10.5 y 10,5 y -10 y A-10 y 10e3";100\r\n'
            f'E-03;12;"Otro registro: {old} kW";0\r\n').encode()
    return [("x.csv", data)], contract, mapping


def test_advisory_no_effect_on_exact_review_export_or_receipt():
    files, contract, mappings = fixture()
    expected = preview(files, contract, mappings)
    bundle = advisory.preview_with_advisory(files, contract, mappings)
    report = json.loads(bundle["review_json"])
    scan = bundle["residual_literal_scan"]
    assert report == expected
    assert scan["preview_sha256"] == expected["preview_sha256"]
    assert scan["status"] == "complete"
    assert scan["matching_cell_change_pairs_observed"] == 3
    assert [(x["location"], x["same_record"], x["match_type"]) for x in scan["examples"]] == [
        ("Registro 2 · Columna Notas (3)", True, "bounded_text"), ("Registro 2 · Columna Otro (4)", True, "whole_cell"),
        ("Registro 4 · Columna Notas (3)", False, "bounded_text")]
    assert "confidencial" not in json.dumps(scan, ensure_ascii=False)
    assert not report["blockers"]
    with zipfile.ZipFile(io.BytesIO(export(files, contract, mappings, confirm(report)))) as z:
        receipt = json.loads(z.read("closure-evidence.json"))
        # The output changes only the explicitly approved first target token.
        assert z.read("copies/x.csv") == files[0][1].replace(b'E-01;"10";', b'E-01;"12";', 1)
        assert "residual_literal_scan" not in receipt["preview"]
        assert "residual_literal_scan" not in receipt["verification"]
        assert receipt["preview"] == expected
        assert digest({k: v for k, v in receipt.items() if k != "receipt_sha256"}) == receipt["receipt_sha256"]


@pytest.mark.parametrize("old,value,match", [
    ("10", "10 kW", True), ("10", "Equipo 10, revisar", True),
    ("10", "110 kW", False), ("10", "1.10 kW", False), ("10", "10.5 kW", False),
    ("10", "10,5 kW", False), ("10", "-10 kW", False), ("10", "10/20", False),
    ("10.5", "10,5 kW", False), ("10.5", "110.5 kW", False),
    ("10,5", "10,50 kW", False), ("10,5", "10,5 kW", True),
    ("10 kW", ".10 kW", False), ("PVC", "PVC-A", False), ("PVC", "XPVC", False),
    ("PVC", "PVC.", True), ("PVC", "pvc", False),
    ("M-1", "M-10", False), ("M-1", "Ver M-1.", True),
    ("PÉ", "APÉ", False),
])
def test_exact_lexical_boundary(old, value, match):
    assert (advisory._pattern(old).search(value) is not None) == match


def test_other_declared_targets_not_false_positives():
    files, contract, mappings = fixture()
    contract["changes"].append({"id": "E-01", "field": "otra_potencia", "old": "10", "new": "15",
                                "unit": "kW", "required_roles": ["schedule"]})
    mappings["x.csv"]["fields"]["otra_potencia"] = {"value_column": "Otro", "fixed_unit": "kW"}
    scan = advisory.preview_with_advisory(files, contract, mappings)["residual_literal_scan"]
    assert not any(x["location"].startswith(("Registro 2 · Columna Potencia", "Registro 2 · Columna Otro")) for x in scan["examples"])
    assert scan["matching_cell_change_pairs_observed"] == 4


def test_bounded_advisory_indicates_partial_and_total_examples_truncated(monkeypatch):
    files, contract, mappings = fixture()
    monkeypatch.setattr(advisory, "MAX_CELL_CHECKS", 4)
    monkeypatch.setattr(advisory, "MAX_EXAMPLES", 1)
    report = advisory.preview_with_advisory(files, contract, mappings)["residual_literal_scan"]
    assert report["status"] == "partial" and report["budget_exhausted"]
    assert report["cell_change_pairs_checked"] == 4
    assert report["matching_cell_change_pairs_observed"] == 2
    assert report["examples_truncated"]
    assert len(report["examples"]) == 1
    assert report["examples"][0]["same_record"] is True


def test_blocked_csv_not_reported_as_clean():
    files, contract, mappings = fixture()
    files[0] = (files[0][0], files[0][1].replace(b'E-01;"10";', b'E-01;"88";'))
    report = advisory.preview_with_advisory(files, contract, mappings)
    scan = report["residual_literal_scan"]
    assert scan["status"] == "partial" and scan["eligible_targets"] == 0
    assert scan["unresolved_targets"] == 1
    assert json.loads(report["review_json"])["blockers"]


def locations(scan, name):
    return {(x["location"], x["same_record"]) for x in scan["examples"] if x["file"] == name}


def test_word_and_excel_mentions_outside_the_declared_cells():
    from test_release_docx import inputs
    files, contract, mappings = inputs()
    word = next(name for name in mappings if name.endswith(".docx"))
    result = advisory.preview_with_advisory(files, contract, mappings)
    scan = result["residual_literal_scan"]
    assert scan["status"] == "complete" and scan["eligible_targets"] == 3
    assert scan["inspected_files"] == sorted(mappings) and not scan["uninspected_files"]
    # Free text, an unrelated table, another row and a second paragraph of the
    # same row. The approved cell itself (Tabla 2, fila 3, columna 2) is absent.
    assert locations(scan, word) == {
        ("Cuerpo · Párrafo 2", False), ("Tabla 1 · Fila 1 · Columna 2", False),
        ("Tabla 2 · Fila 3 · Columna 4", True), ("Tabla 2 · Fila 4 · Columna 2", False)}
    assert "Más notas" not in json.dumps(scan, ensure_ascii=False)
    assert json.loads(result["review_json"]) == preview(files, contract, mappings)


def workbook(fill):
    from openpyxl import Workbook
    book = Workbook()
    book.active.title = "Equipos"
    for row in (["ID", "Potencia", "Nota"], ["E-01", "10", "Equipo de 10 kW"], ["E-02", "7", "110"]):
        book.active.append(row)
    fill(book)
    out = io.BytesIO()
    book.save(out)
    contract = fixture()[1]
    mapping = {"x.xlsx": {"role": "schedule", "worksheet": "Equipos", "header_row": 1, "id_column": "ID", "aliases": {},
                          "fields": {"potencia": {"value_column": "Potencia", "fixed_unit": "kW"}}}}
    return [("x.xlsx", out.getvalue())], contract, mapping


def test_excel_other_sheets_and_read_only_workbook_are_inspected():
    def fill(book):
        book.create_sheet("Resumen")["B7"] = "Carga total: 10 kW"
        book["Resumen"]["B8"] = 10
    scan = advisory.preview_with_advisory(*workbook(fill))["residual_literal_scan"]
    expected = {("Hoja Equipos · Celda C2", True), ("Hoja Resumen · Celda B7", False), ("Hoja Resumen · Celda B8", False)}
    assert scan["status"] == "complete" and locations(scan, "x.xlsx") == expected

    def formula(book):
        fill(book)
        book["Resumen"]["B9"] = "=1+1"
    result = advisory.preview_with_advisory(*workbook(formula))
    assert json.loads(result["review_json"])["status"] == "blocked"
    assert locations(result["residual_literal_scan"], "x.xlsx") == expected


def test_dxf_texts_other_layouts_and_attributes_are_inspected():
    from tests.test_release_dxf import mixed_inputs
    handles = {}

    def mutate(doc, layout, block, insert):
        handles["insert"] = insert.dxf.handle
        handles["text"] = layout.add_text("Red de PVC").dxf.handle
        handles["mtext"] = layout.add_mtext("{\\fArial;Tubo} PVC\\Psegún plano").dxf.handle
        layout.add_text("PVC-U distinto")
    files, contract, mappings = mixed_inputs(mutate)
    scan = advisory.preview_with_advisory(files, contract, mappings)["residual_literal_scan"]
    found = locations(scan, "equipment.dxf")
    assert (f"Layout Model · TEXT {handles['text']}", False) in found
    assert (f"Layout Model · MTEXT {handles['mtext']}", False) in found
    assert not any(handles["insert"] in place for place, _ in found)
    assert any(place.startswith("Layout OTHER · Bloque EQUIP") and place.endswith("Atributo MAT") for place, _ in found)
    assert len(found) == 3


def test_unreadable_file_is_reported_and_never_blocks_the_review(monkeypatch):
    files, contract, mappings = fixture()

    def broken(*_):
        raise RuntimeError("unexpected")
    monkeypatch.setattr(advisory, "_units", broken)
    result = advisory.preview_with_advisory(files, contract, mappings)
    scan = result["residual_literal_scan"]
    assert scan["status"] == "partial" and scan["uninspected_files"] == ["x.csv"]
    assert json.loads(result["review_json"]) == preview(files, contract, mappings)


def test_real_api_opt_in_isolated_and_export_uses_unchanged_confirmation(monkeypatch):
    from fastapi.testclient import TestClient
    from main import app
    files, contract, mappings = fixture()
    expected = preview(files, contract, mappings)
    def forbidden(*args, **kwargs):
        pytest.fail("Advisory/parser unexpectedly executed in web process")
    monkeypatch.setattr(advisory, "preview_with_advisory", forbidden)
    from app.core import release_closure
    monkeypatch.setattr(release_closure, "scan", forbidden)
    client = TestClient(app)
    multipart = [("files", (name, data, "text/csv")) for name, data in files]
    config = {"contract": json.dumps(contract), "mappings": json.dumps(mappings)}
    plain = client.post("/api/v1/release-closure/preview", files=multipart, data=config)
    assert plain.status_code == 200, plain.text
    assert plain.json() == expected
    wrapped = client.post("/api/v1/release-closure/preview", files=multipart,
                          data={**config, "include_advisory": "true"})
    assert wrapped.status_code == 200, wrapped.text
    assert wrapped.headers["cache-control"] == "no-store"
    bundle = wrapped.json()
    assert set(bundle) == {"review_json", "residual_literal_scan"}
    assert json.loads(bundle["review_json"]) == expected
    assert bundle["residual_literal_scan"]["matching_cell_change_pairs_observed"] == 3
    exported = client.post("/api/v1/release-closure/export", files=multipart,
                           data={**config, "confirmation": json.dumps(confirm(expected))})
    assert exported.status_code == 200, exported.text
    with zipfile.ZipFile(io.BytesIO(exported.content)) as z:
        assert json.loads(z.read("closure-evidence.json"))["preview"] == expected
