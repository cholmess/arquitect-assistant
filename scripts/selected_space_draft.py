"""Generate a local partial specialty draft for explicitly selected authored spaces."""
import argparse,hashlib,json,os,sys
from space_membership_worklist import read_regular_source
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("Duplicate JSON key.")
        result[k]=v
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("--source-sha256",required=True)
    p.add_argument("--request",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local Linux worker limits required.")
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import selected_space_draft as draft, large_specialty as limits
    try:
        if args.output.exists():raise ValueError("Output already exists.")
        data=read_regular_source(args.request,limits.MAX_CONFIG)
        config=json.loads(data,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("Nonfinite JSON.")))
        draft.validate(config)
        raw=read_regular_source(args.source,limits.MAX_SOURCE)
        if hashlib.sha256(raw).hexdigest()!=args.source_sha256:raise ValueError("Exact source SHA mismatch.")
        package=draft.run(args.source.name,raw,args.source_sha256,config)
        fd=os.open(args.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"wb") as f:
            f.write(package)
            f.flush()
            os.fsync(f.fileno())
    except (ValueError, OSError, RecursionError) as exc:p.exit(1,"Draft refused: "+str(exc)[:220]+"\n")
    print("Partial documentary draft, selected members only. Not a complete room, design or approval.")
    return 0

if __name__=="__main__":sys.exit(main())
