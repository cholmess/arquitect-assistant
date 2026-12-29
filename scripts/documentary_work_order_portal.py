"""Explicit local-only opt-in portal; never mount in ordinary service/proxy."""
import argparse,hashlib,os,resource,secrets,socket,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--enable-local-portal',action='store_true');p.add_argument('--port',type=int,default=8765);a=p.parse_args()
    if not a.enable_local_portal:p.error('El portal está deshabilitado; usa --enable-local-portal explícitamente.')
    if not sys.platform.startswith('linux') or not 1024<=a.port<=65535:p.error('Linux local y puerto 1024–65535 requeridos.')
    # Persistent coordinator only handles bounded requests, not cumulative
    # CPU quota across the session. Each existing worker retains CPU/wall caps.
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    import uvicorn
    from app.local_work_order_portal import create_app
    token=secrets.token_urlsafe(32);digest=hashlib.sha256(token.encode()).hexdigest()
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1',a.port));listener.listen(8)
        config=uvicorn.Config(create_app(digest,port=a.port),host='127.0.0.1',port=a.port,proxy_headers=False,access_log=False,workers=1,limit_concurrency=8,timeout_keep_alive=5)
        print(f'Abre en este mismo equipo: http://127.0.0.1:{a.port}/#{token}',flush=True)
        print('Enlace de acceso sólo de esta sesión; no compartir ni usar proxy. Cierra Ctrl+C al terminar.',flush=True)
        uvicorn.Server(config).run(sockets=[listener])
if __name__=='__main__':main()
