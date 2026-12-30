"""Explicit local Linux larger IFC selected-native operator; no remote route."""
import argparse
import json
import os
from pathlib import Path
import resource
import sys

from drawing_production_work_order import destination,publish
from mixed_plan_revision import capture

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    for mode in ("inventory","plan","execute","verify"):
        q=sub.add_parser(mode)
        q.add_argument("source",type=Path)
        q.add_argument("--authorize-original-read",action="store_true",required=True,
                       help="Explicit local read permission for only the named regular originals.")
        q.add_argument("--output",type=Path,required=True)
        if mode!="inventory":
            for k in ("inventory","declaration","template","recipe"):
                q.add_argument("--"+k,type=Path,required=True)
        if mode in ("execute","verify"):
            q.add_argument("--plan",type=Path,required=True)
            q.add_argument("--confirm",required=True)
        if mode=="verify":q.add_argument("--artifact",type=Path,required=True)
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local bounded Linux operator required.")
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import large_selected_ifc_native as op
    out=None
    try:
        out=destination(a.output,op.require)
        caps={"source":op.MAX_SOURCE}
        if a.mode!="inventory":
            caps.update(inventory=op.MAX_INVENTORY,declaration=op.MAX_DECLARATION,template=op.MAX_DXF,recipe=op.MAX_RECIPE)
        if a.mode in ("execute","verify"):caps["plan"]=op.MAX_PLAN
        if a.mode=="verify":caps["artifact"]=op.MAX_ARCHIVE
        paths={k:getattr(a,k) for k in caps}
        op.require(len(set(paths.values()))==len(paths),"Exact separate named input files required.")
        # Shared all-input path/FD/inode/aggregate preflight, bounded before reads.
        try:data=capture(paths,caps,op.MAX_TOTAL_INPUT,op.require)
        except ValueError as exc:
            if str(exc)=="Combined input exceeds 64 MiB.":
                raise ValueError("Combined selected-native input exceeds 166 MiB.") from exc
            raise
        if a.mode=="inventory":result=op.views.inventory(a.source.name,data["source"])
        else:
            recipe=op.work.decode(data["recipe"],op.MAX_RECIPE)
            op.require(recipe["native_template"]["name"]==a.template.name,"Exact original native template basename required.")
            args=(a.source.name,data["source"],data["inventory"],data["declaration"],data["template"],data["recipe"])
            if a.mode=="plan":result=op.plan(*args)
            elif a.mode=="execute":result=op.execute(*args,data["plan"],a.confirm)
            else:result=op.verify(*args,data["plan"],a.confirm,data["artifact"])
        publish(a.output,out,result,op.require)
        if a.mode=="plan":
            plan=json.loads(result);print(plan["status"])
            if plan["blockers"]:print(json.dumps(plan["blockers"],ensure_ascii=False))
            else:print("Exact selected native confirmation: "+plan["confirmation_sha256"])
        else:print("Local selected partial scope only; no professional approval, issue or submission.")
        return 0
    except (ValueError,KeyError,TypeError,AttributeError,UnicodeError,OSError,RecursionError,OverflowError) as exc:
        p.exit(1,"Local selected native operation rejected: "+str(exc)[:200]+"\n")
    finally:
        if out is not None:os.close(out)


if __name__=="__main__":sys.exit(main())
