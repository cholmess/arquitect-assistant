import asyncio
import hashlib
import json
import os
from pathlib import Path
import struct

import httpx
import pytest

from app import local_large_selected_portal as portal
from app.core import large_selected_portal_transport as tr, drawing_production_work_order as work
from app.core import large_selected_ifc_native as op, ifc_runtime as runtime
from app.core.cad_revision import proposal_id
from test_large_selected_ifc_native import inputs
from test_local_mixed_revision_portal import slow_group, no_pid, children

PORT=8766
TOKEN="a"*43
DIGEST=hashlib.sha256(TOKEN.encode()).hexdigest()
BASE=f"http://127.0.0.1:{PORT}"
NAMES={"source":"Source selections.ifc","inventory":"inventory.json","declaration":"declaration.json",
       "template":"paper.dxf","recipe":"recipe.json","plan":"plan.json","archive":"archive.zip","request":"request.json"}


@pytest.fixture(scope="module")
def fixture():
    args,_,_=inputs(True)
    name,source,inventory,declaration,template,recipe=args
    assert name==NAMES["source"] and len(source)>16*1024**2
    return dict(zip(tr.BASE,args[1:]))


def frame(mode,parts,confirmation=None):
    m={"schema":tr.SCHEMA,"parts":{k:{"name":NAMES[k],**work.ident(parts[k])} for k in tr.PARTS[mode]}}
    if confirmation is not None:m["confirmation_sha256"]=confirmation
    meta=work.canonical(m)
    return b"".join([meta,*(parts[k] for k in tr.PARTS[mode])]),headers(meta)


def headers(meta):
    return {"authorization":"Bearer "+TOKEN,"origin":BASE,"content-type":"application/octet-stream",tr.HEADER:str(len(meta))}


def client(app,peer="127.0.0.1",base=BASE):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=(peer,123)),base_url=base)


@pytest.mark.asyncio
async def test_actual_oversize_selected_native_roundtrip(fixture,monkeypatch):
    app=portal.create_app(DIGEST,port=PORT)
    async with client(app) as c:
        async def post(mode,parts,confirmation=None):
            b,h=frame(mode,parts,confirmation)
            r=await c.post("/"+mode,content=b,headers=h)
            assert r.status_code==200,(mode,r.text[:200])
            assert r.headers["cache-control"]=="no-store"
            return r.content
        parts=dict(fixture)
        inventory=await post("inventory",parts)
        assert inventory==parts["inventory"]
        catalog=json.loads(await post("template-inventory",parts))
        assert catalog["source_sha256"]==work.ident(parts["template"])["sha256"]
        request=json.loads(parts["recipe"])["native_titleblock"]["request"]
        preview=json.loads(await post("template-preview",{**parts,"request":work.canonical(request)}))
        assert preview["confirmation_sha256"]==json.loads(parts["recipe"])["native_titleblock"]["confirmation_sha256"]
        raw=await post("plan",parts);plan=json.loads(raw)
        assert plan["status"]=="ready_for_exact_selected_native_confirmation"
        parts["plan"]=raw;confirm=plan["confirmation_sha256"]
        rendered=await post("execute",parts,confirm)
        receipt,archive=tr._split_execute(rendered)
        parts["archive"]=archive
        assert await post("verify",parts,confirm)==receipt
        r=json.loads(receipt)
        assert r["counts"]=={"verified_sheets":1,"verified_artifacts":2,"source_tagged_segments":8}
        assert r["source_plan_reproduced"] and not r["professional_approval"]
        m,_=tr.pins("verify",frame("verify",parts,confirm)[0].split(parts["source"],1)[0])
        changed=dict(r);changed["professional_approval"]=True
        changed["receipt_sha256"]=proposal_id({k:v for k,v in changed.items() if k!="receipt_sha256"})
        with pytest.raises(ValueError):tr.check_response("verify",work.canonical(changed),m,parts)
        forged=json.loads(raw)
        forged["geometry_proof"]["counts"]["unselected"]-=1
        forged["geometry_proof"]["proof_sha256"]=proposal_id({k:v for k,v in forged["geometry_proof"].items() if k!="proof_sha256"})
        forged["geometry_proof_raw"]=work.ident(work.canonical(forged["geometry_proof"]))
        forged["confirmation_sha256"]=proposal_id({k:v for k,v in forged.items() if k!="confirmation_sha256"})
        forged=work.canonical(forged)
        planmeta,_=tr.pins("plan",frame("plan",parts)[0].split(parts["source"],1)[0])
        with pytest.raises(ValueError):tr.check_response("plan",forged,planmeta,parts)
        for mutate in [
            lambda obj:obj.update(limitations=["Whole level verified"]),
            lambda obj:obj["sheets"][0].update(extent_m=[3,1,0,0]),
            lambda obj:obj["sheets"][0].update(professional_approval=True),
            lambda obj:obj["sheets"][0]["native_component"].update(viewport_rect_mm=[0,0,1,1]),
            lambda obj:obj["sheets"][0]["native_component"].update(view_center_m=[1e6,1e6]),
        ]:
            bad=json.loads(raw);mutate(bad)
            bad["confirmation_sha256"]=proposal_id({k:v for k,v in bad.items() if k!="confirmation_sha256"})
            with pytest.raises(ValueError):tr.check_response("plan",work.canonical(bad),planmeta,parts)
        def forbidden(*_a,**_kw):pytest.fail("Stale original/confirmation reached coordinator")
        monkeypatch.setattr(tr,"_capture_worker",forbidden)
        for stale,token in [({**parts,"source":parts["source"]+b" "},confirm),(parts,"0"*64)]:
            b,h=frame("execute",stale,token)
            assert (await c.post("/execute",content=b,headers=h)).status_code==422


@pytest.mark.asyncio
async def test_guard_caps_stale_before_worker(fixture,monkeypatch):
    app=portal.create_app(DIGEST,port=PORT);body,h=frame("inventory",fixture)
    def forbidden(*_):pytest.fail("Hostile/stale input reached coordinator")
    monkeypatch.setattr(tr,"run",forbidden)
    async with client(portal.create_app(None,port=PORT)) as c:
        assert (await c.post("/inventory",content=body,headers=h)).status_code==404
    async with client(app,peer="10.0.0.2") as c:
        assert (await c.post("/inventory",content=body,headers=h)).status_code==403
    async with client(app,base="https://127.0.0.1:8766") as c:
        assert (await c.post("/inventory",content=body,headers=h)).status_code==403
    async with client(app) as c:
        for altered in [
            {"origin":"http://attacker.example"},{"host":"localhost:8766"},{"authorization":"Bearer "+"b"*43},
            {"forwarded":"for=127.0.0.1"},{"x-forwarded-for":"127.0.0.1"},{"cookie":"old=1"},
        ]:
            assert (await c.post("/inventory",content=body,headers={**h,**altered})).status_code==403
        for altered in [{"content-encoding":"gzip"},{"transfer-encoding":"chunked"},{"x-mixed-revision-meta-length":"1"}]:
            assert (await c.post("/inventory",content=body,headers={**h,**altered})).status_code==400
        assert (await c.post("/inventory?token=wrong",content=body,headers=h)).status_code==403
        assert (await c.post("/drawing-plan",content=body,headers=h)).status_code==404
        assert (await c.post("/inventory",content=b"x",headers={**h,"content-length":str(tr.MAX_TOTAL+1)})).status_code==413
        assert (await c.post("/inventory",content=body[:-1]+b"x",headers=h)).status_code==422
        assert (await c.post("/inventory",content=body[:-1],headers={**h,"content-length":str(len(body))})).status_code==400
        meta=work.canonical({"schema":tr.SCHEMA,"parts":{"source":{"name":NAMES["source"],"bytes":op.MAX_SOURCE+1,"sha256":"a"*64}}})
        assert (await c.post("/inventory",content=meta+b"x",headers=headers(meta))).status_code==413
        dup=b'{"schema":"large-selected-local-inputs/v1","schema":"large-selected-local-inputs/v1","parts":{}}'
        assert (await c.post("/inventory",content=dup+b"x",headers=headers(dup))).status_code==422


def scope_for(mode,body,h):
    path="/"+mode
    return {"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":"POST","scheme":"http","path":path,
            "raw_path":path.encode(),"query_string":b"","client":("127.0.0.1",1),"server":("127.0.0.1",PORT),
            "headers":[(b"host",f"127.0.0.1:{PORT}".encode()),(b"content-length",str(len(body)).encode()),
                       *[(k.encode(),v.encode()) for k,v in h.items()]]}


@pytest.mark.asyncio
async def test_gate_held_through_response_send(fixture,monkeypatch):
    body,h=frame("inventory",fixture);app=portal.create_app(DIGEST,port=PORT)
    entered=asyncio.Event();release=asyncio.Event();read=False
    monkeypatch.setattr(tr,"run",lambda *_:fixture["inventory"])
    async def receive():
        nonlocal read
        if not read:read=True;return {"type":"http.request","body":body,"more_body":False}
        await asyncio.Future()
    async def send(m):
        if m["type"]=="http.response.body":entered.set();await release.wait()
    task=asyncio.create_task(app(scope_for("inventory",body,h),receive,send))
    try:
        await asyncio.wait_for(entered.wait(),8)
        async with client(app) as c:
            assert (await c.post("/inventory",content=body,headers=h)).status_code==429
        release.set();await asyncio.wait_for(task,8)
        async with client(app) as c:
            assert (await c.post("/inventory",content=body,headers=h)).status_code==200
    finally:
        release.set()
        if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)


@pytest.mark.asyncio
async def test_actual_nested_process_cancel_holds_gate_until_reap(fixture,tmp_path,monkeypatch):
    command,pidfile=slow_group(tmp_path,.5);body,h=frame("inventory",fixture)
    app=portal.create_app(DIGEST,port=PORT)
    def held(mode,meta,parts,event):
        try:runtime._capture_worker(command,b"",20,100,cancel_event=event,graceful_group=True)
        except runtime.IFCWorkerError:raise ValueError("cancelled")
    monkeypatch.setattr(tr,"run",held)
    async with client(app) as c:
        t=asyncio.create_task(c.post("/inventory",content=body,headers=h))
        try:
            for _ in range(500):
                if pidfile.exists():break
                await asyncio.sleep(.01)
            assert pidfile.exists()
            child,parent,group=map(int,pidfile.read_text().split());assert parent==group
            t.cancel();await asyncio.sleep(.05)
            assert not t.done() and (await c.post("/inventory",content=body,headers=h)).status_code==429
            with pytest.raises(asyncio.CancelledError):await t
            no_pid(child);no_pid(parent)
            monkeypatch.setattr(tr,"run",lambda *_:fixture["inventory"])
            assert (await c.post("/inventory",content=body,headers=h)).status_code==200
        finally:
            if not t.done():t.cancel();await asyncio.gather(t,return_exceptions=True)


@pytest.mark.asyncio
async def test_actual_inventory_disconnect_reaps_worker_tree(fixture,monkeypatch):
    body,h=frame("inventory",fixture);app=portal.create_app(DIGEST,port=PORT)
    disconnected=asyncio.Event();sent=[];read=False
    async def receive():
        nonlocal read
        if not read:read=True;return {"type":"http.request","body":body,"more_body":False}
        await disconnected.wait();return {"type":"http.disconnect"}
    async def send(m):sent.append(m)
    task=asyncio.create_task(app(scope_for("inventory",body,h),receive,send))
    try:
        parent=None;nested=None
        for _ in range(500):
            for pid in children(os.getpid()):
                try:cmd=(Path("/proc")/str(pid)/"cmdline").read_bytes()
                except FileNotFoundError:continue
                if b"large_selected_portal_worker.py" in cmd and children(pid):
                    parent=pid;nested=children(pid);break
            if parent:break
            await asyncio.sleep(.01)
        assert parent and nested,"Actual selected inventory did not enter nested IFC worker."
        async with client(app) as c:
            assert (await c.post("/inventory",content=body,headers=h)).status_code==429
        disconnected.set();await asyncio.wait_for(task,8)
        assert sent[0]["status"]==400
        no_pid(parent)
        for pid in nested:no_pid(pid)
        monkeypatch.setattr(tr,"run",lambda *_:fixture["inventory"])
        async with client(app) as c:
            assert (await c.post("/inventory",content=body,headers=h)).status_code==200
    finally:
        disconnected.set()
        if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)
