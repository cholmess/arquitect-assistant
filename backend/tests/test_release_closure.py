import copy
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.core.release_closure import preview, export, parse_csv, sha, digest


def inputs():
    contract = {
        "approved": True, "approved_by": "Ingeniera responsable", "approval_ref": "CO-42",
        "changes": [{"id": "P-01", "field": "material", "old": "PVC", "new": 'HDPE "A"',
                     "unit": "texto", "required_roles": ["schedule", "boq", "spec_register"]}]
    }
    files = [
        ("schedule.csv", b'\xef\xbb\xbfID,Material,Nota\r\nP-01,"PVC","note\r\nline"\r\nP-02,PVC,untouched\r\n'),
        ("boq.csv", b'C\xC3\xB3digo;Desc;Unidad;Cantidad\nB-1;PVC;texto;10\nB-2;;texto;5\n'),
        ("spec.csv", b'Item,Material,Unit\nP-01,"HDPE ""A""",texto\n'),
    ]
    mappings = {
        "schedule.csv": {"role": "schedule", "delimiter": ",", "id_column": "ID", "aliases": {},
                         "fields": {"material": {"value_column": "Material", "fixed_unit": "texto"}}},
        "boq.csv": {"role": "boq", "delimiter": ";", "id_column": "Código", "aliases": {"P-01": "B-1"},
                    "fields": {"material": {"value_column": "Desc", "unit_column": "Unidad"}}},
        "spec.csv": {"role": "spec_register", "delimiter": ",", "id_column": "Item", "aliases": {},
                     "fields": {"material": {"value_column": "Material", "unit_column": "Unit"}}},
    }
    return files, contract, mappings


def confirm(report):
    return {"preview_sha256": report["preview_sha256"],
            "approved_proposal_ids": [p["proposal_id"] for p in report["proposals"]]}


def reasons(report):
    return {b["reason"] for b in report["blockers"]}


def test_exact_changes_and_byte_preservation():
    files, contract, mappings = inputs()
    report = preview(files, contract, mappings)
    assert report["blockers"] == []
    assert len(report["proposals"]) == 2
    assert [c["status"] for c in report["coverage"]].count("already_current") == 1
    result = export(files, contract, mappings, confirm(report))
    with zipfile.ZipFile(io.BytesIO(result)) as z:
        assert z.read("copies/schedule.csv") == files[0][1].replace(b'"PVC"', b'"HDPE ""A"""')
        assert z.read("copies/boq.csv") == files[1][1].replace(b';PVC;', b';"HDPE ""A""";')
        assert z.read("copies/spec.csv") == files[2][1]
        evidence = json.loads(z.read("closure-evidence.json"))
        assert evidence["verification"]["proposals"] == []
        assert all(c["status"] == "already_current" for c in evidence["verification"]["coverage"])
        assert evidence["outputs"]["spec.csv"]["sha256"] == sha(files[2][1])
        assert evidence["preview"]["approval"]["identity_verified"] is False
        receipt_hash = evidence.pop("receipt_sha256")
        assert digest(evidence) == receipt_hash


@pytest.mark.parametrize("filename,operation,reason", [
    ("boq.csv", lambda b: b.replace(b"B-1;", b"B-9;"), "missing_id"),
    ("boq.csv", lambda b: b + b"B-1;PVC;texto;11\n", "duplicate_id"),
    ("boq.csv", lambda b: b.replace(b";PVC;", b";ABS;"), "conflicting_value"),
    ("boq.csv", lambda b: b.replace(b";texto;", b";kg;"), "unit_mismatch"),
    ("boq.csv", lambda b: b + b"P-01;PVC;texto;10\n", "alias_and_original_present"),
    ("boq.csv", lambda b: b.replace(b";Desc;", b";Unidad;"), "invalid_csv_or_schema"),
    ("schedule.csv", lambda b: b + b'P-03,"unclosed', "invalid_csv_or_schema"),
])
def test_fail_closed(filename, operation, reason):
    files, contract, mappings = inputs()
    files = [(n, operation(b) if n == filename else b) for n, b in files]
    report = preview(files, contract, mappings)
    assert report["status"] == "blocked"
    assert reason in reasons(report)
    with pytest.raises(ValueError, match="bloqueada"):
        export(files, contract, mappings, confirm(report))


def test_absent_required_role_and_fields():
    files, contract, mappings = inputs()
    files.pop()
    mappings.pop("spec.csv")
    mappings["schedule.csv"]["fields"]["other"] = mappings["schedule.csv"]["fields"].pop("material")
    report = preview(files, contract, mappings)
    assert {"missing_artifact", "missing_field_mapping"} <= reasons(report)


def test_alias_collisions():
    files, contract, mappings = inputs()
    mappings["boq.csv"]["aliases"]["P-02"] = "B-1"
    assert "alias_collision" in reasons(preview(files, contract, mappings))


def test_tampering_and_partial_approval_block_export():
    files, contract, mappings = inputs()
    conf = confirm(preview(files, contract, mappings))
    for changed_files, changed_contract, changed_mappings, changed_conf in [
        ([(files[0][0], files[0][1] + b"P-09,PVC,X\n"), *files[1:]], contract, mappings, conf),
        (files, {**contract, "approval_ref": "CO-43"}, mappings, conf),
        (files, contract, mappings, {**conf, "approved_proposal_ids": []}),
    ]:
        with pytest.raises(ValueError, match="Confirma"):
            export(changed_files, changed_contract, changed_mappings, changed_conf)


@pytest.mark.parametrize("mutate", [
    lambda c: c.update(approved=False),
    lambda c: c["changes"][0].update(new="=1+2"),
    lambda c: c["changes"][0].update(new="+SUM(A1:A2)"),
    lambda c: c["changes"].append(copy.deepcopy(c["changes"][0])),
    lambda c: c["changes"][0].update(required_roles=[]),
])
def test_invalid_contract(mutate):
    files, contract, mappings = inputs()
    mutate(contract)
    with pytest.raises(ValueError):
        preview(files, contract, mappings)


@pytest.mark.parametrize("data", [b'ID,x\nA,b"c\n', b'ID,x\nA,"b"c\n', b'ID,x\n\n', b'ID,x\nA,\nB\n'])
def test_ambiguous_csv(data):
    with pytest.raises(ValueError):
        parse_csv(data, ",")


def test_multiline_and_terminal_empty_parse():
    _, rows, _ = parse_csv(b'A,B\r\n"y\r\nz",\r\nx,', ",")
    assert rows == [["A", "B"], ["y\r\nz", ""], ["x", ""]]


def test_real_api_entrypoint_and_export():
    from main import app
    files, contract, mappings = inputs()
    multipart = [("files", (n, b, "text/csv")) for n, b in files]
    config = {"contract": json.dumps(contract), "mappings": json.dumps(mappings)}
    client = TestClient(app)
    response = client.post("/api/v1/release-closure/preview", files=multipart, data=config)
    assert response.status_code == 200, response.text
    report = response.json()
    response = client.post("/api/v1/release-closure/export", files=multipart,
                           data={**config, "confirmation": json.dumps(confirm(report))})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    response = client.post("/api/v1/release-closure/preview", files=multipart,
                           data={**config, "contract": '{"approved":true,"approved":false}'})
    assert response.status_code == 422


@pytest.mark.parametrize("value", ["\ufeff=1+2", "＝1+2", "＋SUM(A1:A2)", "＠A1", "－A1", "\u200b=1+2", "\u0085=1+2"])
def test_compatibility_and_invisible_formula_prefixes(value):
    files, contract, mappings = inputs()
    contract["changes"][0]["new"] = value
    with pytest.raises(ValueError):
        preview(files, contract, mappings)


def test_alias_chain_and_unused_alias_collision_block_entire_release():
    files, contract, mappings = inputs()
    aliases = mappings["boq.csv"]["aliases"]
    aliases["B-1"] = "B-2"
    assert "alias_collision" in reasons(preview(files, contract, mappings))
    del aliases["B-1"]
    aliases.update({"P-88": "unrelated", "P-99": "unrelated"})
    assert "alias_collision" in reasons(preview(files, contract, mappings))


def test_identical_source_for_distinct_roles_is_not_independent():
    files, contract, mappings = inputs()
    files[2] = ("spec.csv", files[0][1])
    mappings["spec.csv"] = {**mappings["schedule.csv"], "role": "spec_register"}
    report = preview(files, contract, mappings)
    assert "identical_source_artifacts" in reasons(report)
    with pytest.raises(ValueError, match="bloqueada"):
        export(files, contract, mappings, confirm(report))


def test_original_formula_like_cells_warn_without_silent_mutation():
    files, contract, mappings = inputs()
    files[0] = (files[0][0], files[0][1].replace(b"untouched", "＝1+2".encode("utf-8")))
    report = preview(files, contract, mappings)
    assert not report["blockers"]
    assert report["warnings"] == [{"file": "schedule.csv", "reason": "original_spreadsheet_formula_like_cells",
                                   "count": 1, "examples": [{"record": 3, "column": "Nota"}]}]
    with zipfile.ZipFile(io.BytesIO(export(files, contract, mappings, confirm(report)))) as z:
        assert "＝1+2".encode("utf-8") in z.read("copies/schedule.csv")


def test_distinct_sources_may_legitimately_converge_after_update():
    files, contract, mappings = inputs()
    # Same schema but different revisions. The second source is already current.
    files[2] = ("spec.csv", files[0][1].replace(b'"PVC"', b'"HDPE ""A"""'))
    mappings["spec.csv"] = {**mappings["schedule.csv"], "role": "spec_register"}
    report = preview(files, contract, mappings)
    assert not report["blockers"]
    with zipfile.ZipFile(io.BytesIO(export(files, contract, mappings, confirm(report)))) as z:
        assert z.read("copies/spec.csv") == z.read("copies/schedule.csv")


def test_literal_and_canonical_token_boundaries_used_by_operator_ui():
    from app.core.release_closure import token,safe_text
    for v in ("a","0","A._:/-9","a"*128):
        assert token(v)
    for v in (None,0,"","-1","+1","_a","é","Ａ","😀","a\n","a\x00","a\u00a0","a"*129):
        assert not token(v)
    for v in ("Ana Pérez","-12","-12,34","-١٢.٣","😀"*256,"a\u2028b"):
        assert safe_text(v)
    for v in (None,0,""," Ana","Ana ","=formula","＋12","－12","-abc","a\u202e","a\x00","😀"*257):
        assert not safe_text(v)
