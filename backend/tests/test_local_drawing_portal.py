"""Same local portal guard and admission for explicit native drawing mode."""
import asyncio,copy,hashlib,threading
import pytest
from app import local_work_order_portal as portal
from app.core import drawing_production_work_order as drawing
from test_drawing_production_work_order import scenario
from test_local_work_order_portal import client,DIGEST,PORT,BASE,TOKEN,frame as doc_frame
from test_documentary_work_order import lumen

def frame(raw,files,plan=None,confirm=None):
    _,entries=drawing.order_inputs(raw)
    body=raw+b''.join(files[e['name']] for e in entries)+(plan or b'')
    headers={'authorization':'Bearer '+TOKEN,'origin':BASE,'content-type':'application/octet-stream','x-order-length':str(len(raw))}
    if plan is not None:headers.update({'x-plan-length':str(len(plan)),'x-confirmation-sha256':confirm})
    return body,headers

@pytest.mark.asyncio
async def test_drawing_guard_framing_and_limits_before_worker(monkeypatch):
    order,files=scenario();raw=drawing.canonical(order);body,h=frame(raw,files)
    monkeypatch.setattr(portal,'_drawing_run',lambda *args:pytest.fail('Invalid drawing request entered worker'))
    async with client(portal.create_app(None,port=PORT)) as c:
        assert (await c.post('/drawing-plan',content=body,headers=h)).status_code==404
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        for headers in ({**h,'origin':'http://evil.invalid'},{**h,'authorization':'Bearer '+'B'*43},{**h,'host':'other.invalid'},{**h,'x-forwarded-for':'127.0.0.1'}):
            assert (await c.post('/drawing-plan',content=body,headers=headers)).status_code==403
        for headers,expected in (({**h,'x-plan-length':'1'},400),({**h,'x-confirmation-sha256':'f'*64},400),({**h,'x-closure-config-length':'1'},400),({**h,'content-encoding':'gzip'},400),({**h,'content-length':str(drawing.MAX_ORDER+portal.MAX_SOURCES+1)},413)):
            assert (await c.post('/drawing-plan',content=body,headers=headers)).status_code==expected
        assert (await c.post('/drawing-execute',content=body,headers=h)).status_code==400
        assert (await c.post('/drawing-plan',content=body[:-1],headers={**h,'content-length':str(len(body))})).status_code==400
        switched=body[:len(raw)]+bytes([body[len(raw)]^1])+body[len(raw)+1:]
        assert (await c.post('/drawing-plan',content=switched,headers=h)).status_code==422
        # Both IFC individually admissible; aggregate >32 MiB because of template.
        large=copy.deepcopy(order)
        for s in large['sources']:s['identity']['bytes']=16*1024*1024
        bigger=drawing.canonical(large)
        assert (await c.post('/drawing-plan',content=bigger+b'x',headers={**h,'x-order-length':str(len(bigger))})).status_code==413

@pytest.mark.asyncio
async def test_cross_mode_admission_held_during_drawing_cancel(monkeypatch):
    order,files=scenario();body,h=frame(drawing.canonical(order),files);dr,df=lumen();db,dh=doc_frame(dr,df)
    start=threading.Event();release=threading.Event()
    def held(*args):start.set();assert release.wait(10);return b'{}','application/json'
    monkeypatch.setattr(portal,'_drawing_run',held);monkeypatch.setattr(portal,'_run',lambda *args:pytest.fail('Documentary worker started during drawing admission'))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        task=asyncio.create_task(c.post('/drawing-plan',content=body,headers=h))
        try:
            for _ in range(200):
                if start.is_set():break
                await asyncio.sleep(.01)
            assert start.is_set()
            assert (await c.post('/plan',content=db,headers=dh)).status_code==429
            task.cancel();await asyncio.sleep(.05);assert not task.done()
            assert (await c.post('/plan',content=db,headers=dh)).status_code==429
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task
        assert (await c.post('/drawing-plan',content=body,headers=h)).status_code==200

@pytest.mark.asyncio
async def test_cross_mode_admission_held_until_drawing_response_send(monkeypatch):
    order,files=scenario();body,h=frame(drawing.canonical(order),files);dr,df=lumen();db,dh=doc_frame(dr,df)
    monkeypatch.setattr(portal,'_drawing_run',lambda *args:(b'{}','application/json'))
    app=portal.create_app(DIGEST,port=PORT);entered=asyncio.Event();release=asyncio.Event()
    scope={'type':'http','asgi':{'version':'3.0'},'http_version':'1.1','method':'POST','scheme':'http','path':'/drawing-plan','raw_path':b'/drawing-plan','query_string':b'','client':('127.0.0.1',1),'server':('127.0.0.1',PORT),'headers':[(b'host',f'127.0.0.1:{PORT}'.encode()),(b'content-length',str(len(body)).encode()),*[(k.encode(),v.encode()) for k,v in h.items()]]}
    async def receive():return {'type':'http.request','body':body,'more_body':False}
    async def send(message):
        if message['type']=='http.response.body':entered.set();await release.wait()
    task=asyncio.create_task(app(scope,receive,send))
    try:
        await asyncio.wait_for(entered.wait(),3)
        async with client(app) as c:assert (await c.post('/plan',content=db,headers=dh)).status_code==429
    finally:release.set();await task
    async with client(app) as c:assert (await c.post('/drawing-plan',content=body,headers=h)).status_code==200

def test_drawing_portal_is_not_mounted_in_main():
    from main import app
    # FastAPI now retains included routers lazily. Test the exposed HTTP
    # boundary rather than relying on private router objects having .path.
    from fastapi.testclient import TestClient
    with TestClient(app) as client:
        for path in ('/drawing-plan','/drawing-execute'):
            assert path not in app.openapi()["paths"]
            assert client.get(path).status_code == 404
            assert client.post(path).status_code == 404
