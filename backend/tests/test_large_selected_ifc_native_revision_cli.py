"""Actual read-only trusted local CLI and pre-read/atomic path guards."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import ifcopenshell
import pytest

from app.core import large_selected_ifc_native_revision as op
from test_large_selected_ifc_native_revision import base, rebuild, pair, move

SCRIPTS=Path(__file__).resolve().parents[2]/"scripts"
SCRIPT=SCRIPTS/"large_selected_ifc_native_revision.py"
KEYS=("source","inventory","declaration","template","recipe","plan")


@pytest.fixture(scope="module")
def pair_bundles(base):
    a,wall,*_=base
    m=ifcopenshell.file.from_string(a["source"].decode())
    move(m,m.by_id(wall["step_id"]),(.5,0,0))
    b=rebuild(a,m.to_string().encode(),revision="R2")
    return a,b,pair(a,b)


def write_inputs(directory,bundles):
    a,b,paired=bundles
    paths={}
    for side,record in (("prior",a),("current",b)):
        folder=directory/side;folder.mkdir()
        for key in KEYS:
            name=record["source_name"] if key=="source" else record["template_name"] if key=="template" else key+".json"
            path=folder/name;path.write_bytes(record[key]);paths[f"{side}_{key}"]=path
    path=directory/"pairing.json";path.write_bytes(paired);paths["pairing"]=path
    return paths


def command(paths,output,authorize=True):
    args=[sys.executable,str(SCRIPT)]
    for key,path in paths.items():args.extend(["--"+key.replace("_","-"),str(path)])
    if authorize:args.append("--authorize-original-read")
    args.extend(["--output",str(output)])
    return subprocess.run(args,capture_output=True,timeout=120)


def digest_map(paths):return {k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()}


def test_actual_cli_exact_pair_report_and_private_atomic_output(tmp_path,pair_bundles):
    paths=write_inputs(tmp_path,pair_bundles);before=digest_map(paths)
    out=tmp_path/"review.json"
    result=command(paths,out)
    assert result.returncode==0,result.stderr
    r=json.loads(out.read_bytes())
    assert r["scope_status"]=="explicit_scope_comparable_for_selected_endpoints"
    assert r["selected_status_counts"]=={"both_omitted_same_reason":1,"changed_observed_selected_endpoints":1}
    assert r["selected_endpoint_comparison_count"]==1
    assert r["drawing_written"] is False and r["professional_approval"] is False
    assert out.stat().st_mode&0o777==0o600 and digest_map(paths)==before
    assert set(tmp_path.rglob("*.dxf"))=={paths["prior_template"],paths["current_template"]}
    assert not list(tmp_path.rglob("*.pdf")) and not list(tmp_path.rglob("*.zip"))
    assert not list(tmp_path.rglob(".drawing-order-*"))
    raw=out.read_bytes()
    assert command(paths,out).returncode!=0 and out.read_bytes()==raw


@pytest.mark.parametrize("kind",["permission","same_alias","hardlink","symlink","oversize","stale_pair","stale_source"])
def test_cli_refuses_invalid_or_stale_inputs_without_any_output(tmp_path,pair_bundles,kind):
    paths=write_inputs(tmp_path,pair_bundles);out=tmp_path/"no-report.json"
    if kind=="same_alias":paths["current_template"]=paths["prior_template"]
    if kind=="hardlink":
        paths["current_template"].unlink()
        os.link(paths["prior_template"],paths["current_template"])
    if kind=="symlink":
        paths["current_template"].unlink()
        paths["current_template"].symlink_to(paths["prior_template"])
    if kind=="oversize":
        with paths["prior_source"].open("wb") as f:f.truncate(op.CAPS["source"]+1)
    if kind=="stale_pair":
        value=json.loads(paths["pairing"].read_bytes());value["current_plan"]["sha256"]="a"*64
        paths["pairing"].write_bytes(op.work.canonical(value))
    if kind=="stale_source":
        p=paths["current_source"];raw=p.read_bytes();p.write_bytes(b"J"+raw[1:])
    result=command(paths,out,authorize=kind!="permission")
    assert result.returncode!=0 and not out.exists()
    assert not list(tmp_path.rglob(".drawing-order-*"))


def test_capture_aggregate_and_inode_checks_before_read_or_worker(tmp_path,monkeypatch):
    sys.path.insert(0,str(SCRIPTS))
    spec=importlib.util.spec_from_file_location("large_selected_revision_cli_test",SCRIPT)
    cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
    a=tmp_path/"original";b=tmp_path/"another";a.write_bytes(b"abc");b.write_bytes(b"def")
    monkeypatch.setattr(cli,"captured",lambda *_:pytest.fail("invalid aggregate reached byte capture"))
    with pytest.raises(ValueError,match="240 MiB"):
        cli.capture_unique({"a":a,"b":b},{"a":4,"b":4},5,op.require)
    with pytest.raises(ValueError,match="Separate"):
        cli.capture_unique({"a":a,"b":a},{"a":4,"b":4},9,op.require)
    os.link(a,tmp_path/"alias")
    with pytest.raises(ValueError,match="Distinct"):
        cli.capture_unique({"a":a,"b":tmp_path/"alias"},{"a":4,"b":4},9,op.require)


def test_same_size_replacement_after_preflight_refused_before_bytes(tmp_path,monkeypatch):
    sys.path.insert(0,str(SCRIPTS))
    spec=importlib.util.spec_from_file_location("large_selected_revision_cli_race_test",SCRIPT)
    cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
    original=tmp_path/"original";replacement=tmp_path/"replacement"
    original.write_bytes(b"ABC");replacement.write_bytes(b"XYZ")
    actual_open=cli.os.open
    def race(name,*args,**kwargs):
        if name=="original":
            os.replace(replacement,original)
        return actual_open(name,*args,**kwargs)
    monkeypatch.setattr(cli.os,"open",race)
    monkeypatch.setattr(cli,"captured",lambda *_:pytest.fail("replaced same-size inode entered byte capture"))
    with pytest.raises(ValueError,match="changed before read"):
        cli.capture_unique({"a":original},{"a":4},5,op.require)
