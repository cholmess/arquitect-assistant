"""Bounded declaration composition; real public synthetic sources, no network."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from test_documentary_work_order import lumen,op,CLI

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import documentary_work_order_composer as composer

COMPOSER=ROOT/"scripts/documentary_work_order_composer.py"


@pytest.fixture
def case(tmp_path):
    raw,files=lumen();order=json.loads(raw);src=tmp_path/"src";src.mkdir()
    for n,b in files.items():(src/n).write_bytes(b)
    closure={"contract":order["contract"],"mappings":order["mappings"]}
    selection={"schema":composer.SELECTION_SCHEMA,"work_order_id":"DEMO-LUMEN-NEW", "purpose":"synthetic",
      "current_authorization":{"confirmed":True,"approved_by":order["contract"]["approved_by"],"approval_ref":order["contract"]["approval_ref"]},
      "sources":{k:[e["name"] for e in v] if isinstance(v,list) else v["name"] for k,v in order["sources"].items()},
      "manual_obligations":[]}
    parts=[closure,order["gate_config"],selection]
    paths=[tmp_path/n for n in ("closure-config.json","gate-config.json","selection.json")]
    for p,v in zip(paths,parts):p.write_bytes(op.canonical(v))
    return src,parts,paths,files


def command(case,mode,*args):
    src,_,paths,_=case
    return subprocess.run([sys.executable,str(COMPOSER),mode,str(src),"--closure-config",str(paths[0]),"--gate-config",str(paths[1]),"--selection",str(paths[2]),*map(str,args)],capture_output=True,timeout=15)


def candidate(case):
    src,parts,_,files=case
    return composer.compose_candidate(*(op.canonical(v) for v in parts),src)


def test_real_lumen_compose_then_independent_runner_plan_and_execute(case,tmp_path):
    src,parts,paths,files=case
    preview=command(case,"preview")
    assert preview.returncode==0,preview.stderr
    v=json.loads(preview.stdout);assert v["purpose"]=="synthetic" and not v["worker_executed"] and v["mapped_sheet_links"]==2
    assert v["declarations"]=={k:op.ident(p.read_bytes()) for k,p in zip(("closure_config","gate_config","selection"),paths)}
    output=tmp_path/"order.json"
    res=command(case,"compose","--confirm",v["confirmation_sha256"],"--output",output)
    assert res.returncode==0,res.stderr
    assert output.read_bytes()==op.canonical(v["order"]) and v["order_raw"]==op.ident(output.read_bytes())
    assert output.stat().st_mode&0o777==0o600 and op.order_inputs(output.read_bytes())[0]==v["order"]
    assert command(case,"compose","--confirm",v["confirmation_sha256"],"--output",output).returncode!=0
    assert all((src/n).read_bytes()==b for n,b in files.items()) and not list(tmp_path.glob(".work-order-*"))
    plan=tmp_path/"plan.json";artifact=tmp_path/"review.zip"
    res=subprocess.run([sys.executable,str(CLI),"plan",str(output),str(src),"--output",str(plan)],capture_output=True,timeout=20)
    assert res.returncode==0,res.stderr
    p=json.loads(plan.read_bytes());assert p["status"]=="ready_for_exact_derivative_confirmation"
    res=subprocess.run([sys.executable,str(CLI),"execute",str(output),str(src),"--plan",str(plan),"--confirm",p["confirmation_sha256"],"--output",str(artifact)],capture_output=True,timeout=20)
    assert res.returncode==0,res.stderr
    r=json.loads(res.stdout);assert r["package"]==op.ident(artifact.read_bytes()) and r["status"]=="human_drawing_review_required" and not r["professional_approval"]
    assert all((src/n).read_bytes()==b for n,b in files.items())


@pytest.mark.parametrize("which",["closure_raw","gate_raw","selection_raw","source_bytes"])
def test_composer_confirmation_binds_exact_declarations_and_originals(case,tmp_path,which):
    src,parts,paths,files=case
    preview=json.loads(command(case,"preview").stdout)
    if which=="source_bytes":
        f=src/parts[2]["sources"]["closure"][1];f.write_bytes(f.read_bytes()+b"\n")
    else:
        i=["closure_raw","gate_raw","selection_raw"].index(which);paths[i].write_bytes(paths[i].read_bytes()+b"\n")
    output=tmp_path/"order.json"
    p=command(case,"compose","--confirm",preview["confirmation_sha256"],"--output",output)
    assert p.returncode!=0 and not output.exists() and not list(tmp_path.glob(".work-order-*"))
    assert "obsoleta" in p.stderr.decode()


@pytest.mark.parametrize("mutate",[
    lambda c,g,s:s["sources"]["closure"].__setitem__(0,"../cuadro-lumen.xlsx"),
    lambda c,g,s:s["sources"]["closure"].append(s["sources"]["closure"][0]),
    lambda c,g,s:s["sources"]["closure"].pop(),
    lambda c,g,s:s["current_authorization"].__setitem__("confirmed",False),
    lambda c,g,s:s["current_authorization"].__setitem__("approval_ref","OLD-REF"),
    lambda c,g,s:s.__setitem__("purpose","current"),
    lambda c,g,s:c["contract"].__setitem__("approved",False),
    lambda c,g,s:c["mappings"][s["sources"]["closure"][0]].__setitem__("role","boq"),
    lambda c,g,s:c.__setitem__("preview_sha256","a"*64),
    lambda c,g,s:g.__setitem__("receipt_sha256","a"*64),
])
def test_malformed_selection_or_old_approval_refused_before_read(case,monkeypatch,mutate):
    src,parts,paths,files=case;mutate(*parts)
    monkeypatch.setattr(composer.runner,"read_regular",lambda *_a,**_k:pytest.fail("invalid declarations read source bytes"))
    with pytest.raises((ValueError,KeyError,TypeError)):candidate(case)


def test_duplicate_json_and_duplicate_content_or_link_refused(case):
    src,parts,paths,files=case
    with pytest.raises(ValueError):
        composer.compose_candidate(b'{"contract":{},"contract":{},"mappings":{}}',*(op.canonical(v) for v in parts[1:]),src)
    n=parts[2]["sources"]["change_sheet_mapping"];f=src/n;f.write_bytes(files[n]+files[n].splitlines(keepends=True)[1])
    with pytest.raises(ValueError):candidate(case)
    f.write_bytes(files[n])
    n=parts[2]["sources"]["closure"][1];f=src/n;f.write_bytes(files[parts[2]["sources"]["register"]])
    with pytest.raises(ValueError):candidate(case)


def test_symlink_fifo_hardlink_and_size_bounds_before_source_read(case,monkeypatch):
    src,parts,paths,files=case
    name=parts[2]["sources"]["closure"][0];f=src/name;f.unlink()
    monkeypatch.setattr(composer.runner,"read_regular",lambda *_a,**_k:pytest.fail("unsafe source read"))
    other=src/parts[2]["sources"]["closure"][1]
    for create in (lambda:f.symlink_to(other),lambda:os.mkfifo(f),lambda:os.link(other,f),
                   lambda:f.write_bytes(b"x"*(op.closure.MAX_BYTES+1))):
        create()
        with pytest.raises(ValueError):candidate(case)
        f.unlink()


def test_manual_obligation_retained_and_compose_does_not_execute(case,monkeypatch):
    src,parts,paths,files=case
    original="ORIGINAL-PENDING.xlsx";(src/original).write_bytes(b"fictional original bytes, not parsed")
    parts[2]["manual_obligations"]=[{"role":"schedule","source":original,"declaration_reference":"DEMO-OP-01","reason":"Original nativo pendiente."}]
    monkeypatch.setattr(op,"_tool",lambda *_:pytest.fail("composer may not call native workers"))
    raw,p=candidate(case);order=op.order_inputs(raw)[0]
    assert order["manual_obligations"][0]["source"]=={"name":original,**op.ident((src/original).read_bytes())}
    assert p["native_sources_parsed"] is False and p["worker_executed"] is False


def test_stale_current_register_rejects_changed_drawings(case):
    src,parts,_,_=case
    n=parts[2]["sources"]["sheets"][0];f=src/n;f.write_bytes(f.read_bytes()+b" ")
    with pytest.raises(ValueError,match="Registro"):candidate(case)


def test_aggregate_source_budget_preflight_uses_no_source_reads(case,monkeypatch):
    src,parts,_,_=case
    # Sparse files consume virtually no disk; exact per-file bounds pass but
    # the total exceeds 64 MiB when native obligations are added.
    g=parts[2]["sources"]
    for n in ["D2.pdf","D3.pdf","D4.pdf"]:
        with (src/n).open("wb") as f:f.truncate(op.gate.MAX_FILE)
        g["sheets"].append(n)
    for n in ["M1.xlsx","M2.docx"]:
        with (src/n).open("wb") as f:f.truncate(op.gate.MAX_FILE)
    parts[2]["manual_obligations"]=[
        {"role":"schedule","source":"M1.xlsx","declaration_reference":"DEMO-M1","reason":"Native pending."},
        {"role":"spec_register","source":"M2.docx","declaration_reference":"DEMO-M2","reason":"Native pending."},
    ]
    monkeypatch.setattr(composer.runner,"read_regular",lambda *_a,**_k:pytest.fail("oversized aggregate must not read source bytes"))
    with pytest.raises(ValueError,match="demasiado grandes"):candidate(case)


def test_valid_current_declaration_still_does_not_verify_authorization(case):
    _,parts,_,_=case
    # Explicit non-demo reference is not proof of authenticity; current-mode
    # requires matching declaration and leaves both existing flags false.
    c,g,s=parts
    s["purpose"]="current";s["work_order_id"]="LOCAL-NEW-REV"
    c["contract"]["approval_ref"]="CURRENT-REF-X";s["current_authorization"]["approval_ref"]="CURRENT-REF-X"
    with pytest.raises(ValueError,match="ejemplo DEMO"):candidate(case)
    c["contract"]["approved_by"]="Responsable declarado actual";s["current_authorization"]["approved_by"]="Responsable declarado actual"
    raw,p=candidate(case)
    assert p["purpose"]=="current" and not p["professional_approval_verified"] and not p["worker_executed"]
    assert p["order"]["contract"]["approval_ref"]=="CURRENT-REF-X"


def test_external_hardlink_and_declaration_links_refused_before_read(case,tmp_path,monkeypatch):
    src,parts,paths,files=case
    selected=src/parts[2]["sources"]["closure"][0]
    outside=tmp_path/"unselected-original.xlsx"
    selected.rename(outside);os.link(outside,selected)
    monkeypatch.setattr(composer.runner,"read_regular",lambda *_a,**_k:pytest.fail("linked file must not be read"))
    with pytest.raises(ValueError):candidate(case)
    for p in paths:
        target=p.with_name("unselected-"+p.name);p.rename(target)
        for create in (lambda:os.link(target,p),lambda:p.symlink_to(target),lambda:os.mkfifo(p)):
            create()
            with pytest.raises((ValueError,OSError)):composer.read_local(p,composer.MAX_CLOSURE_CONFIG)
            p.unlink()


def test_output_and_input_directory_path_symlinks_refused(case,tmp_path):
    src,parts,paths,files=case
    preview=json.loads(command(case,"preview").stdout)
    target=tmp_path/"actual-destination";target.mkdir()
    alias=tmp_path/"alias";alias.symlink_to(target,target_is_directory=True)
    output=alias/"order.json"
    res=command(case,"compose","--confirm",preview["confirmation_sha256"],"--output",output)
    assert res.returncode!=0 and not list(target.iterdir())
    # Parent traversal through a symlink must not be silently normalized.
    with pytest.raises((ValueError,OSError)):
        composer.read_local(alias/".."/paths[0].name,composer.MAX_CLOSURE_CONFIG)
    source_alias=tmp_path/"source-alias";source_alias.symlink_to(src,target_is_directory=True)
    with pytest.raises((ValueError,OSError)):
        composer.compose_candidate(*(op.canonical(v) for v in parts),source_alias)
    for create in (lambda:os.mkfifo(target/"order.json"),
                   lambda:(target/"order.json").symlink_to(paths[0]),
                   lambda:os.link(paths[0],target/"order.json")):
        existing=target/"order.json";create();before=existing.lstat()
        res=command(case,"compose","--confirm",preview["confirmation_sha256"],"--output",existing)
        after=existing.lstat();assert res.returncode!=0 and composer.runner._signature(before)==composer.runner._signature(after)
        existing.unlink()
    assert not list(target.iterdir())


def test_pinned_output_directory_replacement_and_late_collision(tmp_path):
    d=tmp_path/"destination";d.mkdir();p=d/"order.json"
    fd=composer.destination(p)
    try:
        p.write_bytes(b"preexisting")
        with pytest.raises(FileExistsError):composer.publish(p,fd,b"not overwrite")
        assert p.read_bytes()==b"preexisting" and not list(d.glob(".work-order-*"))
        p.unlink()
        moved=tmp_path/"renamed";d.rename(moved);d.mkdir()
        with pytest.raises(ValueError,match="Directorio de salida"):
            composer.publish(p,fd,b"not publish")
        assert not list(d.iterdir()) and not list(moved.iterdir())
    finally:os.close(fd)


def test_same_size_same_name_source_change_refuses_prior_confirmation(case,tmp_path):
    src,parts,paths,files=case
    preview=json.loads(command(case,"preview").stdout)
    source=src/parts[2]["sources"]["closure"][1]
    former=source.read_bytes();source.write_bytes(bytes([former[0]^1])+former[1:])
    output=tmp_path/"order.json"
    res=command(case,"compose","--confirm",preview["confirmation_sha256"],"--output",output)
    assert res.returncode!=0 and "obsoleta" in res.stderr.decode()
    assert not output.exists() and not list(tmp_path.glob(".work-order-*"))
