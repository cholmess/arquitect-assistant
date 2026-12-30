"""Local explicit typed native two-plan revision register (no drawings or reissue)."""
import argparse,os,resource,stat,sys
from pathlib import Path
from drawing_production_work_order import captured,destination,open_directory,publish,signature

ROOT=Path(__file__).resolve().parents[1]
FLAGS=os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW


def capture(paths,caps,total_cap,require):
    """All named files and aggregate preflight before reading any bytes."""
    dirs={};seen={};out={}
    try:
        for key,path in paths.items():
            if path.parent not in dirs:dirs[path.parent]=open_directory(path.parent,require)
            d=dirs[path.parent];st=os.stat(path.name,dir_fd=d,follow_symlinks=False)
            require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=caps[key],"Unique regular bounded original required.")
            seen[key]=signature(st)
        require(sum(x[2] for x in seen.values())<=total_cap,"Combined input exceeds 64 MiB.")
        for key,path in paths.items():
            d=dirs[path.parent];sig=seen[key];fd=os.open(path.name,FLAGS,dir_fd=d)
            try:
                st=os.fstat(fd)
                require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and signature(st)==sig,"Original changed before read.")
            except BaseException:
                os.close(fd);raise
            data,inode=captured(fd,lambda:os.stat(path.name,dir_fd=d,follow_symlinks=False),sig[2],require)
            require(inode==sig[:2],"Original changed during read.")
            out[key]=data
        for key,path in paths.items():
            require(signature(os.stat(path.name,dir_fd=dirs[path.parent],follow_symlinks=False))==seen[key],"Original changed during read.")
        for path,d in dirs.items():
            cur=open_directory(path,require)
            try:
                a,b=os.fstat(cur),os.fstat(d)
                require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),"Original directory changed during read.")
            finally:os.close(cur)
        return out
    finally:
        for d in dirs.values():os.close(d)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    keys=("source","inventory","declaration","template","recipe","plan")
    for side in ("prior","current"):
        for k in keys:p.add_argument(f"--{side}-{k}",type=Path,required=True)
    p.add_argument("--pairing",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local bounded Linux operator required.")
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import mixed_plan_revision as op
    out=None
    try:
        out=destination(a.output,op.require)
        paths={f"{side}_{k}":getattr(a,f"{side}_{k}") for side in ("prior","current") for k in keys}
        paths["pairing"]=a.pairing
        caps={f"{side}_{k}":op.CAPS[k] for side in ("prior","current") for k in keys};caps["pairing"]=op.MAX_PAIRING
        data=capture(paths,caps,op.MAX_TOTAL,op.require)
        bundles=[{**{k:data[f"{side}_{k}"] for k in keys},
                  "source_name":paths[f"{side}_source"].name,"template_name":paths[f"{side}_template"].name} for side in ("prior","current")]
        result=op.compare(*bundles,data["pairing"])
        publish(a.output,out,result,op.require)
        print("Registro de diferencias de planes exactos; no se generan ni reemiten láminas.")
        return 0
    except (ValueError,KeyError,TypeError,AttributeError,UnicodeError,OSError,RecursionError,OverflowError):
        p.exit(1,"Comparación rechazada: revisar originales, pares explícitos, planes y límites locales.\n")
    finally:
        if out is not None:os.close(out)
if __name__=="__main__":sys.exit(main())
