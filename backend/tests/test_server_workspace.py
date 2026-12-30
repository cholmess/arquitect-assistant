import asyncio
import copy
import hashlib
import json
import os
import secrets
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import server_workspace as api
from app.core.server_workspace import (
    SnapshotStore, WorkspaceConflict, WorkspaceConfigError, WorkspaceInputError,
    WorkspaceStorageError, bearer_sha256, load_credentials, credentials_from_file,
    authorization_role, canonical_json, strict_json, MAX_SNAPSHOT_BYTES,
)
from app.core.workspace_snapshot_schema import validate_workspace_snapshot

URL='/api/v1/server-workspaces'
FIXTURE=strict_json((Path(__file__).parent/'fixtures/workspace_model_v1.json').read_bytes())


def snapshot():return copy.deepcopy(FIXTURE['workspace'])


def tiny():return {'schema':'project-workspace/v1','projects':[],'selectedId':None,'updatedAt':'2026-12-29T12:00:00.000Z'}


def changed(value):
    value=copy.deepcopy(value);value['selectedId']=None;return value


def private_dir(tmp_path):
    path=tmp_path/'private';path.mkdir(mode=0o700);return path


def credentials():
    tokens={k:secrets.token_urlsafe(32) for k in ('a_write','a_read','b_write')}
    raw=canonical_json({'version':1,'workspaces':{'alpha':{'write_sha256':bearer_sha256(tokens['a_write']),'read_sha256':bearer_sha256(tokens['a_read'])},'beta':{'write_sha256':bearer_sha256(tokens['b_write'])}}})
    return tokens,raw,load_credentials(raw)


def auth(token):return {'Authorization':'Bearer '+token}


def application(store_factory,creds):
    app=FastAPI();app.include_router(api.create_router(lambda:api.WorkspaceService(creds,store_factory)));return app


def put(client,workspace,token,version,data):
    return client.put(f'{URL}/{workspace}',headers=auth(token),json={'expected_version':version,'snapshot':data})


@pytest.fixture
def store(tmp_path):return SnapshotStore(private_dir(tmp_path)/'workspace.sqlite',validate_workspace_snapshot)


def test_default_disabled_and_router_unmounted_in_main(monkeypatch,tmp_path):
    monkeypatch.delenv('ARCHITECT_WORKSPACE_SERVER_ENABLED',raising=False)
    monkeypatch.setenv('ARCHITECT_WORKSPACE_DB_PATH',str(tmp_path/'must-not-create.sqlite'))
    monkeypatch.setenv('ARCHITECT_WORKSPACE_CREDENTIALS_FILE',str(tmp_path/'not-present.json'))
    api.service_from_env.cache_clear()
    try:
        app=FastAPI();app.include_router(api.create_router());client=TestClient(app,base_url='https://testserver')
        result=put(client,'alpha',secrets.token_urlsafe(32),0,snapshot())
        assert result.status_code==404 and result.headers['cache-control']=='no-store'
        assert not (tmp_path/'must-not-create.sqlite').exists()
        from main import app as central
        assert not any(path.startswith(URL) for path in central.openapi()['paths'])
    finally:api.service_from_env.cache_clear()


def test_credential_config_private_and_no_cross_workspace_duplicate(tmp_path):
    tokens,raw,creds=credentials()
    assert authorization_role(creds,'alpha',tokens['a_write'])=='write'
    assert authorization_role(creds,'alpha',tokens['a_read'])=='read'
    assert authorization_role(creds,'beta',tokens['a_write']) is None
    assert authorization_role(creds,'unknown',tokens['a_write']) is None
    assert authorization_role(creds,'alpha','short') is None
    value=strict_json(raw);value['workspaces']['beta']['write_sha256']=value['workspaces']['alpha']['write_sha256']
    with pytest.raises(WorkspaceConfigError):load_credentials(canonical_json(value))
    value=strict_json(raw);value['workspaces']['alpha']['write_sha256']=tokens['a_write']
    with pytest.raises(WorkspaceConfigError):load_credentials(canonical_json(value))
    private=private_dir(tmp_path);config=private/'keys.json';config.write_bytes(raw);config.chmod(0o644)
    with pytest.raises(WorkspaceConfigError):credentials_from_file(config)
    config.chmod(0o600);assert credentials_from_file(config)==creds
    link=private/'link.json';link.symlink_to(config)
    with pytest.raises(WorkspaceConfigError):credentials_from_file(link)


def test_explicit_env_enable_https_only_and_no_db_for_invalid_auth(monkeypatch,tmp_path):
    tokens,raw,_=credentials();private=private_dir(tmp_path);config=private/'keys.json';config.write_bytes(raw);config.chmod(0o600)
    db=private/'snapshots.sqlite'
    monkeypatch.setenv('ARCHITECT_WORKSPACE_SERVER_ENABLED','true')
    monkeypatch.setenv('ARCHITECT_WORKSPACE_DB_PATH',str(db));monkeypatch.setenv('ARCHITECT_WORKSPACE_CREDENTIALS_FILE',str(config))
    api.service_from_env.cache_clear()
    try:
        app=FastAPI();app.include_router(api.create_router())
        insecure=TestClient(app,base_url='http://testserver');assert put(insecure,'alpha',tokens['a_write'],0,snapshot()).status_code==404
        client=TestClient(app,base_url='https://testserver')
        assert put(client,'alpha',tokens['b_write'],0,snapshot()).status_code==404 and not db.exists()
        assert put(client,'alpha',tokens['a_read'],0,snapshot()).status_code==403 and not db.exists()
        assert put(client,'alpha',tokens['a_write'],0,snapshot()).status_code==200
        assert db.exists() and (db.stat().st_mode&0o077)==0
        raw_db=db.read_bytes()
        for token in tokens.values():assert token.encode() not in raw_db and token.encode() not in config.read_bytes()
    finally:api.service_from_env.cache_clear()


def test_exact_portable_backup_multi_workspace_isolation_read_role_and_cas(store):
    tokens,raw,creds=credentials();client=TestClient(application(lambda:store,creds),base_url='https://testserver')
    a=put(client,'alpha',tokens['a_write'],0,snapshot());assert a.status_code==200 and a.json()['version']==1
    assert a.json()['snapshot']==snapshot() and a.json()['snapshot_sha256']==hashlib.sha256(canonical_json(snapshot())).hexdigest()
    b=put(client,'beta',tokens['b_write'],0,tiny());assert b.status_code==200 and b.json()['version']==1
    for action in ('','/export'):
        assert client.get(f'{URL}/alpha{action}',headers=auth(tokens['b_write'])).status_code==404
        assert client.get(f'{URL}/beta{action}',headers=auth(tokens['a_write'])).status_code==404
        assert client.get(f'{URL}/missing{action}',headers=auth(tokens['a_read'])).status_code==404
    assert client.get(f'{URL}/alpha',headers=auth(tokens['a_read'])).json()==a.json()
    duplicate=client.get(f'{URL}/alpha',headers=[('Authorization','Bearer '+tokens['a_read']),('Authorization','Bearer '+tokens['a_write'])])
    assert duplicate.status_code==404
    assert put(client,'alpha',tokens['a_read'],1,changed(snapshot())).status_code==403
    export=client.get(f'{URL}/alpha/export',headers=auth(tokens['a_read']))
    assert export.status_code==200 and export.json()==FIXTURE
    assert export.headers['x-workspace-version']=='1' and export.headers['cache-control']=='no-store'
    assert export.headers['content-disposition']=='attachment; filename="workspace-alpha.json"'
    assert export.headers['vary']=='Authorization'
    stale=put(client,'alpha',tokens['a_write'],0,tiny());assert stale.status_code==409 and stale.json()['detail']['current_version']==1
    fresh=put(client,'alpha',tokens['a_write'],1,changed(snapshot()));assert fresh.status_code==200 and fresh.json()['version']==2
    assert client.get(f'{URL}/beta',headers=auth(tokens['b_write'])).json()==b.json()
    reopened=SnapshotStore(store.path,validate_workspace_snapshot);assert reopened.get('alpha')==fresh.json()


def test_concurrent_cas_one_winner_and_other_stale(store):
    store.put('alpha',0,snapshot());barrier=threading.Barrier(2)
    def writer(value):
        barrier.wait(3)
        try:return ('saved',store.put('alpha',1,value))
        except WorkspaceConflict as exc:return ('conflict',exc.current_version)
    with ThreadPoolExecutor(2) as pool:
        first=pool.submit(writer,tiny());second=pool.submit(writer,changed(snapshot()));results=[first.result(),second.result()]
    assert sorted(x[0] for x in results)==['conflict','saved']
    winner=next(x[1] for x in results if x[0]=='saved');assert winner['version']==2 and store.get('alpha')==winner
    assert next(x[1] for x in results if x[0]=='conflict')==2


def test_disk_failure_before_commit_rolls_back_and_releases_transaction(store,monkeypatch):
    original=store.put('alpha',0,snapshot());connect=store._connection
    class FailingCommit:
        def __init__(self,conn):self.conn=conn
        def execute(self,*a,**k):return self.conn.execute(*a,**k)
        def commit(self):raise sqlite3.OperationalError('simulated I/O failure')
    @contextmanager
    def failing():
        with connect() as conn:yield FailingCommit(conn)
    monkeypatch.setattr(store,'_connection',failing)
    with pytest.raises(WorkspaceStorageError):store.put('alpha',1,tiny())
    monkeypatch.setattr(store,'_connection',connect)
    assert store.get('alpha')==original and store.put('alpha',1,tiny())['version']==2


@pytest.mark.parametrize('mutation',["UPDATE workspaces SET snapshot_json=x'7b7d' WHERE workspace_id='alpha'", "UPDATE workspaces SET version=9 WHERE workspace_id='alpha'", "UPDATE workspaces SET workspace_id='beta' WHERE workspace_id='alpha'"])
def test_corrupt_row_version_or_workspace_binding_is_not_recovered_or_overwritten(store,mutation):
    store.put('alpha',0,snapshot())
    with sqlite3.connect(store.path) as conn:conn.execute(mutation)
    target='beta' if 'workspace_id=\'beta\'' in mutation else 'alpha'
    with pytest.raises(WorkspaceStorageError):store.get(target)
    with pytest.raises(WorkspaceStorageError):store.put(target,1,tiny())


def test_corrupt_database_and_disappeared_path_fail_closed(tmp_path):
    private=private_dir(tmp_path);bad=private/'corrupt.sqlite';bad.write_bytes(b'not sqlite');bad.chmod(0o600)
    with pytest.raises(WorkspaceStorageError):SnapshotStore(bad,validate_workspace_snapshot)
    path=private/'new.sqlite';store=SnapshotStore(path,validate_workspace_snapshot);path.unlink()
    with pytest.raises(WorkspaceStorageError):store.get('alpha')
    assert not path.exists()
    wrong=private/'unrelated.sqlite'
    with sqlite3.connect(wrong) as conn:conn.execute('CREATE TABLE unrelated(x)')
    wrong.chmod(0o600)
    with pytest.raises(WorkspaceStorageError):SnapshotStore(wrong,validate_workspace_snapshot)
    with pytest.raises(WorkspaceConfigError):SnapshotStore('relative.sqlite',validate_workspace_snapshot)
    public=tmp_path/'public';public.mkdir();public.chmod(0o755)
    with pytest.raises(WorkspaceConfigError):SnapshotStore(public/'db.sqlite',validate_workspace_snapshot)


@pytest.mark.parametrize('where', ['project','evidence','event','data_uri','encoded_text'])
def test_metadata_allowlist_rejects_document_payloads(store,where):
    value=snapshot();dossier=value['projects'][0]
    if where=='project':dossier['project']['fileBytes']='c2Vuc2l0aXZl'
    elif where=='evidence':next(i for i in dossier['items'] if i['evidence'])['evidence'][0]['content']='pdf content'
    elif where=='event':dossier['history'][0]['details']['data']['sourceBytes']=[1,2,3]
    elif where=='data_uri':dossier['items'][0]['description']='data:application/pdf;base64,abcdef'
    else:dossier['items'][0]['description']='a'*300
    with pytest.raises(WorkspaceInputError):store.put('alpha',0,value)
    assert store.get('alpha') is None


@pytest.mark.asyncio
async def test_body_is_bounded_and_unauthorized_or_read_only_does_not_read(store):
    tokens,raw,creds=credentials();app=application(lambda:store,creds)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://testserver') as client:
        count=0
        async def data():
            nonlocal count
            count+=1;yield b'{}'
        for token,code in ((tokens['b_write'],404),(tokens['a_read'],403)):
            response=await client.put(f'{URL}/alpha',headers={**auth(token),'Content-Type':'application/json'},content=data())
            assert response.status_code==code and count==0
        response=await client.put(f'{URL}/alpha',headers={**auth(tokens['a_write']),'Content-Type':'application/json','Content-Length':str(api.MAX_REQUEST_BYTES+1)},content=data())
        assert response.status_code==413 and count==0
        async def over():
            for _ in range(5):yield b'x'*(1024*1024)
        response=await client.put(f'{URL}/alpha',headers={**auth(tokens['a_write']),'Content-Type':'application/json'},content=over())
        assert response.status_code==413
        response=await client.put(f'{URL}/alpha',headers={**auth(tokens['a_write']),'Content-Type':'application/json'},content=b'{"expected_version":0,"expected_version":1,"snapshot":{}}')
        assert response.status_code==400
        response=await client.put(f'{URL}/alpha',headers=auth(tokens['a_write']),json={'expected_version':0,'snapshot':snapshot()})
        assert response.status_code==200,response.text


@pytest.mark.asyncio
async def test_http_concurrent_cas_and_storage_fault_status(store):
    tokens,_,creds=credentials();app=application(lambda:store,creds)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://testserver') as client:
        async def writer(value):return await client.put(f'{URL}/alpha',headers=auth(tokens['a_write']),json={'expected_version':0,'snapshot':value})
        results=await asyncio.gather(writer(snapshot()),writer(tiny()))
        assert sorted(r.status_code for r in results)==[200,409]
        with sqlite3.connect(store.path) as conn:conn.execute("UPDATE workspaces SET snapshot_sha256='bad' WHERE workspace_id='alpha'")
        response=await client.get(f'{URL}/alpha',headers=auth(tokens['a_read']))
        assert response.status_code==503 and str(store.path) not in response.text


@pytest.mark.asyncio
async def test_authorized_request_gate_is_bounded_and_recovers(store):
    tokens,_,creds=credentials();started=threading.Event();release=threading.Event();lock=threading.Lock();count=0
    original=store.get
    def slow(workspace_id):
        nonlocal count
        with lock:
            count+=1
            if count==2:started.set()
        assert release.wait(4)
        return original(workspace_id)
    store.put('alpha',0,snapshot());store.get=slow
    app=application(lambda:store,creds)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://testserver') as client:
        async def read():return await client.get(f'{URL}/alpha',headers=auth(tokens['a_read']))
        tasks=[asyncio.create_task(read()) for _ in range(2)]
        try:
            for _ in range(100):
                if started.is_set():break
                await asyncio.sleep(.01)
            assert started.is_set()
            blocked=await read();assert blocked.status_code==429 and blocked.headers['retry-after']=='5'
        finally:
            release.set();assert all(r.status_code==200 for r in await asyncio.gather(*tasks))
        assert (await read()).status_code==200


def test_unexpected_schema_mutation_is_detected_on_existing_service(store):
    store.put('alpha',0,snapshot())
    with sqlite3.connect(store.path) as conn:
        conn.execute('CREATE TRIGGER unexpected AFTER UPDATE ON workspaces BEGIN SELECT 1; END')
    with pytest.raises(WorkspaceStorageError):store.get('alpha')
    with pytest.raises(WorkspaceStorageError):store.put('alpha',1,tiny())


@pytest.mark.parametrize("mutation",["omit_base","relabel_archive","unrecorded_na","unrecorded_owner","unrecorded_review","unrecorded_discipline"])
def test_server_rejects_snapshots_that_actual_browser_replay_cannot_open(store,mutation):
    value=snapshot();d=value["projects"][1]
    if mutation=="omit_base":d["items"]=[i for i in d["items"] if i["id"]!="application_form"]
    elif mutation=="relabel_archive":
        row=d["items"][0];row["custom"]=True;row["archived"]={"actor":"Someone","at":d["project"]["createdAt"],"reason":"omit"}
    elif mutation=="unrecorded_na":
        row=d["items"][0];row["status"]="not_applicable";row["na"]={"actor":"Someone","at":d["project"]["createdAt"],"reason":"omit"}
    elif mutation=="unrecorded_owner":d["project"]["owner"]="Changed owner"
    elif mutation=="unrecorded_discipline":d["activeDisciplines"]=[]
    else:
        row=d["items"][0];row["owner"]="Someone";row["revision"]="A";row["evidence"]=[{"name":"a.pdf","bytes":1,"mime":"application/pdf","revision":"A","sha256":"a"*64,"at":d["project"]["createdAt"]}]
        row["status"]="reviewed";row["review"]={"actor":"Someone","at":d["project"]["createdAt"],"note":"reviewed","revision":"A","hashes":["a"*64]}
    original=store.put("alpha",0,snapshot())
    with pytest.raises(WorkspaceInputError):store.put("alpha",1,value)
    assert store.get("alpha")==original


def test_reviewed_frontend_template_seed_and_fixture_parity():
    import shutil,subprocess
    root=Path(__file__).resolve().parents[2]
    model=Path(os.getenv("WORKSPACE_MODEL_TEST_PATH",str(root/"frontend/src/components/dossierModel.js")))
    if not model.is_file() or not shutil.which("node"):
        pytest.skip("Reviewed frontend model or Node absent from this isolated backend checkout.")
    def run(script):
        p=subprocess.run(["node",str(root/"scripts"/script),str(model)],capture_output=True,check=True,timeout=30)
        return strict_json(p.stdout)
    from app.core.workspace_snapshot_schema import SEEDS
    assert run("generate_workspace_templates.mjs")==SEEDS
    fixture=run("generate_workspace_schema_fixture.mjs")
    assert fixture==FIXTURE
    assert validate_workspace_snapshot(fixture["workspace"])==fixture["workspace"]


def test_ancestor_symlink_and_nonsticky_writable_parent_and_hardlinks(tmp_path):
    root=private_dir(tmp_path);inner=root/"inner";inner.mkdir(mode=0o700)
    alias=tmp_path/"alias";alias.symlink_to(root,target_is_directory=True)
    with pytest.raises(WorkspaceConfigError):SnapshotStore(alias/"inner"/"db.sqlite",validate_workspace_snapshot)
    tokens,raw,_=credentials()
    conf=inner/"keys.json";conf.write_bytes(raw);conf.chmod(0o600)
    with pytest.raises(WorkspaceConfigError):credentials_from_file(alias/"inner"/"keys.json")
    writable=tmp_path/"writable";writable.mkdir();writable.chmod(0o777)
    child=writable/"private";child.mkdir(mode=0o700)
    with pytest.raises(WorkspaceConfigError):SnapshotStore(child/"db.sqlite",validate_workspace_snapshot)
    linked=inner/"keys-hardlink.json";os.link(conf,linked)
    with pytest.raises(WorkspaceConfigError):credentials_from_file(conf)
    db=inner/"db.sqlite";store=SnapshotStore(db,validate_workspace_snapshot)
    os.link(db,inner/"db-hardlink.sqlite")
    with pytest.raises(WorkspaceStorageError):store.get("alpha")


def test_running_store_cannot_switch_inode_reset_versions_or_follow_sidecar(store):
    original=store.put("alpha",0,snapshot())
    other=SnapshotStore(store.path.parent/"other.sqlite",validate_workspace_snapshot)
    # Replace with a structurally valid empty DB. The old service must not
    # treat this as a legitimate version-0 workspace.
    os.replace(other.path,store.path)
    with pytest.raises(WorkspaceStorageError):store.get("alpha")
    with pytest.raises(WorkspaceStorageError):store.put("alpha",0,tiny())
    fresh=SnapshotStore(store.path,validate_workspace_snapshot)
    victim=store.path.parent/"victim.txt";victim.write_bytes(b"unchanged")
    journal=Path(str(fresh.path)+"-journal");journal.symlink_to(victim)
    with pytest.raises(WorkspaceStorageError):fresh.get("alpha")
    with pytest.raises(WorkspaceStorageError):fresh.put("alpha",0,tiny())
    assert victim.read_bytes()==b"unchanged"
    journal.unlink()
    with sqlite3.connect(fresh.path) as conn:
        assert conn.execute("PRAGMA journal_mode=WAL").fetchone()==("wal",)
    with pytest.raises(WorkspaceStorageError):fresh.get("alpha")


def test_canonical_token_and_path_origin_header_method_policy(store,caplog):
    tokens,raw,creds=credentials();token=tokens["a_write"]
    app=application(lambda:store,creds)
    client=TestClient(app,base_url="https://testserver");client.follow_redirects=False
    assert put(client,"alpha",token,0,snapshot()).status_code==200
    assert client.get(f"{URL}/alpha",headers={**auth(token),"Origin":"https://testserver:443"}).status_code==200
    assert client.put(f"{URL}/alpha",headers={**auth(token),"Origin":"https://testserver"},json={"expected_version":1,"snapshot":tiny()}).status_code==200
    assert client.get(f"{URL}/alpha",headers={**auth(token),"Origin":"https://foreign.invalid"}).status_code==404
    assert client.get(f"{URL}/alpha",headers={**auth(token),"Origin":"null"}).status_code==404
    assert client.get(f"{URL}/alpha",headers={**auth(token),"Origin":"https://testserver:0"}).status_code==404
    assert client.get(f"{URL}/alpha",headers=[("Authorization","Bearer "+token),("Origin","https://testserver"),("Origin","https://foreign.invalid")]).status_code==404
    assert client.get(f"{URL}/%61lpha",headers=auth(token)).status_code==404
    assert client.get(f"{URL}/Alpha",headers=auth(token)).status_code==404
    assert client.get(f"{URL}/alpha?unexpected=1",headers=auth(token)).status_code==404
    for method in ("POST","PATCH","DELETE"):
        assert client.request(method,f"{URL}/alpha",headers=auth(token)).status_code==405
    insecure=TestClient(app,base_url="http://testserver");insecure.follow_redirects=False
    assert insecure.get(f"{URL}/alpha",headers={**auth(token),"X-Forwarded-Proto":"https"}).status_code==404
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    alias=token[:-1]+alphabet[alphabet.index(token[-1])+1]
    assert authorization_role(creds,"alpha",alias) is None
    assert client.get(f"{URL}/alpha",headers=auth(alias)).status_code==404
    assert token not in caplog.text


@pytest.mark.parametrize("raw",[b'{"x":1e9999}',b'{"a":'+b"["*33+b"]"*33+b"}",b'{"a":1,"\\u0061":2}'])
def test_strict_json_rejects_overflow_depth_and_duplicate_escaped_key(raw):
    with pytest.raises(WorkspaceInputError):strict_json(raw)


@pytest.mark.asyncio
async def test_slow_authorized_body_timeout_and_invalid_encodings_release_gate(store,monkeypatch):
    tokens,_,creds=credentials();token=tokens["a_write"];app=application(lambda:store,creds)
    monkeypatch.setattr(api,"BODY_TIMEOUT_SECONDS",.01)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="https://testserver") as client:
        async def slow():
            await asyncio.sleep(.1);yield b"{}"
        result=await client.put(f"{URL}/alpha",headers={**auth(token),"Content-Type":"application/json"},content=slow())
        assert result.status_code==408
        for headers in ({"Content-Type":"application/json; charset=latin1"},{"Content-Type":"application/json","Content-Encoding":"gzip"},{"Content-Type":"application/json","Transfer-Encoding":"gzip"}):
            r=await client.put(f"{URL}/alpha",headers={**auth(token),**headers},content=b"{}")
            assert r.status_code in (400,415)
        monkeypatch.setattr(api,"BODY_TIMEOUT_SECONDS",2)
        r=await client.put(f"{URL}/alpha",headers=auth(token),json={"expected_version":0,"snapshot":tiny()})
        assert r.status_code==200


def test_invalid_canonical_auth_does_not_load_config_and_foreign_cors_request_denied(store):
    calls=[]
    tokens,_,creds=credentials()
    def provider():
        calls.append(True);return api.WorkspaceService(creds,lambda:store)
    app=FastAPI()
    from starlette.middleware.cors import CORSMiddleware
    app.add_middleware(CORSMiddleware,allow_origins=["*"],allow_headers=["*"],allow_methods=["*"])
    app.include_router(api.create_router(provider))
    client=TestClient(app,base_url="https://testserver")
    assert client.get(f"{URL}/alpha",headers={"Authorization":"Bearer invalid"}).status_code==404
    assert client.get(f"{URL}/Alpha",headers=auth(tokens["a_write"])).status_code==404
    assert not calls
    # A permissive inherited middleware may approve preflight, but actual
    # browser request still fails the same-origin gate even with valid bearer.
    preflight=client.options(f"{URL}/alpha",headers={"Origin":"https://other.invalid","Access-Control-Request-Method":"PUT","Access-Control-Request-Headers":"Authorization,Content-Type"})
    assert preflight.status_code==200
    blocked=client.put(f"{URL}/alpha",headers={**auth(tokens["a_write"]),"Origin":"https://other.invalid"},json={"expected_version":0,"snapshot":tiny()})
    assert blocked.status_code==404 and store.get("alpha") is None and not calls
    assert put(client,"alpha",tokens["a_write"],0,tiny()).status_code==200


def test_coherent_self_reported_history_not_an_authenticated_person(store):
    value=snapshot();d=value["projects"][0]
    for e in d["history"]:e["actor"]="Another declared person"
    for row in d["items"]:
        for key in ("review","submission","na","archived","applicabilityDecision"):
            if row[key] is not None:row[key]["actor"]="Another declared person"
    # Matching replay is not proof that a declared actor is real.
    result=store.put("alpha",0,value)
    assert result["snapshot"]["projects"][0]["history"][0]["actor"]=="Another declared person"


def test_feature_gate_mounts_only_exact_explicit_opt_in(monkeypatch,tmp_path):
    from fastapi import FastAPI
    app=FastAPI()
    monkeypatch.setenv("ARCHITECT_WORKSPACE_SERVER_ENABLED","TRUE")
    assert not api.mount_if_enabled(app)
    assert not any(path.startswith(URL) for path in app.openapi()["paths"])
    monkeypatch.setenv("ARCHITECT_WORKSPACE_SERVER_ENABLED","true")
    monkeypatch.setenv("ARCHITECT_WORKSPACE_DB_PATH",str(tmp_path/"not-opened.sqlite"))
    assert api.mount_if_enabled(app)
    # FastAPI now lazily includes routers; regenerate the schema after mounting.
    app.openapi_schema = None
    assert any(path.startswith(URL) for path in app.openapi()["paths"])
    assert TestClient(app,base_url='https://testserver').options(URL+'/alpha').status_code==405
    assert not (tmp_path/"not-opened.sqlite").exists()
