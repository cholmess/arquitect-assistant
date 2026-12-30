"""Trusted local CLI: separate exact plan, export, verify; no source changes."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.core import mixed_historical_current_review as op
from test_mixed_historical_current_review import exact,request

SCRIPTS=Path(__file__).resolve().parents[2]/"scripts"
SCRIPT=SCRIPTS/"mixed_historical_current_review.py"
KEYS=("source","inventory","declaration","template","recipe","plan","archive","receipt")


def write_inputs(root,pair):
    a,b,pairing=pair;paths={}
    for side,bundle in (("prior",a),("current",b)):
        folder=root/side;folder.mkdir()
        for k in KEYS:
            name=bundle["source_name"] if k=="source" else bundle["template_name"] if k=="template" else "original.zip" if k=="archive" else k+".json"
            p=folder/name;p.write_bytes(bundle[k]);paths[side+"-"+k]=p
    (root/"pairing.json").write_bytes(pairing);paths["pairing"]=root/"pairing.json"
    (root/"request.json").write_bytes(request(a,b,pairing));paths["request"]=root/"request.json"
    return paths


def command(mode,paths,output,*extra,authorized=True):
    cmd=[sys.executable,str(SCRIPT),mode]
    for key,p in paths.items():cmd.extend(["--"+key,str(p)])
    if authorized:cmd.append("--authorize-original-read")
    cmd.extend(["--output",str(output),*map(str,extra)])
    return subprocess.run(cmd,capture_output=True,timeout=120)


def fingerprints(paths):return {k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()}


def test_actual_separate_plan_export_verify_and_blocked_historical(tmp_path,exact):
    paths=write_inputs(tmp_path,exact);original=fingerprints(paths)
    p=tmp_path/"review-plan.json";r=command("plan",paths,p);assert r.returncode==0,r.stderr
    obj=json.loads(p.read_bytes());assert obj["status"]=="ready_for_exact_review_package_confirmation"
    assert obj["counts"]["planned_members"]==4 and obj["confirmation_sha256"] in r.stdout.decode()
    assert [(d["current_view_id"],d["planned_origin"]) for d in obj["decisions"]]==[("A","HISTORICAL"),("E","CURRENT")]
    # Separate command after checking exact fixture plan; never auto-confirm
    # any plan inside the CLI itself.
    opts=["--review-plan",p,"--confirm",obj["confirmation_sha256"]]
    archive=tmp_path/"review.zip"
    r=command("export",paths,archive,*opts);assert r.returncode==0,r.stderr
    receipt=tmp_path/"review-receipt.json";r=command("verify",paths,receipt,*opts,"--review-package",archive)
    assert r.returncode==0,r.stderr
    proof=json.loads(receipt.read_bytes());assert proof["both_original_bundles_reverified"] and proof["exact_review_archive_bytes_reproduced"]
    assert proof["archive_raw"]==op.work.ident(archive.read_bytes())
    assert not proof["current_issue"] and not proof["professional_approval"]
    assert [m["origin"] for m in proof["members"]]==["HISTORICAL","HISTORICAL","CURRENT","CURRENT"]
    assert all(x.stat().st_mode&0o777==0o600 for x in (p,archive,receipt))
    old=archive.read_bytes();assert command("export",paths,archive,*opts).returncode!=0 and archive.read_bytes()==old
    assert command("export",paths,tmp_path/"wrong-token.zip","--review-plan",p,"--confirm","0"*64).returncode!=0
    assert not (tmp_path/"wrong-token.zip").exists()
    a,b,pairing=exact
    blocked_req=tmp_path/"blocked.json";blocked_req.write_bytes(request(a,b,pairing,("HISTORICAL","HISTORICAL")))
    changed={**paths,"request":blocked_req};blocked=tmp_path/"blocked-plan.json"
    r=command("plan",changed,blocked);assert r.returncode==0,r.stderr
    bp=json.loads(blocked.read_bytes());assert bp["status"]=="blocked" and bp["counts"]["planned_members"]==0
    assert bp["confirmation_sha256"] not in r.stdout.decode()
    denied=tmp_path/"blocked-export.zip";assert command("export",changed,denied,"--review-plan",blocked,"--confirm",bp["confirmation_sha256"]).returncode!=0
    assert not denied.exists() and not list(tmp_path.rglob(".drawing-order-*"))
    assert fingerprints(paths)==original


@pytest.mark.parametrize("kind",["permission","same_alias","hardlink","symlink","oversize","stale_pair","stale_request","same_size_source_changed","output_exists"])
def test_cli_denial_or_stale_no_output(tmp_path,exact,kind):
    paths=write_inputs(tmp_path,exact);out=tmp_path/"no-output.json"
    if kind=="same_alias":paths["current-template"]=paths["prior-template"]
    elif kind in ("hardlink","symlink"):
        p=paths["current-template"];p.unlink()
        if kind=="hardlink":os.link(paths["prior-template"],p)
        else:p.symlink_to(paths["prior-template"])
    elif kind=="oversize":
        with paths["prior-source"].open("wb") as f:f.truncate(op.revision.CAPS["source"]+1)
    elif kind=="stale_pair":
        p=paths["pairing"];d=json.loads(p.read_bytes());d["prior_plan"]["sha256"]="0"*64;p.write_bytes(op.work.canonical(d))
    elif kind=="stale_request":
        p=paths["request"];d=json.loads(p.read_bytes());d["current_receipt_raw"]["sha256"]="0"*64;p.write_bytes(op.work.canonical(d))
    elif kind=="same_size_source_changed":
        p=paths["current-source"];raw=p.read_bytes();p.write_bytes(b"X"+raw[1:])
    elif kind=="output_exists":out.write_bytes(b"original-private-content")
    result=command("plan",paths,out,authorized=kind!="permission")
    assert result.returncode!=0
    if kind=="output_exists":assert out.read_bytes()==b"original-private-content"
    else:assert not out.exists()
    assert not list(tmp_path.rglob(".drawing-order-*"))


def test_nested_original_and_comparison_aggregate_preflight_before_any_read(tmp_path,monkeypatch):
    spec=importlib.util.spec_from_file_location("capture_unique_review_test",SCRIPTS/"large_selected_ifc_native_revision.py")
    sys.path.insert(0,str(SCRIPTS))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    paths={k:tmp_path/k for k in ("source","prior","extra")}
    for f in paths.values():f.write_bytes(b"123")
    monkeypatch.setattr(module,"captured",lambda *_:pytest.fail("Aggregate rejection must precede capture"))
    # Total 9 fits full 10, but comparison family 6 exceeds 5.
    with pytest.raises(ValueError,match="family exceeds"):
        module.capture_unique(paths,{k:3 for k in paths},10,op.require,aggregate_groups=((("source","prior"),5),))


def test_request_composer_exact_order_and_raw_pins_without_verification(tmp_path):
    # Intentionally opaque bytes: request performs no archive/receipt replay.
    paths={key:tmp_path/(key+".bin") for key in ("prior-archive","prior-receipt","current-archive","current-receipt")}
    for key,p in paths.items():p.write_bytes(key.encode())
    pairs=[{"prior_view_id":"A","current_view_id":"A2"},{"prior_view_id":"E","current_view_id":"E2"}]
    pair={"schema":op.revision.PAIRING,"prior_plan":{"bytes":1,"sha256":"0"*64},"current_plan":{"bytes":2,"sha256":"1"*64},
          "confirm_same_project_frame_no_transform":True,"view_pairs":pairs}
    paths["pairing"]=tmp_path/"pairing.json";paths["pairing"].write_bytes(op.work.canonical(pair))
    original=fingerprints(paths);out=tmp_path/"request.json"
    args=("--origin","A","A2","HISTORICAL","--origin","E","E2","CURRENT")
    r=command("request",paths,out,*args)
    assert r.returncode==0,r.stderr
    assert "not verified" in r.stdout.decode()
    assert json.loads(out.read_bytes())=={"schema":op.REQUEST,
      **{k.replace("-","_")+"_raw":op.work.ident(p.read_bytes()) for k,p in paths.items()},
      "decisions":[{**pairs[0],"origin":"HISTORICAL"},{**pairs[1],"origin":"CURRENT"}]}
    assert out.stat().st_mode&0o777==0o600
    before=out.read_bytes()
    assert command("request",paths,out,*args).returncode!=0 and out.read_bytes()==before
    for i,bad in enumerate((args[:4],args[4:]+args[:4],args+args[:4],
                            ("--origin","A","E2","CURRENT","--origin","E","E2","CURRENT"),
                            ("--origin","A","A2","REUSE","--origin","E","E2","CURRENT"))):
        target=tmp_path/f"bad-{i}.json"
        assert command("request",paths,target,*bad).returncode!=0 and not target.exists()
    denied=tmp_path/"denied.json"
    assert command("request",paths,denied,*args,authorized=False).returncode!=0 and not denied.exists()
    assert fingerprints(paths)==original
    assert not list(tmp_path.rglob(".drawing-order-*"))


def test_request_rejects_duplicate_pair_alias_and_malformed_pin(tmp_path):
    paths={key:tmp_path/key for key in ("prior-archive","prior-receipt","current-archive","current-receipt","pairing")}
    for k,p in paths.items():p.write_bytes(k.encode())
    pair={"schema":op.revision.PAIRING,"prior_plan":{"bytes":1,"sha256":"0"*64},"current_plan":{"bytes":2,"sha256":"1"*64},
          "confirm_same_project_frame_no_transform":True,"view_pairs":[{"prior_view_id":"A","current_view_id":"B"}]}
    args=("--origin","A","B","CURRENT")
    for i,mutant in enumerate(({**pair,"view_pairs":pair["view_pairs"]*2},{**pair,"prior_plan":{"bytes":True,"sha256":"0"*64}},
                               {**pair,"confirm_same_project_frame_no_transform":False})):
        paths["pairing"].write_bytes(op.work.canonical(mutant))
        target=tmp_path/f"invalid-{i}.json"
        assert command("request",paths,target,*args).returncode!=0 and not target.exists()
    paths["pairing"].write_bytes(op.work.canonical(pair))
    target=tmp_path/"aliased.json"
    assert command("request",{**paths,"current-archive":paths["prior-archive"]},target,*args).returncode!=0 and not target.exists()
    with paths["current-archive"].open("wb") as f:f.truncate(op.native.MAX_ARCHIVE+1)
    assert command("request",paths,target,*args).returncode!=0 and not target.exists()


def test_inspect_plan_declared_only_blocked_no_confirmation_or_other_reads(tmp_path):
    pin={"bytes":1,"sha256":"1"*64}
    bundle={"plan_raw":pin,"archive_raw":pin,"receipt_raw":pin}
    row={"prior_view_id":"A","current_view_id":"B","origin":"HISTORICAL","choice_compatible":False,
         "planned_origin":None,"historical_reference_eligible":False,
         "historical_abstention_reasons":["selected_endpoints_not_all_emitted_and_equal"],
         "scope_status":"explicit_scope_comparable_for_selected_endpoints","scope_abstention_reasons":[],
         "selected_status_counts":{"changed_observed_selected_endpoints":1},"presentation_changed_components":[],
         "prior_context_view_ids":[],"current_context_view_ids":[],
         "context_pairing_status":"same_declared_context_pairing_order","members":[],"sheet_id":None,"sheet_revision":None}
    plan={"schema":op.PLAN,"status":"blocked","request_raw":pin,"pairing_raw":pin,"comparison_raw":pin,
          "comparison_report_sha256":"2"*64,"origin_bundles":{"CURRENT":bundle,"HISTORICAL":bundle},
          "decisions":[row],"counts":{"view_pairs":1,"requested_current":0,"requested_historical":1,
          "blocked_historical_choices":1,"planned_members":0},"limitations":op.LIMITATIONS,
          **{k:False for k in ("current_issue","native_reissue_supported","professional_approval","authorship_authenticated",
          "alignment_verified","geometry_outside_selection_compared","source_replaced","retirement_performed","submission_performed")}}
    def reseal(p):
        return op.work.canonical({**p,"confirmation_sha256":op.proof_id(p)})
    file=tmp_path/"plan.json";raw=reseal(plan);file.write_bytes(raw)
    def inspect(path=file,permission=True):
        return subprocess.run([sys.executable,str(SCRIPT),"inspect-plan","--review-plan",str(path),
                               *(["--authorize-original-read"] if permission else [])],capture_output=True,timeout=15)
    r=inspect();assert r.returncode==0,r.stderr
    assert b"DECLARED PLAN ONLY" in r.stdout and b"A -> B: requested HISTORICAL; planned NONE" in r.stdout
    assert b"selected_endpoints_not_all_emitted_and_equal" in r.stdout and b"Blocked as declared" in r.stdout
    assert op.work.ident(raw)["sha256"].encode() in r.stdout and json.loads(raw)["confirmation_sha256"].encode() not in r.stdout
    assert file.read_bytes()==raw and list(tmp_path.iterdir())==[file]
    assert inspect(permission=False).returncode!=0
    for altered in (reseal({**plan,"professional_approval":True}),
                    reseal({**plan,"status":"ready_for_exact_review_package_confirmation"}),
                    reseal({**plan,"counts":{**plan["counts"],"planned_members":2}}),
                    reseal({**plan,"decisions":[{**row,"prior_view_id":"A\x1b[2J"}]}),
                    raw+b" ",raw.replace(b'"blocked"',b'"ready"')):
        file.write_bytes(altered);r=inspect()
        assert r.returncode!=0 and b"Declared confirmation" not in r.stdout and file.read_bytes()==altered
    link=tmp_path/"linked.json";link.symlink_to(file)
    assert inspect(link).returncode!=0
