"""In-memory operator jobs for the dedicated large-IFC process only.

One active job (in conjunction with synchronous admission), one terminal
receipt, no queue/durable recovery. All state transitions occur on one ASGI loop.
"""
import asyncio
from dataclasses import dataclass, field
import secrets
import threading
import time

from app.core import large_ifc as core
from app.core.ifc_product_delta import compare_registers

JOB_WALL = 120
RESULT_TTL = 600
CAPACITY_POLL = 1.0
TERMINAL = frozenset({"succeeded", "failed", "cancelled", "timed_out"})


@dataclass
class Job:
    id: str
    sources: list = field(repr=False)
    source_metadata: tuple = field(repr=False)
    coordinates: bool
    state: str = "accepted"
    stage: str = "accepted"
    cancel_reason: str | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    result: bytes | None = field(default=None,repr=False)
    detail: str | None = None
    expires_at: float | None = None
    task: asyncio.Task | None = None
    timeout: asyncio.TimerHandle | None = None
    expiry: asyncio.TimerHandle | None = None
    capacity_timer: asyncio.TimerHandle | None = None
    permit_released: bool = False

    def public(self):
        return {"job_id": self.id, "status": self.state, "stage": self.stage,
                "sources": list(self.source_metadata), "detail": self.detail,
                "result_available": self.state == "succeeded" and self.result is not None,
                "expires_in_seconds": max(0, int(self.expires_at-time.monotonic())) if self.expires_at is not None else None}


class CancelledJob(Exception):
    pass


class Jobs:
    def __init__(self, gate, run_thread, serialize, capacity=None):
        self.gate=gate
        self.run_thread=run_thread
        self.serialize=serialize
        self.capacity=capacity
        self.job=None
        self.closed=False

    def get(self, job_id=None):
        job=self.job
        if job is not None and job.expires_at is not None and time.monotonic()>=job.expires_at:
            self.forget(job)
            job=None
        return job if job is not None and (job_id is None or secrets.compare_digest(job.id,job_id)) else None

    def forget(self, job):
        if self.job is job and job.state in TERMINAL:
            if job.expiry is not None:
                job.expiry.cancel()
                job.expiry=None
            job.result=None
            self.job=None

    def cancel(self, job, reason="cancelled"):
        if job.state not in TERMINAL and job.cancel_reason is None:
            job.cancel_reason=reason
            job.cancel_event.set()
            job.state="cancelling"
            return True
        return False

    def capacity_ok(self):
        if self.capacity is None:return True
        try:return self.capacity()
        except Exception:return False

    def watch_capacity(self,job):
        if self.job is not job or job.state in TERMINAL or job.cancel_reason is not None:return
        if not self.capacity_ok():
            self.cancel(job,"failed")
            return
        job.capacity_timer=asyncio.get_running_loop().call_later(CAPACITY_POLL,self.watch_capacity,job)

    def check(self,job):
        if not self.capacity_ok():
            self.cancel(job,"failed")
        if job.cancel_event.is_set():
            raise CancelledJob()

    @staticmethod
    def compare(job,a,b):
        def check():
            if job.cancel_event.is_set():
                raise CancelledJob()
        return compare_registers(a,b,job.coordinates,cancel_check=check)

    def start(self, sources, metadata, coordinates):
        # Caller owns the only execution permit and complete immutable bytes.
        # Do not replace a prior terminal result until the new task is scheduled.
        if self.closed:raise RuntimeError("Dedicated job service shutting down")
        prior=self.get()
        if prior is not None and prior.state not in TERMINAL:
            raise RuntimeError("Active job already exists")
        job=Job(secrets.token_urlsafe(24),sources,tuple(metadata),coordinates)
        loop=asyncio.get_running_loop()
        job.timeout=loop.call_later(JOB_WALL,self.cancel,job,"timed_out")
        try:
            if self.capacity is not None:
                job.capacity_timer=loop.call_later(CAPACITY_POLL,self.watch_capacity,job)
            coro=self.execute(job)
            try:job.task=loop.create_task(coro)
            except BaseException:
                coro.close();raise
        except BaseException:
            job.timeout.cancel()
            if job.capacity_timer is not None:job.capacity_timer.cancel()
            raise
        if prior is not None:self.forget(prior)
        self.job=job
        job.task.add_done_callback(lambda task:self.task_done(job,task))
        return job

    def task_done(self,job,task):
        # An external cancellation can terminate a task before execute() takes
        # its first step, so its finally would never run. Only release after
        # the task is actually done; execute() shields any native/thread work.
        if not task.cancelled():
            task.exception()
        if job.permit_released:return
        self.cancel(job)
        job.state=job.cancel_reason or "failed"
        job.result=None
        self.finish(job)

    def finish(self,job):
        if job.permit_released:return
        job.sources.clear()
        job.stage="finished"
        for attr in ("timeout","capacity_timer"):
            timer=getattr(job,attr)
            if timer is not None:
                timer.cancel()
                setattr(job,attr,None)
        job.task=None
        job.expires_at=time.monotonic()+RESULT_TTL
        try:job.expiry=asyncio.get_running_loop().call_later(RESULT_TTL,self.forget,job)
        finally:
            job.permit_released=True
            self.gate.release(1)

    async def execute(self, job):
        source=None
        reports=[]
        result=None
        try:
            self.check(job)
            job.state="running"
            while job.sources:
                self.check(job)
                job.stage="extract_baseline" if len(job.sources)==2 else ("extract_current" if reports else "extract_register")
                name,source=job.sources.pop(0)
                report=await self.run_thread(core.inspect_source,name,source,job.cancel_event)
                # Drop the last raw source before evaluating the next.
                source=None
                self.check(job)
                reports.append(report)
                report=None
            job.stage="compare" if len(reports)==2 else "serialize"
            if len(reports)==2:
                result=await self.run_thread(self.compare,job,reports[0],reports[1])
            else:
                result=reports[0]
            reports.clear()
            self.check(job)
            job.stage="serialize"
            body=await self.run_thread(self.serialize,result)
            result=None
            self.check(job)
            job.result=body
            job.state="succeeded"
        except asyncio.CancelledError:
            self.cancel(job)
            job.state=job.cancel_reason or "cancelled"
            job.result=None
        except Exception:
            job.state=job.cancel_reason or "failed"
            job.result=None
            if job.state=="failed":
                job.detail="No se pudo verificar IFC grande dentro de límites."
        finally:
            # The blocking thread wrapper waits for worker exit even on ASGI
            # cancellation. Never return the permit before child reap.
            source=None
            job.sources.clear()
            reports.clear()
            result=None
            self.finish(job)

    async def close(self):
        self.closed=True
        job=self.get()
        if job is not None:
            self.cancel(job)
            task=job.task
            if task is not None:
                # Even if the lifespan waiter itself is cancelled, hold the
                # permit until the real task and native subprocess are gone.
                cancelled=False
                while not task.done():
                    try:await asyncio.shield(task)
                    except asyncio.CancelledError:
                        if asyncio.current_task().cancelling():cancelled=True
                        if task.cancelled():break
                    except Exception:break
                self.task_done(job,task)
                self.forget(job)
                if cancelled:raise asyncio.CancelledError()
            else:self.forget(job)
