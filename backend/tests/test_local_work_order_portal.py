"""Local-only raw framed portal, actual bounded runner and hostile transport."""
import asyncio,copy,hashlib,io,json,struct,threading,time,zipfile
from pathlib import Path
import httpx,pytest
from app import local_work_order_portal as portal
from app.core import documentary_work_order as op,release_review_package as package
from test_documentary_work_order import lumen,negative_case
PORT=8765;BASE=f'http://127.0.0.1:{PORT}';TOKEN='A'*43;DIGEST=hashlib.sha256(TOKEN.encode()).hexdigest()

def client(app):return httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=('127.0.0.1',12345)),base_url=BASE)

def frame(raw,files,plan=None,confirm=None):
    _,entries=op.order_inputs(raw);body=raw+b''.join(files[e['name']] for e in entries)+(plan or b'');h={'authorization':'Bearer '+TOKEN,'origin':BASE,'content-type':'application/octet-stream','x-order-length':str(len(raw))}
    if plan is not None:h.update({'x-plan-length':str(len(plan)),'x-confirmation-sha256':confirm})
    return body,h

@pytest.mark.asyncio
async def test_actual_lumen_plan_and_separate_exact_confirmation():
    app=portal.create_app(DIGEST,port=PORT);raw,files=lumen();body,h=frame(raw,files)
    async with client(app) as c:
        p=await c.post('/plan',content=body,headers=h);assert p.status_code==200,p.text
        assert p.headers['cache-control']=='no-store' and p.headers['cross-origin-resource-policy']=='same-origin';r=json.loads(p.content);assert r['status']=='ready_for_exact_derivative_confirmation' and not r['derivative_written']
        # Byte-exact plan and confirmed hash; no automatic execute in plan.
        bad,bh=frame(raw,files,p.content,'0'*64);no=await c.post('/execute',content=bad,headers=bh);assert no.status_code==422
        edited=p.content+b'\n';bad,bh=frame(raw,files,edited,r['confirmation_sha256']);no=await c.post('/execute',content=bad,headers=bh);assert no.status_code==422
        b,eh=frame(raw,files,p.content,r['confirmation_sha256']);out=await c.post('/execute',content=b,headers=eh);assert out.status_code==200,out.text
        n=struct.unpack('>I',out.content[:4])[0];receipt=json.loads(out.content[4:4+n]);z=out.content[4+n:];assert receipt['package']==op.ident(z) and receipt['plan_file']==op.ident(p.content) and receipt['confirmation_sha256']==r['confirmation_sha256']
        assert not any(receipt[k] for k in ('professional_approval','original_modified','drawing_content_reviewed','submission_performed'))
        with zipfile.ZipFile(io.BytesIO(z)) as archive:assert tuple(archive.namelist())==package.ALL_MEMBERS

@pytest.mark.asyncio
async def test_formula_blocked_never_combined_output(negative_case):
    raw,files,*_=negative_case;body,h=frame(raw,files)
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        p=await c.post('/plan',content=body,headers=h);assert p.status_code==200,p.text;r=p.json();assert r['status']=='blocked_manual_review_required' and r['steps']['drawing_metadata']['state']=='metadata_ready_only' and r['steps']['literal_closure']['state']=='blocked'
        assert any(x['reason']=='xlsx_formula_workbook_read_only' for x in r['steps']['literal_closure']['report']['blockers'])
        b,eh=frame(raw,files,p.content,r['confirmation_sha256']);out=await c.post('/execute',content=b,headers=eh);assert out.status_code==422 and 'application/json' in out.headers['content-type']

@pytest.mark.asyncio
async def test_disabled_origin_host_proxy_bearer_query_duplicates_before_worker(monkeypatch):
    raw,files=lumen();b,h=frame(raw,files);monkeypatch.setattr(portal,'_run',lambda *a:pytest.fail('Forbidden request initiated worker'))
    async with client(portal.create_app(None,port=PORT)) as c:assert (await c.get('/')).status_code==404
    app=portal.create_app(DIGEST,port=PORT)
    async with client(app) as c:
        static=await c.get('/');assert static.status_code==200 and 'frame-ancestors' in static.headers['content-security-policy'] and TOKEN not in static.text
        for bad in ({**h,'authorization':'Bearer '+'B'*43},{**h,'origin':'http://evil.invalid'},{**h,'host':'evil.invalid'},{**h,'x-forwarded-for':'127.0.0.1'},{**h,'forwarded':'for=127.0.0.1'},{k:v for k,v in h.items() if k!='origin'}):
            assert (await c.post('/plan',content=b,headers=bad)).status_code==403
        assert (await c.post('/plan?token=x',content=b,headers=h)).status_code==403
        assert (await c.post('/plan',content=b,headers=[*h.items(),('authorization','Bearer '+TOKEN)])).status_code==403
        assert (await c.options('/plan',headers={'origin':'http://evil.invalid'})).status_code==405
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=('192.0.2.1',123)),base_url=BASE) as c:assert (await c.post('/plan',content=b,headers=h)).status_code==403
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=('127.0.0.1',123)),base_url=f'https://127.0.0.1:{PORT}') as c:assert (await c.post('/plan',content=b,headers=h)).status_code==403

@pytest.mark.asyncio
async def test_exact_length_digest_and_aggregate_no_worker(monkeypatch):
    raw,files=lumen();b,h=frame(raw,files);monkeypatch.setattr(portal,'_run',lambda *a:pytest.fail('Invalid body started worker'))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        for payload,hdr,code in ((b[:-1],{**h,'content-length':str(len(b))},400),(b+b'x',{**h,'content-length':str(len(b))},400),(b,{**h,'content-length':str(portal.MAX_BODY+1)},413),(b,{**h,'transfer-encoding':'chunked'},400),(b,{**h,'content-encoding':'gzip'},400),(b,{**h,'x-order-length':'01'},400),(b,{**h,'x-confirmation-sha256':'f'*64},400),(b[:len(raw)]+bytes([b[len(raw)]^1])+b[len(raw)+1:],h,422)):
            r=await c.post('/plan',content=payload,headers=hdr);assert r.status_code==code,(r.status_code,r.text)
        order=json.loads(raw);order['sources']['sheets'][0]['bytes']=15*1024*1024;order['sources']['sheets'][1]['bytes']=15*1024*1024
        for e in order['sources']['closure']:e['bytes']=1024*1024
        altered=op.canonical(order);r=await c.post('/plan',content=altered+b'x',headers={**h,'x-order-length':str(len(altered))});assert r.status_code==413

@pytest.mark.asyncio
async def test_one_admission_survives_cancellation_until_worker_finished(monkeypatch):
    raw,files=lumen();b,h=frame(raw,files);start=threading.Event();release=threading.Event()
    def held(*args):start.set();assert release.wait(10);return b'{}','application/json'
    monkeypatch.setattr(portal,'_run',held);app=portal.create_app(DIGEST,port=PORT)
    async with client(app) as c:
        task=asyncio.create_task(c.post('/plan',content=b,headers=h))
        try:
            for _ in range(200):
                if start.is_set():break
                await asyncio.sleep(.01)
            assert start.is_set();assert (await c.post('/plan',content=b,headers=h)).status_code==429
            task.cancel();await asyncio.sleep(.05);assert not task.done();assert (await c.post('/plan',content=b,headers=h)).status_code==429
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task
        assert (await c.post('/plan',content=b,headers=h)).status_code==200

@pytest.mark.asyncio
async def test_upload_wall_and_auth_before_receive(monkeypatch):
    monkeypatch.setattr(portal,'UPLOAD_WALL',.05);app=portal.create_app(DIGEST,port=PORT)
    raw,files=lumen();b,h=frame(raw,files);sent=[]
    scope={'type':'http','asgi':{'version':'3.0'},'http_version':'1.1','method':'POST','scheme':'http','path':'/plan','raw_path':b'/plan','query_string':b'','client':('127.0.0.1',1),'server':('127.0.0.1',PORT),'headers':[(b'host',f'127.0.0.1:{PORT}'.encode()),(b'content-length',str(len(b)).encode()),*[(k.encode(),v.encode()) for k,v in h.items()]]}
    async def receive():await asyncio.sleep(10);return {'type':'http.request','body':b,'more_body':False}
    async def send(m):sent.append(m)
    await app(scope,receive,send);assert sent[0]['status']==408
    sent.clear();scope['headers']=[(k,v) for k,v in scope['headers'] if k!=b'authorization']
    async def forbidden():pytest.fail('Unauthenticated request read body.')
    await app(scope,forbidden,send);assert sent[0]['status']==403


def test_launcher_disabled_without_flag_and_occupied_port_never_prints_token(tmp_path):
    import socket,subprocess,sys
    launcher=Path(__file__).resolve().parents[2]/'scripts/documentary_work_order_portal.py'
    r=subprocess.run([sys.executable,str(launcher)],capture_output=True,timeout=15);assert r.returncode!=0 and b'http://127.0.0.1' not in r.stdout
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1);port=s.getsockname()[1]
        # Port conflict must fail before printing a token URL.
        r=subprocess.run([sys.executable,str(launcher),'--enable-local-portal','--port',str(port)],capture_output=True,timeout=20);assert r.returncode!=0 and b'http://127.0.0.1' not in r.stdout

@pytest.mark.asyncio
async def test_held_response_keeps_admission_until_send_finishes(monkeypatch):
    raw,files=lumen();b,h=frame(raw,files);app=portal.create_app(DIGEST,port=PORT);monkeypatch.setattr(portal,'_run',lambda *args:(b'{}','application/json'))
    scope={'type':'http','asgi':{'version':'3.0'},'http_version':'1.1','method':'POST','scheme':'http','path':'/plan','raw_path':b'/plan','query_string':b'','client':('127.0.0.1',1),'server':('127.0.0.1',PORT),'headers':[(b'host',f'127.0.0.1:{PORT}'.encode()),(b'content-length',str(len(b)).encode()),*[(k.encode(),v.encode()) for k,v in h.items()]]}
    async def receive():return {'type':'http.request','body':b,'more_body':False}
    entered=asyncio.Event();release=asyncio.Event()
    async def send(m):
        if m['type']=='http.response.body':entered.set();await release.wait()
    task=asyncio.create_task(app(scope,receive,send))
    try:
        await asyncio.wait_for(entered.wait(),5)
        async with client(app) as c:assert (await c.post('/plan',content=b,headers=h)).status_code==429
    finally:release.set();await task
    async with client(app) as c:assert (await c.post('/plan',content=b,headers=h)).status_code==200


def test_actual_launcher_plan_under_coordinator_memory_cap():
    import socket,subprocess,sys,selectors,signal
    launcher=Path(__file__).resolve().parents[2]/'scripts/documentary_work_order_portal.py'
    raw,files=lumen();expected=op.plan(raw,files)
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    proc=subprocess.Popen([sys.executable,str(launcher),'--enable-local-portal','--port',str(port)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout,selectors.EVENT_READ);assert sel.select(30),'Local launcher did not start.'
            line=proc.stdout.readline();assert line.startswith('Abre en este mismo equipo: '),'Local launcher did not open its dedicated listener.'
        base,token=line.strip().removeprefix('Abre en este mismo equipo: ').split('#');assert base==f'http://127.0.0.1:{port}/' and portal.TOKEN.fullmatch(token)
        # Never log/re-emit launch credential in test output.
        with httpx.Client(base_url=base,timeout=20,trust_env=False) as c:
            for _ in range(100):
                try:
                    if c.get('/').status_code==200:break
                except httpx.TransportError:time.sleep(.05)
            else:pytest.fail('Local launcher not reachable.')
            b,h=frame(raw,files);h.update(authorization='Bearer '+token,origin=base.rstrip('/'));r=c.post('/plan',content=b,headers=h);assert r.status_code==200 and r.content==expected
    finally:
        if proc.poll() is None:proc.send_signal(signal.SIGINT)
        try:proc.wait(timeout=20)
        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
