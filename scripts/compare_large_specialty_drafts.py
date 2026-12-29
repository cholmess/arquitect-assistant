"""Compare two local dedicated specialty draft ZIPs; no source adoption."""
import argparse
import json
import os
from pathlib import Path
import resource
import stat
import sys

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous",type=Path)
    parser.add_argument("current",type=Path)
    parser.add_argument("--confirm-common-project-coordinates",action="store_true",required=True,
                        help="Declare you independently established the common project coordinate frame (no automatic registration).")
    parser.add_argument("--output",type=Path,required=True,help="New comparison JSON, never overwrite.")
    args=parser.parse_args()
    if not sys.platform.startswith("linux"):parser.error("This local experimental operator tool requires Linux resource limits.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(75,75))
    os.environ["OPENBLAS_NUM_THREADS"]="1"
    os.environ["OMP_NUM_THREADS"]="1"
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core.large_specialty_compare import compare,MAX_PACKAGE
    def read(path):
        with path.open("rb") as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_PACKAGE:raise ValueError("Bounded regular ZIP file required")
            data=f.read(MAX_PACKAGE+1)
            if len(data)!=info.st_size:raise ValueError("Draft ZIP changed during read")
            return data
    try:
        if args.output.exists():raise ValueError("Output already exists")
        report=compare(read(args.previous),read(args.current),confirm_common_project_coordinates=args.confirm_common_project_coordinates)
        data=json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
        if len(data)>MAX_PACKAGE:raise ValueError("Comparison JSON exceeds bounded output")
        with args.output.open("xb") as f:f.write(data)
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,OverflowError,RecursionError) as e:parser.exit(1,"Comparison refused: "+str(e)[:240]+"\n")
    print("Documentary comparison; review required. "+str(report["counts"]))
    return 0
if __name__=="__main__":sys.exit(main())
