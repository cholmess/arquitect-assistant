import copy, hashlib, json
import pytest
from fastapi.testclient import TestClient
from main import app
from app.core import change_order
from test_local_agent_jsonrpc import BASE, RAW, COMMANDS


def raw(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
def digest(b):return hashlib.sha256(b).hexdigest()


def send(base,order,extra=None,wrong=False):
    with TestClient(app) as client:
        return client.post('/api/v1/plan-compiler/order/import-preview',files={
            'baseline':('base.json',base,'application/json'),'order_file':('order.json',order,'application/json')},
            data={'baseline_sha256':digest(base),'order_sha256':'0'*64 if wrong else digest(order),**(extra or {})})


def test_exact_raw_import_preview_matches_controlled_review_no_approval():
    order=change_order.make_controlled_order(BASE,'B','Synthetic decision',COMMANDS);a=RAW.encode();b=raw(order)
    reply=send(a,b);assert reply.status_code==200,reply.text
    p=reply.json();assert reply.headers['x-order-review-sha256']==digest(reply.content)
    assert p['baseline_raw']=={'bytes':len(a),'sha256':digest(a)} and p['order_raw']=={'bytes':len(b),'sha256':digest(b)}
    assert p['review']==change_order.apply_order(BASE,order) and p['preview_only'] is True
    assert all(p[k] is False for k in ('professional_approval','execution_performed','derivatives_written'))


@pytest.mark.parametrize('case',['duplicate_order','duplicate_base','bad_utf8','stale_base','wrong_hash','approval','replace','commands','oversize','underflow'])
def test_imported_order_rejects_ambiguous_or_unconfirmed_scope(case):
    o=change_order.make_controlled_order(BASE,'B','Synthetic decision',COMMANDS);a=RAW.encode();b=raw(o);extra={};wrong=False
    if case=='duplicate_order':b=b.replace(b'"revision":"B"',b'"revision":"A","revision":"B"')
    if case=='duplicate_base':a=a.replace(b'"revision":"A"',b'"revision":"X","revision":"A"')
    if case=='bad_utf8':b=b'\xff'+b
    if case=='stale_base':x=copy.deepcopy(BASE);x['operations'][1]['points']=[[1,2],[2,2]];a=raw(x)
    if case=='wrong_hash':wrong=True
    if case=='approval':b=raw({**o,'approved':True})
    if case=='replace':o['actions'][0]['action']='replace';b=raw(o)
    if case=='commands':extra={'commands':COMMANDS}
    if case=='oversize':b=b+b' '*(256*1024)
    if case=='underflow':b=b.replace(b'0.25',b'1e-999')
    r=send(a,b,extra,wrong);assert r.status_code in (413,422),r.text


def test_import_proxy_cap_precedes_general_compiler_limit():
    from pathlib import Path
    config=(Path(__file__).resolve().parents[2]/'deploy/pilot/nginx.conf').read_text()
    assert config.index('^/api/v1/plan-compiler/order/import-preview(/|$) { client_max_body_size 3m;')<config.index('^/api/v1/plan-compiler(/|$) { client_max_body_size 68m;')


def test_browser_fixture_matches_actual_raw_api_response():
    from pathlib import Path
    f=json.loads((Path(__file__).resolve().parents[2]/'frontend/src/components/fixtures/importedChangeOrder.json').read_text())
    r=send(f['baseline'].encode(),f['order'].encode());assert r.status_code==200 and r.text==f['response'] and r.headers['x-order-review-sha256']==f['sha256']


def test_actual_import_aggregate_admission_boundary_and_overcap():
    from app.core.upload_admission import MIB,ROUTE_LIMITS
    path='/api/v1/plan-compiler/order/import-preview'
    assert ROUTE_LIMITS[path]==3*MIB
    with TestClient(app) as c:
        for length,statuses in ((3*MIB+1,(413,)),(3*MIB,(400,422))):
            r=c.post(path,headers={'Content-Length':str(length),'Content-Type':'multipart/form-data; boundary=pilot'},content=b'')
            assert r.status_code in statuses,(length,r.status_code,r.text)
