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


def inspect_plan(raw,op):
    """Structural/declared summary only. No originals or workers are invoked."""
    w=op.work;r=op.require
    p=w.decode(raw,op.MAX_PLAN)
    flags=("current_issue","native_reissue_supported","professional_approval","authorship_authenticated",
           "alignment_verified","geometry_outside_selection_compared","source_replaced","retirement_performed","submission_performed")
    r(w.exact(p,("schema","status","request_raw","pairing_raw","comparison_raw","comparison_report_sha256",
                 "origin_bundles","decisions","counts","limitations","confirmation_sha256",*flags))
      and p["schema"]==op.PLAN and w.canonical(p)==raw
      and p["confirmation_sha256"]==op.proof_id({k:v for k,v in p.items() if k!="confirmation_sha256"})
      and all(p[k] is False for k in flags) and p["limitations"]==op.LIMITATIONS,
      "Canonical self-digested review plan required.")
    rows=p["decisions"];counts=p["counts"]
    r(isinstance(rows,list) and 1<=len(rows)<=op.native.views.MAX_VIEWS
      and w.exact(p["origin_bundles"],op.ORIGINS),"Bounded declared review rows required.")
    def pin(v,cap):
        return w.exact(v,("bytes","sha256")) and type(v["bytes"]) is int and 0<v["bytes"]<=cap and w.digest(v["sha256"])
    r(pin(p["request_raw"],op.MAX_REQUEST) and pin(p["pairing_raw"],op.revision.MAX_PAIRING)
      and pin(p["comparison_raw"],op.revision.MAX_REPORT) and w.digest(p["comparison_report_sha256"]),"Invalid declared report pins.")
    for bundle in p["origin_bundles"].values():
        r(isinstance(bundle,dict) and pin(bundle.get("plan_raw"),op.native.MAX_PLAN)
          and pin(bundle.get("archive_raw"),op.native.MAX_ARCHIVE) and pin(bundle.get("receipt_raw"),op.native.MAX_RECEIPT),
          "Invalid declared origin pins.")
    keys=("prior_view_id","current_view_id","origin","choice_compatible","planned_origin",
          "historical_reference_eligible","historical_abstention_reasons","scope_status","scope_abstention_reasons",
          "selected_status_counts","presentation_changed_components","prior_context_view_ids","current_context_view_ids",
          "context_pairing_status","members","sheet_id","sheet_revision")
    for row in rows:
        r(w.exact(row,keys) and all(w.token(row[k]) for k in ("prior_view_id","current_view_id","scope_status","context_pairing_status"))
          and row["origin"] in op.ORIGINS and type(row["choice_compatible"]) is bool
          and type(row["historical_reference_eligible"]) is bool,"Invalid declared row.")
        for key in ("historical_abstention_reasons","scope_abstention_reasons","presentation_changed_components",
                    "prior_context_view_ids","current_context_view_ids"):
            r(isinstance(row[key],list) and len(row[key])<=100 and all(w.token(x) for x in row[key]),"Invalid declared reason/list.")
        cs=row["selected_status_counts"]
        r(isinstance(cs,dict) and len(cs)<=20 and all(w.token(k) and type(v) is int and 0<v<=100000 for k,v in cs.items()),
          "Invalid declared selected counts.")
        r(row["historical_reference_eligible"]==(not row["historical_abstention_reasons"])
          and row["choice_compatible"]==(row["origin"]=="CURRENT" or row["historical_reference_eligible"]),"Contradictory declared origin.")
    r(all(len({row[k].casefold() for row in rows})==len(rows) for k in ("prior_view_id","current_view_id")),"Duplicate declared view.")
    blocked=any(not row["choice_compatible"] for row in rows)
    r(p["status"]==("blocked" if blocked else "ready_for_exact_review_package_confirmation"),"Contradictory declared status.")
    for row in rows:
        r(row["planned_origin"]==(None if blocked else row["origin"])
          and isinstance(row["members"],list) and len(row["members"])==(0 if blocked else 2),"Contradictory declared copy set.")
        r((row["sheet_id"] is None and row["sheet_revision"] is None) if blocked
          else (isinstance(row["sheet_id"],str) and isinstance(row["sheet_revision"],str)),"Invalid declared sheet metadata.")
        for member in row["members"]:
            r(w.exact(member,("name","original_member_path","origin","bytes","sha256","source","plan_raw","receipt_raw","receipt_sha256","archive_raw"))
              and member["origin"]==row["origin"] and isinstance(member["name"],str)
              and w.digest(member["sha256"]) and type(member["bytes"]) is int and 0<member["bytes"]<=op.MAX_PACKAGE,
              "Invalid declared member.")
    expected={"view_pairs":len(rows),"requested_current":sum(x["origin"]=="CURRENT" for x in rows),
              "requested_historical":sum(x["origin"]=="HISTORICAL" for x in rows),
              "blocked_historical_choices":sum(not x["choice_compatible"] for x in rows),
              "planned_members":sum(len(x["members"]) for x in rows)}
    r(w.canonical(expected)==w.canonical(counts),"Contradictory declared counts.")
    # JSON escaping even on locally supplied files prevents terminal controls.
    # All displayed evidence remains declared, not independently reproduced.
    lines=["DECLARED PLAN ONLY — no originals, archives, eligibility, authorship or approval verified.",
           "Exact plan SHA-256: "+w.ident(raw)["sha256"],"Declared status: "+p["status"],
           "Declared counts: "+json.dumps(counts,sort_keys=True,ensure_ascii=True)]
    def show(v):return json.dumps(v,ensure_ascii=True,sort_keys=True)
    for origin in op.ORIGINS:
        bundle=p["origin_bundles"][origin]
        lines.append(f"{origin} declared origin: plan {bundle['plan_raw']['sha256']}; archive {bundle['archive_raw']['sha256']}; receipt {bundle['receipt_raw']['sha256']}")
    for row in rows:
        lines.extend(("",f"{row['prior_view_id']} -> {row['current_view_id']}: requested {row['origin']}; planned {row['planned_origin'] or 'NONE'}",
                      f"  Choice compatible as declared: {'yes' if row['choice_compatible'] else 'NO'}; historical eligible as declared: {'yes' if row['historical_reference_eligible'] else 'NO'}",
                      "  Scope: "+row["scope_status"]+"; reasons "+show(row["scope_abstention_reasons"]),
                      "  Historical abstention reasons: "+show(row["historical_abstention_reasons"]),
                      "  Selected counts: "+show(row["selected_status_counts"]),
                      "  Presentation changes: "+show(row["presentation_changed_components"]),
                      "  Context: "+row["context_pairing_status"]+" "+show(row["prior_context_view_ids"])+" -> "+show(row["current_context_view_ids"]),
                      "  Sheet / revision: "+show(row["sheet_id"])+" / "+show(row["sheet_revision"])))
        for member in row["members"]:
            lines.append("    "+member["origin"]+" "+show(member["name"])+" | "+str(member["bytes"])+" bytes | SHA-256 "+member["sha256"])
    if blocked:lines.append("Blocked as declared; no confirmation shown.")
    else:lines.append("Declared confirmation SHA-256 (not verified; requires separate full original replay and explicit review): "+p["confirmation_sha256"])
    return "\n".join(lines)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    p=sub.add_parser("inspect-plan",help="Read exact saved plan only; no originals or independent verification.")
    p.add_argument("--review-plan",type=Path,required=True)
    p.add_argument("--authorize-original-read",action="store_true",required=True,help="Permission to read only this exact named plan.")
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
        if a.mode=="inspect-plan":
            data=capture_unique({"plan":a.review_plan},{"plan":op.MAX_PLAN},op.MAX_PLAN,op.require)
            print(inspect_plan(data["plan"],op))
            return 0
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
