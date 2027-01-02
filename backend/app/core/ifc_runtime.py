"""Bound concurrent IFC kernels and reuse results only for the current request.

The IFC iterator remains single-threaded: multi-threaded IfcOpenShell changes
emission order even when geometry is identical, invalidating existing sheet
content signatures. Independent model kernels may run concurrently instead.
"""
import json
import os
import selectors
import signal
import subprocess
import sys
import time
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from app.core.cad_revision import sha,proposal_id


def _detected_default():
    # Each kernel already has an independent 3 GiB address-space ceiling.
    # Unknown/small budgets default to one kernel, preserving the old behavior.
    try:
        cores=len(os.sched_getaffinity(0))
    except (AttributeError,OSError):
        cores=os.cpu_count() or 1
    if cores < 2:
        return 1
    try:
        text=Path('/proc/meminfo').read_text()
        total=int(next(l.split()[1] for l in text.splitlines() if l.startswith('MemTotal:')))*1024
    except (OSError,ValueError,StopIteration):
        return 1
    # Container memory limits can be less than the host's MemTotal.
    for path in ('/sys/fs/cgroup/memory.max','/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        try:
            value=Path(path).read_text().strip()
            if value!='max':
                limit=int(value)
                if limit>0:total=min(total,limit)
        except (OSError,ValueError):
            pass
    for quota_path,period_path in (('/sys/fs/cgroup/cpu/cpu.cfs_quota_us','/sys/fs/cgroup/cpu/cpu.cfs_period_us'),):
        try:
            quota=int(Path(quota_path).read_text());period=int(Path(period_path).read_text())
            if quota>0 and period>0 and quota<2*period:return 1
        except (OSError,ValueError):
            pass
    try:
        quota,period=Path('/sys/fs/cgroup/cpu.max').read_text().split()
        if quota!='max' and int(quota)<2*int(period):return 1
    except (OSError,ValueError):
        pass
    return 2 if total>=8*1024**3 else 1


def _kernel_limit():
    try:
        value=os.getenv('ARCHITECT_IFC_MAX_KERNELS')
        if value is not None:return max(1,min(2,int(value)))
    except ValueError:
        pass
    return _detected_default()


MAX_KERNELS = _kernel_limit()
WAIT_SECONDS = 15
_KERNEL_GATE = threading.BoundedSemaphore(MAX_KERNELS)


@contextmanager
def kernel_slot():
    """Process-local admission gate; configure one web worker per memory budget."""
    if not _KERNEL_GATE.acquire(timeout=WAIT_SECONDS):
        raise ValueError('Motor IFC ocupado; vuelve a intentar en unos segundos.')
    try:
        yield
    finally:
        _KERNEL_GATE.release()



# Geometry includes repeated room polygon/omission records for up to eight
# views; its segment ceiling alone does not bound response bytes. Metadata can
# contain long IFC strings even with only 2,000 spaces. Bound both before JSON
# parsing in the web process, not just after subprocess.communicate() accumulates.
_WORKERS = {
    'metadata': ('ifc_worker.py',15,32*1024**2),
    'products': ('ifc_products_worker.py',40,40*1024**2),
    'products_authored': ('ifc_products_authored_worker.py',40,40*1024**2),
    'identity_products': ('ifc_identity_products_worker.py',40,40*1024**2),
    'identity_authored': ('ifc_identity_authored_worker.py',40,40*1024**2),
    'geometry': ('plan_ifc_worker.py',90,64*1024**2),
    'specialty_set': ('specialty_set_worker.py',180,64*1024**2),
    'plan_source': ('plan_source_worker.py',90,32*1024**2),
    'plan_source_ifc': ('plan_source_ifc_worker.py',60,16*1024**2),
    'site_lot': ('site_lot_worker.py',60,8*1024**2),
    'installation_ifc': ('installation_ifc_worker.py',60,16*1024**2),
    'drawing_set': ('drawing_set_worker.py',300,64*1024**2),
    'model_merge': ('model_merge_worker.py',150,64*1024**2),
    'change_plan': ('change_plan_worker.py',120,16*1024**2),
    'quantities': ('quantities_worker.py',120,16*1024**2),
    'permit': ('permit_worker.py',120,24*1024**2),
}
IFC_ENV = {
    'LANG':'C.UTF-8', 'LC_ALL':'C.UTF-8',
    'OMP_NUM_THREADS':'1', 'OPENBLAS_NUM_THREADS':'1',
    'MKL_NUM_THREADS':'1', 'NUMEXPR_NUM_THREADS':'1',
    'BLIS_NUM_THREADS':'1', 'VECLIB_MAXIMUM_THREADS':'1',
}


WORKER_FAILURE_REASONS=frozenset({"unknown","wall_timeout","response_too_large","nonzero_exit",
    "signal_exit","cpu_limit_signal","empty_response","cancelled","transport_failed"})


class IFCWorkerError(Exception):
    """Internal process/transport/JSON failure, category from observed facts."""
    def __init__(self,message="",reason_code="unknown"):
        super().__init__(message)
        self.reason_code=reason_code if isinstance(reason_code,str) and reason_code in WORKER_FAILURE_REASONS else "unknown"


def _worker_exit_reason(status):
    if status<0:
        return "cpu_limit_signal" if -status==getattr(signal,"SIGXCPU",None) else "signal_exit"
    return "nonzero_exit" if status>0 else "empty_response"


# Only the dedicated local comparison coordinator opts into this context.
# Ordinary API/CLI subprocesses keep independent process groups and semantics.
_COMPARISON_GROUP=ContextVar("local_comparison_group",default=None)


def in_local_comparison_group():
    return _COMPARISON_GROUP.get() is not None


@contextmanager
def local_comparison_group(cancel_event):
    if sys.platform!="linux" or os.getpgrp()!=os.getpid() or os.getsid(0)!=os.getpid() or in_local_comparison_group():
        raise IFCWorkerError("Dedicated comparison process group required")
    token=_COMPARISON_GROUP.set(cancel_event)
    try:yield
    finally:_COMPARISON_GROUP.reset(token)


def _capture_worker(command,payload,wall,max_output,*,env=None,cancel_event=None,graceful_group=False):
    """POSIX pipe multiplexing: bounded response, absolute wall-clock deadline.

    No files, inherited environment, buffered stderr or communicate() with
    unbounded capture. The worker runs in its own process group, killed and
    reaped on error. This is resource/environment isolation, not a sandbox.
    """
    if os.name!='posix':
        raise IFCWorkerError('IFC subprocess requires POSIX limits')
    inherited=_COMPARISON_GROUP.get()
    if graceful_group and sys.platform!="linux":
        raise IFCWorkerError("Dedicated comparison cleanup requires Linux")
    if inherited is not None:
        if graceful_group or cancel_event is not None and cancel_event is not inherited:
            raise IFCWorkerError("Inconsistent comparison worker cancellation")
        cancel_event=inherited
        command=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("comparison_child_guard.py")),str(os.getpid()),*command]
    deadline=time.monotonic()+wall
    def check_cancel():
        if cancel_event is not None and cancel_event.is_set():
            raise IFCWorkerError('IFC worker cancelled','cancelled')
    check_cancel()
    try:
        with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,env=IFC_ENV if env is None else env,
                              start_new_session=inherited is None,close_fds=True) as child:
            succeeded=False
            try:
                output=bytearray()
                pending=memoryview(payload)
                with selectors.DefaultSelector() as sel:
                    for stream,event in ((child.stdin,selectors.EVENT_WRITE),(child.stdout,selectors.EVENT_READ)):
                        os.set_blocking(stream.fileno(),False)
                        sel.register(stream,event)
                    while sel.get_map():
                        check_cancel()
                        remaining=deadline-time.monotonic()
                        if remaining<=0:
                            raise IFCWorkerError('IFC worker wall time exceeded','wall_timeout')
                        events=sel.select(min(remaining,.1) if cancel_event is not None else remaining)
                        if not events:
                            check_cancel()
                            if time.monotonic()>=deadline:
                                raise IFCWorkerError('IFC worker wall time exceeded','wall_timeout')
                            continue
                        for key,event in events:
                            stream=key.fileobj
                            if event==selectors.EVENT_WRITE:
                                if pending:
                                    try:
                                        pending=pending[os.write(stream.fileno(),pending[:65536]):]
                                    except BlockingIOError:
                                        continue
                                    except BrokenPipeError:
                                        # An input-rejecting worker may still return a bounded error JSON.
                                        pending=pending[len(pending):]
                                if not pending:
                                    sel.unregister(stream)
                                    stream.close()
                            else:
                                try:
                                    part=os.read(stream.fileno(),min(65536,max_output+1-len(output)))
                                except BlockingIOError:
                                    continue
                                if not part:
                                    sel.unregister(stream)
                                    stream.close()
                                else:
                                    output.extend(part)
                                    if len(output)>max_output:
                                        raise IFCWorkerError('IFC worker response exceeded limit','response_too_large')
                if graceful_group:
                    # Keep the session leader waitable until group cleanup:
                    # its PID cannot be reused while the zombie is unreaped.
                    while True:
                        check_cancel()
                        remaining=deadline-time.monotonic()
                        if remaining<=0:
                            raise IFCWorkerError('IFC worker wall time exceeded','wall_timeout')
                        info=os.waitid(os.P_PID,child.pid,os.WEXITED|os.WNOWAIT|os.WNOHANG)
                        if info is not None:
                            if info.si_code==os.CLD_EXITED:status=info.si_status
                            elif info.si_code in (os.CLD_KILLED,os.CLD_DUMPED):status=-info.si_status
                            else:raise IFCWorkerError('IFC worker failed or returned no response')
                            break
                        time.sleep(min(.05,remaining))
                    check_cancel()
                elif cancel_event is None:
                    status=child.wait(timeout=max(0,deadline-time.monotonic()))
                else:
                    # A worker can close stdout before it actually exits.
                    while True:
                        check_cancel()
                        remaining=deadline-time.monotonic()
                        if remaining<=0:
                            raise IFCWorkerError('IFC worker wall time exceeded','wall_timeout')
                        try:
                            status=child.wait(timeout=min(.1,remaining));break
                        except subprocess.TimeoutExpired:
                            continue
                    check_cancel()
                if status or not output:
                    raise IFCWorkerError('IFC worker failed or returned no response',_worker_exit_reason(status))
                succeeded=True
                return output
            finally:
                if graceful_group:
                    if not succeeded and os.waitid(os.P_PID,child.pid,os.WEXITED|os.WNOWAIT|os.WNOHANG) is None:
                        # Allow the coordinator to cancel/reap its nested child.
                        # Do not call Popen.poll/send_signal (may reap leader).
                        try:os.kill(child.pid,signal.SIGTERM)
                        except ProcessLookupError:pass
                        cleanup_deadline=time.monotonic()+2
                        while time.monotonic()<cleanup_deadline:
                            if os.waitid(os.P_PID,child.pid,os.WEXITED|os.WNOWAIT|os.WNOHANG) is not None:break
                            time.sleep(.05)
                    try:os.killpg(child.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    child.wait()
                elif not succeeded:
                    if inherited is not None:
                        # Known direct child shares the dedicated outer group.
                        # Reap it without killing its supervising coordinator.
                        if child.poll() is None:child.kill()
                    else:
                        try:os.killpg(child.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                    child.wait()
    except subprocess.TimeoutExpired as exc:
        raise IFCWorkerError('IFC worker failed or exceeded wall time','wall_timeout') from exc
    except OSError as exc:
        raise IFCWorkerError('IFC worker failed or exceeded wall time','transport_failed') from exc


def run_json_worker(kind,payload):
    """All IFC parser/geometry entry points share admission and transport."""
    filename,wall,max_output=_WORKERS[kind]
    # -E ignores PYTHON* variables; -s disables user site; -B avoids pycache writes.
    command=[sys.executable,'-E','-s','-B',str(Path(__file__).with_name(filename))]
    with kernel_slot():
        raw=_capture_worker(command,payload,wall,max_output)
        try:
            result=json.loads(raw)
        except (UnicodeError,ValueError,RecursionError) as exc:
            raise IFCWorkerError('IFC worker returned invalid JSON') from exc
        if not isinstance(result,dict):
            raise IFCWorkerError('IFC worker returned invalid JSON structure')
        return result


def geometry_key(blob,config):
    return sha(blob),proposal_id(config)


def cached_views(extract,blob,config,cache=None):
    """Identical byte/config identity only; no retention outside caller's dict."""
    if cache is None:
        return extract(blob,config)['views']
    k=geometry_key(blob,config)
    if k not in cache:
        cache[k]=extract(blob,config)['views']
    return cache[k]


def prefetch_views(extract,jobs,cache):
    """Extract unique missing jobs using at most MAX_KERNELS worker calls.

    Only the calling thread writes the request-local cache, including on
    failure. A duplicate IFC/version/config is never extracted concurrently.
    No geometry is committed unless all missing jobs succeeded.
    """
    pending={}
    for blob,config in jobs:
        k=geometry_key(blob,config)
        if k not in cache:
            pending.setdefault(k,(blob,config))
    if not pending:
        return
    if len(pending)==1 or MAX_KERNELS==1 or in_local_comparison_group():
        done={k:extract(blob,config)['views'] for k,(blob,config) in pending.items()}
    else:
        with ThreadPoolExecutor(max_workers=min(MAX_KERNELS,len(pending))) as pool:
            futures={k:pool.submit(extract,blob,config) for k,(blob,config) in pending.items()}
            done={k:f.result()['views'] for k,f in futures.items()}
    cache.update(done)
