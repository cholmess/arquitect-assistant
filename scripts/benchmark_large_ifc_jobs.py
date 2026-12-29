"""Synthetic large-byte upload comparison, no network or source files.

Run each mode in a fresh process; the same two fixed IFC4 fixtures are padded
to 80/84 MiB to exercise input memory, not real native geometry complexity.
"""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import resource
import secrets
import sys
import threading
import time

import httpx
import ifcopenshell
import ifcopenshell.guid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.core import ifc_runtime
from large_ifc_main import create_app

MIB=1024**2
BASE="/api/v1/large-ifc"
PAD=b" "*MIB


def make(width):
    model=ifcopenshell.file(schema="IFC4")
    model.header.file_name.time_stamp="2026-01-01T00:00:00"
    model.create_entity("IfcDoor",GlobalId=ifcopenshell.guid.compress("1"*32),Name="D1",OverallWidth=width)
    return model.to_string().encode()


def parts(data,length):
    yield data
    remaining=length-len(data)
    while remaining:
        n=min(MIB,remaining)
        yield PAD[:n]
        remaining-=n


def digest(data,length):
    h=hashlib.sha256()
    for p in parts(data,length):
        h.update(p)
    return h.hexdigest()


def rss(pid):
    try:
        return int(next(x.split()[1] for x in Path(f"/proc/{pid}/status").read_text().splitlines() if x.startswith("VmRSS:")))
    except (OSError,ValueError,StopIteration):
        return 0


async def main(mode):
    samples=[(make(900.),80*MIB),(make(1000.),84*MIB)]
    [a,b]=[n for _,n in samples]
    [ha,hb]=[digest(data,n) for data,n in samples]
    token=secrets.token_urlsafe(32)
    auth={"Authorization":"Bearer "+token}
    headers={**auth,"Content-Type":"application/octet-stream","Content-Length":str(a+b),
             "X-Baseline-Name":"A.ifc","X-Current-Name":"B.ifc","X-Baseline-Length":str(a),"X-Current-Length":str(b),
             "X-Baseline-SHA256":ha,"X-Current-SHA256":hb,"X-Confirm-Common-Coordinates":"false"}
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),enable_jobs=mode=="async")
    tracked={};lock=threading.Lock();stopped=threading.Event()
    peaks={"api_rss_kib":0,"child_rss_kib":0,"combined_rss_kib":0,"simultaneous_children":0}
    real_popen=ifc_runtime.subprocess.Popen
    def track(*a,**kw):
        p=real_popen(*a,**kw)
        with lock:tracked[p.pid]=p
        return p
    def monitor():
        while not stopped.is_set():
            with lock:kids=[p for p,proc in tracked.items() if proc.returncode is None]
            api=rss(os.getpid());child=sum(rss(p) for p in kids)
            for k,v in [("api_rss_kib",api),("child_rss_kib",child),("combined_rss_kib",api+child),("simultaneous_children",len(kids))]:
                peaks[k]=max(peaks[k],v)
            stopped.wait(.02)
    async def body():
        for data,n in samples:
            for piece in parts(data,n):
                yield piece
    ifc_runtime.subprocess.Popen=track
    thread=threading.Thread(target=monitor,daemon=True);thread.start()
    start=time.monotonic()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",1234)),base_url="http://localhost") as c:
            r=await c.post(BASE+("/jobs/delta-preview" if mode=="async" else "/delta-preview"),headers=headers,content=body())
            acknowledged=time.monotonic()-start
            if mode=="async":
                if r.status_code!=202:raise RuntimeError(f"submit failed: {r.status_code}")
                loc=r.headers["location"];deadline=time.monotonic()+125
                while time.monotonic()<deadline:
                    status=await c.get(loc,headers=auth)
                    state=status.json()["status"]
                    if state=="succeeded":break
                    if state in ("failed","timed_out","cancelled"):raise RuntimeError(f"job ended: {state}")
                    await asyncio.sleep(.05)
                else:raise RuntimeError("job timeout")
                r=await c.get(loc+"/result",headers=auth)
                if r.status_code!=200:raise RuntimeError(f"result failed: {r.status_code}")
                await c.delete(loc,headers=auth)
            if r.status_code!=200:raise RuntimeError(f"comparison failed: {r.status_code}")
            data=r.json()
            assert (data["baseline"]["source_sha256"],data["current"]["source_sha256"])==(ha,hb)
            print(json.dumps({"mode":mode,"api_ack_seconds":round(acknowledged,3),"total_seconds":round(time.monotonic()-start,3),
                 "source_bytes":[a,b],"receipt":data["confirmation_sha256"],"response_sha256":hashlib.sha256(r.content).hexdigest(),
                 "response_bytes":len(r.content),"peaks":peaks,"child_ru_maxrss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                 "children":len(tracked),"unreaped":sum(p.returncode is None for p in tracked.values())},indent=2))
    finally:
        stopped.set();thread.join();ifc_runtime.subprocess.Popen=real_popen


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--mode",choices=["sync","async"],required=True)
    asyncio.run(main(p.parse_args().mode))
