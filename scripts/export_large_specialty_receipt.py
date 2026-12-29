"""Export received-only local specialty draft receipt from existing exact ZIP."""
import argparse
import os
from pathlib import Path
import resource
import stat
import sys

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--output",type=Path,required=True,help="New compact receipt JSON; never overwrite")
    args=parser.parse_args()
    if not sys.platform.startswith("linux"):parser.error("Local Linux resource limits required")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(75,75))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core.large_specialty_compare import MAX_PACKAGE,canonical
    from app.core.large_specialty_receipt import portable_receipt
    try:
        if args.output.exists():raise ValueError("Output already exists")
        with args.archive.open("rb") as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_PACKAGE:raise ValueError("Bounded regular ZIP file required")
            raw=f.read(MAX_PACKAGE+1)
            if len(raw)!=info.st_size:raise ValueError("ZIP changed during read")
        result=portable_receipt(raw)
        with args.output.open("xb") as f:f.write(canonical(result))
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,OverflowError,RecursionError) as e:parser.exit(1,"Receipt refused: "+str(e)[:240]+"\n")
    print("Documentary draft receipt only. Attach as received metadata; retain original ZIP separately.")
    return 0
if __name__=="__main__":sys.exit(main())
