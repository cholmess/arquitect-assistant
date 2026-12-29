"""Local standalone documentary reissue with explicit confirmed retirements."""
import argparse,json,os,resource,stat,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    for name in ("preview","export"):
        q=sub.add_parser(name)
        q.add_argument("previous",type=Path);q.add_argument("current_contract",type=Path);q.add_argument("delta",type=Path)
        q.add_argument("--retire",type=Path,help="Explicit JSON list of [level,discipline] removed sheets; default none.")
        q.add_argument("--output",required=True,type=Path)
        if name=="export":q.add_argument("--confirm",required=True)
    args=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Experimental local CLI requires Linux resource limits.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import contract_full_reissue as core
    def read(path,limit):
        with os.fdopen(os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC),"rb") as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit:raise ValueError("Bounded regular file required.")
            b=f.read(limit+1)
            if len(b)!=info.st_size:raise ValueError("File changed during read.")
            return b
    try:
        if args.output.exists():raise ValueError("Output already exists.")
        prev=read(args.previous,core.MAX_ARCHIVE);contract=core.jsonpart(read(args.current_contract,core.MAX_CONTRACT));delta=read(args.delta,core.MAX_ARCHIVE)
        retired=core.jsonpart(read(args.retire,32768)) if args.retire else []
        if args.mode=="preview":blob=core.canonical(core.preview(prev,contract,delta,retired))
        else:blob=core.export(prev,contract,delta,retired,args.confirm)
        fd=os.open(args.output,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        with os.fdopen(fd,"wb") as f:f.write(blob)
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:p.exit(1,"No documentary reissue generated: "+str(e)[:220]+"\n")
    print("Documentary review required; no issue or approval.")
if __name__=="__main__":main()
