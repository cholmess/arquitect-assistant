"""Trusted local explicit comparison of two exact selected-native IFC plans."""
import argparse
import os
from pathlib import Path
import resource
import stat
import sys

from drawing_production_work_order import captured,destination,open_directory,publish,signature

ROOT=Path(__file__).resolve().parents[1]
FLAGS=os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW


def capture_unique(paths,caps,aggregate,require,*,aggregate_groups=()):
    """Same guarded FD capture as work orders; reject aliases before reads."""
    dirs={};seen={};inodes=set();data={}
    try:
        require(len(set(paths.values()))==len(paths),"Separate named original inputs required.")
        for key,path in paths.items():
            if path.parent not in dirs:dirs[path.parent]=open_directory(path.parent,require)
            d=dirs[path.parent];st=os.stat(path.name,dir_fd=d,follow_symlinks=False)
            inode=(st.st_dev,st.st_ino)
            require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=caps[key]
                    and inode not in inodes,"Distinct regular bounded original inputs required; aliases not admitted.")
            inodes.add(inode);seen[key]=signature(st)
        require(sum(x[2] for x in seen.values())<=aggregate,"Combined selected-native pair exceeds 240 MiB.")
        # Optional nested aggregate scopes let a later operator bound both
        # original-input families and the enclosing operation before any
        # bytes are read. Existing comparison call has no extra groups.
        for keys,limit in aggregate_groups:
            require(len(keys)==len(set(keys)) and all(k in seen for k in keys)
                    and sum(seen[k][2] for k in keys)<=limit,
                    "Combined original input family exceeds its declared cap.")
        for key,path in paths.items():
            d=dirs[path.parent];sig=seen[key];fd=os.open(path.name,FLAGS,dir_fd=d)
            try:
                st=os.fstat(fd)
                require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and signature(st)==sig,
                        "Original changed before read.")
            except BaseException:
                os.close(fd);raise
            blob,inode=captured(fd,lambda:os.stat(path.name,dir_fd=d,follow_symlinks=False),sig[2],require)
            require(inode==sig[:2] and len(blob)==sig[2],"Original changed during read.")
            data[key]=blob
        for key,path in paths.items():
            require(signature(os.stat(path.name,dir_fd=dirs[path.parent],follow_symlinks=False))==seen[key],
                    "Original changed during read.")
        for path,d in dirs.items():
            current=open_directory(path,require)
            try:
                a,b=os.fstat(current),os.fstat(d)
                require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),"Original directory changed during read.")
            finally:os.close(current)
        return data
    finally:
        for fd in dirs.values():os.close(fd)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    keys=("source","inventory","declaration","template","recipe","plan")
    for side in ("prior","current"):
        for key in keys:p.add_argument(f"--{side}-{key}",type=Path,required=True)
    p.add_argument("--pairing",type=Path,required=True)
    p.add_argument("--authorize-original-read",action="store_true",required=True,
                   help="Explicit local read permission for only these named regular originals.")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local bounded Linux operator required.")
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import large_selected_ifc_native_revision as op
    out=None
    try:
        out=destination(a.output,op.require)
        paths={f"{side}_{key}":getattr(a,f"{side}_{key}") for side in ("prior","current") for key in keys}
        paths["pairing"]=a.pairing
        caps={f"{side}_{key}":op.CAPS[key] for side in ("prior","current") for key in keys}
        caps["pairing"]=op.MAX_PAIRING
        data=capture_unique(paths,caps,op.MAX_TOTAL,op.require)
        bundles=[{**{key:data[f"{side}_{key}"] for key in keys},
                  "source_name":paths[f"{side}_source"].name,"template_name":paths[f"{side}_template"].name}
                 for side in ("prior","current")]
        report=op.compare(*bundles,data["pairing"])
        # Read-only comparison returns bytes. Only this new report is
        # atomically published; no native generation and no source mutation.
        publish(a.output,out,report,op.require)
        print("Exact selected-native plan revision evidence. No drawing, reissue, approval or submission.")
        return 0
    except (ValueError,KeyError,TypeError,AttributeError,UnicodeError,OSError,RecursionError,OverflowError) as exc:
        p.exit(1,"Local selected-native comparison rejected: "+str(exc)[:200]+"\n")
    finally:
        if out is not None:os.close(out)


if __name__=="__main__":
    sys.exit(main())
