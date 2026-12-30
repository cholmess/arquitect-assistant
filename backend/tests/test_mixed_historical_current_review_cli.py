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
