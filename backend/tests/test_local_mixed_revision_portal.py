"""Actual bounded nested comparison worker, framing and shared local admission."""
import asyncio
import copy
import json
import os
from pathlib import Path
import signal
import sys
import threading
import time

import pytest

from app.core import mixed_revision_transport as transport, drawing_production_work_order as work
from app.core import ifc_runtime as runtime
from app import local_work_order_portal as portal
from app.local_mixed_revision_portal import ROUTE,HEADER
from test_local_work_order_portal import DIGEST,PORT,BASE,TOKEN,client,frame as doc_frame
from test_documentary_work_order import lumen
from test_mixed_plan_revision import labelled,bundle,revise,pair

ROOT=Path(__file__).resolve().parents[2]

@pytest.fixture(scope="module")
def revisions():
    args,ids,_=labelled(False);a=bundle(args);b=revise(a,ids,shift_gear=True,tag=True)
    raw=pair(a,b)
    def pins(x):
        return {k:{"name":x[k+"_name"] if k in ("source","template") else k+".json",**work.ident(x[k])} for k in transport.KEYS}
    m={"schema":transport.SCHEMA,"prior":pins(a),"current":pins(b),"pairing_raw":work.ident(raw)}
    meta=work.canonical(m);parts=[x[k] for x in (a,b) for k in transport.KEYS]
    return meta,raw,parts

def frame(revisions):
    meta,pairing,parts=revisions;body=b"".join((meta,pairing,*parts))
    return body,{"authorization":"Bearer "+TOKEN,"origin":BASE,"content-type":"application/octet-stream",HEADER:str(len(meta))}

@pytest.mark.asyncio
async def test_actual_original_comparison_and_rehashed_wrong_report(revisions):
    body,h=frame(revisions)
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        r=await c.post(ROUTE,content=body,headers=h);assert r.status_code==200,r.text
        assert r.headers["cache-control"]=="no-store" and r.headers["content-type"].startswith("application/json")
    meta,pb,parts=revisions;m,_=transport.pins(meta);p=transport.pairing_check(pb,m)
    raw=r.content;v=json.loads(raw)
    assert v["counts"]["comparable_selected_scope_pairs"]==2
    assert all(v[k] is False for k in transport.FLAGS)
    assert any(o["status"]=="changed_observed_selected_endpoints" for x in v["view_pairs"] for o in x["selected_rows"])
    assert transport.verify_report(raw,m,p,[parts[5],parts[11]],[parts[1],parts[7]])==raw
    for change in (lambda x:x["prior"]["source"].update(sha256="f"*64),
                   lambda x:x.update(professional_approval=True),
                   lambda x:x["view_pairs"][0].update(prior_view_id="other"),
                   lambda x:x["counts"].update(paired_views=True),
                   lambda x:x["view_pairs"][0]["prior_scope"].update(unit_semantics_sha256="f"*64),
                   lambda x:x["view_pairs"][0]["prior_scope"]["storey_placement_witness"]["chain"][0].update(local_placement_step_id="NOT-STEP"),
                   lambda x:x["prior"].update(storey_placement_witness_sha256="f"*64),
                   lambda x:x["prior"].update(storey_placement_witness_sha256=None),
                   lambda x:next(v for v in x["view_pairs"] if v["selected_rows"])["selected_rows"][0].update(status="INVENTED")):
        x=copy.deepcopy(v);change(x);x["report_sha256"]=transport.op.native.proposal_id({k:y for k,y in x.items() if k!="report_sha256"})
        with pytest.raises(ValueError):transport.verify_report(work.canonical(x),m,p,[parts[5],parts[11]],[parts[1],parts[7]])

@pytest.mark.asyncio
async def test_guard_caps_pins_pairing_no_worker(revisions,monkeypatch):
    body,h=frame(revisions);meta,pb,parts=revisions
    def forbidden(*_args,**_kw):pytest.fail("Invalid comparison entered worker")
    monkeypatch.setattr(transport,"run",forbidden)
    async with client(portal.create_app(None,port=PORT)) as c:
        assert (await c.post(ROUTE,content=body,headers=h)).status_code==404
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        for hdr in ({**h,"origin":"http://evil.invalid"},{**h,"host":"evil.invalid"},{**h,"authorization":"Bearer "+"B"*43},{**h,"x-forwarded-for":"127.0.0.1"}):
            assert (await c.post(ROUTE,content=body,headers=hdr)).status_code==403
        for hdr,code in (({**h,"x-confirmation-sha256":"a"*64},400),({**h,"x-order-length":"1"},400),
                         ({**h,"transfer-encoding":"chunked"},400),({**h,"content-encoding":"gzip"},400),
                         ({**h,"content-length":str(transport.MAX_TOTAL+1)},413)):
            assert (await c.post(ROUTE,content=body,headers=hdr)).status_code==code
        tampered=bytearray(body);tampered[len(meta)+len(pb)]^=1
        assert (await c.post(ROUTE,content=bytes(tampered),headers=h)).status_code==422
        m=json.loads(meta);m["prior"]["source"]["bytes"]=transport.op.CAPS["source"];m["current"]["source"]["bytes"]=transport.op.CAPS["source"]
        b=work.canonical(m)
        assert (await c.post(ROUTE,content=b+b"x",headers={**h,HEADER:str(len(b))})).status_code==413
        p=json.loads(pb);p["view_pairs"]=[];bad=work.canonical(p);m=json.loads(meta);m["pairing_raw"]=work.ident(bad);b=work.canonical(m)
        assert (await c.post(ROUTE,content=b+bad+b"".join(parts),headers={**h,HEADER:str(len(b))})).status_code==422
        doc,dh=doc_frame(*lumen())
        for path in ("/plan","/execute","/compose-preview","/compose","/drawing-plan","/drawing-execute",
                     "/drawing-inventory","/drawing-compose-preview","/drawing-compose","/mixed-drawing-plan",
                     "/mixed-drawing-execute","/mixed-inventory","/mixed-compose-preview","/mixed-compose","/source-readiness"):
            r=await c.post(path,content=doc,headers={**dh,HEADER:"1"})
            # Every actual mounted POST must reject the foreign revision header.
            assert r.status_code==400,(path,r.status_code)

# A real nested process in the dedicated group, delayed coordinator exit to
# test cancellation admission. Only this TEST fixture writes PID markers.
def slow_group(tmp_path,delay=.25):
    pid_file=tmp_path/"nested-pid";backend=str(ROOT/"backend")
    child=f"import os,time,pathlib;pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid())+' '+str(os.getppid())+' '+str(os.getpgrp()));time.sleep(60)"
    code=f"""
import sys,os,signal,threading,time
sys.path.insert(0,{backend!r})
from app.core.ifc_runtime import _capture_worker,local_comparison_group,IFCWorkerError
cancel=threading.Event()
signal.signal(signal.SIGTERM,lambda *_:cancel.set())
try:
 with local_comparison_group(cancel):
  _capture_worker([sys.executable,'-E','-s','-B','-c',{child!r}],b'',60,100)
except IFCWorkerError:
 time.sleep({delay})
"""
    return [sys.executable,"-E","-s","-B","-c",code],pid_file

def no_pid(pid):
    with pytest.raises(ProcessLookupError):os.kill(pid,0)

def test_outer_timeout_reaps_actual_nested_child(tmp_path):
    command,pid_file=slow_group(tmp_path)
    start=time.monotonic()
    with pytest.raises(runtime.IFCWorkerError):runtime._capture_worker(command,b'',2.5,100,graceful_group=True)
    assert time.monotonic()-start<6 and pid_file.exists()
    child,parent,group=map(int,pid_file.read_text().split());assert child!=parent==group
    no_pid(child);no_pid(parent)

@pytest.mark.asyncio
async def test_cross_mode_busy_through_actual_worker_cancel_and_reap(revisions,tmp_path,monkeypatch):
    command,pid_file=slow_group(tmp_path,.5);body,h=frame(revisions);doc,dh=doc_frame(*lumen())
    def held(a,b,c,event):
        try:runtime._capture_worker(command,b'',20,100,cancel_event=event,graceful_group=True)
        except runtime.IFCWorkerError:raise ValueError("cancelled")
    monkeypatch.setattr(transport,"run",held)
    monkeypatch.setattr(portal,"_run",lambda *_:(b"{}","application/json"))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        t=asyncio.create_task(c.post(ROUTE,content=body,headers=h))
        try:
            for _ in range(300):
                if pid_file.exists():break
                await asyncio.sleep(.01)
            assert pid_file.exists()
            child,parent,group=map(int,pid_file.read_text().split());assert parent==group
            assert (await c.post("/plan",content=doc,headers=dh)).status_code==429
            t.cancel();await asyncio.sleep(.05)
            assert not t.done() and (await c.post("/plan",content=doc,headers=dh)).status_code==429
            with pytest.raises(asyncio.CancelledError):await t
            no_pid(child);no_pid(parent)
            assert (await c.post("/plan",content=doc,headers=dh)).status_code==200
        finally:
            if not t.done():
                t.cancel()
                with pytest.raises(asyncio.CancelledError):await t

def children(pid):
    # Some restricted Linux runtimes omit /proc/<pid>/task/*/children.
    # Read only process parent IDs from the local proc namespace, then
    # inspect command line exclusively for this test's own direct children.
    out=set()
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():continue
        try:
            fields=(d/"stat").read_text().rsplit(")",1)[1].split()
            if int(fields[1])==pid:out.add(int(d.name))
        except (FileNotFoundError,PermissionError,ProcessLookupError,ValueError,IndexError):pass
    return out

def comparison_tree():
    for pid in children(os.getpid()):
        try:cmd=(Path("/proc")/str(pid)/"cmdline").read_bytes()
        except FileNotFoundError:continue
        if b"mixed_revision_portal_worker.py" in cmd:
            nested=children(pid)
            if nested:return pid,nested
    return None,None

def scope_for(body,h):
    return {"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":"POST","scheme":"http","path":ROUTE,
        "raw_path":ROUTE.encode(),"query_string":b"","client":("127.0.0.1",1),"server":("127.0.0.1",PORT),
        "headers":[(b"host",f"127.0.0.1:{PORT}".encode()),(b"content-length",str(len(body)).encode()),
                   *[(k.encode(),v.encode()) for k,v in h.items()]]}

@pytest.mark.asyncio
async def test_partial_revision_upload_disconnect_releases_admission_without_worker(revisions,monkeypatch):
    body,h=frame(revisions);doc,dh=doc_frame(*lumen());app=portal.create_app(DIGEST,port=PORT)
    entered=asyncio.Event();disconnected=asyncio.Event();sent=[];read=False
    def forbidden(*_args,**_kw):pytest.fail("Partial revision upload entered coordinator")
    monkeypatch.setattr(transport,"run",forbidden)
    monkeypatch.setattr(portal,"_run",lambda *_:(b"{}","application/json"))
    async def receive():
        nonlocal read
        if not read:
            read=True
            return {"type":"http.request","body":body[:len(revisions[0])+len(revisions[1])+1],"more_body":True}
        entered.set();await disconnected.wait();return {"type":"http.disconnect"}
    async def send(m):sent.append(m)
    task=asyncio.create_task(app(scope_for(body,h),receive,send))
    try:
        await asyncio.wait_for(entered.wait(),3)
        async with client(app) as c:assert (await c.post("/plan",content=doc,headers=dh)).status_code==429
        disconnected.set();await asyncio.wait_for(task,3);assert sent[0]["status"]==400
        async with client(app) as c:assert (await c.post("/plan",content=doc,headers=dh)).status_code==200
    finally:
        disconnected.set()
        if not task.done():
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task


@pytest.mark.asyncio
async def test_actual_comparison_disconnect_reaps_real_native_worker_tree(revisions,monkeypatch):
    body,h=frame(revisions);doc,dh=doc_frame(*lumen())
    app=portal.create_app(DIGEST,port=PORT);disconnected=asyncio.Event();sent=[];read=False
    monkeypatch.setattr(portal,"_run",lambda *_:(b"{}","application/json"))
    async def receive():
        nonlocal read
        if not read:read=True;return {"type":"http.request","body":body,"more_body":False}
        await disconnected.wait();return {"type":"http.disconnect"}
    async def send(m):sent.append(m)
    task=asyncio.create_task(app(scope_for(body,h),receive,send))
    try:
        for _ in range(500):
            parent,nested=comparison_tree()
            if parent:break
            await asyncio.sleep(.01)
        assert parent and nested,"Actual comparison never entered nested source worker"
        async with client(app) as c:assert (await c.post("/plan",content=doc,headers=dh)).status_code==429
        disconnected.set();await asyncio.wait_for(task,timeout=8)
        assert sent[0]["status"]==400
        no_pid(parent)
        for pid in nested:no_pid(pid)
        async with client(app) as c:assert (await c.post("/plan",content=doc,headers=dh)).status_code==200
    finally:
        disconnected.set()
        if not task.done():
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task

@pytest.mark.asyncio
async def test_comparison_gate_retained_during_response_send(revisions,monkeypatch):
    body,h=frame(revisions);doc,dh=doc_frame(*lumen());app=portal.create_app(DIGEST,port=PORT)
    entered=asyncio.Event();release=asyncio.Event();read=False
    monkeypatch.setattr(transport,"run",lambda *_:b"{}")
    monkeypatch.setattr(portal,"_run",lambda *_:(b"{}","application/json"))
    async def receive():
        nonlocal read
        if not read:read=True;return {"type":"http.request","body":body,"more_body":False}
        await asyncio.Future()
    async def send(m):
        if m["type"]=="http.response.body":entered.set();await release.wait()
    task=asyncio.create_task(app(scope_for(body,h),receive,send))
    try:
        await asyncio.wait_for(entered.wait(),timeout=5)
        async with client(app) as c:assert (await c.post("/plan",content=doc,headers=dh)).status_code==429
    finally:release.set();await task
    async with client(app) as c:assert (await c.post("/plan",content=doc,headers=dh)).status_code==200
