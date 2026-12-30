"""Typed native routes share existing loopback guard/framing/admission."""
import asyncio,copy,json,threading
import pytest
from app import local_work_order_portal as portal,local_mixed_portal as mixed
from app.core import declared_ifc_native as op
from test_declared_ifc_native import data
from test_local_work_order_portal import client,DIGEST,PORT,BASE,TOKEN,frame as documentary_frame
from test_documentary_work_order import lumen
from test_drawing_production_work_order import scenario
from test_local_drawing_composer import inv_frame

@pytest.fixture(scope="module")
def args():return data(False)[0]

def frame(args,plan=None,confirm=None):
    _,s,i,d,t,r=args
    h={"authorization":"Bearer "+TOKEN,"origin":BASE,"content-type":"application/octet-stream",
       "x-view-recipe-length":str(len(r)),"x-view-inventory-length":str(len(i)),"x-view-declaration-length":str(len(d))}
    if plan is not None:h.update({"x-plan-length":str(len(plan)),"x-confirmation-sha256":confirm})
    return r+i+d+s+t+(plan or b""),h

@pytest.mark.asyncio
async def test_mixed_guard_exact_frames_source_pins_and_limits(args,monkeypatch):
    body,h=frame(args);monkeypatch.setattr(mixed,"operate",lambda *a:pytest.fail("Invalid mixed request entered worker"))
    async with client(portal.create_app(None,port=PORT)) as c:
        assert (await c.post("/mixed-drawing-plan",content=body,headers=h)).status_code==404
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        for bad in ({"origin":"http://evil.invalid"},{"authorization":"Bearer "+"B"*43},{"host":"other.invalid"},{"x-forwarded-for":"127.0.0.1"}):
            assert (await c.post("/mixed-drawing-plan",content=body,headers={**h,**bad})).status_code==403
        for bad,status in (({"x-plan-length":"1"},400),({"x-confirmation-sha256":"f"*64},400),({"x-order-length":"1"},400),
                           ({"x-pins-length":"1"},400),({"x-drawing-spec-length":"1"},400),({"content-encoding":"gzip"},400),({"content-length":str(64*1024*1024)},413)):
            assert (await c.post("/mixed-drawing-plan",content=body,headers={**h,**bad})).status_code==status
        assert (await c.post("/mixed-drawing-execute",content=body,headers=h)).status_code==400
        assert (await c.post("/mixed-drawing-plan",content=body[:-1],headers={**h,"content-length":str(len(body))})).status_code==400
        assert (await c.post("/mixed-drawing-plan",content=body+b"extra",headers={**h,"content-length":str(len(body))})).status_code==400
        _,s,i,d,t,r=args;offset=len(r)+len(i)+len(d)
        switched=body[:offset]+bytes([body[offset]^1])+body[offset+1:]
        assert (await c.post("/mixed-drawing-plan",content=switched,headers=h)).status_code==422
        switched=body[:len(r)]+bytes([body[len(r)]^1])+body[len(r)+1:]
        assert (await c.post("/mixed-drawing-plan",content=switched,headers=h)).status_code==422
        for path in ("/plan","/execute","/drawing-plan","/drawing-execute","/compose-preview","/compose","/drawing-inventory","/drawing-compose-preview","/drawing-compose"):
            assert (await c.post(path,content=body,headers=h)).status_code==400

@pytest.mark.asyncio
async def test_mixed_cross_mode_cancel_and_send_hold(args,monkeypatch):
    body,h=frame(args);dr,df=lumen();db,dh=documentary_frame(dr,df)
    _,draw_files=scenario();ib,ih=inv_frame(draw_files)
    start=threading.Event();release=threading.Event()
    def hold(*a):start.set();assert release.wait(10);return b"{}","application/json"
    monkeypatch.setattr(mixed,"operate",hold)
    monkeypatch.setattr(portal,"_run",lambda *a:pytest.fail("Documentary worker entered during mixed admission"))
    monkeypatch.setattr(portal,"_drawing_inventory",lambda *a:pytest.fail("Drawing inventory entered during mixed admission"))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        task=asyncio.create_task(c.post("/mixed-drawing-plan",content=body,headers=h))
        try:
            for _ in range(200):
                if start.is_set():break
                await asyncio.sleep(.01)
            assert start.is_set()
            assert (await c.post("/plan",content=db,headers=dh)).status_code==429
            assert (await c.post("/drawing-inventory",content=ib,headers=ih)).status_code==429
            task.cancel();await asyncio.sleep(.05);assert not task.done()
            assert (await c.post("/plan",content=db,headers=dh)).status_code==429
            assert (await c.post("/drawing-inventory",content=ib,headers=ih)).status_code==429
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task
    monkeypatch.setattr(mixed,"operate",lambda *a:(b"{}","application/json"))
    app=portal.create_app(DIGEST,port=PORT);entered=asyncio.Event();sent=asyncio.Event()
    scope={"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":"POST","scheme":"http","path":"/mixed-drawing-plan",
           "raw_path":b"/mixed-drawing-plan","query_string":b"","client":("127.0.0.1",1),"server":("127.0.0.1",PORT),
           "headers":[(b"host",f"127.0.0.1:{PORT}".encode()),(b"content-length",str(len(body)).encode()),*[(k.encode(),v.encode()) for k,v in h.items()]]}
    async def receive():return {"type":"http.request","body":body,"more_body":False}
    async def send(message):
        if message["type"]=="http.response.body":entered.set();await sent.wait()
    task=asyncio.create_task(app(scope,receive,send))
    try:
        await asyncio.wait_for(entered.wait(),3)
        async with client(app) as c:assert (await c.post("/plan",content=db,headers=dh)).status_code==429
    finally:sent.set();await task
    async with client(app) as c:assert (await c.post("/mixed-drawing-plan",content=body,headers=h)).status_code==200

def test_mixed_local_only():
    from main import app
    # FastAPI now retains included routers lazily. Test the exposed HTTP
    # boundary rather than relying on private router objects having .path.
    from fastapi.testclient import TestClient
    with TestClient(app) as client:
        for path in ('/mixed-drawing-plan','/mixed-drawing-execute','/mixed-drawing.js'):
            assert path not in app.openapi()["paths"]
            assert client.get(path).status_code == 404
            assert client.post(path).status_code == 404



def test_execute_with_receipt_does_not_replay_artifact_worker_twice(monkeypatch):
    calls=[]
    monkeypatch.setattr(op,"confirmed",lambda *args:({"plan":"exact"},["prepared"]))
    monkeypatch.setattr(op,"_render",lambda *args:b"draft")
    def isolated(archive,template,p,raw):
        calls.append((archive,template,p,raw))
        receipt={"source_plan_reproduced":False,"professional_approval":False}
        receipt["receipt_sha256"]=op.proposal_id(receipt)
        return op.work.canonical(receipt)
    monkeypatch.setattr(op,"verify_isolated",isolated)
    args=("model.ifc",b"ifc",b"inventory",b"declaration",b"dxf",b"recipe",b"plan","confirm")
    archive,raw=op.execute_with_receipt(*args)
    receipt=json.loads(raw)
    assert archive==b"draft" and calls==[(b"draft",b"dxf",{"plan":"exact"},b"plan")]
    assert receipt["source_plan_reproduced"] is True and receipt["professional_approval"] is False
    assert receipt["receipt_sha256"]==op.proposal_id({k:v for k,v in receipt.items() if k!="receipt_sha256"})
    calls.clear();assert op.execute(*args)==archive and len(calls)==1
    assert op.verify(*args,archive)==raw and len(calls)==2

@pytest.mark.asyncio
async def test_drawing_inventory_holds_shared_mixed_admission(args,monkeypatch):
    body,h=frame(args);_,draw_files=scenario();ib,ih=inv_frame(draw_files)
    enter=threading.Event();release=threading.Event()
    def held(*a):enter.set();assert release.wait(10);return b"{}"
    monkeypatch.setattr(portal,"_drawing_inventory",held)
    monkeypatch.setattr(mixed,"operate",lambda *a:pytest.fail("Mixed worker entered during drawing inventory"))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        task=asyncio.create_task(c.post("/drawing-inventory",content=ib,headers=ih))
        try:
            for _ in range(200):
                if enter.is_set():break
                await asyncio.sleep(.01)
            assert enter.is_set()
            assert (await c.post("/mixed-drawing-plan",content=body,headers=h)).status_code==429
            task.cancel();await asyncio.sleep(.05);assert not task.done()
            assert (await c.post("/mixed-drawing-plan",content=body,headers=h)).status_code==429
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task



@pytest.mark.asyncio
async def test_optional_labels_transport_exact_shape_no_default(args,monkeypatch):
    r=json.loads(args[-1]);pinned=json.loads(args[3])
    r["literal_tag_labels"]={"schema":op.tag_labels.LABELS,"tag_catalog_sha256":"f"*64,
                            "labels":[{"view_id":pinned["views"][0]["view_id"],"occurrence":pinned["views"][0]["selected_occurrences"][0],"tag":"EXPLICIT","placement":{"mode":"absolute_xy","anchor_m":[0,0]},"height_m":.12}]}
    observed=[]
    def capture(values,*rest):observed.append(values[-1]);return b"{}","application/json"
    monkeypatch.setattr(mixed,"operate",capture)
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        # Transport pins shape only; actual source catalog is validated by
        # the real immutable worker (exercised in browser regression).
        raw=op.work.canonical(r);body,h=frame((*args[:-1],raw))
        assert (await c.post("/mixed-drawing-plan",content=body,headers=h)).status_code==200 and observed==[raw]
        for change in (lambda x:x["literal_tag_labels"].update(labels=[]),
                       lambda x:x["literal_tag_labels"].update(schema="other"),
                       lambda x:x["literal_tag_labels"].update(professional_approval=True),
                       lambda x:x.update(extra_authority=True)):
            bad=copy.deepcopy(r);change(bad);body,h=frame((*args[:-1],op.work.canonical(bad)))
            assert (await c.post("/mixed-drawing-plan",content=body,headers=h)).status_code==422
        assert observed==[raw]
