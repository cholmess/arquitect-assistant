import asyncio
import json

import httpx
import pytest
from fastapi import FastAPI,File,UploadFile
from starlette.middleware.cors import CORSMiddleware

from app.core.upload_admission import DocumentAdmissionMiddleware,ROUTE_LIMITS,MIB,_route_limit

URL='/api/v1/upload/test'
PREFIX='/api/v1/upload'
TYPE=b'multipart/form-data; boundary=upload-test'
START=b'--upload-test\r\nContent-Disposition: form-data; name="file"; filename="plan.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
END=b'\r\n--upload-test--\r\n'


def scope(path=URL,headers=None,method='POST',root_path=''):
    return {'type':'http','http_version':'1.1','asgi':{'version':'3.0'},'scheme':'http',
            'path':path,'raw_path':path.encode(),'query_string':b'','root_path':root_path,
            'method':method,'headers':headers or [],'client':('test',123),'server':('test',80)}


async def interact(app,headers,events,path=URL):
    observed=[];reads=[];remaining=iter(events)
    async def receive():
        reads.append(1)
        return next(remaining,{'type':'http.disconnect'})
    async def send(message):
        observed.append(message)
    await app(scope(path,headers),receive,send)
    result=[m for m in observed if m['type']=='http.response.start']
    assert len(result)==1
    body=b''.join(m.get('body',b'') for m in observed if m['type']=='http.response.body')
    return result[0]['status'],dict(result[0]['headers']),json.loads(body),len(reads)


def event(body,more=False):
    return {'type':'http.request','body':body,'more_body':more}


def fixture_app(limit,slots=1):
    api=FastAPI()
    seen=[]
    @api.post(URL)
    async def document(file:UploadFile=File(...)):
        data=await file.read();seen.append(data)
        return {'size':len(data)}
    api.add_middleware(DocumentAdmissionMiddleware,slots=slots,limits={PREFIX:limit})
    return api,seen


@pytest.mark.asyncio
@pytest.mark.parametrize('lengths,expected',[
    ([b'1025'],413),([b'9999999999999999999999999999999999999999'],413),
    ([b'-1'],400),([b'1.5'],400),([b'abc'],400),([b''],400),([b'1',b'1'],400),([b'1, 1'],400),
])
async def test_header_rejection_does_not_read_body(lengths,expected):
    api,seen=fixture_app(1024)
    status,headers,body,reads=await interact(api,[(b'content-type',TYPE),*[(b'content-length',v) for v in lengths]],[])
    assert status==expected and reads==0 and not seen and body['detail']
    assert headers[b'cache-control']==b'no-store'


@pytest.mark.asyncio
async def test_transfer_encoding_and_length_rejected_as_ambiguous():
    api,seen=fixture_app(1024)
    result=await interact(api,[(b'content-type',TYPE),(b'content-length',b'1'),(b'transfer-encoding',b'chunked')],[])
    assert result[0]==400 and result[-1]==0 and not seen


@pytest.mark.asyncio
async def test_chunked_multipart_exact_limit_and_over_limit():
    body=START+b'synthetic content'*12+END
    api,seen=fixture_app(len(body))
    headers=[(b'content-type',TYPE),(b'transfer-encoding',b'chunked')]
    result=await interact(api,headers,[event(body[:150],True),event(body[150:])])
    assert result[0]==200 and result[2]=={'size':len(b'synthetic content'*12)}
    assert seen==[b'synthetic content'*12]
    result=await interact(api,headers,[event(body[:150],True),event(body[150:]+b'x')])
    assert result[0]==413 and len(seen)==1
    # Rejected requests release admission immediately; declared exact length is valid too.
    result=await interact(api,[(b'content-type',TYPE),(b'content-length',str(len(body)).encode())],[event(body)])
    assert result[0]==200 and len(seen)==2


@pytest.mark.asyncio
async def test_lie_about_content_length_still_enforces_stream_limit_and_exact_length():
    api,seen=fixture_app(200)
    body=START+b'x'*100+END
    assert len(body)>200
    result=await interact(api,[(b'content-type',TYPE),(b'content-length',b'190')],[event(body)])
    assert result[0]==413 and not seen
    small=START+b'x'+END
    for declared in (len(small)-1,len(small)+1):
        result=await interact(api,[(b'content-type',TYPE),(b'content-length',str(declared).encode())],[event(small)])
        assert result[0]==400 and not seen


@pytest.mark.asyncio
async def test_rejected_and_interrupted_multipart_closes_partial_spooled_file(monkeypatch):
    from starlette import formparsers
    real=formparsers.SpooledTemporaryFile
    created=[]
    def record(*args,**kwargs):
        file=real(*args,**kwargs);created.append(file);return file
    monkeypatch.setattr(formparsers,'SpooledTemporaryFile',record)
    api,seen=fixture_app(2*MIB)
    first=START+b'x'*(MIB+1024)
    headers=[(b'content-type',TYPE)]
    result=await interact(api,headers,[event(first,True),event(b'x'*MIB)])
    assert result[0]==413 and not seen and len(created)==1
    assert created[0]._rolled and created[0].closed
    result=await interact(api,headers,[event(first,True),{'type':'http.disconnect'}])
    assert result[0]==400 and len(created)==2 and created[1].closed and not seen
    result=await interact(api,headers,[event(START+b'ok'+END)])
    assert result[0]==200 and seen==[b'ok']


@pytest.mark.asyncio
async def test_invalid_multipart_preserves_validation_and_releases_gate():
    api,seen=fixture_app(1024)
    result=await interact(api,[(b'content-type',b'multipart/form-data')],[event(b'bad')])
    assert result[0]==400 and not seen
    result=await interact(api,[(b'content-type',TYPE)],[event(START+b'ok'+END)])
    assert result[0]==200 and seen==[b'ok']


@pytest.mark.asyncio
async def test_admission_held_through_endpoint_processing_and_other_routes_unblocked():
    api=FastAPI();started=asyncio.Event();release=asyncio.Event()
    @api.post(URL)
    async def document(file:UploadFile=File(...)):
        started.set();await release.wait();return {'size':len(await file.read())}
    @api.get('/health')
    async def health():return {'healthy':True}
    api.add_middleware(DocumentAdmissionMiddleware,slots=1,limits={PREFIX:1024})
    api.add_middleware(CORSMiddleware,allow_origins=['*'],allow_methods=['*'],allow_headers=['*'])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),base_url='http://test') as c:
        task=asyncio.create_task(c.post(URL,files={'file':('plan.pdf',b'ok')}))
        try:
            await asyncio.wait_for(started.wait(),2)
            blocked=await c.post(URL,files={'file':('plan.pdf',b'blocked')},headers={'Origin':'https://client.example'})
            assert blocked.status_code==429 and blocked.headers['retry-after']=='5'
            assert blocked.headers['access-control-allow-origin']=='*'
            assert (await c.get('/health')).status_code==200
        finally:
            release.set()
            result=await task
        assert result.status_code==200
        assert (await c.post(URL,files={'file':('plan.pdf',b'ok')})).status_code==200


@pytest.mark.asyncio
async def test_slot_held_while_uploading_then_released_on_cancel():
    api,seen=fixture_app(1024)
    entered=asyncio.Event()
    async def receive():
        entered.set();await asyncio.Future()
    async def send(message):pass
    task=asyncio.create_task(api(scope(headers=[(b'content-type',TYPE)]),receive,send))
    try:
        await asyncio.wait_for(entered.wait(),2)
        blocked=await interact(api,[(b'content-type',TYPE)],[event(START+b'blocked'+END)])
        assert blocked[0]==429 and blocked[-1]==0
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
    good=await interact(api,[(b'content-type',TYPE)],[event(START+b'ok'+END)])
    assert good[0]==200


def test_all_route_families_and_multipart_fallback_and_root_path():
    expected={'upload':14,'coordination':54,'cad-revision':72,'plan-compiler':68,'cad-base':24,'anchor-revision':40,
              'issue-assembly':100,'project-reissue':84,'issue-gate':56,'release-closure':16,'office-mapping-profile':20,'office-format-triage':2,'release-ledger':30,'ifc-products':22,'ifc-product-delta':40,'project-review':56}
    for name,limit in expected.items():
        path='/api/v1/'+name+'/whatever'
        assert _route_limit(scope(path=path),ROUTE_LIMITS)==limit*MIB
        assert _route_limit(scope(path='/proxy'+path,root_path='/proxy'),ROUTE_LIMITS)==limit*MIB
    assert _route_limit(scope(path='/api/v1/upload-other'),ROUTE_LIMITS) is None
    assert _route_limit(scope(path='/future',headers=[(b'content-type',TYPE)]),ROUTE_LIMITS)==100*MIB
    assert _route_limit(scope(method='GET'),ROUTE_LIMITS) is None


@pytest.mark.asyncio
async def test_main_middleware_is_registered_before_multipart_and_cors_visible():
    from main import app
    # No body is provided; if form parsing ran first, response wouldn't be 413.
    result=await interact(app,[(b'content-type',TYPE),(b'content-length',str(101*MIB).encode()),(b'host',b'localhost:8000'),(b'origin',b'http://localhost:3000')],[],path='/api/v1/issue-assembly/export')
    assert result[0]==413 and result[-1]==0
    assert result[1][b'access-control-allow-origin']==b'http://localhost:3000'


HEAVY='/api/v1/plan-compiler/generate'
LIGHT='/api/v1/plan-compiler/anchors/catalog'


def weighted_app():
    api=FastAPI();entered={p:asyncio.Event() for p in (HEAVY,LIGHT)};release=asyncio.Event();seen=[]
    def endpoint(path):
        async def document(file:UploadFile=File(...)):
            seen.append(path);entered[path].set();await release.wait();return {'size':len(await file.read())}
        return document
    api.add_api_route(HEAVY,endpoint(HEAVY),methods=['POST'])
    api.add_api_route(LIGHT,endpoint(LIGHT),methods=['POST'])
    api.add_middleware(DocumentAdmissionMiddleware,slots=2,limits={'/api/v1/plan-compiler':1024})
    return api,entered,release,seen


@pytest.mark.asyncio
async def test_heavy_reserves_both_slots_before_body_and_releases_after_response():
    api,entered,release,seen=weighted_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),base_url='http://test') as c:
        task=asyncio.create_task(c.post(HEAVY,files={'file':('model.ifc',b'ok')}))
        try:
            await asyncio.wait_for(entered[HEAVY].wait(),2)
            for path in (HEAVY,LIGHT):
                result=await interact(api,[(b'content-type',TYPE)],[event(START+b'blocked'+END)],path=path)
                assert result[0]==429 and result[-1]==0 and result[1][b'retry-after']==b'5'
            assert seen==[HEAVY]
        finally:
            release.set();assert (await task).status_code==200
        assert (await c.post(HEAVY,files={'file':('model.ifc',b'ok')})).status_code==200


@pytest.mark.asyncio
async def test_light_pair_coexists_heavy_does_not_partially_consume_remaining_slot():
    api,entered,release,seen=weighted_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),base_url='http://test') as c:
        first=asyncio.create_task(c.post(LIGHT,files={'file':('a.ifc',b'ok')}))
        second=None
        try:
            await asyncio.wait_for(entered[LIGHT].wait(),2)
            result=await interact(api,[(b'content-type',TYPE)],[event(START+b'blocked'+END)],path=HEAVY)
            assert result[0]==429 and result[-1]==0
            second=asyncio.create_task(c.post(LIGHT,files={'file':('b.ifc',b'ok')}))
            for _ in range(100):
                if len(seen)==2:break
                await asyncio.sleep(.01)
            assert seen==[LIGHT,LIGHT],seen
            result=await interact(api,[(b'content-type',TYPE)],[event(START+b'blocked'+END)],path=LIGHT)
            assert result[0]==429 and result[-1]==0
        finally:
            release.set();assert (await first).status_code==200
            if second is not None:assert (await second).status_code==200
        assert (await c.post(HEAVY,files={'file':('model.ifc',b'ok')})).status_code==200


@pytest.mark.asyncio
async def test_heavy_cancellation_or_stream_rejection_releases_entire_budget():
    api,entered,release,seen=weighted_app()
    started=asyncio.Event()
    async def receive():started.set();await asyncio.Future()
    async def send(message):pass
    request=scope(path=HEAVY,headers=[(b'content-type',TYPE)])
    task=asyncio.create_task(api(request,receive,send))
    try:
        await asyncio.wait_for(started.wait(),2)
        assert (await interact(api,[(b'content-type',TYPE)],[event(START+b'ok'+END)],path=LIGHT))[0]==429
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
    too_big=await interact(api,[(b'content-type',TYPE)],[event(START+b'x'*2048+END)],path=HEAVY)
    assert too_big[0]==413 and not seen
    release.set()
    assert (await interact(api,[(b'content-type',TYPE)],[event(START+b'ok'+END)],path=HEAVY))[0]==200


def test_heavy_classifier_and_automatic_slots_follow_effective_ifc_limit(monkeypatch):
    from app.core import upload_admission as admission
    for route in admission.HEAVY_ROUTES:
        assert admission._heavy_route(scope(path=route))
        assert admission._heavy_route(scope(path='/mount'+route+'/',root_path='/mount'))
    for prefix in admission.HEAVY_PREFIXES:
        assert admission._heavy_route(scope(path=prefix+'/export'))
        assert not admission._heavy_route(scope(path=prefix+'-other/export'))
    assert not admission._heavy_route(scope(path=LIGHT))
    assert not admission._heavy_route(scope(path='/api/v1/project-reissue/inspect'))
    monkeypatch.delenv('ARCHITECT_MAX_DOCUMENT_REQUESTS',raising=False)
    monkeypatch.setattr(admission,'_detected_default',lambda:2)
    monkeypatch.setattr(admission,'MAX_KERNELS',1)
    assert admission._default_slots()==1
    monkeypatch.setattr(admission,'MAX_KERNELS',2)
    assert admission._default_slots()==2


def test_native_stationery_reissue_caps_and_exclusive_routes():
    from app.core.upload_admission import _heavy_route
    for name,cap in [('generate',84),('generate-hybrid',84),('native-reissue/inspect',52),('native-reissue/preview',192),('native-reissue/export',192)]:
        path='/api/v1/plan-compiler/'+name
        assert _route_limit(scope(path=path),ROUTE_LIMITS)==cap*MIB
        assert _heavy_route(scope(path=path)) is (name!='native-reissue/inspect')
    assert _route_limit(scope(path='/api/v1/plan-compiler/other'),ROUTE_LIMITS)==68*MIB


def test_ifc_closure_reread_has_exclusive_admission_and_full_body_cap():
    from app.core.upload_admission import _heavy_route
    path='/api/v1/ifc-closure-verification/verify'
    assert _route_limit(scope(path=path),ROUTE_LIMITS)==54*MIB and _heavy_route(scope(path=path))


def test_cross_guid_source_reread_is_bounded_and_exclusive():
    from app.core.upload_admission import _heavy_route
    for route in ('candidates','declare'):
        path='/api/v1/ifc-cross-guid/'+route
        assert _route_limit(scope(path=path),ROUTE_LIMITS)==40*MIB and _heavy_route(scope(path=path))


def test_literal_origin_reverification_uses_separate_bounded_admission():
    assert _route_limit(scope(path="/api/v1/office-format-triage/reverify"),ROUTE_LIMITS)==5*MIB
    for action in ("inspect","derive"):
        assert _route_limit(scope(path="/api/v1/office-format-triage/"+action),ROUTE_LIMITS)==2*MIB
    assert _route_limit(scope(path="/api/v1/office-format-triage/manual-instruction"),ROUTE_LIMITS)==4*MIB
    assert _route_limit(scope(path="/api/v1/office-format-triage/manual-observation"),ROUTE_LIMITS)==3*MIB

@pytest.mark.asyncio
@pytest.mark.parametrize("path,cap",[
    ("/api/v1/calculate/cabida",1*MIB),
    ("/api/v1/validate/compliance",1*MIB),
    ("/api/v1/reports/generate-pdf",4*MIB),
    ("/api/v1/reports/generate-summary",4*MIB),
])
async def test_cabida_json_admission_before_parser(path,cap):
    from main import app
    assert _route_limit(scope(path=path,headers=[(b'content-type',b'application/json')]),ROUTE_LIMITS)==cap
    status,headers,_,reads=await interact(app,[(b'content-type',b'application/json'),(b'content-length',str(cap+1).encode())],[],path=path)
    assert status==413 and reads==0 and headers[b'cache-control']==b'no-store'
