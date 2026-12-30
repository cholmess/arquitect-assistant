"""Opt-in separate Linux local portal for partial selected native drafts only."""
import argparse
import hashlib
import os
from pathlib import Path
import resource
import secrets
import socket
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))


def capacity_check():
    from app.core import large_ifc
    if not large_ifc.capacity_check():return False
    # Dedicated operator should have visible available headroom for request,
    # coordinator, selected worker, and browser. Hidden limits remain IT's
    # responsibility. No automatic capacity/deployment claim.
    try:
        available=int(next(x.split()[1] for x in Path("/proc/meminfo").read_text().splitlines()
                           if x.startswith("MemAvailable:")))*1024
        for path in large_ifc._visible_cgroup_paths()["memory"]:
            limit=large_ifc._read(path/"memory.max");current=large_ifc._read(path/"memory.current")
            if limit is not None and limit!="max":
                if current is None:return False
                available=min(available,int(limit)-int(current))
            limit=large_ifc._read(path/"memory.limit_in_bytes");current=large_ifc._read(path/"memory.usage_in_bytes")
            if limit is not None:
                if current is None:return False
                available=min(available,int(limit)-int(current))
        return available>=6*1024**3
    except (OSError,ValueError,AttributeError,IndexError,StopIteration):return False


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--enable-large-selected-local-portal",action="store_true")
    p.add_argument("--confirm-dedicated-trusted-linux",action="store_true")
    p.add_argument("--port",type=int,default=8766);a=p.parse_args()
    if not a.enable_large_selected_local_portal or not a.confirm_dedicated_trusted_linux:
        p.error("Portal deshabilitado; se requiere habilitación explícita y confirmación Linux dedicado de confianza.")
    if sys.platform!="linux" or not 1024<=a.port<=65535:
        p.error("Linux local y puerto 1024–65535 requeridos.")
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    if not capacity_check():p.error("Capacidad no calificada: 8 GiB totales, 6 GiB disponibles y 2 CPU visibles requeridos; revisa con TI.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    import uvicorn
    from app.local_large_selected_portal import create_app
    token=secrets.token_urlsafe(32);digest=hashlib.sha256(token.encode()).hexdigest()
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1",a.port));listener.listen(4)
        config=uvicorn.Config(create_app(digest,port=a.port),host="127.0.0.1",port=a.port,proxy_headers=False,
                              access_log=False,workers=1,limit_concurrency=4,timeout_keep_alive=5)
        print(f"Abre sólo en este equipo: http://127.0.0.1:{a.port}/#{token}",flush=True)
        print("Sesión local de borrador parcial; no compartir ni usar proxy. Cierra Ctrl+C al terminar.",flush=True)
        uvicorn.Server(config).run(sockets=[listener])


if __name__=="__main__":main()
