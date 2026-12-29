"""Synthetic technical token principals and exact atomic CAS audit boundary."""
import copy
import json
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import server_workspace as v1_api, server_workspace_v2 as api
from app.core import server_workspace as base, server_workspace_v2_principal as principal
from app.core.server_workspace_v2 import V2SnapshotStore
from test_server_workspace_v2 import body,auth,change,write_private
from test_server_workspace import tiny

URL=api.PREFIX


def settings():
    tokens={x:secrets.token_urlsafe(32) for x in ('writer','reader','other')}
    records={'technical-writer':{'credential_id':'key-generation-1','token_sha256':base.bearer_sha256(tokens['writer']),
                                'workspaces':{'alpha':'write','beta':'read'}},
             'technical-reader':{'credential_id':'key-reader','token_sha256':base.bearer_sha256(tokens['reader']),
                                'workspaces':{'alpha':'read'}},
             'technical-other':{'credential_id':'key-other','token_sha256':base.bearer_sha256(tokens['other']),
                               'workspaces':{'beta':'write'}}}
    return tokens,{'version':2,'principals':records}


@pytest.fixture
def private(tmp_path):
    path=tmp_path/'private';path.mkdir(mode=0o700);return path


@pytest.fixture(autouse=True)
def clear_cache_after():
    yield
    api.service_from_env.cache_clear();v1_api.service_from_env.cache_clear()


def configure(monkeypatch,private,enabled=True):
    tokens,conf=settings()
    for k in (api.V1_ENABLED,api.V1_CREDENTIALS,api.V1_DATABASE):monkeypatch.delenv(k,raising=False)
    monkeypatch.setenv(api.ENABLED,'true' if enabled else 'false')
    monkeypatch.setenv(api.PRINCIPAL_MODE,'true')
    keys=private/'principals.json';db=private/'principal.sqlite'
    monkeypatch.setenv(api.CREDENTIALS,write_private(keys,base.canonical_json(conf)))
    monkeypatch.setenv(api.DATABASE,str(db))
    api.service_from_env.cache_clear()
    return tokens,conf,keys,db


def client():
    app=FastAPI();assert api.mount_if_enabled(app)
    return TestClient(app,base_url='https://testserver')


def put(c,token,b,version=0,workspace='alpha',extra=None):
    return c.put(URL+'/'+workspace,headers={**auth(token),**(extra or {})},json={'expected_version':version,'snapshot':b})


def test_default_disabled_and_invalid_mode_no_files(monkeypatch,private):
    tokens,_,_,db=configure(monkeypatch,private,enabled=False)
    app=FastAPI();assert not api.mount_if_enabled(app)
    app.include_router(api.create_router())
    c=TestClient(app,base_url='https://testserver')
    assert put(c,tokens['writer'],body()).status_code==404 and not db.exists()
    monkeypatch.setenv(api.ENABLED,'true');monkeypatch.setenv(api.PRINCIPAL_MODE,'yes');api.service_from_env.cache_clear()
    assert put(c,tokens['writer'],body()).status_code==404 and not db.exists()


def test_auth_scope_attempts_no_db_then_atomic_audit(monkeypatch,private):
    tokens,_,_,db=configure(monkeypatch,private);c=client()
    assert put(c,secrets.token_urlsafe(32),body()).status_code==404
    assert put(c,tokens['other'],body()).status_code==404
    assert put(c,tokens['reader'],body()).status_code==403
    assert put(c,tokens['writer'],body(),workspace='beta').status_code==403
    assert put(c,tokens['writer'],body(),extra={'Origin':'https://foreign.invalid'}).status_code==404
    assert not db.exists()
    first=put(c,tokens['writer'],body());assert first.status_code==200,first.text
    r1=first.json();s=api.service_from_env().store_factory();events=s.audit_events('alpha')
    assert len(events)==1 and events[0]['principal_id']=='technical-writer' and events[0]['credential_id']=='key-generation-1'
    assert events[0]['prior_version']==0 and events[0]['prior_snapshot_sha256'] is None and events[0]['prior_event_sha256'] is None
    assert events[0]['snapshot_sha256']==r1['snapshot_sha256'] and events[0]['recorded_at']==r1['updated_at']
    assert body()['workspace']['projects'][0]['history'][0]['actor']!='technical-writer'
    assert body()['workspace']['projects'][0]['history'][0]['actor'] in json.dumps(r1['snapshot'],ensure_ascii=False)
    assert body()['workspace']['projects'][0]['history'][0]['actor'] not in json.dumps(events,ensure_ascii=False)
    assert 'snapshot' not in events[0] and 'actor' not in events[0] and 'token_sha256' not in events[0]
    assert c.get(URL+'/alpha',headers=auth(tokens['reader'])).json()==r1
    assert c.get(URL+'/alpha/export',headers=auth(tokens['reader'])).status_code==200
    assert c.get(URL+'/alpha/audit',headers=auth(tokens['writer'])).status_code==404
    assert s.audit_events('alpha')==events
    second=put(c,tokens['writer'],change(body()),1);assert second.status_code==200,second.text
    r2=second.json();e=s.audit_events('alpha')
    assert len(e)==2 and e[1]['prior_version']==1 and e[1]['prior_snapshot_sha256']==r1['snapshot_sha256']
    assert e[1]['snapshot_sha256']==r2['snapshot_sha256'] and e[1]['prior_event_sha256']==e[0]['event_sha256']
    assert put(c,tokens['writer'],body(),1).status_code==409
    rollback={'schema':'project-workspace/v2','workspace':tiny(),'extensions':[]}
    assert put(c,tokens['writer'],rollback,2).status_code==422
    assert s.audit_events('alpha')==e and s.get('alpha')==r2
    assert put(c,tokens['other'],body(),workspace='beta').status_code==200
    assert c.get(URL+'/beta',headers=auth(tokens['writer'])).status_code==200
    assert s.audit_events('beta')[0]['principal_id']=='technical-other'
    raw=db.read_bytes()
    for token in tokens.values():
        assert token.encode() not in raw and base.bearer_sha256(token).encode() not in raw


@pytest.mark.parametrize('alter',[
    lambda c:c.update(version=1),
    lambda c:c['principals']['technical-reader'].update(credential_id='key-generation-1'),
    lambda c:c['principals']['technical-reader'].update(token_sha256=c['principals']['technical-writer']['token_sha256']),
    lambda c:c['principals']['technical-reader'].update(token_sha256='raw-secret'),
    lambda c:c['principals']['technical-reader']['workspaces'].update(alpha='admin'),
    lambda c:c['principals']['technical-reader']['workspaces'].update({'__proto__':'write'}),
    lambda c:c['principals']['technical-reader'].update(extra=True),
])
def test_invalid_principal_config_refused(alter):
    _,conf=settings();alter(conf)
    with pytest.raises(base.WorkspaceConfigError):principal.load_principals(base.canonical_json(conf))


def test_compare_all_provisioned_digests_before_role_selection(monkeypatch):
    tokens,conf=settings();creds=principal.load_principals(base.canonical_json(conf));calls=[]
    compare=principal.hmac.compare_digest
    def measured(a,b):calls.append(b);return compare(a,b)
    monkeypatch.setattr(principal.hmac,'compare_digest',measured)
    for token,scope in ((tokens['writer'],'alpha'),(tokens['reader'],'beta'),(secrets.token_urlsafe(32),'alpha')):
        calls.clear();principal.authorize_principal(creds,scope,token)
        assert len(calls)==3


def test_rotation_restart_preserves_labels_and_refuses_shared_mode_rollback(monkeypatch,private):
    tokens,conf,keys,db=configure(monkeypatch,private);c=client()
    assert put(c,tokens['writer'],body()).status_code==200
    new_token=secrets.token_urlsafe(32)
    conf['principals']['technical-writer'].update(credential_id='key-generation-2',token_sha256=base.bearer_sha256(new_token))
    keys.write_bytes(base.canonical_json(conf))
    # Cached operator config is static until actual process restart.
    assert c.get(URL+'/alpha',headers=auth(new_token)).status_code==404
    api.service_from_env.cache_clear();c=client()
    assert c.get(URL+'/alpha',headers=auth(tokens['writer'])).status_code==404
    assert put(c,new_token,change(body()),1).status_code==200
    store=api.service_from_env().store_factory();events=store.audit_events('alpha')
    assert [x['credential_id'] for x in events]==['key-generation-1','key-generation-2']
    assert {x['principal_id'] for x in events}=={'technical-writer'}
    # Audited schema is never silently interpreted by old shared V2 mode.
    monkeypatch.setenv(api.PRINCIPAL_MODE,'false')
    keys.write_bytes(base.canonical_json({'version':1,'workspaces':{'alpha':{'write_sha256':base.bearer_sha256(new_token)}}}))
    api.service_from_env.cache_clear();c=client()
    assert put(c,new_token,body(),2).status_code==503
    assert principal.PrincipalSnapshotStore(db).audit_events('alpha')==events
    with pytest.raises(base.WorkspaceStorageError):V2SnapshotStore(db)


def test_cross_live_v1_credential_collision_refused(monkeypatch,private):
    tokens,conf,keys,db=configure(monkeypatch,private);other=secrets.token_urlsafe(32)
    old=private/'v1.json'
    old.write_bytes(base.canonical_json({'version':1,'workspaces':{'alpha':{'write_sha256':base.bearer_sha256(tokens['writer'])}}}));old.chmod(0o600)
    monkeypatch.setenv(api.V1_ENABLED,'true');monkeypatch.setenv(api.V1_CREDENTIALS,str(old));monkeypatch.setenv(api.V1_DATABASE,str(private/'v1.sqlite'))
    v1_api.service_from_env.cache_clear();assert v1_api.service_from_env() is not None
    old.write_bytes(base.canonical_json({'version':1,'workspaces':{'alpha':{'write_sha256':base.bearer_sha256(other)}}}))
    api.service_from_env.cache_clear()
    with pytest.raises(base.WorkspaceConfigError):api.service_from_env()
    assert not db.exists() and not (private/'v1.sqlite').exists()


def test_atomic_rollback_on_append_failure_and_capacity(private,monkeypatch):
    store=principal.PrincipalSnapshotStore(private/'db.sqlite');g=principal.PrincipalGrant('p','k','alpha','write')
    first=store.put('alpha',0,body(),g);events=store.audit_events('alpha')
    before=store._before_commit
    def fail_after(*args):
        before(*args);raise base.WorkspaceStorageError('synthetic post-append failure')
    monkeypatch.setattr(store,'_before_commit',fail_after)
    with pytest.raises(base.WorkspaceStorageError):store.put('alpha',1,change(body()),g)
    assert store.get('alpha')==first and store.audit_events('alpha')==events
    monkeypatch.setattr(store,'_before_commit',before)
    monkeypatch.setattr(principal,'MAX_AUDIT_PER_WORKSPACE',1)
    with pytest.raises(base.WorkspaceStorageError):store.put('alpha',1,change(body()),g)
    assert store.get('alpha')==first and store.audit_events('alpha')==events


def test_cross_instance_cas_one_audited_winner(private):
    path=private/'db.sqlite';a=principal.PrincipalSnapshotStore(path);b=principal.PrincipalSnapshotStore(path)
    first=principal.PrincipalGrant('first','key-first','alpha','write');second=principal.PrincipalGrant('second','key-second','alpha','write')
    a.put('alpha',0,body(),first);barrier=Barrier(2)
    def attempt(store,g):
        barrier.wait()
        try:return ('saved',g.principal_id,store.put('alpha',1,change(body()),g))
        except base.WorkspaceConflict:return ('conflict',g.principal_id,None)
    with ThreadPoolExecutor(max_workers=2) as ex:
        x=ex.submit(attempt,a,first);y=ex.submit(attempt,b,second);results=[x.result(),y.result()]
    assert sorted(x[0] for x in results)==['conflict','saved']
    winner=next(x for x in results if x[0]=='saved')
    events=a.audit_events('alpha');assert len(events)==2 and events[-1]['principal_id']==winner[1]
    assert a.get('alpha')==winner[2]


@pytest.mark.parametrize('alter',["delete_tail","bad_digest","orphan"])
def test_corrupt_audit_chain_blocks_reads_and_writes_after_restart(private,alter):
    db=private/'db.sqlite';store=principal.PrincipalSnapshotStore(db);g=principal.PrincipalGrant('p','k','alpha','write')
    store.put('alpha',0,body(),g);store.put('alpha',1,change(body()),g)
    with sqlite3.connect(db) as conn:
        if alter=='delete_tail':conn.execute('DELETE FROM audit_events WHERE version=2')
        elif alter=='bad_digest':conn.execute("UPDATE audit_events SET event_sha256=? WHERE version=1",('0'*64,))
        else:conn.execute("UPDATE audit_events SET workspace_id='orphan' WHERE version=1")
    fresh=principal.PrincipalSnapshotStore(db)
    with pytest.raises(base.WorkspaceStorageError):fresh.get('alpha')
    with pytest.raises(base.WorkspaceStorageError):fresh.put('alpha',2,change(body()),g)


def test_global_capacity_and_local_audit_export_only_metadata(private,monkeypatch):
    import subprocess,sys
    from pathlib import Path
    db=private/'db.sqlite';store=principal.PrincipalSnapshotStore(db);g=principal.PrincipalGrant('principal-a','key-a','alpha','write')
    first=store.put('alpha',0,body(),g)
    monkeypatch.setattr(principal,'MAX_AUDIT_EVENTS',1)
    with pytest.raises(base.WorkspaceStorageError):store.put('alpha',1,change(body()),g)
    assert store.get('alpha')==first and len(store.audit_events('alpha'))==1
    cli=Path(__file__).resolve().parents[2]/'scripts'/'inspect_workspace_v2_principal_audit.py'
    output=private/'audit.json'
    args=[sys.executable,str(cli),'--db',str(db),'--workspace','alpha','--output',str(output)]
    result=subprocess.run(args,capture_output=True,timeout=10);assert result.returncode==0,result.stderr
    exported=json.loads(output.read_bytes());assert output.stat().st_mode&0o077==0
    assert exported['events']==store.audit_events('alpha') and not exported['human_actor_authenticated'] and not exported['tamper_proof_against_operator']
    assert b'Arquitecta' not in output.read_bytes() and b'snapshot_json' not in output.read_bytes()
    saved=output.read_bytes();assert subprocess.run(args,capture_output=True,timeout=10).returncode!=0 and output.read_bytes()==saved
    absent=private/'absent.sqlite';args[3]=str(absent);args[-1]=str(private/'never.json')
    assert subprocess.run(args,capture_output=True,timeout=10).returncode!=0 and not absent.exists()


def test_cli_audit_is_read_only_for_empty_blank_and_real_db_and_refuses_fifos(private):
    import os,subprocess,sys
    from pathlib import Path
    cli=Path(__file__).resolve().parents[2]/'scripts'/'inspect_workspace_v2_principal_audit.py'
    def call(db,output):
        return subprocess.run([sys.executable,str(cli),'--db',str(db),'--workspace','alpha','--output',str(output)],
                              capture_output=True,timeout=10)
    empty=private/'empty.sqlite';empty.touch(mode=0o600)
    blank=private/'blank.sqlite'
    with sqlite3.connect(blank) as conn:conn.execute('PRAGMA user_version=0')
    blank.chmod(0o600)
    for path in (empty,blank):
        saved=path.read_bytes()
        output=private/(path.stem+'.json')
        assert call(path,output).returncode!=0 and not output.exists()
        assert path.read_bytes()==saved
    fifo=private/'input.pipe';os.mkfifo(fifo,0o600)
    assert call(fifo,private/'never.json').returncode!=0
    db=private/'principal.sqlite';writer=principal.PrincipalSnapshotStore(db)
    grant=principal.PrincipalGrant('technical-a','key-1','alpha','write')
    expected=writer.put('alpha',0,body(),grant);old=db.read_bytes()
    output=private/'audit.json';result=call(db,output);assert result.returncode==0,result.stderr
    assert output.stat().st_mode&0o777==0o600
    assert json.loads(output.read_bytes())['events']==writer.audit_events('alpha')
    assert db.read_bytes()==old
    reader=principal.PrincipalSnapshotStore(db,read_only=True)
    assert reader.get('alpha')==expected
    with pytest.raises(base.WorkspaceStorageError):reader.put('alpha',1,change(body()),grant)
    assert db.read_bytes()==old
    output_fifo=private/'output.pipe';os.mkfifo(output_fifo,0o600)
    assert call(db,output_fifo).returncode!=0
    dangling=private/'dangling.json';dangling.symlink_to(private/'never-created.json')
    assert call(db,dangling).returncode!=0 and dangling.is_symlink()
    assert not (private/'never-created.json').exists()


def test_untrusted_json_cannot_supply_principal_and_path_aliases_refused(monkeypatch,private,caplog):
    tokens,_,_,db=configure(monkeypatch,private);c=client()
    payload={'expected_version':0,'snapshot':body(),'principal_id':'technical-other','credential_id':'key-other'}
    r=c.put(URL+'/alpha',headers=auth(tokens['writer']),json=payload)
    assert r.status_code==422 and not db.exists()
    for path in (URL+'/%61lpha',URL+'/alpha?workspace=beta'):
        response=c.get(path,headers=auth(tokens['writer']))
        assert response.status_code==404
        for token in tokens.values():assert token not in response.text and token not in str(response.headers)
    assert not db.exists()
    for token in tokens.values():assert token not in caplog.text
    assert put(c,tokens['writer'],body()).status_code==200
    store=api.service_from_env().store_factory()
    assert len(store.audit_events('alpha'))==1 and store.audit_events('alpha')[0]['principal_id']=='technical-writer'


@pytest.mark.parametrize('limit,field',[('MAX_PRINCIPALS','principals'),('MAX_GRANTS','grants')])
def test_principal_config_explicit_caps_refuse_not_truncate(monkeypatch,limit,field):
    _,conf=settings()
    monkeypatch.setattr(principal,limit,1)
    with pytest.raises(base.WorkspaceConfigError):principal.load_principals(base.canonical_json(conf))


def test_principal_config_duplicate_json_key_refused():
    _,conf=settings();raw=base.canonical_json(conf)
    corrupted=raw.replace(b'"version":2',b'"version":2,"version":2')
    assert corrupted!=raw
    with pytest.raises(base.WorkspaceConfigError):principal.load_principals(corrupted)
