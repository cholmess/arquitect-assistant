"""Actual >ordinary-limit selected-native plan, archive and independent proof."""
import copy
import io
import json
from pathlib import Path
import sys
import zipfile

import ezdxf
import fitz
import pytest

from app.core import large_selected_ifc_native as op, office_titleblock as tb
from app.core import declared_ifc_native as ordinary
from app.core.cad_revision import sha,proposal_id
from test_large_selected_ifc_views import setup,choice

SCRIPTS=Path(__file__).resolve().parents[2]/"scripts"


def inputs(pad=False):
    raw,inv,i,floor,wall,gear,high,upstairs=setup(pad)
    d=op.work.canonical(choice(i,floor,[wall,high]))
    sys.path.insert(0,str(SCRIPTS))
    from generate_mixed_native_training import make_template
    template,request,placement=make_template()
    vals={"project_title":"Selected proof","sheet_id":"P-A01","revision":"R1","scale":"1:50",
          "paper":"A3","purpose":op.PARTIAL_SCOPE}
    req={**request,"source_sha256":sha(template),"declared_paper":"A3",
         "fields":[{**f,"value":vals[f["role"]]} for f in request["fields"]]}
    preview=tb.preview(template,req)
    recipe={"schema":op.RECIPE,"recipe_id":"PARTIAL-EXERCISE","source":i["source"],
          "inventory_raw":op.work.ident(inv),"declaration_raw":op.work.ident(d),
          "native_template":{"name":"paper.dxf",**op.work.ident(template)},"paper":"A3","scale":50,
          "native_titleblock":{"schema":"ifc-office-template/v1","request":req,
          "confirmation_sha256":preview["confirmation_sha256"],"placement":placement},
          "sheet_profile":{"schema":"office-sheet-profile/v1","project_code":"SYN","project_title":"Selected proof",
          "office":"Synthetic","purpose":op.PARTIAL_SCOPE,"sheets":[{"level":"Ground","discipline":"arquitectura",
          "sheet_id":"P-A01","title":"Selected wall cut","revision":"R1","date":"2000-01-01","prepared_by":"Synthetic"}]},
          "view_id":"AR"}
    return ("Source selections.ifc",raw,inv,d,template,op.work.canonical(recipe)),wall,high


@pytest.fixture(scope="module")
def completed():
    args,wall,high=inputs(True)
    plan=op.plan(*args);p=json.loads(plan)
    assert p["status"]=="ready_for_exact_selected_native_confirmation"
    archive,receipt=op.execute_with_receipt(*args,plan,p["confirmation_sha256"])
    return args,wall,high,plan,p,archive,receipt


def test_actual_oversized_selected_native_archive_and_exact_independent_reverify(completed):
    args,wall,high,plan,p,archive,receipt=completed
    assert len(args[1])>ordinary.compiler.MAX_FILE
    r=json.loads(receipt)
    assert r["schema"]==op.RECEIPT and r["archive"]==op.work.ident(archive)
    assert r["counts"]=={"verified_sheets":1,"verified_artifacts":2,"source_tagged_segments":8}
    assert r["source_plan_reproduced"] and r["source_tagged_endpoints_rechecked"] and r["native_artifacts_semantically_rechecked"]
    assert not r["professional_approval"] and not r["legacy_reissue_compatible"] and not r["submission_performed"]
    assert op.verify(*args,plan,p["confirmation_sha256"],archive)==receipt
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        assert set(z.namelist())=={"manifest.json","views/AR/P-A01.dxf","views/AR/P-A01.pdf"}
        m=json.loads(z.read("manifest.json"));s,=m["sheets"]
        assert m["schema"]==op.ARCHIVE and m["geometry_proof"]==p["geometry_proof"]
        assert m["geometry_proof"]["counts"]["selected"]==2
        assert m["geometry_proof"]["counts"]["selected_omitted"]==1
        assert m["geometry_proof"]["counts"]["unselected"]==2
        doc=ezdxf.read(io.StringIO(z.read(s["paths"][0]).decode()))
        assert doc.units==6 and len(doc.modelspace())==8
        assert {e.dxf.layer for e in doc.modelspace()}=={"arquitectura_IFCWALL"}
        assert all([t.value for t in e.get_xdata("ARQUITECT")]==[sha(args[1]),wall["guid"],wall["step_id"]] for e in doc.modelspace())
        assert {a.dxf.tag:a.dxf.text for a in doc.layouts.get("LAMINA").query("INSERT")[0].attribs}["PURPOSE"]==op.PARTIAL_SCOPE
        with fitz.open(stream=z.read(s["paths"][1]),filetype="pdf") as pdf:
            assert op.PARTIAL_SCOPE in pdf[0].get_text() and "BORRADOR DOCUMENTAL" in pdf[0].get_text()
    with pytest.raises(ValueError):ordinary.legacy.inspect_package(archive)


@pytest.mark.parametrize("kind",["stale_confirmation","source","template","recipe","plan"])
def test_changed_exact_inputs_rejected_before_workers(monkeypatch,completed,kind):
    args,*_,plan,p,archive,receipt=completed
    modified=list(args);confirm=p["confirmation_sha256"]
    if kind=="stale_confirmation":confirm="0"*64
    if kind=="source":modified[1]+=b" "
    if kind=="template":modified[4]+=b" "
    if kind=="recipe":modified[5]+=b"\n"
    if kind=="plan":plan+=b"\n";plan=json.loads(plan);plan["geometry_proof"]["counts"]["selected"]=1;plan=op.work.canonical(plan)
    monkeypatch.setattr(op,"prepare",lambda *_:pytest.fail("stale input reached source preparation"))
    with pytest.raises(ValueError):op.execute(*modified,plan,confirm)


def test_missing_partial_scope_role_or_inherited_sample_refused():
    args,*_=inputs()
    c=json.loads(args[-1]);c["sheet_profile"]["purpose"]="Research"
    with pytest.raises(ValueError,match="partial scope"):op.plan(*args[:-1],op.work.canonical(c))
    c=json.loads(args[-1]);req=c["native_titleblock"]["request"]
    next(f for f in req["fields"] if f["role"]=="purpose")["value"]="Research"
    c["native_titleblock"]["confirmation_sha256"]=tb.preview(args[4],req)["confirmation_sha256"]
    with pytest.raises(ValueError,match="partial scope"):op.plan(*args[:-1],op.work.canonical(c))


def test_blocked_all_omitted_cannot_generate_archive():
    args,wall,high=inputs();d=json.loads(args[3]);d["view"]["selected_occurrences"]=[{**high,"membership":"unique_direct_storey"}]
    d=op.work.canonical(d);r=json.loads(args[-1]);r["declaration_raw"]=op.work.ident(d)
    altered=(*args[:3],d,args[4],op.work.canonical(r))
    plan=op.plan(*altered);p=json.loads(plan)
    assert p["status"]=="blocked" and p["sheets"]==[]
    with pytest.raises(ValueError):op.execute(*altered,plan,p["confirmation_sha256"])


@pytest.mark.parametrize("kind",["step","endpoint","partial_scope","clip","manifest_ledger","extra_member"])
def test_resealed_actual_native_archive_refused(completed,kind):
    args,*_,plan,p,archive,receipt=completed
    with zipfile.ZipFile(io.BytesIO(archive)) as z:parts={n:z.read(n) for n in z.namelist()}
    m=json.loads(parts["manifest.json"]);s=m["sheets"][0];dxf,pdf=s["paths"]
    if kind in ("step","endpoint","partial_scope"):
        doc=ezdxf.read(io.StringIO(parts[dxf].decode()))
        if kind=="step":
            e=doc.modelspace().query("LINE")[0]
            tags=list(e.get_xdata("ARQUITECT"))
            e.set_xdata("ARQUITECT",[(1000,tags[0].value),(1000,tags[1].value),(1071,tags[2].value+1)])
        elif kind=="endpoint":
            e=doc.modelspace().query("LINE")[0];e.dxf.end=(e.dxf.end.x+.1,e.dxf.end.y,0)
        else:
            ins=doc.layouts.get("LAMINA").query("INSERT")[0]
            next(a for a in ins.attribs if a.dxf.tag=="PURPOSE").dxf.text="WHOLE LEVEL"
        out=io.StringIO();doc.write(out);parts[dxf]=out.getvalue().encode(doc.output_encoding)
        s["files"][dxf]=s["native_titleblock"]["output_sha256"]=sha(parts[dxf])
    elif kind=="clip":
        with fitz.open(stream=parts[pdf],filetype="pdf") as doc:
            xref=doc[0].get_contents()[0];doc.update_stream(xref,b"q 0 0 0 0 re W n\n"+doc.xref_stream(xref)+b"\nQ")
            parts[pdf]=doc.tobytes()
        s["files"][pdf]=sha(parts[pdf])
    elif kind=="manifest_ledger":m["geometry_proof"]["unselected"].pop()
    else:parts["unapproved.dxf"]=parts[dxf]
    parts["manifest.json"]=op.work.canonical(m)
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    with pytest.raises(ValueError):op.verify_isolated(out.getvalue(),args[4],p,plan)


def test_worker_receipt_resealed_false_proof_refused(completed,monkeypatch):
    args,*_,plan,p,archive,receipt=completed
    original=op._capture_worker
    captured=[]
    def capture(*a,**kw):
        reply=original(*a,**kw);captured.append(reply);return reply
    monkeypatch.setattr(op,"_capture_worker",capture)
    op.verify_isolated(archive,args[4],p,plan)
    r=json.loads(captured[0][1:])
    for mutate in (
        lambda x:x.update(source_plan_reproduced=True),
        lambda x:x.update(professional_approval=True),
        lambda x:x["sheet"]["native_pdf_emission"].update(endpoint_multiset_rechecked=1),
        lambda x:x["sheet"]["native_pdf_emission"].update(line_occurrences=9),
        lambda x:x["sheet"]["native_pdf_emission"].update(pixel_visibility_verified=True),
        lambda x:x["counts"].update(verified_sheets=True),
        lambda x:x.update(geometry_proof_raw={"bytes":1,"sha256":"a"*64}),
        lambda x:x.update(archive={"bytes":len(archive),"sha256":"b"*64}),
    ):
        changed=copy.deepcopy(r);mutate(changed)
        changed["receipt_sha256"]=proposal_id({k:v for k,v in changed.items() if k!="receipt_sha256"})
        monkeypatch.setattr(op,"_capture_worker",lambda *_:b"J"+op.work.canonical(changed))
        with pytest.raises(ValueError):
            op.verify_isolated(archive,args[4],p,plan)


def test_actual_local_cli_separate_confirm_and_atomic_private_outputs(tmp_path):
    import os,subprocess
    args,*_=inputs()
    name,raw,inv,d,template,recipe=args
    sources={name:raw,"inventory.json":inv,"declaration.json":d,"paper.dxf":template,"recipe.json":recipe}
    for n,b in sources.items():(tmp_path/n).write_bytes(b)
    script=SCRIPTS/"large_selected_ifc_native.py"
    source=tmp_path/name
    common=["--inventory",tmp_path/"inventory.json","--declaration",tmp_path/"declaration.json",
            "--template",tmp_path/"paper.dxf","--recipe",tmp_path/"recipe.json"]
    def run(mode,output,*extra,authorize=True):
        return subprocess.run([sys.executable,str(script),mode,str(source),
          *(["--authorize-original-read"] if authorize else []),"--output",str(output),*map(str,extra)],
          capture_output=True,timeout=120)
    invpath=tmp_path/"independent-inventory.json";r=run("inventory",invpath)
    assert r.returncode==0,r.stderr
    assert invpath.read_bytes()==inv
    plan=tmp_path/"plan.json";r=run("plan",plan,*common)
    assert r.returncode==0,r.stderr
    p=json.loads(plan.read_bytes())
    confirm=p["confirmation_sha256"]
    bad=tmp_path/"bad.zip"
    assert run("execute",bad,*common,"--plan",plan,"--confirm","0"*64).returncode!=0 and not bad.exists()
    archive=tmp_path/"draft.zip";r=run("execute",archive,*common,"--plan",plan,"--confirm",confirm)
    assert r.returncode==0,r.stderr
    receipt=tmp_path/"receipt.json";r=run("verify",receipt,*common,"--plan",plan,"--confirm",confirm,"--artifact",archive)
    assert r.returncode==0,r.stderr
    assert json.loads(receipt.read_bytes())["archive"]==op.work.ident(archive.read_bytes())
    assert all(x.stat().st_mode&0o777==0o600 for x in (invpath,plan,archive,receipt))
    assert all((tmp_path/n).read_bytes()==b for n,b in sources.items())
    assert run("plan",plan,*common).returncode!=0
    assert run("inventory",bad,authorize=False).returncode!=0 and not bad.exists()
    link=tmp_path/"linked.ifc";os.link(source,link)
    try:assert run("inventory",bad).returncode!=0 and not bad.exists()
    finally:link.unlink()
    assert not list(tmp_path.glob(".drawing-order-*"))
