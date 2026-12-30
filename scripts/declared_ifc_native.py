"""Local typed mixed IFC native drafts; exact plan, execute, verify."""
import argparse,json,os,resource,sys
from pathlib import Path
from drawing_production_work_order import destination,publish
from declared_ifc_views import read

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="mode",required=True)
    tags=sub.add_parser("tags");tags.add_argument("source",type=Path);tags.add_argument("--output",type=Path,required=True)
    for mode in ("plan","execute","verify"):
        q=sub.add_parser(mode);q.add_argument("source",type=Path)
        q.add_argument("--inventory",type=Path);q.add_argument("--declaration",type=Path);q.add_argument("--bundle",type=Path)
        q.add_argument("--template",type=Path,required=True);q.add_argument("--recipe",type=Path)
        q.add_argument("--output",type=Path,required=True)
        if mode!="plan":q.add_argument("--plan",type=Path,required=True);q.add_argument("--confirm",required=True)
        if mode=="verify":q.add_argument("--artifact",type=Path,required=True)
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local bounded Linux operator required.")
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import declared_ifc_native as op
    out=None
    try:
        out=destination(a.output,op.require)
        if a.mode=="tags":
            result=op.tag_labels.catalog(a.source.name,read(a.source,op.compiler.MAX_FILE,op.require))
            publish(a.output,out,result,op.require)
            print("Explicit literal Tag choices required; no drawings generated.")
            return 0
        # The optional mixed composer bundle carries exactly the existing
        # canonical three typed artifacts. No source-plan or execute bypass.
        if a.bundle is not None:
            op.require(all(x is None for x in (a.inventory,a.declaration,a.recipe)),
                       "Use either the candidate bundle or all three typed inputs, not both.")
            from app.core import mixed_native_composer as mixed
            inventory,declaration,recipe=mixed.bundle_inputs(read(a.bundle,mixed.MAX_BUNDLE,op.require))
        else:
            op.require(all(x is not None for x in (a.inventory,a.declaration,a.recipe)),
                       "Inventory, declaration and recipe or candidate bundle required.")
            inventory=read(a.inventory,op.views.MAX_JSON,op.require)
            declaration=read(a.declaration,op.views.MAX_DECLARATION,op.require)
            recipe=read(a.recipe,op.MAX_RECIPE,op.require)
        declared=op.work.decode(recipe,op.MAX_RECIPE)
        op.require(declared["native_template"]["name"]==a.template.name,"Exact native template basename required.")
        inputs=(a.source.name,read(a.source,op.compiler.MAX_FILE,op.require),
                inventory,declaration,
                read(a.template,op.MAX_DXF,op.require),recipe)
        if a.mode=="plan":result=op.plan(*inputs)
        else:
            plan=read(a.plan,op.MAX_PLAN,op.require)
            if a.mode=="execute":result=op.execute(*inputs,plan,a.confirm)
            else:result=op.verify(*inputs,plan,a.confirm,read(a.artifact,op.MAX_ARCHIVE,op.require))
        publish(a.output,out,result,op.require)
        if a.mode=="plan":
            p_result=json.loads(result);print(p_result["status"])
            if p_result["blockers"]:print(json.dumps(p_result["blockers"],ensure_ascii=False))
            else:print("Exact plan confirmation: "+p_result["confirmation_sha256"])
        else:print("Local source-view documentary draft only; no professional approval or issue.")
        return 0
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:
        p.exit(1,"Native view operation rejected: "+str(e)[:240]+"\n")
    finally:
        if out is not None:os.close(out)
if __name__=="__main__":sys.exit(main())
