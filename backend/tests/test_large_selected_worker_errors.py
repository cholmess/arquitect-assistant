"""Observed worker failure categories only, no fabricated OOM/timeout diagnosis."""
import json
import sys

import ifcopenshell
import pytest

from app.core import ifc_runtime as rt, large_selected_ifc_views as views
from app.core import large_selected_ifc_worker as worker
from app.core import large_selected_worker_errors as errors
from app.core import large_selected_portal_transport as tr
from app import local_large_selected_portal as portal
from test_large_selected_ifc_views import small,choice
from test_large_selected_ifc_native import inputs
from test_local_large_selected_portal import frame,client,DIGEST,PORT
from app.core.cad_revision import proposal_id

PRIVATE="PRIVATE-SOURCE-ID-DO-NOT-ECHO"


@pytest.mark.parametrize("code,wall,limit,reason",[
    ("import time;time.sleep(5)",.1,1024,"wall_timeout"),
    ("import os;os._exit(7)",3,1024,"nonzero_exit"),
    ("import os,signal;os.kill(os.getpid(),signal.SIGTERM)",3,1024,"signal_exit"),
    ("import os,signal;os.kill(os.getpid(),signal.SIGKILL)",3,1024,"signal_exit"),
    ("import os,signal;os.kill(os.getpid(),signal.SIGXCPU)",3,1024,"cpu_limit_signal"),
    ("pass",3,1024,"empty_response"),
    ("import sys;sys.stdout.buffer.write(b'x'*100000)",3,512,"response_too_large"),
])
@pytest.mark.parametrize("graceful",[False,True])
def test_actual_process_status_category_and_reap(code,wall,limit,reason,graceful):
    with pytest.raises(rt.IFCWorkerError) as exc:
        rt._capture_worker([sys.executable,"-E","-s","-c",code],b"",wall,limit,graceful_group=graceful)
    assert exc.value.reason_code==reason
    assert rt._capture_worker([sys.executable,"-E","-s","-c","print('J')"],b"",3,512,graceful_group=graceful)==b"J\n"


def test_kernel_unknown_detail_never_reclassified_by_message_or_leaked(monkeypatch,small):
    raw,inv,i,floor,wall,*_=small
    d=views.work.canonical(choice(i,floor,[wall]))
    for reason in rt.WORKER_FAILURE_REASONS:
        def bad(*_args,**_kw):raise rt.IFCWorkerError(PRIVATE,reason)
        monkeypatch.setattr(views,"_capture_worker",bad)
        with pytest.raises(errors.SelectedOperationFailure) as exc:views.prepare(i["source"]["name"],raw,inv,d)
        assert exc.value.reason_code==reason and exc.value.stage=="selected_geometry" and PRIVATE not in str(exc.value)
    # Existing arbitrary text with no observed category remains unknown.
    def old(*_args,**_kw):raise rt.IFCWorkerError("timeout "+PRIVATE)
    monkeypatch.setattr(views,"_capture_worker",old)
    with pytest.raises(errors.SelectedOperationFailure) as exc:views.prepare(i["source"]["name"],raw,inv,d)
    assert exc.value.reason_code=="unknown" and PRIVATE not in str(exc.value)


@pytest.mark.parametrize("frame_bytes,reason",[
    (b'E{"reason_code":"triangle_limit"}',"triangle_limit"),
    (b'E{"reason_code":"memory_error"}',"memory_error"),
    (b'E{"reason_code":"worker_rejected"}',"worker_rejected"),
    (b'E{"reason_code":"unknown"}',"unknown"),
    (b'E{"reason_code":"wall_timeout"}',"invalid_response"), # process-observed only
    (b'E{"reason_code":"memory_error","error":"PRIVATE-SOURCE-ID-DO-NOT-ECHO"}',"invalid_response"),
    (b'E{"reason_code":"memory_error","reason_code":"worker_rejected"}',"invalid_response"),
    (b'E{"error":"PRIVATE-SOURCE-ID-DO-NOT-ECHO"}',"invalid_response"),
    (b'J[]',"invalid_response"),(b'J{"a":1}',"invalid_response"),(b'Jnot json',"invalid_response"),
    (b'Q{}',"invalid_response"),(b'',"invalid_response"),(b'E',"invalid_response"),
])
def test_error_protocol_exact_and_nonleaking(monkeypatch,small,frame_bytes,reason):
    raw,inv,i,floor,wall,*_=small;d=views.work.canonical(choice(i,floor,[wall]))
    monkeypatch.setattr(views,"_capture_worker",lambda *_a,**_kw:frame_bytes)
    with pytest.raises(errors.SelectedOperationFailure) as exc:views.prepare(i["source"]["name"],raw,inv,d)
    assert exc.value.reason_code==reason and PRIVATE not in str(exc.value)


def test_actual_selected_geometry_caps_and_memory_error_abstain(monkeypatch,small):
    raw,inv,i,floor,wall,*_=small
    model=ifcopenshell.file.from_string(raw.decode())
    c,_,wanted=views.selection(i,views.work.canonical(choice(i,floor,[wall],mode="projection")))
    with monkeypatch.context() as m:
        m.setattr(views,"MAX_TRIANGLES",0)
        with pytest.raises(errors.SelectedWorkerRejection) as exc:worker.extract(model,c["view"],wanted)
        assert exc.value.reason_code=="triangle_limit"
    with monkeypatch.context() as m:
        m.setattr(views,"MAX_SEGMENTS",0)
        with pytest.raises(errors.SelectedWorkerRejection) as exc:worker.extract(model,c["view"],wanted)
        assert exc.value.reason_code=="segment_limit"
    with monkeypatch.context() as m:
        def no_memory(*_a,**_kw):raise MemoryError(PRIVATE)
        m.setattr(worker,"band_outline",no_memory)
        with pytest.raises(MemoryError):worker.extract(model,c["view"],wanted)


def test_actual_success_roundtrip_unchanged_by_taxonomy(monkeypatch,small):
    raw,inv,i,floor,wall,*_=small;d=views.work.canonical(choice(i,floor,[wall]))
    capture=views._capture_worker;record={}
    def observe(*a,**k):
        result=capture(*a,**k);record["success"]=bytes(result);return result
    monkeypatch.setattr(views,"_capture_worker",observe)
    original=views.plan(i["source"]["name"],raw,inv,d)
    assert record["success"][:1]==b"J" and "reason_code" not in json.loads(record["success"][1:])
    monkeypatch.setattr(views,"_capture_worker",lambda *_a,**_k:record["success"])
    assert views.plan(i["source"]["name"],raw,inv,d)==original


@pytest.mark.asyncio
async def test_actual_resealed_inventory_is_refused_by_source_worker_and_portal_typed_error():
    args,_,_=inputs(False);parts=dict(zip(tr.BASE,args[1:]))
    i=json.loads(parts["inventory"])
    d=json.loads(parts["declaration"]);c=json.loads(parts["recipe"])
    selected=d["view"]["selected_occurrences"][0]["step_id"]
    row=next(x for x in i["nonopening_elements"] if x["step_id"]==selected)
    row["representation_declared"]=not row["representation_declared"]
    i["inventory_sha256"]=proposal_id({k:v for k,v in i.items() if k!="inventory_sha256"})
    parts["inventory"]=views.work.canonical(i)
    d["inventory_sha256"]=i["inventory_sha256"];parts["declaration"]=views.work.canonical(d)
    c["inventory_raw"]=views.work.ident(parts["inventory"]);c["declaration_raw"]=views.work.ident(parts["declaration"])
    parts["recipe"]=views.work.canonical(c)
    body,h=frame("plan",parts)
    async with client(portal.create_app(DIGEST,port=PORT)) as conn:
        r=await conn.post("/plan",content=body,headers=h)
        assert r.status_code==422 and r.json()==errors.SelectedOperationFailure("source_inventory_changed").public()
        assert r.headers["cache-control"]=="no-store"


@pytest.mark.asyncio
async def test_outer_worker_errors_and_forged_frames_safe(monkeypatch):
    args,_,_=inputs(False);parts=dict(zip(tr.BASE,args[1:]));body,h=frame("plan",parts)
    async with client(portal.create_app(DIGEST,port=PORT)) as conn:
        def outer(*_a,**_k):raise rt.IFCWorkerError(PRIVATE,"wall_timeout")
        monkeypatch.setattr(tr,"_capture_worker",outer)
        r=await conn.post("/plan",content=body,headers=h)
        assert r.status_code==422 and r.json()==errors.SelectedOperationFailure("wall_timeout","portal_coordinator").public()
        for payload,reason,stage in [
            (b'E{"reason_code":"segment_limit","stage":"selected_geometry"}',"segment_limit","selected_geometry"),
            (b'E{"reason_code":"memory_error","stage":"selected_geometry","detail":"PRIVATE-SOURCE-ID-DO-NOT-ECHO"}',"invalid_response","portal_coordinator"),
            (b'E{"reason_code":"PRIVATE-SOURCE-ID-DO-NOT-ECHO","stage":"selected_geometry"}',"invalid_response","portal_coordinator"),
            (b'E{"reason_code":"memory_error","stage":"portal_coordinator"}',"invalid_response","portal_coordinator"),
            (b'J{}',"invalid_response","portal_coordinator"),
        ]:
            monkeypatch.setattr(tr,"_capture_worker",lambda *_a,**_kw:payload)
            r=await conn.post("/plan",content=body,headers=h)
            assert r.status_code==422 and r.json()==errors.SelectedOperationFailure(reason,stage).public()
            assert PRIVATE not in r.text
        monkeypatch.setattr(tr,"_capture_worker",lambda *_a,**_kw:b"E")
        r=await conn.post("/plan",content=body,headers=h)
        assert r.status_code==422 and set(r.json())=={"detail"}


def test_transport_launch_failure_and_cancellation_are_observed_not_guessed():
    import threading
    with pytest.raises(rt.IFCWorkerError) as exc:
        rt._capture_worker(["/nonexistent-selected-worker-command"],b"",1,512)
    assert exc.value.reason_code=="transport_failed"
    cancelled=threading.Event();cancelled.set()
    with pytest.raises(rt.IFCWorkerError) as exc:
        rt._capture_worker([sys.executable,"-c","print('never')"],b"",1,512,cancel_event=cancelled)
    assert exc.value.reason_code=="cancelled"
