"""Local explicit source/candidate/ZIP binding; never map cross-GUID identity."""
import argparse,os,resource,stat,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("before_ifc","after_ifc","before_zip","after_zip","candidate_json"):p.add_argument(name,type=Path)
    p.add_argument("--confirm-common-project-coordinates",action="store_true",required=True)
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Experimental local workflow requires Linux resource limits.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(75,75))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import specialty_candidate_bridge as core,ifc_cross_guid as cross,large_specialty_compare as specialty
    def read(path,limit):
        with os.fdopen(os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC),"rb") as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit:raise ValueError("Bounded regular file required.")
            data=f.read(limit+1)
            if len(data)!=info.st_size:raise ValueError("File changed during read.")
            return data
    try:
        if args.output.exists():raise ValueError("Output exists.")
        result=core.bridge(args.before_ifc.name,read(args.before_ifc,cross.MAX_BYTES),args.after_ifc.name,read(args.after_ifc,cross.MAX_BYTES),
                           read(args.before_zip,specialty.MAX_PACKAGE),read(args.after_zip,specialty.MAX_PACKAGE),read(args.candidate_json,cross.MAX_REPORT),
                           confirm_common_project_coordinates=args.confirm_common_project_coordinates)
        with args.output.open("xb") as f:f.write(specialty.canonical(result))
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:p.exit(1,"No worklist produced: "+str(e)[:220]+"\n")
    print(result["counts"])
if __name__=="__main__":main()
