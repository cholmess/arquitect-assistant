import threading
from collections import Counter
import pytest
from app.core import ifc_runtime as rt
from app.core import plan_compiler,anchor_drafting
from app.core.anchor_revision import baseline_recipe,reconcile,reissue
from test_anchor_drafting import room_source,ruleset,LEVELS


def test_same_bytes_config_deduplicated_and_existing_values_kept(monkeypatch):
    monkeypatch.setattr(rt,'MAX_KERNELS',2)
    calls=[]
    def extract(blob,cfg):
        calls.append((blob,cfg['cut']))
        return {'views':[{'blob':blob,'cut':cfg['cut']}]}
    a,b={'cut':1},{'cut':2}
    cache={}
    rt.prefetch_views(extract,[(b'ifc',a),(b'ifc',a),(b'ifc',b)],cache)
    assert Counter(calls)==Counter({(b'ifc',1):1,(b'ifc',2):1})
    assert rt.cached_views(extract,b'ifc',a,cache)==[{'blob':b'ifc','cut':1}]
    assert len(calls)==2
    # Other requests do not reuse the caller-owned dictionary.
    rt.prefetch_views(extract,[(b'ifc',a)],{})
    assert len(calls)==3


def test_two_distinct_jobs_run_concurrently_and_failure_is_atomic(monkeypatch):
    monkeypatch.setattr(rt,'MAX_KERNELS',2)
    barrier=threading.Barrier(2)
    def extract(blob,cfg):
        barrier.wait(timeout=3)
        if blob==b'bad':
            raise ValueError('kernel failed')
        return {'views':[blob]}
    with pytest.raises(ValueError,match='kernel failed'):
        cache={}
        rt.prefetch_views(extract,[(b'ok',{}),(b'bad',{})],cache)
    assert cache=={}


def test_kernel_slot_saturation_and_release(monkeypatch):
    gate=threading.BoundedSemaphore(1)
    monkeypatch.setattr(rt,'_KERNEL_GATE',gate)
    monkeypatch.setattr(rt,'WAIT_SECONDS',.01)
    with pytest.raises(RuntimeError):
        with rt.kernel_slot():
            with pytest.raises(ValueError,match='ocupado'):
                with rt.kernel_slot():
                    pass
            raise RuntimeError('simulated failure')
    with rt.kernel_slot():
        pass


def test_same_ifc_revision_reuses_both_exact_room_and_full_views(monkeypatch):
    blob=room_source();catalogue=anchor_drafting.catalog('a.ifc',blob,LEVELS)
    recipe=baseline_recipe(catalogue,LEVELS,anchor_drafting.make_overlay(catalogue,ruleset(catalogue)))
    actual=plan_compiler.geometry
    calls=[]
    def measured(blob,cfg):
        calls.append(bool(cfg.get('rooms_only')))
        return actual(blob,cfg)
    monkeypatch.setattr(plan_compiler,'geometry',measured)
    monkeypatch.setattr(anchor_drafting,'geometry',measured)
    result=reconcile('a.ifc',blob,'b.ifc',blob,recipe,LEVELS,'B')
    assert result['can_export']
    assert all(s['status']=='keep_prior' for s in result['sheet_delta'])
    assert Counter(calls)==Counter({True:1,False:1})
    calls.clear()
    raw=reissue('a.ifc',blob,'b.ifc',blob,recipe,LEVELS,'B',result['confirmation_sha256'])
    assert raw.startswith(b'PK')
    assert Counter(calls)==Counter({True:1,False:1})


def test_initial_anchor_export_does_not_rescan_catalog_for_recipe(monkeypatch):
    from app.api.plan_compiler import anchor_export
    blob=room_source();cat=anchor_drafting.catalog('a.ifc',blob,LEVELS)
    request=ruleset(cat);proposal=anchor_drafting.make_overlay(cat,request)
    actual=anchor_drafting.catalog;calls=[]
    def measured(*args,**kwargs):
        calls.append(1)
        return actual(*args,**kwargs)
    monkeypatch.setattr(anchor_drafting,'catalog',measured)
    raw=anchor_export('a.ifc',blob,LEVELS,request,proposal['confirmation_sha256'],True)
    assert raw.startswith(b'PK') and calls==[1]


def _python_worker(code):
    import sys
    return [sys.executable,'-E','-s','-B','-c',code]


def test_worker_transport_allowlist_and_bidirectional_pipes(monkeypatch):
    import json
    # Parent's credentials, import paths and dynamic loader overrides must not
    # reach a native parser. Large payload/output ensures pipes cannot deadlock.
    for key in ('SECRET_TOKEN','DATABASE_URL','AWS_ACCESS_KEY_ID','HOME','PYTHONPATH','LD_LIBRARY_PATH'):
        monkeypatch.setenv(key,'private-marker')
    payload=b'x'*500_000
    code='''import os,sys,json
sys.stderr.buffer.write(b'e'*200000)
print(json.dumps({'env':dict(os.environ),'input':len(sys.stdin.buffer.read()),'out':'z'*200000}))'''
    result=json.loads(rt._capture_worker(_python_worker(code),payload,5,300_000))
    assert result['input']==len(payload) and len(result['out'])==200_000
    assert result['env']==rt.IFC_ENV and 'private-marker' not in repr(result)


@pytest.mark.parametrize('code,wall,limit,match',[
    ('import time;time.sleep(10)',.15,1000,'wall time'),
    ('import sys;sys.stdout.buffer.write(b"x"*1000000);sys.stdout.flush()',3,1000,'response exceeded'),
    ('import sys;sys.exit(7)',3,1000,'failed'),
    ('pass',3,1000,'no response'),
    ('import sys,time;sys.stdout.close();time.sleep(10)',.15,1000,'wall time'),
])
def test_worker_failure_reaps_child_and_releases_admission(monkeypatch,code,wall,limit,match):
    children=[]
    real=rt.subprocess.Popen
    def record(*args,**kwargs):
        proc=real(*args,**kwargs)
        children.append(proc)
        return proc
    monkeypatch.setattr(rt.subprocess,'Popen',record)
    gate=threading.BoundedSemaphore(1)
    monkeypatch.setattr(rt,'_KERNEL_GATE',gate)
    with pytest.raises(rt.IFCWorkerError,match=match):
        with rt.kernel_slot():
            rt._capture_worker(_python_worker(code),b'input'*50000,wall,limit)
    assert children and children[0].poll() is not None
    with rt.kernel_slot():
        assert rt._capture_worker(_python_worker('print("{}")'),b'',3,1024)==b'{}\n'


def test_metadata_and_geometry_share_gate(monkeypatch):
    from app.core.ifc_source import inspect_spaces
    monkeypatch.setattr(rt,'_KERNEL_GATE',threading.BoundedSemaphore(1))
    monkeypatch.setattr(rt,'WAIT_SECONDS',.02)
    with rt.kernel_slot():
        with pytest.raises(ValueError,match='ocupado'):
            inspect_spaces(b'fake')
        with pytest.raises(ValueError,match='ocupado'):
            plan_compiler.geometry(b'fake',{'mode':'section','z':1.2})
    # Neither entry point leaks its slot on transport/invalid JSON failure.
    monkeypatch.setattr(rt,'_capture_worker',lambda *args:b'not-json')
    with pytest.raises(ValueError,match='límites'):
        inspect_spaces(b'fake')
    with pytest.raises(ValueError,match='límites'):
        plan_compiler.geometry(b'fake',{'mode':'section','z':1.2})
    with rt.kernel_slot():
        pass


def test_worker_response_exact_limit_and_invalid_json_shape(monkeypatch):
    assert rt._capture_worker(_python_worker('print("1234",end="")'),b'',3,4)==b'1234'
    monkeypatch.setattr(rt,'_capture_worker',lambda *args:b'[]')
    with pytest.raises(rt.IFCWorkerError,match='JSON structure'):
        rt.run_json_worker('metadata',b'fake')
