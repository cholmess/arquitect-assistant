"""Dedicated local comparison coordinator; no sockets, files, drawing output."""
import ctypes
import os
from pathlib import Path
import resource
import signal
import sys
import threading


def guard():
    if sys.platform!="linux" or len(sys.argv)!=2 or not sys.argv[1].isdigit():raise ValueError()
    parent=int(sys.argv[1])
    if parent<=1 or os.getppid()!=parent or os.getpgrp()!=os.getpid() or os.getsid(0)!=os.getpid():raise ValueError()
    if ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=parent:raise ValueError()
    # Coordinator soft ceiling lower than CLI; known nested workers can
    # raise their own soft ceiling to existing hard limit (never above it).
    resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(90,90))


def main():
    guard()
    cancelled=threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:cancelled.set())
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from app.core import mixed_revision_transport as transport
    from app.core.ifc_runtime import local_comparison_group
    from app.core import mixed_plan_revision as op
    raw=sys.stdin.buffer.read(transport.MAX_TOTAL+5)
    bundles,pairing=transport.unpack(raw);del raw
    with local_comparison_group(cancelled):
        out=op.compare(*bundles,pairing)
    if cancelled.is_set() or not 0<len(out)<=op.MAX_REPORT:raise ValueError()
    sys.stdout.buffer.write(b"J"+out)


if __name__=="__main__":
    try:main()
    except Exception:sys.stdout.buffer.write(b"E")
