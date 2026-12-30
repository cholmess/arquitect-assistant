"""Read-only mixed composition transport is local and shares admission."""
import asyncio,json,threading
import pytest
from app import local_work_order_portal as portal,local_mixed_composer_portal as mixed
from app.core import mixed_native_composer as composer
from test_local_work_order_portal import client,DIGEST,PORT,BASE,TOKEN,frame as doc_frame
from test_documentary_work_order import lumen
from test_declared_ifc_native import data
from test_local_readiness_portal import frame as readiness_frame
from test_office_source_readiness import entry as readiness_entry
from app.core import office_source_readiness as readiness

@pytest.fixture(scope="module")
def frame():
    name,blob,_,_,tpl,_=data(False)[0];template="office.dxf"
    spec={"source":name,"template":template,"include_tag_catalog":False,"flat_selection":None,"combined_selection":None}
    a=composer.work.canonical(spec);b=composer.work.canonical([{"name":name,**composer.work.ident(blob)},{"name":template,**composer.work.ident(tpl)}])
    body=a+b+blob+tpl;headers={"authorization":"Bearer "+TOKEN,"origin":BASE,"content-type":"application/octet-stream",
                             mixed.HEADERS[0]:str(len(a)),mixed.HEADERS[1]:str(len(b))}
    return body,headers,len(a)+len(b)


@pytest.mark.asyncio
async def test_guard_frames_exact_pins_and_mode_exclusion(frame,monkeypatch):
    body,h,offset=frame
    monkeypatch.setattr(mixed,"worker",lambda *args:pytest.fail("Invalid request entered mixed composer"))
    async with client(portal.create_app(None,port=PORT)) as c:
        assert (await c.post("/mixed-inventory",content=body,headers=h)).status_code==404
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        for bad in ({"origin":"http://evil.invalid"},{"authorization":"Bearer "+"B"*43},{"host":"other.invalid"},{"x-forwarded-for":"127.0.0.1"}):
            assert (await c.post("/mixed-inventory",content=body,headers={**h,**bad})).status_code==403
        for bad,status in ({"x-plan-length":"1"},400),({"x-confirmation-sha256":"f"*64},400),({"x-order-length":"1"},400),({"x-view-recipe-length":"1"},400),({"x-drawing-spec-length":"1"},400),({"x-readiness-manifest-length":"1"},400),({"content-encoding":"gzip"},400),({"content-length":str(64*1024*1024)},413):
            assert (await c.post("/mixed-inventory",content=body,headers={**h,**bad})).status_code==status
        assert (await c.post("/mixed-compose",content=body,headers=h)).status_code==400
        assert (await c.post("/mixed-inventory",content=body[:-1],headers={**h,"content-length":str(len(body))})).status_code==400
        assert (await c.post("/mixed-inventory",content=body+b"x",headers={**h,"content-length":str(len(body)+1)})).status_code==400
        changed=body[:offset]+bytes([body[offset]^1])+body[offset+1:]
        assert (await c.post("/mixed-inventory",content=changed,headers=h)).status_code==422
        for path in ("/plan","/drawing-plan","/drawing-inventory","/mixed-drawing-plan","/compose-preview","/source-readiness"):
            assert (await c.post(path,content=body,headers=h)).status_code==400


@pytest.mark.asyncio
async def test_cross_mode_admission_cancel_and_response_send(frame,monkeypatch):
    body,h,_=frame;dr,df=lumen();db,dh=doc_frame(dr,df);started=threading.Event();release=threading.Event()
    rb,rh,*_=readiness_frame([readiness_entry("missing.csv")],{})
    def held(*args):started.set();assert release.wait(10);return b"{}"
    monkeypatch.setattr(mixed,"worker",held);monkeypatch.setattr(portal,"_run",lambda *args:pytest.fail("Admission released early"))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        task=asyncio.create_task(c.post("/mixed-inventory",content=body,headers=h))
        try:
            for _ in range(200):
                if started.is_set():break
                await asyncio.sleep(.01)
            assert started.is_set()
            assert (await c.post("/plan",content=db,headers=dh)).status_code==429
            assert (await c.post("/source-readiness",content=rb,headers=rh)).status_code==429
            task.cancel();await asyncio.sleep(.05);assert not task.done()
            assert (await c.post("/plan",content=db,headers=dh)).status_code==429
            assert (await c.post("/source-readiness",content=rb,headers=rh)).status_code==429
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task
    monkeypatch.setattr(mixed,"worker",lambda *args:b"{}")
    app=portal.create_app(DIGEST,port=PORT);entered=asyncio.Event();sent=asyncio.Event()
    scope={"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":"POST","scheme":"http","path":"/mixed-inventory",
           "raw_path":b"/mixed-inventory","query_string":b"","client":("127.0.0.1",1),"server":("127.0.0.1",PORT),
           "headers":[(b"host",f"127.0.0.1:{PORT}".encode()),(b"content-length",str(len(body)).encode()),*[(k.encode(),v.encode()) for k,v in h.items()]]}
    async def receive():return {"type":"http.request","body":body,"more_body":False}
    async def send(message):
        if message["type"]=="http.response.body":entered.set();await sent.wait()
    task=asyncio.create_task(app(scope,receive,send))
    try:
        await asyncio.wait_for(entered.wait(),3)
        async with client(app) as c:assert (await c.post("/plan",content=db,headers=dh)).status_code==429
    finally:sent.set();await task
    async with client(app) as c:assert (await c.post("/mixed-inventory",content=body,headers=h)).status_code==200

def test_no_main_mixed_composer_mount():
    from main import app
    # FastAPI now retains included routers lazily. Test the exposed HTTP
    # boundary rather than relying on private router objects having .path.
    from fastapi.testclient import TestClient
    with TestClient(app) as client:
        for path in ('/mixed-inventory','/mixed-compose','/mixed-compose-preview','/mixed-compose.js'):
            assert path not in app.openapi()["paths"]
            assert client.get(path).status_code == 404
            assert client.post(path).status_code == 404

@pytest.mark.asyncio
async def test_readiness_holds_shared_mixed_composition_admission(frame,monkeypatch):
    body,h,_=frame;rb,rh,*_=readiness_frame([readiness_entry("missing.csv")],{})
    entered,release=threading.Event(),threading.Event()
    def hold(*args):entered.set();assert release.wait(10);return b"{}"
    monkeypatch.setattr(readiness,"browser_report",hold)
    monkeypatch.setattr(mixed,"worker",lambda *args:pytest.fail("Mixed composer entered during readiness"))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        task=asyncio.create_task(c.post("/source-readiness",content=rb,headers=rh))
        try:
            for _ in range(200):
                if entered.is_set():break
                await asyncio.sleep(.01)
            assert entered.is_set()
            assert (await c.post("/mixed-inventory",content=body,headers=h)).status_code==429
            task.cancel();await asyncio.sleep(.05);assert not task.done()
            assert (await c.post("/mixed-inventory",content=body,headers=h)).status_code==429
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task
