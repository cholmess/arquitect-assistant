"""Fixed local coordinator for selected native operations; no external services."""
import ctypes
import os
from pathlib import Path
import resource
import signal
import struct
import sys
import threading


def guard():
    if sys.platform!="linux" or len(sys.argv)!=3 or not sys.argv[1].isdigit():raise ValueError()
    parent=int(sys.argv[1])
    if parent<=1 or os.getppid()!=parent or os.getpgrp()!=os.getpid() or os.getsid(0)!=os.getpid():raise ValueError()
    if ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=parent:raise ValueError()
    # Dedicated coordinator bounded separately; nested workers may use their
    # existing 3 GiB hard ceiling, never more. Parent wall guard covers tree.
    resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(90,90))


def template_read(mode,parts):
    from app.core import cad_execution as cad,drawing_production_work_order as work
    from app.core.ifc_runtime import _capture_worker
    from app.core.large_selected_portal_transport import MAX_TEMPLATE_REPORT
    # Fixed narrow read-only actions; do not broaden comparison CAD dispatch.
    if mode=="template-inventory":
        action="office_titleblock_catalog";options={}
    elif mode=="template-preview":
        action="office_titleblock_preview";options={"request":work.decode(parts["request"],512*1024)}
    else:raise ValueError()
    blob=parts["template"]
    header=work.canonical({"action":action,"options":options,"sizes":[len(blob)]})
    if not 0<len(header)<=cad.MAX_HEADER or not cad._WORKER_SLOTS.acquire(blocking=False):raise ValueError()
    try:
        command=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("cad_worker.py"))]
        result=_capture_worker(command,struct.pack(">I",len(header))+header+blob,120,MAX_TEMPLATE_REPORT+1,
                               env=cad.worker_environment())
    finally:cad._WORKER_SLOTS.release()
    if not result or result[:1]!=b"J":raise ValueError()
    return work.canonical(work.decode(bytes(result[1:]),MAX_TEMPLATE_REPORT))


def main():
    guard()
    cancelled=threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:cancelled.set())
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from app.core import large_selected_portal_transport as tr,large_selected_ifc_native as op
    from app.core import large_selected_ifc_views as views
    from app.core.ifc_runtime import local_comparison_group
    from app.core.large_selected_worker_errors import SelectedOperationFailure
    mode=sys.argv[2]
    payload=sys.stdin.buffer.read(tr.route_total(mode)+5)
    m,parts=tr.unpack(mode,payload);del payload
    tr.precheck(mode,m,parts)
    try:
        with local_comparison_group(cancelled):
            if mode=="inventory":
                result=views.inventory(m["parts"]["source"]["name"],parts["source"])
            elif mode=="selection-transfer":
                from app.core import large_selected_ifc_selection_transfer as transfer
                result=transfer.transfer(*(parts[k] for k in tr.PARTS[mode]))
            elif mode.startswith("template-"):
                result=template_read(mode,parts)
            else:
                args=(m["parts"]["source"]["name"],*(parts[k] for k in tr.BASE))
                if mode=="plan":result=op.plan(*args)
                elif mode=="execute":
                    archive,receipt=op.execute_with_receipt(*args,parts["plan"],m["confirmation_sha256"])
                    result=b"".join([struct.pack(">I",len(receipt)),receipt,archive])
                elif mode=="verify":result=op.verify(*args,parts["plan"],m["confirmation_sha256"],parts["archive"])
                else:raise ValueError()
    except SelectedOperationFailure as exc:
        if cancelled.is_set() or exc.stage!="selected_geometry":raise ValueError()
        sys.stdout.buffer.write(b"E"+tr.work.canonical({"reason_code":exc.reason_code,"stage":exc.stage}))
        return
    if cancelled.is_set() or not 0<len(result)<=tr.OUTPUTS[mode]:raise ValueError()
    # The transfer pure model is already the exact response producer.
    if mode!="selection-transfer":tr.check_response(mode,result,m,parts)
    sys.stdout.buffer.write(b"J"+result)


if __name__=="__main__":
    try:main()
    except Exception:sys.stdout.buffer.write(b"E")
