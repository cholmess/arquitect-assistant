"""Read-only local declared IFC view evidence; no native drawing is written."""
import argparse,json,os,resource,sys
from pathlib import Path
from drawing_production_work_order import captured,open_directory,destination,publish

ROOT=Path(__file__).resolve().parents[1]
FLAGS=os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW

def read(path,cap,require):
    fd=open_directory(path.parent,require)
    try:
        blob,_=captured(os.open(path.name,FLAGS,dir_fd=fd),
                        lambda:os.stat(path.name,dir_fd=fd,follow_symlinks=False),cap,require)
        current=open_directory(path.parent,require)
        try:
            a,b=os.fstat(fd),os.fstat(current)
            require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),"Source directory changed during read.")
        finally:os.close(current)
        return blob
    finally:os.close(fd)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="mode",required=True)
    for mode in ("inventory","prove"):
        q=sub.add_parser(mode);q.add_argument("source",type=Path);q.add_argument("--output",type=Path,required=True)
        if mode=="prove":q.add_argument("--inventory",type=Path,required=True);q.add_argument("--declaration",type=Path,required=True)
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local bounded Linux operator required.")
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import declared_ifc_views as op
    out=None
    try:
        out=destination(a.output,op.require)
        source=read(a.source,op.compiler.MAX_FILE,op.require)
        if a.mode=="inventory":result=op.inventory(a.source.name,source)
        else:result=op.prove(a.source.name,source,read(a.inventory,op.MAX_JSON,op.require),read(a.declaration,op.MAX_DECLARATION,op.require))
        publish(a.output,out,result,op.require)
        print(json.loads(result)["status"])
        return 0
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:
        p.exit(1,"Local view evidence rejected: "+str(e)[:240]+"\n")
    finally:
        if out is not None:os.close(out)
if __name__=="__main__":sys.exit(main())
