"""Independent synthetic adversarial tests of optional private V2 snapshot boundary."""
import asyncio
import copy
import hashlib
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import server_workspace as v1_api,server_workspace_v2 as v2_api
from app.core import server_workspace as core,server_workspace_v2 as remote
from app.core.workspace_snapshot_schema import validate_workspace_snapshot
from app.core.workspace_extensions_v2 import validate_workspace_v2,import_workspace_v2
from test_server_workspace import private_dir,credentials,auth,tiny,snapshot
from test_workspace_extensions_v2 import body,rechain,digest

URL='/api/v2/server-workspaces'
V1_URL='/api/v1/server-workspaces'


def put(client,token,version,data,workspace='alpha',prefix=URL,extra=None):
    return client.put(f'{prefix}/{workspace}',headers={**auth(token),**(extra or {})},json={'expected_version':version,'snapshot':data})


def app_for(store,creds,v1=None):
    app=FastAPI();app.include_router(v2_api.create_router(lambda:v1_api.WorkspaceService(creds,lambda:store)))
    if v1:
        old,old_creds=v1
        app.include_router(v1_api.create_router(lambda:v1_api.WorkspaceService(old_creds,lambda:old)))
    return app


def empty_v2():
    return {'schema':'project-workspace/v2','workspace':tiny(),'extensions':[]}


@pytest.fixture
def store(tmp_path):
    return remote.V2SnapshotStore(private_dir(tmp_path)/'remote-v2.sqlite')


def setup_env(monkeypatch,tmp_path,*,enabled=True):
    path=private_dir(tmp_path)
    a,araw,_=credentials();b,braw,_=credentials()
    v1keys=path/'v1-credentials.json';v2keys=path/'v2-credentials.json'
    for target,raw in ((v1keys,araw),(v2keys,braw)):
        target.write_bytes(raw);target.chmod(0o600)
    v1db=path/'v1.db';v2db=path/'v2.db'
    for key,val in ((v2_api.ENABLED,'true' if enabled else 'false'),(v2_api.CREDENTIALS,str(v2keys)),(v2_api.DATABASE,str(v2db)),
                    (v2_api.V1_ENABLED,'true'),(v2_api.V1_CREDENTIALS,str(v1keys)),(v2_api.V1_DATABASE,str(v1db))):
        monkeypatch.setenv(key,val)
    v2_api.service_from_env.cache_clear();v1_api.service_from_env.cache_clear()
    return a,b,v1keys,v2keys,v1db,v2db


@pytest.fixture(autouse=True)
def clear_service_cache():
    yield
    v2_api.service_from_env.cache_clear();v1_api.service_from_env.cache_clear()


def test_disabled_unmounted_and_bad_auth_never_materializes_db(monkeypatch,tmp_path):
    a,b,_,_,_,db=setup_env(monkeypatch,tmp_path,enabled=False)
    app=FastAPI();assert v2_api.mount_if_enabled(app) is False
    assert not any(getattr(r,'path','').startswith(URL) for r in app.routes)
    monkeypatch.setenv(v2_api.ENABLED,'true');app=FastAPI();assert v2_api.mount_if_enabled(app)
    c=TestClient(app,base_url='https://testserver')
    assert put(c,a['a_write'],0,body()).status_code==404
    assert put(c,b['b_write'],0,body()).status_code==404
    assert put(c,b['a_read'],0,body()).status_code==403
    assert not db.exists()
    assert put(c,b['a_write'],0,body()).status_code==200
    assert db.exists() and db.stat().st_mode&0o077==0


@pytest.mark.parametrize('overlap',['same_db','cross_v1credentials','cross_v1db','same_v2file','symlink','hardlink','duplicate_token'])
def test_version_config_alias_or_reused_cross_role_token_refused(monkeypatch,tmp_path,overlap):
    a,b,v1keys,v2keys,v1db,v2db=setup_env(monkeypatch,tmp_path)
    if overlap=='same_db':monkeypatch.setenv(v2_api.DATABASE,str(v1db))
    elif overlap=='cross_v1credentials':monkeypatch.setenv(v2_api.DATABASE,str(v1keys))
    elif overlap=='cross_v1db':monkeypatch.setenv(v2_api.CREDENTIALS,str(v1db))
    elif overlap=='same_v2file':monkeypatch.setenv(v2_api.DATABASE,str(v2keys))
    elif overlap in ('symlink','hardlink'):
        alias=v2keys.with_name('alias')
        if overlap=='symlink':alias.symlink_to(v1keys)
        else:alias.hardlink_to(v1keys)
        monkeypatch.setenv(v2_api.CREDENTIALS,str(alias))
    elif overlap=='duplicate_token':
        keys=json.loads(v2keys.read_bytes());keys['workspaces']['alpha']['write_sha256']=core.bearer_sha256(a['a_read'])
        v2keys.write_bytes(core.canonical_json(keys))
    with pytest.raises(core.WorkspaceConfigError):v2_api.service_from_env()
    assert not v2db.exists() and not v1db.exists()


def test_exact_canonical_export_and_cross_version_auth_scope(store):
    tokens,_,creds=credentials();old_tokens,_,old_creds=credentials()
    old=core.SnapshotStore(store.path.with_name('v1.db'),validate_workspace_snapshot)
    c=TestClient(app_for(store,creds,(old,old_creds)),base_url='https://testserver')
    data=body();r=put(c,tokens['a_write'],0,data);assert r.status_code==200,r.text
    assert r.json()['snapshot_sha256']==digest(data) and r.json()['version']==1
    assert put(c,old_tokens['a_write'],0,tiny(),prefix=V1_URL).status_code==200
    for action in ('','/export'):
        assert c.get(URL+'/alpha'+action,headers=auth(old_tokens['a_write'])).status_code==404
        assert c.get(URL+'/alpha'+action,headers=auth(tokens['b_write'])).status_code==404
        assert c.get(V1_URL+'/alpha'+action,headers=auth(tokens['a_write'])).status_code==404
    export=c.get(URL+'/alpha/export',headers=auth(tokens['a_read']))
    assert export.status_code==200 and export.content==core.canonical_json({**data,'sha256':digest(data)})
    assert import_workspace_v2(export.content,enabled=True)['body']==data
    assert export.headers['cache-control']=='no-store' and export.headers['x-workspace-version']=='1'
    assert c.get(URL+'/alpha',headers=auth(tokens['a_read'])).json()==r.json()
    assert put(c,tokens['a_read'],1,data).status_code==403
    assert put(c,tokens['a_write'],1,tiny()).status_code==422
    assert put(c,old_tokens['a_write'],1,data,prefix=V1_URL).status_code==422
    assert put(c,tokens['a_write'],1,{**data,'sha256':digest(data)}).status_code==422
    assert c.delete(URL+'/alpha',headers=auth(tokens['a_write'])).status_code==405
    assert c.get(V1_URL+'/alpha',headers=auth(old_tokens['a_read'])).json()['snapshot']==tiny()
    assert c.get(URL+'/alpha',headers=auth(tokens['a_read'])).json()==r.json()
    # Manifest/receipt metadata is allowed, actual documents are not.
    assert all(t.encode() not in store.path.read_bytes() for t in tokens.values())


def test_tls_origin_host_query_duplicate_header_and_wrong_scope(store):
    tokens,_,creds=credentials();app=app_for(store,creds)
    c=TestClient(app,base_url='https://testserver');token=tokens['a_write']
    assert put(c,token,0,empty_v2()).status_code==200
    insecure=TestClient(app,base_url='http://testserver')
    assert insecure.get(URL+'/alpha',headers={**auth(token),'X-Forwarded-Proto':'https'}).status_code==404
    for path,headers in (
        (URL+'/alpha?token='+token,{}),
        (URL+'/alpha?token='+token,auth(token)),
        (URL+'/alpha', {**auth(token),'Origin':'https://evil.invalid'}),
        (URL+'/alpha', {**auth(token),'Origin':'null'}),
        (URL+'/alpha', {**auth(token),'Origin':'https://testserver:444'}),
        (URL+'/alpha', {**auth(token),'Host':'testserver/path'}),
        (URL+'/Alpha',auth(token)),
        (URL+'/%61lpha',auth(token)),
        (URL+'/alpha',[('Authorization','Bearer '+token),('Authorization','Bearer '+tokens['a_read'])]),
        (URL+'/alpha',[('Host','testserver'),('Host','testserver'),('Authorization','Bearer '+token)]),
    ):
        r=c.get(path,headers=headers);assert r.status_code==404,(path,r.status_code)
        assert token not in r.text
    assert c.get(URL+'/alpha',headers={**auth(token),'Origin':'https://testserver'}).status_code==200
    # URL-token requests are rejected but proxy/access log sanitization is
    # a deployment responsibility; never claim that a malicious URL cannot
    # be recorded by an upstream HTTP access logger.


def historical_append(old,anchor):
    b=copy.deepcopy(old);d=b['workspace']['projects'][1];entry=b['extensions'][1]
    event=copy.deepcopy(entry['events'][-1])
    event['kind']='graph_add';event['payload']={'downstream':d['items'][2]['id'],'prerequisite':d['items'][3]['id']}
    event['dossierSeq']=anchor;event['dossierHistorySha256']=digest(d['history'][:anchor])
    entry['events'].append(event);rechain(entry)
    return b


def test_remote_forward_rejects_new_retroactive_anchor_and_rehashed_history(store):
    tokens,_,creds=credentials();c=TestClient(app_for(store,creds),base_url='https://testserver')
    old=body();r=put(c,tokens['a_write'],0,old);assert r.status_code==200,r.text
    head=len(old['workspace']['projects'][1]['history'])
    stale=historical_append(old,head-1)
    validate_workspace_v2(stale)  # valid offline, not a new remote append
    bad=put(c,tokens['a_write'],1,stale);assert bad.status_code==422,bad.text
    altered=copy.deepcopy(old);altered['extensions'][0]['events'][0]['note']='Different coherent history';rechain(altered['extensions'][0]);validate_workspace_v2(altered)
    assert put(c,tokens['a_write'],1,altered).status_code==422
    deleted=copy.deepcopy(old);deleted['extensions'].pop();validate_workspace_v2(deleted)
    assert put(c,tokens['a_write'],1,deleted).status_code==422
    assert put(c,tokens['a_write'],1,empty_v2()).status_code==422
    assert c.get(URL+'/alpha',headers=auth(tokens['a_read'])).json()==r.json()
    good=historical_append(old,head);validate_workspace_v2(good)
    fresh=put(c,tokens['a_write'],1,good);assert fresh.status_code==200,fresh.text
    assert fresh.json()['version']==2
    assert put(c,tokens['a_write'],1,good).status_code==409
    # Initial remote import of a valid historical local dossier is explicit;
    # history anchors predating its final base head are permitted.
    second=put(c,tokens['b_write'],0,stale,workspace='beta')
    assert second.status_code==200,second.text


@pytest.mark.parametrize('mutation',['graph','witness','receipt-raw','data-uri'])
def test_tampered_rehashed_v2_graph_milestone_and_raw_file_payload_refused(store,mutation):
    b=body();entry=b['extensions'][0]
    if mutation=='graph':entry['events'][0]['payload']['prerequisite']='missing-item'
    elif mutation=='witness':b['extensions'][1]['events'][1]['payload']['witnesses']=[]
    elif mutation=='receipt-raw':
        ev=next(x for x in entry['events'] if x['kind']=='milestone_append' and x['payload']['receipt'] is not None)
        ev['payload']['receipt']['raw_bytes_base64']='JVBERi0xLjQK'
    elif mutation=='data-uri':entry['events'][0]['note']='prefix data:application/pdf;base64,JVBERi0xLjQK'
    for ext in b['extensions']:rechain(ext)
    with pytest.raises(core.WorkspaceInputError):store.put('alpha',0,b)
    assert store.get('alpha') is None


def test_simultaneous_cross_instances_compare_and_swap_and_cross_schema_isolation(store):
    old=body();store.put('alpha',0,old)
    other=remote.V2SnapshotStore(store.path)
    v1=core.SnapshotStore(store.path.with_name('old.sqlite'),validate_workspace_snapshot)
    v1.put('alpha',0,tiny())
    candidate_a=copy.deepcopy(old);candidate_a['workspace']['selectedId']=None
    candidate_b=copy.deepcopy(old);candidate_b['workspace']['selectedId']=old['workspace']['projects'][1]['project']['id']
    barrier=threading.Barrier(2)
    def write(instance,value):
        barrier.wait(3)
        try:return ('saved',instance.put('alpha',1,value))
        except core.WorkspaceConflict as e:return ('stale',e.current_version)
    with ThreadPoolExecutor(2) as pool:
        a=pool.submit(write,store,candidate_a);b=pool.submit(write,other,candidate_b)
        results=[a.result(),b.result()]
    assert sorted(x[0] for x in results)==['saved','stale']
    winner=next(x[1] for x in results if x[0]=='saved')
    assert winner['version']==2 and other.get('alpha')==winner
    assert v1.get('alpha')['version']==1
    # Mixed schemas cannot be reinterpreted after restart.
    before=store.path.read_bytes();other_before=v1.path.read_bytes()
    with pytest.raises(core.WorkspaceStorageError):core.SnapshotStore(store.path,validate_workspace_snapshot)
    with pytest.raises(core.WorkspaceStorageError):remote.V2SnapshotStore(v1.path)
    assert store.path.read_bytes()==before and v1.path.read_bytes()==other_before


def test_corrupt_row_rehashed_schema_still_rejected_after_restart(store):
    good=store.put('alpha',0,body())
    invalid=copy.deepcopy(good['snapshot']);invalid['extensions'][0]['events'][0]['payload']['prerequisite']='missing-item'
    rechain(invalid['extensions'][0])
    raw=core.canonical_json(invalid);h=hashlib.sha256(raw).hexdigest()
    with sqlite3.connect(store.path) as conn:
        conn.execute('UPDATE workspaces SET snapshot_json=?,snapshot_sha256=?,record_sha256=? WHERE workspace_id=?',
            (raw,h,core._record_hash('alpha',1,h,good['updated_at']),'alpha'))
    reopened=remote.V2SnapshotStore(store.path)
    with pytest.raises(core.WorkspaceStorageError):reopened.get('alpha')
    with pytest.raises(core.WorkspaceStorageError):reopened.put('alpha',1,body())
    with sqlite3.connect(store.path) as conn:assert conn.execute('SELECT version,snapshot_json FROM workspaces').fetchone()==(1,raw)


def test_byte_limit_portable_envelope_and_replay_limits(store,monkeypatch):
    b=body();limit=len(core.canonical_json({**b,'sha256':digest(b)}))
    monkeypatch.setattr(remote,'MAX_V2_LOCAL_BYTES',limit-1)
    with pytest.raises(core.WorkspaceInputError):store.put('alpha',0,b)
    monkeypatch.setattr(remote,'MAX_V2_LOCAL_BYTES',limit)
    assert store.put('alpha',0,b)['version']==1


@pytest.mark.asyncio
async def test_v2_admission_retained_during_slow_actual_asgi_response_transfer(store):
    tokens,_,creds=credentials();store.put('alpha',0,body());app=app_for(store,creds)
    began=asyncio.Event();unblock=asyncio.Event();messages=[]
    path=URL+'/alpha/export'
    scope={'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},'http_version':'1.1','method':'GET',
           'scheme':'https','path':path,'raw_path':path.encode(),'query_string':b'','root_path':'',
           'headers':[(b'host',b'testserver'),(b'authorization',('Bearer '+tokens['a_read']).encode())],
           'client':('127.0.0.1',1234),'server':('testserver',443)}
    async def receive():return {'type':'http.request','body':b'','more_body':False}
    async def send(message):
        messages.append(message)
        if message['type']=='http.response.body':
            began.set();await unblock.wait()
    slow=asyncio.create_task(app(scope,receive,send))
    try:
        await asyncio.wait_for(began.wait(),3)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://testserver') as c:
            busy=await c.get(URL+'/alpha',headers=auth(tokens['a_read']))
            assert busy.status_code==429
            assert busy.headers['retry-after']
            unblock.set();await asyncio.wait_for(slow,3)
            assert (await c.get(URL+'/alpha',headers=auth(tokens['a_read']))).status_code==200
    finally:
        unblock.set()
        if not slow.done():await asyncio.wait_for(slow,3)
    assert messages[0]['status']==200


@pytest.mark.asyncio
async def test_v2_external_asgi_task_cancel_retains_slot_until_thread_reaped(store,monkeypatch):
    old=store.put('alpha',0,body());tokens,_,creds=credentials();app=app_for(store,creds)
    entered=threading.Event();leave=threading.Event();actual=store.get
    def slow(key):
        if not entered.is_set():
            entered.set();assert leave.wait(5)
        return actual(key)
    monkeypatch.setattr(store,'get',slow)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://testserver') as c:
        task=asyncio.create_task(c.get(URL+'/alpha',headers=auth(tokens['a_read'])))
        try:
            assert await asyncio.to_thread(entered.wait,3)
            task.cancel();await asyncio.sleep(.05)
            # The raw task cancellation must not admit a new replay/read
            # while an abandoned native thread is still executing.
            busy=await c.get(URL+'/alpha',headers=auth(tokens['a_read']))
            assert busy.status_code==429
        finally:
            leave.set()
            with pytest.raises(asyncio.CancelledError):await asyncio.wait_for(task,3)
        assert (await c.get(URL+'/alpha',headers=auth(tokens['a_read']))).json()==old


def test_malformed_json_body_limits_and_no_mutation(store,monkeypatch):
    tokens,_,creds=credentials();c=TestClient(app_for(store,creds),base_url='https://testserver')
    token=tokens['a_write'];base=body();r=put(c,token,0,base);assert r.status_code==200
    raw=core.canonical_json({'expected_version':1,'snapshot':base})
    malformed=[
        raw.replace(b'"expected_version":1',b'"expected_version":1,"expected_version":0',1),
        b'{"expected_version":1,"snapshot":'+b'['*40+b'0'+b']'*40+b'}',
        b'{"expected_version":1,"snapshot":1e9999}',
        b'{"expected_version":1,"snapshot":NaN}',
        raw+b'\xff',
    ]
    for payload in malformed:
        bad=c.put(URL+'/alpha',headers={**auth(token),'Content-Type':'application/json'},content=payload)
        assert bad.status_code==400
    assert c.put(URL+'/alpha',headers={**auth(token),'Content-Type':'text/plain'},content=raw).status_code==415
    assert c.put(URL+'/alpha',headers={**auth(token),'Content-Type':'application/json','Content-Encoding':'gzip'},content=raw).status_code==415
    monkeypatch.setattr(v1_api,'MAX_REQUEST_BYTES',len(raw)-1)
    assert c.put(URL+'/alpha',headers={**auth(token),'Content-Type':'application/json'},content=raw).status_code==413
    assert c.get(URL+'/alpha',headers=auth(tokens['a_read'])).json()==r.json()


@pytest.mark.asyncio
async def test_cancelled_put_finishes_atomic_write_before_unlock_and_needs_readback(store,monkeypatch):
    tokens,_,creds=credentials();app=app_for(store,creds)
    entered=threading.Event();leave=threading.Event();actual=store.put
    def slow(*args):
        entered.set();assert leave.wait(5)
        return actual(*args)
    monkeypatch.setattr(store,'put',slow)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://testserver') as c:
        task=asyncio.create_task(c.put(URL+'/alpha',headers=auth(tokens['a_write']),json={'expected_version':0,'snapshot':empty_v2()}))
        try:
            assert await asyncio.to_thread(entered.wait,3)
            task.cancel();await asyncio.sleep(.05)
            assert (await c.get(URL+'/alpha',headers=auth(tokens['a_read']))).status_code==429
        finally:
            leave.set()
            with pytest.raises(asyncio.CancelledError):await asyncio.wait_for(task,3)
        # No promise of rollback on loss of client connection. Authoritative
        # readback reveals the atomically finished commit and version.
        r=await c.get(URL+'/alpha',headers=auth(tokens['a_read']))
        assert r.status_code==200 and r.json()['version']==1 and r.json()['snapshot']==empty_v2()


def test_live_v1_cached_credential_rotation_cannot_reuse_in_v2(monkeypatch,tmp_path):
    a,b,v1keys,v2keys,_,v2db=setup_env(monkeypatch,tmp_path)
    live=v1_api.service_from_env()
    assert core.authorization_role(live.credentials,'alpha',a['a_read'])=='read'
    # File was rotated without process restart. V1 still authorizes A.
    _,rotated,_=credentials();v1keys.write_bytes(rotated)
    keys=json.loads(v2keys.read_bytes());keys['workspaces']['alpha']['write_sha256']=core.bearer_sha256(a['a_read'])
    v2keys.write_bytes(core.canonical_json(keys))
    assert core.authorization_role(v1_api.service_from_env().credentials,'alpha',a['a_read'])=='read'
    with pytest.raises(core.WorkspaceConfigError):v2_api.service_from_env()
    assert not v2db.exists()


@pytest.mark.asyncio
async def test_v2_response_send_deadline_releases_admission_after_timeout(store,monkeypatch):
    tokens,_,creds=credentials();store.put('alpha',0,empty_v2());app=app_for(store,creds)
    monkeypatch.setattr(v1_api,'RESPONSE_TIMEOUT_SECONDS',.05)
    sent=asyncio.Event()
    p=URL+'/alpha'
    scope={'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},'http_version':'1.1','method':'GET',
           'scheme':'https','path':p,'raw_path':p.encode(),'query_string':b'','root_path':'',
           'headers':[(b'host',b'testserver'),(b'authorization',('Bearer '+tokens['a_read']).encode())],
           'client':('127.0.0.1',1234),'server':('testserver',443)}
    async def receive():return {'type':'http.request','body':b'','more_body':False}
    async def send(message):
        if message['type']=='http.response.body':
            sent.set();await asyncio.sleep(10)
    with pytest.raises(TimeoutError):await asyncio.wait_for(app(scope,receive,send),2)
    assert sent.is_set()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://testserver') as c:
        assert (await c.get(URL+'/alpha',headers=auth(tokens['a_read']))).status_code==200
