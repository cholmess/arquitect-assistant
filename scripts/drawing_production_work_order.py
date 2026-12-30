"""Local direct native IFC first-issue work order: plan, execute, verify."""
import argparse,json,os,resource,stat,sys,secrets
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def captured(fd,stat_path,cap,require):
    with os.fdopen(fd,"rb") as f:
        info=os.fstat(f.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and 0<info.st_size<=cap,"Se requiere archivo regular acotado.")
        def signature(s):return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        data=f.read(cap+1)
        require(len(data)==info.st_size and signature(info)==signature(os.fstat(f.fileno()))==signature(stat_path()),
                "Archivo cambió durante lectura.")
        return data,(info.st_dev,info.st_ino)


def signature(st):return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns


def open_directory(path,require):
    require(".." not in Path(path).parts,"Ruta local sin segmentos ascendentes requerida.")
    absolute=Path(os.path.abspath(path))
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC|os.O_NOFOLLOW
    fd=os.open("/",flags)
    try:
        for part in absolute.parts[1:]:
            child=os.open(part,flags,dir_fd=fd);os.close(fd);fd=child
        return fd
    except BaseException:os.close(fd);raise


def destination(path,require):
    require(path.name not in ("",".",".."),"Nombre de salida explícito requerido.")
    fd=open_directory(path.parent,require)
    try:
        try:os.stat(path.name,dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:return fd
        raise ValueError("Salida ya existe.")
    except BaseException:os.close(fd);raise


def publish(path,dir_fd,data,require):
    tmp=".drawing-order-"+secrets.token_hex(16)
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC|os.O_NOFOLLOW,0o600,dir_fd=dir_fd)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),0o600);f.write(data);f.flush();os.fsync(f.fileno())
        current=open_directory(path.parent,require)
        try:
            a,b=os.fstat(dir_fd),os.fstat(current)
            require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),"Directorio de salida cambió durante operación.")
        finally:os.close(current)
        os.link(tmp,path.name,src_dir_fd=dir_fd,dst_dir_fd=dir_fd,follow_symlinks=False)
    finally:os.unlink(tmp,dir_fd=dir_fd)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    for name in ("plan","execute","verify"):
        p=sub.add_parser(name);p.add_argument("order",type=Path);p.add_argument("source_dir",type=Path);p.add_argument("--output",required=True,type=Path)
        if name!="plan":p.add_argument("--plan",required=True,type=Path);p.add_argument("--confirm",required=True)
        if name=="verify":p.add_argument("--artifact",required=True,type=Path)
    a=parser.parse_args()
    if not sys.platform.startswith("linux"):parser.error("Local bounded Linux operator required.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import drawing_production_work_order as op
    flags=os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW
    def read(path,cap):
        directory=open_directory(path.parent,op.require)
        try:
            data,_=captured(os.open(path.name,flags,dir_fd=directory),lambda:os.stat(path.name,dir_fd=directory,follow_symlinks=False),cap,op.require)
            return data
        finally:os.close(directory)
    output_fd=None
    try:
        output_fd=destination(a.output,op.require)
        raw=read(a.order,op.MAX_ORDER);order,identities=op.order_inputs(raw)
        directory=open_directory(a.source_dir,op.require)
        files={};inodes=set();observed={}
        try:
            # Check every exact expected size and file identity before reading
            # any source bytes; sparse oversized files never reach a worker.
            for e in identities:
                st=os.stat(e["name"],dir_fd=directory,follow_symlinks=False)
                inode=(st.st_dev,st.st_ino)
                op.require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size==e["bytes"] and inode not in inodes,"Fuente regular única de tamaño exacto requerida.")
                inodes.add(inode);observed[e["name"]]=signature(st)
            for e in identities:
                name=e["name"]
                data,inode=captured(os.open(name,flags,dir_fd=directory),
                                    lambda:os.stat(name,dir_fd=directory,follow_symlinks=False),e["bytes"],op.require)
                op.require(inode==observed[name][:2] and signature(os.stat(name,dir_fd=directory,follow_symlinks=False))==observed[name],"Fuente cambió durante lectura.")
                files[name]=data
            for name,observed_signature in observed.items():
                op.require(signature(os.stat(name,dir_fd=directory,follow_symlinks=False))==observed_signature,"Fuente cambió durante lectura.")
            current=open_directory(a.source_dir,op.require)
            try:
                a_stat,b_stat=os.fstat(directory),os.fstat(current)
                op.require((a_stat.st_dev,a_stat.st_ino)==(b_stat.st_dev,b_stat.st_ino),"Directorio de fuentes cambió durante lectura.")
            finally:os.close(current)
        finally:os.close(directory)
        if a.mode=="plan":data=op.plan(raw,files)
        elif a.mode=="execute":data=op.execute(raw,files,read(a.plan,op.MAX_PLAN),a.confirm)
        else:data=op.verify(raw,files,read(a.plan,op.MAX_PLAN),a.confirm,read(a.artifact,op.native.MAX_ARCHIVE))
        publish(a.output,output_fd,data,op.require)
        if a.mode=="plan":
            p=json.loads(data)
            print(p["status"])
            if p["blockers"]:print("Bloqueos: "+json.dumps(p["blockers"],ensure_ascii=False))
            else:print("Confirmación exacta: "+p["confirmation_sha256"])
        else:print("Salida local para revisión documental; no emitida ni aprobada.")
        return 0
    except (ValueError,TypeError,AttributeError,KeyError,UnicodeError,OSError,RecursionError) as e:
        parser.exit(1,"Operación rechazada: "+str(e)[:240]+"\n")
    finally:
        if output_fd is not None:os.close(output_fd)

if __name__=="__main__":sys.exit(main())
