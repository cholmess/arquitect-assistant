"""Local read-only mixed-native inventory and explicit recipe bundle composer."""
import argparse,json,os,resource,sys
from pathlib import Path
from drawing_production_work_order import destination,publish
from declared_ifc_views import read

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("inventory");q.add_argument("source",type=Path);q.add_argument("--template",required=True,type=Path)
    q.add_argument("--include-tags",action="store_true");q.add_argument("--flat-layout");q.add_argument("--flat-layer")
    q.add_argument("--combined-layout");q.add_argument("--combined-layer","--paper-layer",action="append");q.add_argument("--output",required=True,type=Path)
    q=sub.add_parser("compose");q.add_argument("source",type=Path);q.add_argument("--template",required=True,type=Path)
    q.add_argument("--inventory",required=True,type=Path);q.add_argument("--choices",required=True,type=Path)
    q.add_argument("--confirm");q.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local bounded Linux operator required.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import mixed_native_composer as op
    from app.core.office_sheet_composition import CombinedPlacementError
    out=None
    try:
        out=destination(a.output,op.require)
        source=read(a.source,op.compiler.MAX_FILE,op.require);template=read(a.template,op.native.MAX_DXF,op.require)
        args=(a.source.name,source,a.template.name,template)
        if a.mode=="inventory":
            op.require((a.flat_layout is None)==(a.flat_layer is None) and (a.combined_layout is None)==(a.combined_layer is None),
                       "Explicit layout and corresponding layer(s) required.")
            flat={"layout":a.flat_layout,"layer":a.flat_layer} if a.flat_layout is not None else None
            combined={"layout":a.combined_layout,"layers":a.combined_layer} if a.combined_layout is not None else None
            result=op.inventory(*args,include_tag_catalog=a.include_tags,flat_selection=flat,combined_selection=combined)
        else:
            inventory=read(a.inventory,op.MAX_BUNDLE,op.require);choices=read(a.choices,op.MAX_CHOICES,op.require)
            result=op.compose(*args,inventory,choices,a.confirm)
        publish(a.output,out,result,op.require)
        v=json.loads(result);print(v["status"])
        if v.get("missing_choices"):print("Missing explicit choices: "+json.dumps(v["missing_choices"],ensure_ascii=False))
        if v.get("required_composition_confirmation_sha256"):print("Review complete composition; confirmation: "+v["required_composition_confirmation_sha256"])
        if v["schema"]==op.BUNDLE:print("Candidate bundle only. Separate source plan and exact plan confirmation are required.")
        return 0
    except CombinedPlacementError as e:
        p.exit(1,"Mixed native composition rejected: "+str(e)+"\nLocal layout diagnostic: "+json.dumps(e.diagnostic,ensure_ascii=False,sort_keys=True,allow_nan=False)+"\n")
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:
        p.exit(1,"Mixed native composition rejected: "+str(e)[:240]+"\n")
    finally:
        if out is not None:os.close(out)
if __name__=="__main__":sys.exit(main())
