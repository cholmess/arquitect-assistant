"""Private V2 server adapter tests; no deployment or customer data."""
import copy
import hashlib
import json
import secrets
import sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import server_workspace as v1_api, server_workspace_v2 as api
from app.core.server_workspace import (
    SnapshotStore, WorkspaceConfigError, WorkspaceStorageError, WorkspaceInputError,
    WorkspaceConflict, canonical_json, bearer_sha256, load_credentials, _record_hash,
)
from app.core.server_workspace_v2 import V2SnapshotStore, MAX_DB_BYTES, MAX_JOURNAL_BYTES
from app.core.workspace_snapshot_schema import validate_workspace_snapshot
from app.core.workspace_extensions_v2 import import_workspace_v2

URL=api.PREFIX
FIXTURE=json.loads((Path(__file__).parent/'fixtures/workspace_extensions_v2.json').read_bytes())
ENVELOPE=json.loads(FIXTURE['portableJson'])
BODY={key:value for key,value in ENVELOPE.items() if key!='sha256'}


def body():return copy.deepcopy(BODY)
def auth(token):return {'Authorization':'Bearer '+token}
def creds():
    tokens={k:secrets.token_urlsafe(32) for k in ('a','read','b')}
    raw=canonical_json({'version':1,'workspaces':{
        'alpha':{'write_sha256':bearer_sha256(tokens['a']),'read_sha256':bearer_sha256(tokens['read'])},
        'beta':{'write_sha256':bearer_sha256(tokens['b'])},
    }})
    return tokens,raw,load_credentials(raw)


@pytest.fixture
def private(tmp_path):
    p=tmp_path/'private';p.mkdir(mode=0o700);return p


@pytest.fixture
def store(private):return V2SnapshotStore(private/'v2.sqlite')


def app_for(store,credentials):
    app=FastAPI()
    app.include_router(api.create_router(lambda:api.WorkspaceService(credentials,lambda:store)))
    return app


def put(client,token,value,version=0,workspace='alpha'):
    return client.put(f'{URL}/{workspace}',headers=auth(token),json={'expected_version':version,'snapshot':value})


def change(value):
    value=copy.deepcopy(value)
    value['workspace']['selectedId']=None
    return value


def write_private(path,raw):
    path.write_bytes(raw);path.chmod(0o600);return str(path)


def configure(monkeypatch,private):
    tokens,raw,_=creds()
    for name in (api.V1_ENABLED,api.V1_DATABASE,api.V1_CREDENTIALS):monkeypatch.delenv(name,raising=False)
    monkeypatch.setenv(api.ENABLED,'true')
    monkeypatch.setenv(api.CREDENTIALS,write_private(private/'v2-keys.json',raw))
    monkeypatch.setenv(api.DATABASE,str(private/'v2.sqlite'))
    api.service_from_env.cache_clear()
    return tokens


def test_default_unmounted_and_disabled_provider_no_storage(monkeypatch,private):
    monkeypatch.delenv(api.ENABLED,raising=False)
    monkeypatch.setenv(api.DATABASE,str(private/'never.sqlite'))
    api.service_from_env.cache_clear()
    try:
        app=FastAPI()
        assert not api.mount_if_enabled(app)
        assert not any(getattr(r,'path','').startswith(URL) for r in app.routes)
        from main import app as main
        assert not any(getattr(r,'path','').startswith(URL) for r in main.routes)
        app.include_router(api.create_router())
        assert put(TestClient(app,base_url='https://testserver'),secrets.token_urlsafe(32),body()).status_code==404
        assert not (private/'never.sqlite').exists()
    finally:api.service_from_env.cache_clear()


def test_opt_in_auth_origin_and_no_lazy_db_before_authorized(monkeypatch,private):
    tokens=configure(monkeypatch,private)
    try:
        app=FastAPI();assert api.mount_if_enabled(app)
        insecure=TestClient(app,base_url='http://testserver')
        assert put(insecure,tokens['a'],body()).status_code==404
        secure=TestClient(app,base_url='https://testserver')
        assert put(secure,tokens['b'],body()).status_code==404
        assert put(secure,tokens['read'],body()).status_code==403
        assert secure.put(URL+'/alpha',headers={**auth(tokens['a']),'Origin':'https://evil.invalid'},json={'expected_version':0,'snapshot':body()}).status_code==404
        assert not (private/'v2.sqlite').exists()
        result=put(secure,tokens['a'],body())
        assert result.status_code==200,result.text
        assert result.headers['cache-control']=='no-store'
        assert (private/'v2.sqlite').exists()
        for token in tokens.values():
            assert token.encode() not in (private/'v2.sqlite').read_bytes()
    finally:api.service_from_env.cache_clear()


def test_export_exact_js_bytes_cas_and_snapshot_isolation(store):
    tokens,_,credentials=creds();client=TestClient(app_for(store,credentials),base_url='https://testserver')
    initial=put(client,tokens['a'],body());assert initial.status_code==200,initial.text
    first=initial.json()
    assert first['version']==1 and first['snapshot']==body()
    assert first['snapshot_sha256']==ENVELOPE['sha256']
    assert client.get(URL+'/alpha',headers=auth(tokens['read'])).json()==first
    assert client.get(URL+'/beta',headers=auth(tokens['a'])).status_code==404
    exported=client.get(URL+'/alpha/export',headers=auth(tokens['read']))
    assert exported.status_code==200 and exported.content==FIXTURE['portableJson'].encode()
    assert exported.headers['x-workspace-version']=='1'
    assert import_workspace_v2(exported.content,enabled=True)['body']==BODY
    next_value=change(BODY)
    changed=put(client,tokens['a'],next_value,1);assert changed.status_code==200
    assert changed.json()['version']==2
    stale=put(client,tokens['a'],body(),1)
    assert stale.status_code==409 and stale.json()['detail']['current_version']==2
    assert put(client,tokens['b'],body(),workspace='beta').status_code==200
    assert client.get(URL+'/alpha',headers=auth(tokens['a'])).json()['snapshot']==next_value


def test_v1_v2_database_schema_cross_open_and_payload_isolation(private):
    v1=SnapshotStore(private/'v1.sqlite',validate_workspace_snapshot)
    v2=V2SnapshotStore(private/'v2.sqlite')
    base=body()['workspace']
    assert v1.put('alpha',0,base)['snapshot']==base
    assert v2.put('alpha',0,body())['snapshot']==BODY
    with pytest.raises(WorkspaceStorageError):V2SnapshotStore(v1.path)
    with pytest.raises(WorkspaceStorageError):SnapshotStore(v2.path,validate_workspace_snapshot)
    with pytest.raises(WorkspaceInputError):v1.put('alpha',1,body())
    with pytest.raises(WorkspaceInputError):v2.put('alpha',1,base)
    assert v1.get('alpha')['version']==v2.get('alpha')['version']==1


def test_v2_path_cross_role_and_active_v1_digest_overlap(monkeypatch,private):
    tokens=configure(monkeypatch,private)
    v1_api.service_from_env.cache_clear()
    try:
        monkeypatch.setenv(api.V1_DATABASE,str(private/'v2-keys.json'))
        with pytest.raises(WorkspaceConfigError):api.service_from_env()
        monkeypatch.delenv(api.V1_DATABASE)
        monkeypatch.setenv(api.V1_ENABLED,'true')
        monkeypatch.setenv(api.V1_DATABASE,str(private/'v1.sqlite'))
        raw=(private/'v2-keys.json').read_bytes()
        monkeypatch.setenv(api.V1_CREDENTIALS,write_private(private/'v1-keys.json',raw))
        with pytest.raises(WorkspaceConfigError):api.service_from_env()
        _,independent,_=creds()
        write_private(private/'v1-keys.json',independent)
        # Disk rotation without restart cannot bypass live V1 token isolation.
        with pytest.raises(WorkspaceConfigError):api.service_from_env()
        v1_api.service_from_env.cache_clear()
        assert api.service_from_env() is not None
        assert not (private/'v2.sqlite').exists()
    finally:
        api.service_from_env.cache_clear()
        v1_api.service_from_env.cache_clear()


def test_simultaneous_two_store_instances_exact_cas_restart(private):
    one=V2SnapshotStore(private/'concurrent.sqlite')
    two=V2SnapshotStore(one.path)
    one.put('alpha',0,body())
    barrier=Barrier(2)
    def write(store,day):
        candidate=body();candidate['workspace']['updatedAt']=f'2027-01-{day:02d}T12:00:00.000Z'
        barrier.wait(timeout=5)
        try:return store.put('alpha',1,candidate)
        except WorkspaceConflict as exc:return exc.current_version
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.submit(write,one,1),pool.submit(write,two,2)
        values=(a.result(timeout=20),b.result(timeout=20))
    winner=next(x for x in values if isinstance(x,dict))
    assert sorted(x for x in values if isinstance(x,int))==[2]
    reopened=V2SnapshotStore(one.path);assert reopened.get('alpha')==winner


@pytest.mark.parametrize('mutation',['removed_extension','deleted_project','unknown_source','rehashed_corrupt_history','v1','bad_digest'])
def test_remote_declines_lossy_or_forged_metadata(store,mutation):
    first=store.put('alpha',0,body());candidate=body()
    if mutation=='removed_extension':candidate['extensions'].pop()
    elif mutation=='deleted_project':
        d=candidate['workspace']['projects'].pop()
        candidate['workspace']['selectedId']=None
        candidate['extensions']=[e for e in candidate['extensions'] if e['project']['id']!=d['project']['id']]
    elif mutation=='unknown_source':candidate['source_bytes']='data:application/pdf;base64,AA=='
    elif mutation=='rehashed_corrupt_history':
        ext=candidate['extensions'][0];ext['events'][0]['dossierHistorySha256']='0'*64
        prev=None
        for e in ext['events']:
            e['previousEventSha256']=prev
            e['eventSha256']=hashlib.sha256(canonical_json({k:v for k,v in e.items() if k!='eventSha256'})).hexdigest();prev=e['eventSha256']
        ext['headSha256']=prev
    elif mutation=='v1':candidate=candidate['workspace']
    else:candidate['sha256']=ENVELOPE['sha256']
    with pytest.raises(WorkspaceInputError):store.put('alpha',1,candidate)
    assert store.get('alpha')==first


def test_corrupted_storage_even_rehashed_semantically_invalid(store):
    first=store.put('alpha',0,body())
    broken=body();broken['extensions'][0]['headSha256']='0'*64
    raw=canonical_json(broken);digest=hashlib.sha256(raw).hexdigest()
    with sqlite3.connect(store.path) as conn:
        conn.execute('UPDATE workspaces SET snapshot_json=?,snapshot_sha256=?,record_sha256=? WHERE workspace_id=?',
                     (raw,digest,_record_hash('alpha',1,digest,first['updated_at']),'alpha'))
    with pytest.raises(WorkspaceStorageError):store.get('alpha')
    with pytest.raises(WorkspaceStorageError):store.put('alpha',1,body())


def test_db_and_journal_size_limits_fail_closed(private):
    oversized=private/'oversized.sqlite'
    oversized.touch();oversized.chmod(0o600)
    with oversized.open('r+b') as f:f.truncate(MAX_DB_BYTES+1)
    with pytest.raises(WorkspaceStorageError):V2SnapshotStore(oversized)
    oversized.unlink()
    store=V2SnapshotStore(private/'v2.sqlite')
    journal=Path(str(store.path)+'-journal');journal.touch();journal.chmod(0o600)
    with journal.open('r+b') as f:f.truncate(MAX_JOURNAL_BYTES+1)
    with pytest.raises(WorkspaceStorageError):store.get('alpha')


def test_main_has_v2_namespace_only_on_explicit_operator_flag():
    import os, subprocess, sys
    env = {k: v for k, v in os.environ.items() if not k.startswith("ARCHITECT_WORKSPACE_")}
    root = Path(__file__).resolve().parents[1]
    probe = "from main import app; import os; present=any(getattr(r,'path','').startswith('/api/v2/server-workspaces/') for r in app.routes); assert present == (os.getenv('ARCHITECT_WORKSPACE_V2_SERVER_ENABLED') == 'true')"
    subprocess.run([sys.executable, "-c", probe], cwd=root, env=env, check=True, timeout=30)
    subprocess.run([sys.executable, "-c", probe], cwd=root,
                   env={**env, api.ENABLED: "true"}, check=True, timeout=30)
