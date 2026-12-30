import hashlib
import json
from pathlib import Path
import os
import subprocess
import sys

import pytest
from openpyxl import Workbook

from app.core import documentary_work_order as op

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import office_source_readiness as readiness


def entry(name, purpose="native_register", permission=True, locator=None):
    return dict(name=name, role="declared-role", purpose=purpose, permission_declared=permission, locator=locator)


def packet(entries):
    return op.canonical(dict(schema="office-source-readiness/v1", sources=entries))


def test_actual_mixed_local_cli(tmp_path):
    src = tmp_path / "originals"; src.mkdir()
    originals = {"table.csv": b"ID;secret-header\nPRIVATE-ROW;private-value\n",
                 "unknown.dxf": b"0\nNOT-DXF\n",
                 "index.html": b"<script>secret-payload</script>",
                 "sheet.pdf": b"%PDF-1.4\nnot parsed\n",
                 "native.dwg": b"AC1032binary",
                 "denied.csv": b"DO-NOT-READ"}
    for name, blob in originals.items(): (src / name).write_bytes(blob)
    w = Workbook(); s = w.active; s.append(["ID", "secret-header"]); s.append(["ID-private", "=1+2"])
    w.save(src / "formula.xlsx")
    originals["formula.xlsx"] = (src / "formula.xlsx").read_bytes()
    raw = packet([entry("table.csv", locator={"delimiter": ";"}), entry("formula.xlsx", locator={"worksheet":"Sheet","header_row":1}),
                  entry("unknown.dxf"), entry("index.html", "other"), entry("sheet.pdf", "pdf_issue"),
                  entry("native.dwg", "other"), entry("denied.csv", permission=False), entry("missing.csv")])
    m=tmp_path/"manifest.json";m.write_bytes(raw); out=tmp_path/"report.json"
    run=subprocess.run([sys.executable,str(ROOT/"scripts/office_source_readiness.py"),str(m),str(src),"--output",str(out)],
                       capture_output=True,timeout=90)
    assert run.returncode==0, run.stderr
    report=json.loads(out.read_bytes()); rows={r["name"]:r for r in report["sources"]}
    assert report["declared_sources"]==8 and report["exact_source_hashes_observed"]==6
    assert rows["table.csv"]["status"]=="observed_shape_mapping_pending"
    assert rows["formula.xlsx"]["status"]=="manual_or_author_export_review"
    assert rows["formula.xlsx"]["counts"]["formula_cells"]==1
    assert rows["unknown.dxf"]["status"]=="manual_or_author_export_review"
    assert rows["index.html"]["status"]==rows["native.dwg"]["status"]=="unsupported_format"
    assert rows["sheet.pdf"]["status"]=="pdf_identity_review_pending"
    assert rows["denied.csv"]["status"]=="permission_pending" and rows["denied.csv"]["identity"] is None
    assert rows["missing.csv"]["status"]=="missing_source"
    for name, blob in originals.items():
        assert (src/name).read_bytes()==blob
        if name!="denied.csv": assert rows[name]["identity"]==op.ident(blob)
    assert report["report_sha256"]==op.digest({k:v for k,v in report.items() if k!="report_sha256"})
    for secret in (b"private-value",b"secret-header",b"PRIVATE-ROW",b"ID-private",b"secret-payload",b"DO-NOT-READ"):
        assert secret not in out.read_bytes()
    assert os.stat(out).st_mode & 0o777 == 0o600
    assert not report["eligibility_denominator_assessed"] and not report["professional_approval"]
    # Reject output overwrite without changing an existing source or report.
    before=out.read_bytes(); again=subprocess.run(run.args,capture_output=True,timeout=15)
    assert again.returncode and out.read_bytes()==before


@pytest.mark.parametrize("entries",[[entry("../secret.csv")],[entry("A.csv"),entry("a.csv")],
                                    [entry("a.csv",permission=1)],[entry("a.csv",locator={"mapping":{}})],
                                    [entry("a.pdf",purpose="pdf_issue",locator={"page":1})]])
def test_bad_manifest(entries):
    with pytest.raises(ValueError): readiness.manifest(packet(entries),op)


def test_duplicate_keys_and_no_symlink_hardlink_or_oversize(tmp_path):
    with pytest.raises(ValueError):
        readiness.manifest(b'{"schema":"office-source-readiness/v1","schema":"office-source-readiness/v1","sources":[]}',op)
    (tmp_path/"actual").write_bytes(b"sensitive")
    (tmp_path/"link.csv").symlink_to(tmp_path/"actual")
    os.link(tmp_path/"actual",tmp_path/"hard.csv")
    with (tmp_path/"large.csv").open("wb") as f: f.truncate(1024*1024+1)
    raw=packet([entry("link.csv"),entry("hard.csv"),entry("large.csv")])
    r=json.loads(readiness.report(raw,tmp_path,op))
    assert r["exact_source_hashes_observed"]==0
    assert [x["status"] for x in r["sources"]]==["source_unreadable","source_unreadable","size_blocked"]


def test_aggregate_reject_before_read(tmp_path,monkeypatch):
    for i in range(3):
        with (tmp_path/f"s{i}.ifc").open("wb") as f: f.truncate(12*1024*1024)
    monkeypatch.setattr(readiness,"captured",lambda *args: pytest.fail("read before aggregate check"))
    with pytest.raises(ValueError,match="32 MiB"):
        readiness.report(packet([entry(f"s{i}.ifc","ifc_model") for i in range(3)]),tmp_path,op)


def test_actual_ifc_and_native_paper_only_shape_counts(tmp_path):
    from test_drawing_production_work_order import scenario
    _, files = scenario()
    for name, data in files.items(): (tmp_path/name).write_bytes(data)
    raw = packet([entry("arq.ifc", "ifc_model"), entry("office.dxf", "paper_template")])
    r = json.loads(readiness.report(raw, tmp_path, op))
    assert [x["status"] for x in r["sources"]]==["observed_ifc_scope_pending","observed_template_selection_pending"]
    assert r["sources"][0]["counts"]["selectable_storey_identities"]==1
    assert r["sources"][1]["counts"]["block_candidates_with_tags"]==1
    assert b"Authored floor" not in op.canonical(r)
    assert not r["coverage_verified"] and not r["mapping_verified"]


def test_no_read_permission_and_source_replacement_abstain(tmp_path,monkeypatch):
    (tmp_path/"denied.csv").write_bytes(b"private")
    (tmp_path/"a.csv").write_bytes(b"id,val\nA,1\n")
    orig=readiness.captured
    def replace_after_capture(fd, stat_path, cap, require):
        data,inode=orig(fd,stat_path,cap,require)
        assert data!=b"private"
        (tmp_path/"replacement").write_bytes(b"id,val\nA,2\n")
        os.replace(tmp_path/"replacement",tmp_path/"a.csv")
        return data,inode
    monkeypatch.setattr(readiness,"captured",replace_after_capture)
    with pytest.raises(ValueError,match="cambió"):
        readiness.report(packet([entry("denied.csv",permission=False),entry("a.csv")]),tmp_path,op)


def test_exact_preflight_inode_replacement_never_reaches_capture(tmp_path,monkeypatch):
    # Simulate same-size replacement after packet stat, before the real open.
    original=tmp_path/"allowed.csv";replacement=tmp_path/"replacement"
    original.write_bytes(b"I;V\nA;1\n");replacement.write_bytes(b"P;Q\nS;9\n")
    orig_open=os.open;opened=[]
    def race(path,*args,**kwargs):
        if path=="allowed.csv":os.replace(replacement,original)
        fd=orig_open(path,*args,**kwargs)
        if path=="allowed.csv":opened.append(fd)
        return fd
    monkeypatch.setattr(os,"open",race)
    monkeypatch.setattr(readiness,"captured",lambda *args:pytest.fail("Replacement bytes must not be read"))
    with pytest.raises(ValueError,match="antes de lectura"):
        readiness.report(packet([entry("allowed.csv")]),tmp_path,op)
    assert opened
    with pytest.raises(OSError):os.fstat(opened[0])


def test_pending_permission_path_not_even_statted_or_opened(tmp_path,monkeypatch):
    (tmp_path/"private.csv").write_bytes(b"SECRET")
    original_stat=os.stat;original_open=os.open
    def guarded_stat(name,*a,**kw):
        assert name!="private.csv","Denied path stat"
        return original_stat(name,*a,**kw)
    def guarded_open(name,*a,**kw):
        assert name not in ("private.csv","absent.csv"),"Denied or missing path open"
        return original_open(name,*a,**kw)
    monkeypatch.setattr(os,"stat",guarded_stat);monkeypatch.setattr(os,"open",guarded_open)
    r=json.loads(readiness.report(packet([entry("private.csv",permission=False),entry("absent.csv")]),tmp_path,op))
    assert [x["status"] for x in r["sources"]]==["permission_pending","missing_source"]
    assert r["exact_source_hashes_observed"]==0


@pytest.mark.parametrize("defect",["unknown_issue","string_count","bool_count","format","locator","flag","false_mapping","missing_header"])
def test_contradictory_worker_reply_stays_aggregate_only(monkeypatch,defect):
    from app.core import cad_execution,office_format_triage as triage
    raw=b"A;B\nX;1\n";src=entry("data.csv",locator={"delimiter":";"})
    reply=triage.inspect("data.csv",raw,{"locator":{"delimiter":";"}})
    if defect=="unknown_issue":reply["issues"]=[{"code":"PRIVATE_SECRET"}]
    elif defect=="string_count":reply["inventory"]["row_records"]="PRIVATE_CELL"
    elif defect=="bool_count":reply["inventory"]["row_records"]=True
    elif defect=="format":reply["format"]="xlsx"
    elif defect=="locator":reply["selected_locator"]={"delimiter":","}
    elif defect=="flag":reply["approval_inferred"]=True
    elif defect=="false_mapping":reply["selected_mapping_check"]["status"]="mapped_structure_verified"
    else:reply["selected_header_or_tags"]=None
    monkeypatch.setattr(cad_execution,"run",lambda *_a,**_kw:reply)
    result=readiness.observe(src,raw,op)
    assert result["status"]=="inventory_blocked" and result["identity"]==op.ident(raw)
    assert "PRIVATE_SECRET" not in json.dumps(result) and "PRIVATE_CELL" not in json.dumps(result)
    assert not {"counts","issue_codes"}&set(result)


def test_actual_malformed_ifc_and_paper_remain_blocked_without_raw_diagnostics(tmp_path):
    original={"bad.ifc":b"PRIVATE_INVALID_STEP", "bad.dxf":b"PRIVATE_INVALID_PAPER"}
    for name,raw in original.items():(tmp_path/name).write_bytes(raw)
    r=json.loads(readiness.report(packet([entry("bad.ifc","ifc_model"),entry("bad.dxf","paper_template")]),tmp_path,op))
    assert [x["status"] for x in r["sources"]]==["inventory_blocked","inventory_blocked"]
    assert r["exact_source_hashes_observed"]==2 and not r["coverage_verified"]
    assert all(x["identity"]==op.ident(original[x["name"]]) for x in r["sources"])
    assert "PRIVATE_INVALID" not in json.dumps(r)


def test_actual_empty_header_and_hidden_rows_remain_manual(tmp_path):
    (tmp_path/"empty.csv").write_bytes(b"\n")
    w=Workbook();s=w.active;s.append(["ID","VALUE"]);s.append(["HIDDEN","123"]);s.row_dimensions[2].hidden=True
    w.save(tmp_path/"hidden.xlsx")
    r=json.loads(readiness.report(packet([entry("empty.csv",locator={"delimiter":";"}),entry("hidden.xlsx",locator={"worksheet":"Sheet","header_row":1})]),tmp_path,op))
    a,b=r["sources"]
    assert a["status"]==b["status"]=="manual_or_author_export_review"
    assert "header_ambiguous" in a["issue_codes"] and a["counts"]["header_width"]==0
    assert "formula_merge_or_hidden_observed" in b["issue_codes"] and b["counts"]["hidden_rows"]==1
    assert b"HIDDEN" not in op.canonical(r)
