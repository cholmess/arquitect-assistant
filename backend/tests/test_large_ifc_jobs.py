import asyncio
import hashlib
import json
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

from app.core import large_ifc as core, large_ifc_jobs as jobs, ifc_runtime
from app.core.ifc_product_delta import compare
from app.core.ifc_products import inspect
from large_ifc_main import create_app
from test_ifc_products import fixture
from test_ifc_product_delta import edit
from test_large_ifc import TOKEN,DIGEST,client,headers,INSPECT

BASE="/api/v1/large-ifc/jobs"
AUTH={"Authorization":"Bearer "+TOKEN}


def sha(x):
    return hashlib.sha256(x).hexdigest()


def single(data,**extra):
    return headers(len(data),**{"X-IFC-SHA256":sha(data),**extra})


def pair(a,b):
    return headers(len(a)+len(b),**{"X-Baseline-Name":"A.ifc","X-Current-Name":"B.ifc",
        "X-Baseline-Length":str(len(a)),"X-Current-Length":str(len(b)),
        "X-Baseline-SHA256":sha(a),"X-Current-SHA256":sha(b),"X-Confirm-Common-Coordinates":"true"})


async def terminal(c,loc,seconds=15):
    t=time.monotonic()+seconds
    while time.monotonic()<t:
        r=await c.get(loc,headers=AUTH)
        assert r.status_code==200,r.text
        value=r.json()
        if value["status"] in jobs.TERMINAL:
            return value
        await asyncio.sleep(.02)
    pytest.fail("job did not become terminal")


@pytest.mark.asyncio
async def test_actual_job_exact_register_and_delta_same_receipts():
    a=fixture();b=edit(a)
    async with client(create_app(DIGEST,enable_jobs=True)) as c:
        r=await c.post(BASE+"/inspect",content=a,headers=single(a))
        assert r.status_code==202 and r.headers["location"].endswith(r.json()["job_id"])
        loc=r.headers["location"]
        assert (await terminal(c,loc))["status"]=="succeeded"
        assert (await c.get(loc+"/result",headers=AUTH)).json()==inspect("A.ifc",a)
        r=await c.post(BASE+"/delta-preview",content=a+b,headers=pair(a,b))
        assert r.status_code==202
        newloc=r.headers["location"]
        assert (await c.get(loc,headers=AUTH)).status_code==404
        assert (await terminal(c,newloc))["status"]=="succeeded"
        assert (await c.get(newloc+"/result",headers=AUTH)).json()==compare("A.ifc",a,"B.ifc",b,True)
        assert (await c.get(BASE+"/current",headers=AUTH)).json()["job_id"]==r.json()["job_id"]
        assert (await c.delete(newloc,headers=AUTH)).status_code==204
        assert (await c.get(newloc,headers=AUTH)).status_code==404


@pytest.mark.asyncio
async def test_default_disabled_auth_hash_length_capacity_no_worker(monkeypatch):
    async def never():
        pytest.fail("body read despite guard")
        yield b""
    monkeypatch.setattr(core,"inspect_source",lambda *_:pytest.fail("worker invoked"))
    for app,head,status in [(create_app(DIGEST),single(b"x"),404),
        (create_app(None,enable_jobs=True),single(b"x"),404),
        (create_app(DIGEST,enable_jobs=True),single(b"x",Authorization="Bearer invalid"),403),
        (create_app(DIGEST,enable_jobs=True),single(b"x",Origin="https://invalid"),403)]:
        async with client(app) as c:
            assert (await c.post(BASE+"/inspect",content=never(),headers=head)).status_code==status
    monkeypatch.setattr(core,"capacity_check",lambda:False)
    async with client(create_app(DIGEST,recheck_capacity=True,enable_jobs=True)) as c:
        assert (await c.post(BASE+"/inspect",content=never(),headers=single(b"x"))).status_code==503
        assert (await c.get(BASE+"/current",headers=AUTH)).status_code==503
    async with client(create_app(DIGEST,enable_jobs=True)) as c:
        assert (await c.post(BASE+"/inspect",content=b"x",headers=single(b"x",**{"X-IFC-SHA256":"0"*64}))).status_code==422
        assert (await c.post(BASE+"/inspect",content=b"x",headers=single(b"xx"))).status_code==400
        over=single(b"x");over["Content-Length"]=str(core.MAX_SOURCE+1)
        assert (await c.post(BASE+"/inspect",content=never(),headers=over)).status_code==413
        assert (await c.get(BASE+"/current",headers=AUTH)).status_code==404


@pytest.mark.asyncio
async def test_one_active_job_shared_sync_gate_cancel_reaps_before_release(monkeypatch):
    entered=threading.Event();cancelled=threading.Event();release=threading.Event();calls=[]
    def slow(name,data,event=None):
        calls.append(name)
        assert isinstance(data,bytes) if event is not None else True
        if event is not None:
            entered.set()
            assert event.wait(3)
            cancelled.set()
            assert release.wait(3)
            raise ValueError("cancelled")
        return {"ok":True}
    monkeypatch.setattr(core,"inspect_source",slow)
    app=create_app(DIGEST,enable_jobs=True)
    async with client(app) as c:
        r=await c.post(BASE+"/delta-preview",content=b"ab",headers=pair(b"a",b"b"))
        loc=r.headers["location"]
        assert await asyncio.to_thread(entered.wait,2)
        assert (await c.post(INSPECT,content=b"z",headers=headers(1))).status_code==429
        assert (await c.post(BASE+"/inspect",content=b"z",headers=single(b"z"))).status_code==429
        assert (await c.get(loc+"/result",headers=AUTH)).status_code==409
        assert (await c.delete(loc,headers=AUTH)).status_code==202
        assert await asyncio.to_thread(cancelled.wait,2)
        assert (await c.get(loc,headers=AUTH)).json()["status"]=="cancelling"
        assert (await c.post(BASE+"/inspect",content=b"z",headers=single(b"z"))).status_code==429
        release.set()
        assert (await terminal(c,loc))["status"]=="cancelled"
        assert calls==["A.ifc"]
        assert (await c.post(INSPECT,content=b"z",headers=headers(1))).status_code==200


@pytest.mark.asyncio
async def test_timeout_expiry_and_restart_no_result_leak(monkeypatch):
    monkeypatch.setattr(jobs,"JOB_WALL",.04)
    monkeypatch.setattr(jobs,"RESULT_TTL",.2)
    def slow(_name,_blob,event):
        assert event.wait(2)
        raise ValueError("stop")
    monkeypatch.setattr(core,"inspect_source",slow)
    app=create_app(DIGEST,enable_jobs=True)
    async with client(app) as c:
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"]
        assert (await terminal(c,loc))["status"]=="timed_out"
        assert (await c.get(loc+"/result",headers=AUTH)).status_code==409
        await asyncio.sleep(.25)
        assert (await c.get(loc,headers=AUTH)).status_code==404
        monkeypatch.setattr(jobs,"JOB_WALL",120)
        monkeypatch.setattr(jobs,"RESULT_TTL",10)
        monkeypatch.setattr(core,"inspect_source",lambda *_:{"ok":True})
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"]
        assert (await terminal(c,loc))["status"]=="succeeded"
        other="b"*42+"A"
        async with client(create_app(sha(other.encode()),enable_jobs=True)) as c2:
            assert (await c2.get(loc,headers=AUTH)).status_code==403
            assert (await c2.get(loc,headers={"Authorization":"Bearer "+other})).status_code==404
        async with client(create_app(DIGEST,enable_jobs=True)) as c3:
            assert (await c3.get(loc,headers=AUTH)).status_code==404
        assert (await c.delete(loc,headers=AUTH)).status_code==204


@pytest.mark.asyncio
async def test_disconnect_after_accepted_independent_background(monkeypatch):
    monkeypatch.setattr(core,"inspect_source",lambda *_:{"ok":True})
    app=create_app(DIGEST,enable_jobs=True)
    got=[]
    payload=b"x"
    hs=[(k.lower().encode(),v.encode()) for k,v in single(payload,Host="localhost").items()]
    scope={"type":"http","method":"POST","scheme":"http","path":BASE+"/inspect","root_path":"","query_string":b"",
           "headers":hs,"client":("127.0.0.1",1234),"server":("localhost",80),"http_version":"1.1"}
    messages=iter([{"type":"http.request","body":payload,"more_body":False}])
    async def receive():return next(messages)
    async def send(message):
        if message["type"]=="http.response.start":
            assert message["status"]==202
            got.append(dict(message["headers"])[b"location"].decode())
            raise asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await app(scope,receive,send)
    assert len(got)==1
    async with client(app) as c:
        assert (await terminal(c,got[0]))["status"]=="succeeded"
        assert (await c.get(got[0]+"/result",headers=AUTH)).json()=={"ok":True}
        await c.delete(got[0],headers=AUTH)


def test_cancelled_transport_kills_and_reaps_real_child(monkeypatch):
    event=threading.Event()
    spawned=[]
    popen=ifc_runtime.subprocess.Popen
    def track(*a,**kw):
        p=popen(*a,**kw);spawned.append(p);return p
    monkeypatch.setattr(ifc_runtime.subprocess,"Popen",track)
    timer=threading.Timer(.25,event.set);timer.start()
    started=time.monotonic()
    try:
        with pytest.raises(ifc_runtime.IFCWorkerError,match="cancelled"):
            ifc_runtime._capture_worker([sys.executable,"-c","import time;time.sleep(20)"],b"",30,1024,cancel_event=event)
    finally:
        timer.cancel()
    assert time.monotonic()-started<3
    assert len(spawned)==1 and spawned[0].returncode is not None
    assert not Path(f"/proc/{spawned[0].pid}").exists()


@pytest.mark.asyncio
async def test_runtime_capacity_loss_requests_cancel_active_job(monkeypatch):
    capacity=threading.Event();capacity.set()
    entered=threading.Event();reaped=threading.Event()
    monkeypatch.setattr(core,"capacity_check",capacity.is_set)
    def slow(_name,_blob,event):
        entered.set()
        assert event.wait(3)
        reaped.set()
        raise ValueError("stopped")
    monkeypatch.setattr(core,"inspect_source",slow)
    async with client(create_app(DIGEST,recheck_capacity=True,enable_jobs=True)) as c:
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"]
        assert await asyncio.to_thread(entered.wait,2)
        capacity.clear()
        assert (await c.get(loc,headers=AUTH)).status_code==503
        assert await asyncio.to_thread(reaped.wait,2)
        capacity.set()
        assert (await terminal(c,loc))["status"]=="failed"


def test_cancel_worker_after_pipes_closed(monkeypatch):
    event=threading.Event()
    spawned=[]
    popen=ifc_runtime.subprocess.Popen
    def track(*a,**kw):
        p=popen(*a,**kw);spawned.append(p);return p
    monkeypatch.setattr(ifc_runtime.subprocess,"Popen",track)
    timer=threading.Timer(.25,event.set);timer.start()
    try:
        with pytest.raises(ifc_runtime.IFCWorkerError,match="cancelled"):
            ifc_runtime._capture_worker([sys.executable,"-c","import os,time;os.close(0);os.close(1);time.sleep(20)"],b"",30,1024,cancel_event=event)
    finally:
        timer.cancel()
    assert len(spawned)==1 and spawned[0].returncode is not None


@pytest.mark.asyncio
async def test_job_headers_bounded_and_result_expiry_clears_success(monkeypatch):
    monkeypatch.setattr(jobs,"RESULT_TTL",.15)
    monkeypatch.setattr(core,"inspect_source",lambda *_:{"ok":True})
    async def never():
        pytest.fail("oversized headers read body")
        yield b""
    async with client(create_app(DIGEST,enable_jobs=True)) as c:
        huge=single(b"x",**{"X-Extra":"x"*(17*1024)})
        assert (await c.post(BASE+"/inspect",content=never(),headers=huge)).status_code==431
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"]
        assert (await terminal(c,loc))["status"]=="succeeded"
        assert (await c.get(loc+"/result",headers=AUTH)).status_code==200
        await asyncio.sleep(.2)
        assert (await c.get(loc+"/result",headers=AUTH)).status_code==404


def test_compare_cooperative_check_does_not_change_receipt():
    from app.core.ifc_product_delta import compare_registers
    a=inspect("A.ifc",fixture());b=inspect("B.ifc",edit(fixture()))
    checked=[]
    assert compare_registers(a,b,True,cancel_check=lambda:checked.append(1))==compare_registers(a,b,True)
    assert len(checked)>3
    def stop():
        raise jobs.CancelledJob()
    with pytest.raises(jobs.CancelledJob):compare_registers(a,b,True,cancel_check=stop)


@pytest.mark.asyncio
async def test_graceful_lifespan_cancels_and_forgets(monkeypatch):
    started=threading.Event();done=threading.Event()
    def slow(_name,_blob,event):
        started.set()
        assert event.wait(2)
        done.set()
        raise ValueError("cancelled")
    monkeypatch.setattr(core,"inspect_source",slow)
    app=create_app(DIGEST,enable_jobs=True)
    async with app.router.lifespan_context(app):
        async with client(app) as c:
            r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
            loc=r.headers["location"]
            assert await asyncio.to_thread(started.wait,2)
    assert done.is_set()
    async with client(app) as c:
        assert (await c.get(loc,headers=AUTH)).status_code==404


@pytest.mark.asyncio
async def test_result_download_gate_releases_on_cancel(monkeypatch):
    monkeypatch.setattr(core,"inspect_source",lambda *_:{"ok":True})
    app=create_app(DIGEST,enable_jobs=True)
    async with client(app) as c:
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"]
        assert (await terminal(c,loc))["status"]=="succeeded"
        started=asyncio.Event()
        scope={"type":"http","method":"GET","scheme":"http","path":loc+"/result","root_path":"","query_string":b"",
               "headers":[(b"host",b"localhost"),(b"authorization",AUTH["Authorization"].encode())],
               "client":("127.0.0.1",1234),"server":("localhost",80),"http_version":"1.1"}
        async def receive():return {"type":"http.request","body":b"","more_body":False}
        async def send(message):
            if message["type"]=="http.response.body":
                started.set()
                await asyncio.sleep(30)
        transfer=asyncio.create_task(app(scope,receive,send))
        await asyncio.wait_for(started.wait(),2)
        assert (await c.get(loc+"/result",headers=AUTH)).status_code==429
        transfer.cancel()
        with pytest.raises(asyncio.CancelledError):await transfer
        assert (await c.get(loc+"/result",headers=AUTH)).status_code==200
        await c.delete(loc,headers=AUTH)


@pytest.mark.asyncio
async def test_capacity_watchdog_cancels_without_operator_poll(monkeypatch):
    capacity=threading.Event();capacity.set()
    entered=threading.Event();stopped=threading.Event()
    monkeypatch.setattr(core,"capacity_check",capacity.is_set)
    monkeypatch.setattr(jobs,"CAPACITY_POLL",.025)
    def extraction(_name,_blob,event):
        entered.set()
        assert event.wait(2)
        stopped.set()
        raise ValueError("capacity lost")
    monkeypatch.setattr(core,"inspect_source",extraction)
    async with client(create_app(DIGEST,recheck_capacity=True,enable_jobs=True)) as c:
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"]
        assert await asyncio.to_thread(entered.wait,2)
        capacity.clear()
        # No status or other request while capacity changes.
        assert await asyncio.to_thread(stopped.wait,2)
        capacity.set()
        assert (await terminal(c,loc))["status"]=="failed"


@pytest.mark.asyncio
async def test_actual_large_worker_cancel_reap_before_admission_release(monkeypatch,tmp_path):
    entered=threading.Event();release=threading.Event();spawned=[]
    original=ifc_runtime.subprocess.Popen
    def tracked(*a,**kw):
        p=original(*a,**kw);spawned.append(p)
        if len(spawned)==1:
            entered.set();assert release.wait(5)
        return p
    monkeypatch.setattr(ifc_runtime.subprocess,"Popen",tracked)
    monkeypatch.chdir(tmp_path)
    a=fixture()+b" "*(17*1024**2)
    async with client(create_app(DIGEST,enable_jobs=True)) as c:
        try:
            r=await c.post(BASE+"/inspect",content=a,headers=single(a));assert r.status_code==202
            loc=r.headers["location"]
            assert await asyncio.to_thread(entered.wait,3)
            assert spawned[0].poll() is None
            assert (await c.delete(loc,headers=AUTH)).status_code==202
            assert (await c.get(loc,headers=AUTH)).json()["status"]=="cancelling"
            assert (await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))).status_code==429
        finally:release.set()
        assert (await terminal(c,loc))["status"]=="cancelled"
        assert spawned[0].returncode is not None and not Path(f"/proc/{spawned[0].pid}").exists()
        assert (await c.get(loc+"/result",headers=AUTH)).status_code==409
        r=await c.post(BASE+"/inspect",content=a,headers=single(a));assert r.status_code==202
        loc=r.headers["location"]
        assert (await terminal(c,loc))["status"]=="succeeded"
        assert (await c.get(loc+"/result",headers=AUTH)).json()["source_sha256"]==sha(a)
        assert len(spawned)==2 and all(p.returncode is not None for p in spawned)
    assert not list(tmp_path.iterdir())


@pytest.mark.asyncio
@pytest.mark.parametrize("stage",["compare","serialize"])
async def test_cancel_during_python_phase_no_partial_result(monkeypatch,stage):
    from app.core import large_ifc_jobs
    import large_ifc_main
    entered=threading.Event();leave=threading.Event()
    original_compare=large_ifc_jobs.compare_registers
    original_serialize=large_ifc_main.json_result
    def blocked_compare(*a,**kw):
        entered.set();assert leave.wait(5)
        return original_compare(*a,**kw)
    def blocked_serialize(result):
        entered.set();assert leave.wait(5)
        return original_serialize(result)
    if stage=="compare":monkeypatch.setattr(large_ifc_jobs,"compare_registers",blocked_compare)
    else:monkeypatch.setattr(large_ifc_main,"json_result",blocked_serialize)
    a=fixture();b=edit(a)
    async with client(create_app(DIGEST,enable_jobs=True)) as c:
        try:
            r=await c.post(BASE+"/delta-preview",content=a+b,headers=pair(a,b))
            assert r.status_code==202;loc=r.headers["location"]
            assert await asyncio.to_thread(entered.wait,8)
            assert (await c.get(loc,headers=AUTH)).json()["stage"]==stage
            assert (await c.delete(loc,headers=AUTH)).status_code==202
            assert (await c.get(loc,headers=AUTH)).json()["status"]=="cancelling"
            assert (await c.get(loc+"/result",headers=AUTH)).status_code==409
            assert (await c.post(INSPECT,content=b"x",headers=headers(1))).status_code==429
        finally:leave.set()
        assert (await terminal(c,loc))["status"]=="cancelled"
        assert (await c.get(loc+"/result",headers=AUTH)).status_code==409


@pytest.mark.asyncio
async def test_prestart_cancel_releases_exactly_once_and_clears_sources():
    from app.core.upload_admission import WeightedAdmission
    import large_ifc_main
    gate=WeightedAdmission(1);assert gate.try_acquire(1)
    manager=jobs.Jobs(gate,large_ifc_main.run_bounded_thread,lambda x:b"")
    sources=[("A.ifc",b"x"*1024)]
    job=manager.start(sources,[],False)
    task=job.task
    task.cancel() # coroutine has not had any opportunity to begin
    with pytest.raises(asyncio.CancelledError):await task
    await asyncio.sleep(0)
    assert not sources and job.permit_released and job.state=="cancelled" and job.task is None
    assert gate.try_acquire(1) and not gate.try_acquire(1)
    manager.task_done(job,task)
    assert not gate.try_acquire(1)
    gate.release(1)
    await manager.close()


@pytest.mark.asyncio
async def test_stalled_download_blocks_new_job_even_after_terminal_delete(monkeypatch):
    monkeypatch.setattr(core,"inspect_source",lambda *_:{"ok":True})
    app=create_app(DIGEST,enable_jobs=True)
    async with client(app) as c:
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"];assert (await terminal(c,loc))["status"]=="succeeded"
        started=asyncio.Event();leave=asyncio.Event()
        scope={"type":"http","method":"GET","scheme":"http","path":loc+"/result","root_path":"","query_string":b"",
               "headers":[(b"host",b"localhost"),(b"authorization",AUTH["Authorization"].encode())],
               "client":("127.0.0.1",1234),"server":("localhost",80),"http_version":"1.1"}
        async def receive():return {"type":"http.request","body":b"","more_body":False}
        async def send(message):
            if message["type"]=="http.response.body":
                started.set();await leave.wait()
        async def never():
            pytest.fail("new submission read before old response released");yield b""
        transfer=asyncio.create_task(app(scope,receive,send))
        try:
            await asyncio.wait_for(started.wait(),2)
            assert (await c.delete(loc,headers=AUTH)).status_code==204
            assert (await c.get(loc,headers=AUTH)).status_code==404
            assert (await c.post(BASE+"/inspect",content=never(),headers=single(b"x"))).status_code==429
            assert (await c.post(INSPECT,content=never(),headers=headers(1))).status_code==429
        finally:leave.set();await transfer
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        assert r.status_code==202 and (await terminal(c,r.headers["location"]))["status"]=="succeeded"


@pytest.mark.asyncio
async def test_failed_repeat_upload_preserves_prior_result_and_slow_deadline(monkeypatch):
    monkeypatch.setattr(core,"inspect_source",lambda *_:{"ok":True})
    async with client(create_app(DIGEST,enable_jobs=True)) as c:
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"];assert (await terminal(c,loc))["status"]=="succeeded"
        assert (await c.post(BASE+"/inspect",content=b"xy",headers=single(b"x"))).status_code==400
        assert (await c.post(BASE+"/inspect",content=b"x",headers=single(b"y"))).status_code==422
        assert (await c.post(BASE+"/delta-preview",content=b"x",headers=pair(b"x",b"y"))).status_code==400
        monkeypatch.setattr(core,"UPLOAD_WALL",.02)
        async def slow():
            await asyncio.sleep(.5);yield b"x"
        assert (await c.post(BASE+"/inspect",content=slow(),headers=single(b"x"))).status_code==408
        assert (await c.get(BASE+"/current",headers=AUTH)).json()["job_id"]==loc.rsplit("/",1)[-1]
        assert (await c.get(loc+"/result",headers=AUTH)).json()=={"ok":True}
        for method in ("GET","DELETE"):
            r=await c.request(method,loc,headers=AUTH,content=b"x")
            assert r.status_code==400
        assert (await c.get(loc,headers={"Authorization":"Bearer invalid"})).status_code==403
        assert (await c.get(loc,headers={**AUTH,"Host":"external.example"})).status_code==403
        assert (await c.get(loc,headers={**AUTH,"X-Forwarded-For":"127.0.0.1"})).status_code==403


def test_dedicated_worker_parent_death_signal_actual_child():
    import os,subprocess,textwrap
    worker=Path(core.__file__).with_name("large_ifc_worker.py")
    # Isolated Linux subreaper harness adopts SIGKILLed worker's orphan, so the
    # test itself reaps it and never leaves a zombie to the host.
    script=textwrap.dedent("""
        import ctypes,os,signal,subprocess,sys,time
        libc=ctypes.CDLL(None,use_errno=True)
        assert libc.prctl(36,1,0,0,0)==0
        r,w=os.pipe()
        parent_code='''import os,subprocess,sys,time
        c=subprocess.Popen([sys.executable,"-E","-s","-B",sys.argv[1],str(os.getpid())],stdin=int(sys.argv[2]),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        print(c.pid,flush=True)
        time.sleep(20)
        '''
        p=subprocess.Popen([sys.executable,"-c",parent_code,sys.argv[1],str(r)],pass_fds=(r,),stdout=subprocess.PIPE,text=True)
        os.close(r)
        pid=int(p.stdout.readline());reaped=False
        try:
            time.sleep(.35)
            assert os.path.exists(f"/proc/{pid}")
            p.kill();p.wait(timeout=3)
            # Hold the writer open: without PDEATHSIG, worker cannot finish
            # stdin.read just because its parent disappeared.
            deadline=time.monotonic()+3
            while time.monotonic()<deadline:
                try:got,status=os.waitpid(pid,os.WNOHANG)
                except ChildProcessError:got=0
                if got:
                    reaped=True
                    assert os.WIFSIGNALED(status) and os.WTERMSIG(status)==signal.SIGKILL,status
                    break
                time.sleep(.025)
            else:raise AssertionError("orphan worker still alive")
        finally:
            os.close(w)
            if p.poll() is None:p.kill();p.wait()
            if not reaped:
                try:os.kill(pid,signal.SIGKILL)
                except ProcessLookupError:pass
                try:os.waitpid(pid,0)
                except ChildProcessError:pass
    """)
    result=subprocess.run([sys.executable,"-c",script,str(worker)],capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stderr


@pytest.mark.asyncio
async def test_upload_disconnect_before_accept_retains_prior_and_permit(monkeypatch):
    monkeypatch.setattr(core,"inspect_source",lambda *_:{"ok":True})
    app=create_app(DIGEST,enable_jobs=True)
    async with client(app) as c:
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        loc=r.headers["location"];assert (await terminal(c,loc))["status"]=="succeeded"
        hs=[(k.lower().encode(),v.encode()) for k,v in pair(b"a",b"b").items()]
        hs.append((b"host",b"localhost"))
        scope={"type":"http","method":"POST","scheme":"http","path":BASE+"/delta-preview","root_path":"","query_string":b"",
               "headers":hs,"client":("127.0.0.1",1234),"server":("localhost",80),"http_version":"1.1"}
        messages=iter([{"type":"http.request","body":b"a","more_body":True},{"type":"http.disconnect"}])
        sent=[]
        async def receive():return next(messages)
        async def send(m):sent.append(m)
        await app(scope,receive,send)
        assert sent[0]["status"]==400
        assert (await c.get(loc+"/result",headers=AUTH)).json()=={"ok":True}
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        assert r.status_code==202 and (await terminal(c,r.headers["location"]))["status"]=="succeeded"


@pytest.mark.asyncio
async def test_stalled_sync_response_uses_same_permit(monkeypatch):
    monkeypatch.setattr(core,"inspect_source",lambda *_:{"ok":True})
    app=create_app(DIGEST,enable_jobs=True)
    started=asyncio.Event();leave=asyncio.Event()
    hs=[(k.lower().encode(),v.encode()) for k,v in headers(1,Host="localhost").items()]
    scope={"type":"http","method":"POST","scheme":"http","path":INSPECT,"root_path":"","query_string":b"",
           "headers":hs,"client":("127.0.0.1",1234),"server":("localhost",80),"http_version":"1.1"}
    async def receive():return {"type":"http.request","body":b"x","more_body":False}
    async def send(message):
        if message["type"]=="http.response.body":
            started.set();await leave.wait()
    transfer=asyncio.create_task(app(scope,receive,send))
    async with client(app) as c:
        try:
            await asyncio.wait_for(started.wait(),2)
            assert (await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))).status_code==429
        finally:leave.set();await transfer
        r=await c.post(BASE+"/inspect",content=b"x",headers=single(b"x"))
        assert r.status_code==202 and (await terminal(c,r.headers["location"]))["status"]=="succeeded"


@pytest.mark.asyncio
async def test_cancel_lifespan_waiter_still_waits_for_worker_and_forgets(monkeypatch):
    import large_ifc_main
    from app.core.upload_admission import WeightedAdmission
    entered=threading.Event();leave=threading.Event()
    def extraction(name,blob,event):
        entered.set();assert event.wait(2);assert leave.wait(3)
        raise ValueError("cancelled")
    monkeypatch.setattr(core,"inspect_source",extraction)
    gate=WeightedAdmission(1);assert gate.try_acquire(1)
    manager=jobs.Jobs(gate,large_ifc_main.run_bounded_thread,lambda x:b"")
    job=manager.start([("A.ifc",b"x")],[],False)
    assert await asyncio.to_thread(entered.wait,2)
    waiter=asyncio.create_task(manager.close())
    await asyncio.sleep(.02);waiter.cancel()
    try:
        await asyncio.sleep(.02)
        assert not waiter.done() and not gate.try_acquire(1)
    finally:leave.set()
    with pytest.raises(asyncio.CancelledError):await waiter
    assert manager.get() is None and job.sources==[] and job.result is None
    assert gate.try_acquire(1);gate.release(1)
