"""Local bounded manual edit instructions and exact selected-scope replay."""
import argparse,json,os,resource,stat,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest="mode",required=True)
    a=subs.add_parser("propose");a.add_argument("source",type=Path);a.add_argument("declaration",type=Path)
    b=subs.add_parser("verify");b.add_argument("source",type=Path);b.add_argument("revised",type=Path);b.add_argument("instruction",type=Path)
    for q in (a,b):q.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Experimental operator CLI requires Linux resource bounds.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(60,60))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import manual_literal_change as core,office_literal_reverify as replay,release_closure as closure
    def read(path,limit):
        # Open nonblocking so an accidentally supplied FIFO cannot defeat
        # the finite CPU budget before file-type validation. Never read a
        # nonregular input.
        with os.fdopen(os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC),"rb") as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit:raise ValueError("Bounded regular file required.")
            data=f.read(limit+1)
            if len(data)!=info.st_size:raise ValueError("File changed during read.")
            return data
    try:
        if args.output.exists():raise ValueError("Output already exists.")
        original=read(args.source,closure.MAX_BYTES)
        if args.mode=="propose":
            d=replay.strict_decode(read(args.declaration,replay.MAX_PROOF))
            if not isinstance(d,dict) or set(d)!={"selection","change"}:raise ValueError("Exact declaration requires selection and change.")
            r=core.propose(args.source.name,original,d["selection"],d["change"])
        else:r=core.verify(args.source.name,original,args.revised.name,read(args.revised,closure.MAX_BYTES),read(args.instruction,replay.MAX_PROOF))
        with args.output.open("xb") as f:f.write(replay.canonical(r))
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:p.exit(1,"No instruction or observation generated: "+str(e)[:220]+"\n")
    print("Documentary selected-scope evidence only; manual review required.")
if __name__=="__main__":main()
