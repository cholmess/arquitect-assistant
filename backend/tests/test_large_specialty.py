import asyncio
import hashlib
import io
import json
import threading
import zipfile

import ezdxf
import fitz
import ifcopenshell
import ifcopenshell.api
import pytest
from app.core import large_specialty as draft,large_ifc as core
from app.core.plan_compiler import geometry
from app.core.cad_revision import proposal_id
from large_ifc_main import create_app
from test_large_ifc import TOKEN,DIGEST,client,headers,INSPECT
from test_plan_compiler import box_ifc

BASE="/api/v1/large-ifc/specialty"


def sha(b):return hashlib.sha256(b).hexdigest()


def fixture(pad=False):
    m=ifcopenshell.file.from_string(box_ifc("IfcBeam",length=5,width=.4,height=.6).decode())
    beam=m.by_type("IfcBeam")[0]
    s=m.create_entity("IfcBuildingStorey",GlobalId=ifcopenshell.guid.new(),Name="L1",Elevation=0.,CompositionType="ELEMENT")
    other=m.create_entity("IfcBuildingStorey",GlobalId=ifcopenshell.guid.new(),Name="L2",Elevation=3000.,CompositionType="ELEMENT")
    m.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),RelatedElements=[beam],RelatingStructure=s)
    out=m.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),Name="Outside")
    m.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),RelatedElements=[out],RelatingStructure=other)
    m.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),Name="Uncontained")
    raw=m.to_string().encode()+(b" "*(17*1024**2) if pad else b"")
    cfg={"schema":draft.SCHEMA,"storey_guid":s.GlobalId,"storey_step_id":s.id(),"level":"L1","discipline":"estructura","mode":"projection",
         "section_z":.3,"band_bottom":0,"band_top":1,"scale":50,"paper":"A3","confirm_explicit_storey_scope":True}
    return raw,cfg,beam.GlobalId


def head(raw,cfg=None,**extra):
    h=headers(len(raw),**{"X-IFC-SHA256":sha(raw),**extra})
    if cfg is not None:h["X-Draft-Config"]=json.dumps(cfg)
    return h


def package(z,raw,cfg,beam):
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        assert set(f.namelist())=={"specialty.dxf","specialty.pdf","manifest.json"}
        m=json.loads(f.read("manifest.json"));assert m["manifest_sha256"]==proposal_id({k:v for k,v in m.items() if k!="manifest_sha256"})
        assert m["source"]["sha256"]==sha(raw) and m["storey"]["guid"]==cfg["storey_guid"]
        assert not m["professional_approval"] and not m["whole_level_coverage_verified"] and not m["design_inferred"]
        assert m["coverage"]["included_elements"]==1 and m["coverage"]["unselected_elements"]==2
        assert m["coverage"]["selected_omitted"]==0 and m["coverage"]["segments"]>0
        assert {x["reason"] for x in m["unselected"]}=={"different_explicit_spatial_target","missing_direct_containment"}
        assert m["included"][0]["guid"]==beam
        for n,h in m["artifacts"].items():assert sha(f.read(n))==h
        d=ezdxf.read(io.StringIO(f.read("specialty.dxf").decode()))
        assert d.units==6 and len(d.modelspace())==m["coverage"]["segments"]
        assert all(e.get_xdata("ARQUITECT")[0].value==sha(raw) and e.get_xdata("ARQUITECT")[1].value==beam for e in d.modelspace())
        with fitz.open(stream=f.read("specialty.pdf"),filetype="pdf") as pdf:
            assert len(pdf)==1 and "BORRADOR DOCUMENTAL" in pdf[0].get_text() and "REV UNVERIFIED" in pdf[0].get_text()


@pytest.mark.asyncio
async def test_actual_dedicated_specialty_large_source_and_ordinary_limit():
    raw,cfg,beam=fixture(pad=True)
    with pytest.raises(ValueError,match="16 MB"):geometry(raw,{"mode":"section","z":.3})
    async with client(create_app(DIGEST,enable_specialty=True)) as c:
        r=await c.post(BASE+"/storeys",content=raw,headers=head(raw))
        assert r.status_code==200,r.text
        assert r.json()["source"]["sha256"]==sha(raw)
        assert r.json()["model_scope"]["uncontained"]==1
        r=await c.post(BASE+"/generate",content=raw,headers=head(raw,cfg))
        assert r.status_code==200,r.text
        assert r.headers["Cache-Control"]=="no-store" and r.headers["Content-Type"]=="application/zip"
        package(r.content,raw,cfg,beam)


@pytest.mark.asyncio
async def test_disabled_auth_source_frame_and_scope_before_worker(monkeypatch):
    async def never():
        pytest.fail("unauthorized/invalid headers body read");yield b""
    monkeypatch.setattr(draft,"run",lambda *_:pytest.fail("worker invoked"))
    b=b"x"
    for app,h,status in [(create_app(DIGEST),head(b),404),(create_app(None,enable_specialty=True),head(b),404),
                         (create_app(DIGEST,enable_specialty=True),head(b,Authorization="Bearer bad"),403),
                         (create_app(DIGEST,enable_specialty=True),head(b,Host="example.org"),403)]:
        async with client(app) as c:assert (await c.post(BASE+"/storeys",content=never(),headers=h)).status_code==status
    async with client(create_app(DIGEST,enable_specialty=True)) as c:
        assert (await c.post(BASE+"/generate",content=never(),headers=head(b,{"schema":draft.SCHEMA}))).status_code==400
        assert (await c.post(BASE+"/storeys",content=b"x",headers=head(b"xy"))).status_code==400
        assert (await c.post(BASE+"/storeys",content=b"xy",headers=head(b"x"))).status_code==400
    monkeypatch.setattr(core,"capacity_check",lambda:False)
    async with client(create_app(DIGEST,enable_specialty=True,recheck_capacity=True)) as c:
        assert (await c.post(BASE+"/storeys",content=never(),headers=head(b))).status_code==503


def test_wrong_hash_guid_and_scale_fail_closed():
    raw,cfg,_=fixture()
    with pytest.raises(ValueError,match="SHA"):draft.run("A.ifc",raw,"0"*64,cfg)
    with pytest.raises(ValueError,match="Nivel IFC exacto"):draft.run("A.ifc",raw,sha(raw),{**cfg,"storey_step_id":999999})
    with pytest.raises(ValueError,match="alcance exclusivo"):draft.run("A.ifc",raw,sha(raw),{**cfg,"confirm_explicit_storey_scope":False})


@pytest.mark.asyncio
async def test_autonomous_capacity_loss_keeps_shared_gate_until_worker_exit(monkeypatch):
    ok=threading.Event();ok.set()
    entered=threading.Event();cancelled=threading.Event();leave=threading.Event()
    monkeypatch.setattr(core,"capacity_check",ok.is_set)
    monkeypatch.setattr(draft,"CAPACITY_POLL",.025)
    def slow(_name,_blob,_sha,_config,event):
        entered.set();assert event.wait(3);cancelled.set();assert leave.wait(3)
        raise ValueError("cancelled")
    monkeypatch.setattr(draft,"run",slow)
    async with client(create_app(DIGEST,enable_specialty=True,enable_jobs=True,recheck_capacity=True)) as c:
        task=asyncio.create_task(c.post(BASE+"/storeys",content=b"x",headers=head(b"x")))
        try:
            assert await asyncio.to_thread(entered.wait,2)
            ok.clear();assert await asyncio.to_thread(cancelled.wait,2)
            ok.set()
            assert (await c.post(INSPECT,content=b"x",headers=headers(1))).status_code==429
        finally:leave.set()
        assert (await task).status_code==503


@pytest.mark.asyncio
async def test_external_task_cancel_signals_worker_and_drops_no_partial_zip(monkeypatch):
    entered=threading.Event();cancelled=threading.Event();leave=threading.Event()
    def slow(_name,_blob,_sha,_config,event):
        entered.set();assert event.wait(3);cancelled.set();assert leave.wait(3)
        raise ValueError("cancelled")
    monkeypatch.setattr(draft,"run",slow)
    async with client(create_app(DIGEST,enable_specialty=True)) as c:
        task=asyncio.create_task(c.post(BASE+"/storeys",content=b"x",headers=head(b"x")))
        try:
            assert await asyncio.to_thread(entered.wait,2)
            task.cancel()
            assert await asyncio.to_thread(cancelled.wait,2)
            assert (await c.post(INSPECT,content=b"x",headers=headers(1))).status_code==429
        finally:leave.set()
        with pytest.raises(asyncio.CancelledError):await task


@pytest.mark.asyncio
async def test_normal_api_no_specialty_route():
    from main import app
    async with client(app) as c:assert (await c.post(BASE+"/storeys",content=b"x",headers=head(b"x"))).status_code==404


def test_independent_all_lines_pdf_source_and_cli_digest():
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
    from benchmark_large_specialty_draft import verify_package
    from large_specialty_client import validate_package
    raw,cfg,_=fixture();z=draft.run("A.ifc",raw,sha(raw),cfg)
    result=verify_package(z,raw,cfg)
    assert result["dxf_lines_rechecked"]==result["pdf_lines_rechecked"]==4
    assert result["source_elements_spot_checked"]==1 and not result["professional_approval"]
    validate_package(z,sha(raw),cfg)
    with pytest.raises(ValueError):validate_package(z,"0"*64,cfg)


def test_operator_alias_cannot_replace_actual_ifc_storey_title():
    raw,cfg,_=fixture();cfg={**cfg,"level":"Incorrect alias L2"}
    z=draft.run("A.ifc",raw,sha(raw),cfg)
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        m=json.loads(f.read("manifest.json"))
        assert m["operator_level_alias"]=="Incorrect alias L2" and m["displayed_ifc_level"]=="L1"
        with fitz.open(stream=f.read("specialty.pdf"),filetype="pdf") as d:
            text=d[0].get_text()
            assert "Incorrect alias L2" not in text and "ESTRUCTURA | L1" in text
            assert f'IFC STEP {cfg["storey_step_id"]}' in text and sha(raw)[:12] in text


def test_actual_loopback_operator_specialty_socket():
    import socket,time,uvicorn,httpx
    raw,cfg,beam=fixture()
    app=create_app(DIGEST,enable_specialty=True)
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,proxy_headers=False,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        deadline=time.monotonic()+5
        while not server.started and time.monotonic()<deadline:time.sleep(.01)
        assert server.started
        with httpx.Client(base_url=f"http://127.0.0.1:{port}",trust_env=False,timeout=45) as c:
            assert c.post(BASE+"/storeys",content=raw,headers=head(raw,Authorization="Bearer bad")).status_code==403
            assert c.post(BASE+"/storeys",content=raw,headers=head(raw,**{"X-Forwarded-For":"127.0.0.1"})).status_code==403
            r=c.post(BASE+"/storeys",content=raw,headers=head(raw));assert r.status_code==200,r.text
            r=c.post(BASE+"/generate",content=raw,headers=head(raw,cfg));assert r.status_code==200,r.text
            assert r.headers["Content-Disposition"]=='attachment; filename="specialty-draft.zip"'
            package(r.content,raw,cfg,beam)
    finally:
        server.should_exit=True;thread.join(timeout=5)
        assert not thread.is_alive()
