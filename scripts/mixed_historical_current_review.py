"""Local explicit historical/current mixed typed review; NOT current issue or reissue."""
import argparse
import json
import os
from pathlib import Path
import resource
import sys

from drawing_production_work_order import destination,publish
from large_selected_ifc_native_revision import capture_unique

ROOT=Path(__file__).resolve().parents[1]
BUNDLE_KEYS=("source","inventory","declaration","template","recipe","plan","archive","receipt")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    p=sub.add_parser("request",help="Compose exact raw-pinned origin choices only; no source or native verification.")
    for side in ("prior","current"):
        for key in ("archive","receipt"):p.add_argument(f"--{side}-{key}",type=Path,required=True)
    p.add_argument("--pairing",type=Path,required=True)
    p.add_argument("--origin",action="append",nargs=3,required=True,metavar=("PRIOR_VIEW","CURRENT_VIEW","ORIGIN"),
                   help="One explicit ordered pair and CURRENT or HISTORICAL; repeat for every pair.")
    p.add_argument("--authorize-original-read",action="store_true",required=True)
    p.add_argument("--output",type=Path,required=True,help="New private unconfirmed request path; no overwrite.")
    for mode in ("plan","export","verify"):
        p=sub.add_parser(mode)
        for side in ("prior","current"):
            for key in BUNDLE_KEYS:p.add_argument(f"--{side}-{key}",type=Path,required=True)
        p.add_argument("--pairing",type=Path,required=True)
        p.add_argument("--request",type=Path,required=True,help="Exact explicit origin decision request, not inferred from paths.")
        p.add_argument("--authorize-original-read",action="store_true",required=True,
                       help="Explicit local authorization to read only these exact named regular originals.")
        p.add_argument("--output",type=Path,required=True,help="New private output path; no overwrite.")
        if mode!="plan":
            p.add_argument("--review-plan",type=Path,required=True)
            p.add_argument("--confirm",required=True,help="Exact digest from separately reviewed unblocked review plan.")
        if mode=="verify":p.add_argument("--review-package",type=Path,required=True)
    a=parser.parse_args()
    if not sys.platform.startswith("linux"):parser.error("Local bounded Linux operator required.")
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import mixed_historical_current_review as op
    out=None;published=False
    try:
        if a.mode in ("export","verify"):op.require(op.work.digest(a.confirm),"Exact confirmation digest required.")
        # Check destination before reading any file. Existing trusted capture
        # refuses symlinks/hardlink aliases and rechecks path/FD signatures.
        out=destination(a.output,op.require)
        if a.mode=="request":
            op.require(1<=len(a.origin)<=op.native.views.MAX_VIEWS
                       and all(op.native.views.TOKEN.fullmatch(x) and op.native.views.TOKEN.fullmatch(y)
                               and origin in op.ORIGINS for x,y,origin in a.origin),
                       "Explicit bounded origin choices required.")
            paths={f"{side}_{k}":getattr(a,f"{side}_{k}") for side in ("prior","current") for k in ("archive","receipt")}
            paths["pairing"]=a.pairing
            caps={f"{side}_{k}":cap for side in ("prior","current") for k,cap in
                  (("archive",op.native.MAX_ARCHIVE),("receipt",op.native.MAX_RECEIPT))}
            caps["pairing"]=op.revision.MAX_PAIRING
            data=capture_unique(paths,caps,sum(caps.values()),op.require)
            pairing=op.revision.pairing_inputs(data["pairing"])
            decisions=[{"prior_view_id":x,"current_view_id":y,"origin":origin} for x,y,origin in a.origin]
            op.require(len(decisions)==len(pairing["view_pairs"]) and
                       all({k:d[k] for k in ("prior_view_id","current_view_id")}==v
                           for d,v in zip(decisions,pairing["view_pairs"])),
                       "Each ordered supplied pair requires exactly one explicit origin.")
            result=op.work.canonical({"schema":op.REQUEST,
                       **{k+"_raw":op.work.ident(v) for k,v in data.items()},"decisions":decisions})
            op.require(len(result)<=op.MAX_REQUEST,"Composed request exceeds local bound.")
            publish(a.output,out,result,op.require);published=True
            print("Unconfirmed origin request only. Source, native archives, receipts and pairing coverage not verified; run separate plan.")
            return 0
        paths={f"{side}_{k}":getattr(a,f"{side}_{k}") for side in ("prior","current") for k in BUNDLE_KEYS}
        inputs={**op.revision.CAPS,"archive":op.native.MAX_ARCHIVE,"receipt":op.native.MAX_RECEIPT}
        caps={f"{side}_{k}":inputs[k] for side in ("prior","current") for k in BUNDLE_KEYS}
        paths.update(pairing=a.pairing,request=a.request)
        caps.update(pairing=op.revision.MAX_PAIRING,request=op.MAX_REQUEST)
        original_keys=tuple(paths)
        comparison_keys=tuple(f"{side}_{k}" for side in ("prior","current") for k in op.revision.CAPS)+("pairing",)
        total=op.MAX_INPUT
        if a.mode!="plan":
            paths["review_plan"]=a.review_plan;caps["review_plan"]=op.MAX_PLAN;total+=op.MAX_PLAN
        if a.mode=="verify":
            paths["review_package"]=a.review_package;caps["review_package"]=op.MAX_PACKAGE;total+=op.MAX_PACKAGE
        data=capture_unique(paths,caps,total,op.require,
                            aggregate_groups=((original_keys,op.MAX_INPUT),(comparison_keys,op.revision.MAX_TOTAL)))
        bundles=[{**{k:data[f"{side}_{k}"] for k in BUNDLE_KEYS},
                  "source_name":paths[f"{side}_source"].name,"template_name":paths[f"{side}_template"].name}
                 for side in ("prior","current")]
        args=(*bundles,data["pairing"],data["request"])
        if a.mode=="plan":result=op.plan(*args)
        elif a.mode=="export":result=op.export(*args,data["review_plan"],a.confirm)
        else:result=op.verify_review(*args,data["review_plan"],a.confirm,data["review_package"])
        # Atomic private new output only. Neither originals nor selected
        # historical/current native artifacts are generated or rewritten.
        publish(a.output,out,result,op.require);published=True
        if a.mode=="plan":
            plan=json.loads(result)
            print(plan["status"])
            if plan["status"]=="ready_for_exact_review_package_confirmation":
                print("Review the exact plan separately. Confirmation SHA-256: "+plan["confirmation_sha256"])
            else:print("Blocked historical choice; inspect the plan. No export permitted; no confirmation printed.")
        else:print("Local historical/current documentary review only; no current issue, reissue, approval or submission.")
        return 0
    except (ValueError,KeyError,TypeError,AttributeError,UnicodeError,OSError,RecursionError,OverflowError,MemoryError):
        parser.exit(1,"Local historical/current review output was committed, but final reporting failed; inspect the specified output path.\n" if published else
                    "Local historical/current review rejected: review exact named originals, explicit choices, confirmation and resource limits. No output published.\n")
    finally:
        if out is not None:os.close(out)


if __name__=="__main__":
    sys.exit(main())
