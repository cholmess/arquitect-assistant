"""Static contract only; no Docker daemon, external traffic or port binding."""
import importlib.util
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]


def load(file,name):
    spec=importlib.util.spec_from_file_location(name,ROOT/file);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def test_local_pilot_static_contract():
    check=load('scripts/check_pilot_packaging.py','check_pilot_packaging')
    result=check.check(ROOT)
    assert result['native_ingress_mib']==192 and result['host_port']=='127.0.0.1:8080'
    assert result['python_pins']>=len(check.pins(ROOT/'backend/requirements.txt'))


def test_startup_refuses_unsafe_slot_or_remote_storage_override():
    entry=load('deploy/pilot/api_entrypoint.py','pilot_entrypoint')
    base={'ARCHITECT_WORKSPACE_SERVER_ENABLED':'false'}
    assert entry.validate_config(base,1)==(1,1)
    assert entry.validate_config({**base,'ARCHITECT_IFC_MAX_KERNELS':'2'},2)==(1,2)
    assert entry.validate_config({**base,'ARCHITECT_MAX_DOCUMENT_REQUESTS':'2','ARCHITECT_IFC_MAX_KERNELS':'2'},2)==(2,2)
    for config,detected in [
        ({**base,'ARCHITECT_MAX_DOCUMENT_REQUESTS':'2'},2),
        ({**base,'ARCHITECT_IFC_MAX_KERNELS':'2'},1),
        ({**base,'ARCHITECT_IFC_MAX_KERNELS':'3'},2),
        ({**base,'ARCHITECT_WORKSPACE_SERVER_ENABLED':'true'},2),
        ({**base,'ARCHITECT_WORKSPACE_CREDENTIALS_FILE':'/fake/credential.json'},2),
        ({**base,'ARCHITECT_WORKSPACE_V2_SERVER_ENABLED':'true'},2),
        ({**base,'ARCHITECT_WORKSPACE_V2_CREDENTIALS_FILE':'/fake/v2.json'},2),
        ({**base,'ARCHITECT_WORKSPACE_V2_DB_PATH':'/fake/v2.sqlite'},2),
        ({**base,'ARCHITECT_WORKSPACE_V2_PRINCIPAL_MODE':'true'},2),
        ({**base,'ARCHITECT_LARGE_IFC_TOKEN_SHA256':'a'*64},2),
        ({**base,'ARCHITECT_LARGE_IFC_DEDICATED_HOST':'8GiB-2CPU-single-worker'},2),
        ({**base,'ARCHITECT_LARGE_IFC_SPECIALTY_DRAFT':'true'},2),
        ({**base,'ARCHITECT_LARGE_IFC_ASYNC_JOBS':'true'},2),
        ({**base,'DATABASE_URL':'sqlite:///persistent.sqlite'},2),
        ({**base,'DEBUG':'true'},2),
        ({**base,'ARCHITECT_WORKSPACE_DB_PATH':'/fake/data.sqlite'},2),
        ({},2),
    ]:
        with pytest.raises(ValueError):entry.validate_config(config,detected)
    cmd=entry.command()
    assert cmd[cmd.index('--workers')+1]=='1' and '--no-access-log' in cmd and '--no-proxy-headers' in cmd


def test_loopback_ingress_only_for_web():
    import json
    compose=json.loads((ROOT/'compose.pilot.json').read_text())
    assert compose['services']['api']['networks']==['pilot_private']
    assert not compose['services']['api'].get('ports')
    assert compose['services']['web']['networks']==['pilot_private','pilot_ingress']
    assert compose['services']['web']['ports']==['127.0.0.1:8080:8080']
    assert compose['networks']['pilot_private']=={'internal':True}
    assert compose['networks']['pilot_ingress']['driver_opts']['com.docker.network.bridge.host_binding_ipv4']=='127.0.0.1'


@pytest.mark.asyncio
async def test_bounded_loopback_readiness_recovers_then_fails_closed():
    import httpx
    smoke=load('scripts/smoke_pilot_packaging.py','pilot_smoke')
    responses=iter([None,503,200])
    async def handler(request):
        assert str(request.url)=='http://127.0.0.1:8080/health'
        status=next(responses)
        if status is None:
            raise httpx.ConnectError('not ready',request=request)
        return httpx.Response(status,json={'status':'healthy' if status==200 else 'unavailable'})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler),base_url=smoke.LOOPBACK,trust_env=False) as client:
        result=await smoke.await_loopback_ready(client,seconds=2)
        assert result.status_code==200
    async def bad(request):
        return httpx.Response(200,json={'status':'not healthy'})
    async with httpx.AsyncClient(transport=httpx.MockTransport(bad),base_url=smoke.LOOPBACK,trust_env=False) as client:
        with pytest.raises(RuntimeError,match='Host loopback health not ready'):
            await smoke.await_loopback_ready(client,seconds=.05)


def test_expanded_declared_cap_probes_match_longest_api_prefix():
    check=load('scripts/check_pilot_packaging.py','check_pilot_packaging')
    smoke=load('scripts/smoke_pilot_packaging.py','pilot_smoke')
    limits,_=check.declared_limits(ROOT)
    for path,mib in smoke.LIMIT_PROBES.items():
        prefix=max((p for p in limits if path==p or path.startswith(p+'/')),key=len)
        assert limits[prefix]==mib*smoke.MIB
    assert smoke.LIMIT_PROBES['/api/v1/office-format-triage/reverify']==5
    assert smoke.LIMIT_PROBES['/api/v1/office-format-triage/derive']==2
    assert smoke.LIMIT_PROBES['/api/v1/office-format-triage/manual-instruction']==4
    assert smoke.LIMIT_PROBES['/api/v1/office-format-triage/manual-observation']==3


def test_proxy_oversize_probe_sends_headers_only_and_checks_fragmented_response(monkeypatch):
    smoke=load('scripts/smoke_pilot_packaging.py','pilot_smoke')
    sent=[]
    def connection(addr,timeout):
        assert addr==('127.0.0.1',8080) and timeout==5
        class Socket:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def sendall(self,data):sent.append(data)
            def recv(self,n):return next(parts)
        return Socket()
    parts=iter([b'HTTP/1.1 413 Request Entity Too Large\r\nCache-Con',
                b'trol: no-store\r\nConnection: close\r\n\r\n'])
    monkeypatch.setattr(smoke.socket,'create_connection',connection)
    path='/api/v1/office-format-triage/reverify'
    assert smoke.proxy_declared_oversize(path,5)==413
    assert len(sent)==1 and sent[0].endswith(b'\r\n\r\n')
    assert b'Content-Length: 5242881\r\n' in sent[0]
    assert sent[0].count(b'\r\n\r\n')==1


def test_review_package_exact_ingress_boundaries_keep_ledger_family(monkeypatch):
    smoke=load('scripts/smoke_pilot_packaging.py','pilot_smoke')
    paths={'/api/v1/release-ledger/document-review-template':43,'/api/v1/release-ledger/document-review-build':45,
           '/api/v1/release-ledger/review-archive-replay':43,'/api/v1/release-ledger/review-package':34,'/api/v1/release-ledger/build':30,
           '/api/v1/office-format-triage/mapping-candidates':2,
           '/api/v1/office-format-triage/manual-instruction':4,'/api/v1/office-format-triage/manual-observation':3}
    assert all(smoke.LIMIT_PROBES[k]==v for k,v in paths.items())
    sent=[]
    def connection(addr,timeout):
        assert addr==('127.0.0.1',8080) and timeout==5
        chunks=iter([b'HTTP/1.1 100 Cont',b'inue\r\n\r\n'])
        class Socket:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def sendall(self,data):sent.append(data)
            def recv(self,n):return next(chunks)
        return Socket()
    monkeypatch.setattr(smoke.socket,'create_connection',connection)
    for path,mib in paths.items():
        assert smoke.proxy_accepts_declared_boundary(path,mib)==100
    assert len(sent)==8
    for data,(path,mib) in zip(sent,paths.items()):
        assert data.startswith(f'POST {path} HTTP/1.1\r\n'.encode())
        assert f'Content-Length: {mib*smoke.MIB}\r\n'.encode() in data
        assert data.endswith(b'Expect: 100-continue\r\n\r\n')
        assert data.count(b'\r\n\r\n')==1


def test_operator_preflight_rejects_remote_context(monkeypatch):
    verify=load('scripts/verify_pilot_install.py','pilot_install_verify')
    for key in ('DOCKER_HOST','DOCKER_CONTEXT','COMPOSE_FILE','COMPOSE_PROJECT_NAME','COMPOSE_PROFILES','COMPOSE_ENV_FILES'):
        monkeypatch.delenv(key,raising=False)
    def command(*args,**kwargs):
        if args[1:]==('context','show'):return 'remote'
        if args[1:3]==('context','inspect'):return 'ssh://example.invalid'
        raise AssertionError('must not access remote engine')
    monkeypatch.setattr(verify,'run',command)
    with pytest.raises(RuntimeError,match='not a local socket'):verify.local_docker()
    monkeypatch.setenv('DOCKER_HOST','tcp://example.invalid:2375')
    with pytest.raises(RuntimeError,match='routing overrides'):verify.local_docker()


def test_operator_running_revision_mismatch_stops_before_serving(monkeypatch):
    verify=load('scripts/verify_pilot_install.py','pilot_install_verify')
    docker=('docker','--context','default')
    compose=(*docker,'compose','-f','compose.pilot.json')
    responses=iter(['127.0.0.1:8080','ab'*32,'sha256:'+'ef'*32,'0'*40])
    monkeypatch.setattr(verify,'run',lambda *args,**kwargs:next(responses))
    monkeypatch.setattr(verify,'get_loopback',lambda *args:pytest.fail('must not contact unverified running service'))
    with pytest.raises(RuntimeError,match='revision label does not match'):verify.verify_running(docker,compose,'1'*40)


def test_operator_running_checks_exact_demo_and_languages(monkeypatch):
    import hashlib,json
    verify=load('scripts/verify_pilot_install.py','pilot_install_verify')
    docker=('docker','--context','default');compose=(*docker,'compose','-f','compose.pilot.json')
    revision='1'*40
    flags={'user':'10001:10001','read_only':True,'privileged':False,'cap_drop':['ALL'],
        'security_opt':['no-new-privileges:true'],'bind_count':0,'mount_types':'tmpfs:/tmp;',
        'log_driver':'none','restart':'no','memory':4096,'swap':4096}
    responses=iter(['127.0.0.1:8080','ab'*32,'sha256:'+'ef'*32,revision,'healthy','1','',
                    json.dumps({**flags,'pids':128}),verify.PRIVATE_NETWORK,
                    'cd'*32,'sha256:'+'12'*32,revision,'healthy','2','127.0.0.1:8080',
                    json.dumps({**flags,'pids':64}),verify.PRIVATE_NETWORK+' '+verify.INGRESS_NETWORK,
                    'true bridge','false bridge 127.0.0.1','List of available languages\neng\nspa'])
    demo=(ROOT/verify.DEMO).read_bytes()
    monkeypatch.setattr(verify,'run',lambda *args,**kwargs:next(responses))
    monkeypatch.setattr(verify,'get_loopback',lambda path,cap:b'{"status":"healthy"}' if path=='/health' else demo)
    result=verify.verify_running(docker,compose,revision)
    assert result['running_revision_labels_match'] and result['synthetic_demo_sha256']==hashlib.sha256(demo).hexdigest()
    assert result['ocr_languages']==['eng','spa']

@pytest.mark.parametrize('overrides',[
    {'read_only':False},{'user':'0:0'},{'privileged':True},{'cap_drop':[]},
    {'security_opt':[]},{'bind_count':1},{'mount_types':'volume:/data;'},
    {'log_driver':'json-file'},{'restart':'always'},{'swap':8192},{'pids':0},
])
def test_runtime_pilot_rejects_unsafe_actual_container_policy(monkeypatch,overrides):
    import json
    verify=load('scripts/verify_pilot_install.py','pilot_install_verify')
    flags={'user':'10001:10001','read_only':True,'privileged':False,'cap_drop':['ALL'],
        'security_opt':['no-new-privileges:true'],'bind_count':0,'mount_types':'tmpfs:/tmp;',
        'log_driver':'none','restart':'no','memory':4096,'swap':4096,'pids':128}
    monkeypatch.setattr(verify,'run',lambda *a,**k:json.dumps({**flags,**overrides}))
    with pytest.raises(RuntimeError,match='runtime'):verify.verify_runtime_policy(('docker',),'ab'*32,'api')


def test_runtime_pilot_rejects_different_network_with_same_count(monkeypatch):
    import json
    verify=load('scripts/verify_pilot_install.py','pilot_install_verify')
    flags={'user':'10001:10001','read_only':True,'privileged':False,'cap_drop':['ALL'],
        'security_opt':['no-new-privileges:true'],'bind_count':0,'mount_types':'',
        'log_driver':'none','restart':'no','memory':4096,'swap':4096,'pids':128}
    results=iter([json.dumps(flags),'external'])
    monkeypatch.setattr(verify,'run',lambda *a,**k:next(results))
    with pytest.raises(RuntimeError,match='network identity'):verify.verify_runtime_policy(('docker',),'ab'*32,'api')


def test_operator_preflight_prints_context_pinned_build_and_start(monkeypatch,capsys):
    import json,sys
    verify=load('scripts/verify_pilot_install.py','pilot_install_verify')
    revision='1'*40
    docker=('docker','--context','reviewed-local')
    compose=(*docker,'compose','-f','compose.pilot.json')
    monkeypatch.setattr(sys,'argv',['verify_pilot_install.py'])
    monkeypatch.setattr(verify,'checkout_revision',lambda:revision)
    monkeypatch.setattr(verify,'local_docker',lambda:(docker,compose,{'engine':'28.1'}))
    assert verify.main()==0
    result=json.loads(capsys.readouterr().out)
    prefix='docker --context reviewed-local compose -f compose.pilot.json'
    assert result['build_command']==prefix+' build --build-arg ARCHITECT_PILOT_REVISION='+revision
    assert result['start_command']==prefix+' up -d --no-build --wait --wait-timeout 90'

def test_direct_development_entrypoint_defaults_to_loopback():
    import ast
    tree=ast.parse((ROOT/'backend/main.py').read_text())
    calls=[node for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
           and isinstance(node.func.value,ast.Name) and node.func.value.id=='uvicorn' and node.func.attr=='run']
    assert len(calls)==1
    host=next(kw.value for kw in calls[0].keywords if kw.arg=='host')
    assert ast.literal_eval(host)=='127.0.0.1'
