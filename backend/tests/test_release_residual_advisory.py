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
    assert [(x["record"], x["column"], x["same_record"], x["match_type"]) for x in scan["examples"]] == [
        (2, "Notas", True, "bounded_text"), (2, "Otro", True, "whole_cell"),
        (4, "Notas", False, "bounded_text")]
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
    assert not any(x["record"] == 2 and x["column"] in ("Potencia", "Otro") for x in scan["examples"])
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
    assert scan["status"] == "partial" and scan["eligible_csv_targets"] == 0
    assert scan["unresolved_csv_targets"] == 1
    assert json.loads(report["review_json"])["blockers"]


def test_mixed_scope_explicitly_excludes_native_office_and_no_csv_is_not_applicable():
    from test_release_docx import inputs
    files, contract, mappings = inputs()
    result = advisory.preview_with_advisory(files, contract, mappings)
    scan = result["residual_literal_scan"]
    assert scan["eligible_csv_targets"] == 1
    assert scan["other_or_missing_format_targets"] == 2
    assert scan["matching_cell_change_pairs_observed"] == 0
    # MX-A really exists outside mapped cells in both Excel and Word fixtures;
    # absence of a CSV mention must not be generalized to those artifacts.
    files = [pair for pair in files if pair[0] != "boq.csv"]
    mappings.pop("boq.csv")
    contract["changes"][0]["required_roles"].remove("boq")
    scan = advisory.preview_with_advisory(files, contract, mappings)["residual_literal_scan"]
    assert scan["status"] == "not_applicable"
    assert scan["cell_change_pairs_checked"] == 0
    assert scan["other_or_missing_format_targets"] == 2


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
