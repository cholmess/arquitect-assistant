"""Local explicit documentary work order; existing workers only, no server."""
import argparse,json,os,resource,stat,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.core import documentary_work_order as op

def _signature(s):return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def read_regular(name,cap,dir_fd=None):
    flags=os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW
    with os.fdopen(os.open(name,flags,dir_fd=dir_fd),"rb") as f:
        before=os.fstat(f.fileno())
        op.require(stat.S_ISREG(before.st_mode) and 0<before.st_size<=cap,"Archivo regular acotado requerido (sin enlaces simbólicos).")
        raw=f.read(cap+1)
        op.require(len(raw)==before.st_size and _signature(before)==_signature(os.fstat(f.fileno()))==_signature(os.stat(name,dir_fd=dir_fd,follow_symlinks=False)),"Archivo cambió durante lectura.")
        return raw,(before.st_dev,before.st_ino)

def open_source_directory(folder):
    # Walk lexical absolute components through anchored directory descriptors,
    # refusing symlinks in every source-directory path component.
    path=Path(os.path.abspath(folder))
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC|os.O_NOFOLLOW
    fd=os.open("/",flags)
    try:
        for part in path.parts[1:]:
            child=os.open(part,flags,dir_fd=fd);os.close(fd);fd=child
        return fd
    except BaseException:os.close(fd);raise

def read_sources(order_raw,folder):
    _,entries=op.order_inputs(order_raw)
    folder_fd=open_source_directory(folder);files={};identities=set()
    try:
        for e in entries:
            b,inode=read_regular(e["name"],e["bytes"],dir_fd=folder_fd)
            op.require(inode not in identities and op.ident(b)=={"bytes":e["bytes"],"sha256":e["sha256"]},"Fuente duplicada o cambiada; se requiere nueva orden explícita.")
            identities.add(inode);files[e["name"]]=b
        op.require(os.fstat(folder_fd).st_ino==os.stat(folder,follow_symlinks=False).st_ino and os.fstat(folder_fd).st_dev==os.stat(folder,follow_symlinks=False).st_dev,"Directorio de fuentes cambió durante lectura.")
    finally:os.close(folder_fd)
    return files

def publish(path,data):
    # Explicit trusted local destination; exact private staging/link without
    # overwriting or exposing a partial final artifact.
    fd,tmp=tempfile.mkstemp(prefix=".work-order-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.link(tmp,path,follow_symlinks=False)
    finally:os.unlink(tmp)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="mode",required=True)
    for mode in ("plan","execute"):
        q=sub.add_parser(mode);q.add_argument("order",type=Path);q.add_argument("source_dir",type=Path);q.add_argument("--output",required=True,type=Path)
        if mode=="execute":q.add_argument("--plan",required=True,type=Path);q.add_argument("--confirm",required=True)
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Operador local Linux acotado requerido.")
    # Coordinator limits; every native action also uses existing isolated
    # worker limits of 3 GiB/90 CPU-s/120 wall-s. Run serially, not as a service.
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    try:
        op.require(not os.path.lexists(a.output),"Salida ya existe.")
        raw,_=read_regular(a.order,op.MAX_ORDER);files=read_sources(raw,a.source_dir)
        if a.mode=="plan":
            plan=op.plan(raw,files);publish(a.output,plan);r=op.decode(plan,op.MAX_PLAN)
            print(r["status"])
            for name,step in r["steps"].items():print(name+": "+step["state"])
            if r["status"]=="ready_for_exact_derivative_confirmation":print("Revisa el plan exacto; confirmación de operador: "+r["confirmation_sha256"])
            else:print("No se permite ensamblar; requiere decisiones o fuentes corregidas.")
        else:
            plan,_=read_regular(a.plan,op.MAX_PLAN)
            artifact,report=op.execute(raw,files,plan,a.confirm);publish(a.output,artifact)
            # Compact receipt on stdout, not a second file that could be
            # partially published. Exact review ZIP is the only artifact.
            print(op.canonical(report).decode("utf-8"))
        return 0
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:p.exit(1,"Orden rechazada: "+str(e)[:240]+"\n")
if __name__=="__main__":sys.exit(main())
