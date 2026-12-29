"""Adversarial transport tests for the independently mounted loopback portal."""
import asyncio
import copy

import pytest

from app import local_work_order_portal as portal
from test_local_work_order_portal import BASE, PORT, TOKEN, DIGEST, frame, client
from test_documentary_work_order import lumen


def scope_for(payload, headers):
    return {
        'type':'http', 'asgi':{'version':'3.0'}, 'http_version':'1.1',
        'method':'POST','scheme':'http','path':'/plan','raw_path':b'/plan',
        'query_string':b'','client':('127.0.0.1',12345),'server':('127.0.0.1',PORT),
        'headers':[(b'host',f'127.0.0.1:{PORT}'.encode()),
                   (b'content-length',str(len(payload)).encode()),
                   *[(k.lower().encode(),v.encode()) for k,v in headers.items()]]
    }


async def send_frame(app, payload, scope, send, chunks=None):
    pieces=iter(chunks or [payload])
    async def receive():
        part=next(pieces,None)
        return {'type':'http.request','body':part or b'','more_body':part is not None}
    await app(scope,receive,send)


@pytest.mark.asyncio
@pytest.mark.parametrize('end',['completed','cancelled','timed_out','send_failed'])
async def test_admission_held_until_response_send_finishes(monkeypatch,end):
    raw,files=lumen();payload,headers=frame(raw,files)
    app=portal.create_app(DIGEST,port=PORT)
    calls=[]
    def run(*args):
        calls.append(args)
        return b'{"exact":"response"}','application/json'
    monkeypatch.setattr(portal,'_run',run)
    monkeypatch.setattr(portal,'RESPONSE_WALL',1 if end=='timed_out' else 5)
    entered=asyncio.Event();release=asyncio.Event()
    async def blocked_send(message):
        if message['type']=='http.response.body':
            entered.set()
            await release.wait()
            if end=='send_failed':raise OSError('client socket closed')
    task=asyncio.create_task(send_frame(app,payload,scope_for(payload,headers),blocked_send))
    try:
        await asyncio.wait_for(entered.wait(),1)
        async with client(app) as c:
            busy=await c.post('/plan',content=payload,headers=headers)
            assert busy.status_code==429 and len(calls)==1
        if end=='cancelled':
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
        elif end=='timed_out':
            with pytest.raises(asyncio.TimeoutError):await task
        elif end=='send_failed':
            release.set()
            with pytest.raises(OSError):await task
        else:
            release.set();await task
    finally:
        release.set()
        if not task.done():task.cancel()
        await asyncio.gather(task,return_exceptions=True)
    async with client(app) as c:
        fresh=await c.post('/plan',content=payload,headers=headers)
        assert fresh.status_code==200 and fresh.content==b'{"exact":"response"}'
    assert len(calls)==2


@pytest.mark.asyncio
async def test_exact_framing_split_at_every_boundary_and_disconnect(monkeypatch):
    raw,files=lumen();payload,headers=frame(raw,files)
    app=portal.create_app(DIGEST,port=PORT);seen=[]
    def run(order,source,plan,confirmation):
        assert (order,source,plan,confirmation)==(raw,files,None,None)
        seen.append(True)
        return b'{}','application/json'
    monkeypatch.setattr(portal,'_run',run)
    messages=[]
    async def send(message):messages.append(message)
    # Every byte separately; empty ASGI chunk must not terminate data early.
    await send_frame(app,payload,scope_for(payload,headers),send,[bytes([b]) for b in payload])
    assert messages[0]['status']==200 and seen==[True]
    messages.clear()
    async def disconnect():return {'type':'http.disconnect'}
    await app(scope_for(payload,headers),disconnect,send)
    assert messages[0]['status']==400 and seen==[True]
    async with client(app) as c:
        assert (await c.post('/plan',content=payload,headers=headers)).status_code==200


@pytest.mark.asyncio
async def test_http_context_and_raw_limits_before_body(monkeypatch):
    raw,files=lumen();payload,headers=frame(raw,files)
    app=portal.create_app(DIGEST,port=PORT)
    async def forbidden():pytest.fail('Denied request read upload')
    monkeypatch.setattr(portal,'_run',lambda *a:pytest.fail('Denied request entered runner'))
    base=scope_for(payload,headers)
    tests=[]
    for name,value in [('scheme','https'),('client',None),('server',('127.0.0.1',PORT+1)),('query_string',b'credential=x')]:
        s=copy.deepcopy(base);s[name]=value;tests.append((s,403))
    for name,value,code in [(b'origin',BASE.encode(),403),(b'authorization',('Bearer '+TOKEN).encode(),403),
                            (b'host',f'127.0.0.1:{PORT}'.encode(),403),(b'content-length',b'1',400),
                            (b'x-forwarded-proto',b'http',403),(b'x-real-ip',b'127.0.0.1',403),
                            (b'content-encoding',b'identity',400),(b'content-type',b'application/octet-stream',400)]:
        s=copy.deepcopy(base);s['headers'].append((name,value));tests.append((s,code))
    s=copy.deepcopy(base);s['headers'].append((b'x-big',b'x'*16384));tests.append((s,431))
    for cap in (portal.op.MAX_ORDER+portal.MAX_SOURCES+1,portal.MAX_BODY+1):
        s=copy.deepcopy(base);s['headers']=[(k,str(cap).encode() if k==b'content-length' else v) for k,v in s['headers']];tests.append((s,413))
    for s,code in tests:
        messages=[]
        async def send(m):messages.append(m)
        await app(s,forbidden,send)
        assert messages[0]['status']==code,(s['scheme'],code,messages)


@pytest.mark.asyncio
async def test_actual_atomic_result_has_no_working_directory_artifacts(tmp_path,monkeypatch):
    """Actual isolated worker chain; no files persisted by coordinator."""
    import json
    import struct
    from app.core import documentary_work_order as op, release_review_archive
    monkeypatch.chdir(tmp_path)
    raw,files=lumen();original={name:op.ident(b) for name,b in files.items()}
    payload,headers=frame(raw,files)
    app=portal.create_app(DIGEST,port=PORT)
    async with client(app) as c:
        plan=await c.post('/plan',content=payload,headers=headers)
        assert plan.status_code==200 and list(tmp_path.iterdir())==[]
        plan_raw=plan.content;parsed=plan.json()
        invalid,ih=frame(raw,files,plan_raw,'0'*64)
        refused=await c.post('/execute',content=invalid,headers=ih)
        assert refused.status_code==422 and refused.headers['content-type'].startswith('application/json')
        assert list(tmp_path.iterdir())==[]
        # Failure after actual preparation must not emit a partial artifact.
        original_execute=op.execute
        def corrupt_receipt(*args):
            artifact,receipt=original_execute(*args)
            receipt['package']['sha256']='0'*64
            return artifact,receipt
        monkeypatch.setattr(op,'execute',corrupt_receipt)
        valid,vh=frame(raw,files,plan_raw,parsed['confirmation_sha256'])
        refused=await c.post('/execute',content=valid,headers=vh)
        assert refused.status_code==422 and refused.headers['content-type'].startswith('application/json')
        assert list(tmp_path.iterdir())==[]
        monkeypatch.setattr(op,'execute',original_execute)
        result=await c.post('/execute',content=valid,headers=vh)
        assert result.status_code==200 and result.headers['content-type']=='application/octet-stream'
        n=struct.unpack('>I',result.content[:4])[0]
        receipt=json.loads(result.content[4:4+n]);artifact=result.content[4+n:]
        replay=release_review_archive.replay(artifact)
        assert receipt['package']==op.ident(artifact) and replay['exact_archive_bytes_reproduced']
        assert not any(receipt[k] for k in ('professional_approval','original_modified','drawing_content_reviewed','submission_performed'))
        assert list(tmp_path.iterdir())==[] and original=={name:op.ident(b) for name,b in files.items()}
