"""Read-only comparison of two exact independently replayed selected-native plans.

Only a declared pair, authored GUID/class and comparable explicit storey/role/
cut/unit/placement scope may compare selected emitted 2D endpoint hashes.
Never generate, reissue, reuse, delete or pronounce engineering geometry.
"""
from collections import Counter,defaultdict
import json
import math
import os
from pathlib import Path
import sys

from app.core import large_selected_ifc_native as native,large_selected_ifc_views as views
from app.core import drawing_production_work_order as work,mixed_plan_revision as ordinary
from app.core.cad_revision import proposal_id
from app.core.ifc_runtime import IFCWorkerError,_capture_worker,kernel_slot

PAIRING="large-selected-ifc-native-plan-pair/v1"
REPORT="large-selected-ifc-native-revision-register/v1"
WITNESS="large-selected-storey-placement-witness/v1"
MAX_TOTAL=240*1024**2
MAX_REPORT=8*1024**2
MAX_PAIRING=32*1024
CAPS={"source":native.MAX_SOURCE,"inventory":native.MAX_INVENTORY,"declaration":native.MAX_DECLARATION,
      "template":native.MAX_DXF,"recipe":native.MAX_RECIPE,"plan":native.MAX_PLAN}
LIMITATIONS=[
 "Two independently replayed exact local selected-native first-draft plans; original source, inventory, declaration, template and recipe provided for each. No drawing, archive, reissue, deletion or reuse.",
 "Pairing and same project frame/no transform are explicit operator declarations. Matching bounded authored storey-local SI origin/upright rotation, unit and cut/band are not georeferencing, alignment, source authorship or frame authentication.",
 "Only selected globally unique exact GUID and identical IFC class in comparable authored membership scope can compare observed emitted 2D endpoint hashes/multiplicity. STEP is source-local, never cross-source identity.",
 "One-sided selection, omitted occurrence, changed class or authored membership are not geometry comparisons or creation/deletion. Unselected population accounted separately; its geometry was not compared.",
 "Presentation and declared sheet metadata changes are separate observations. Equal selected endpoints do not prove unchanged object, model, drawing, pixel, quantity or technical design.",
 "Any current native draft requires its own generation and professional documentary review; no signature, approval, issue or submission.",
]
require=work.require


def _ident(raw):
    return work.ident(raw)


def pairing_inputs(raw):
    p=work.decode(raw,MAX_PAIRING)
    require(work.exact(p,("schema","prior_plan","current_plan","prior_view_id","current_view_id",
                          "common_frame_reference","confirm_same_project_frame_no_transform"))
            and p["schema"]==PAIRING and p["confirm_same_project_frame_no_transform"] is True
            and isinstance(p["common_frame_reference"],str) and 1<=len(p["common_frame_reference"].strip())<=250
            and p["common_frame_reference"].isprintable(),"Explicit one-view pair and same-project/no-transform reference required.")
    for side in ("prior_plan","current_plan"):
        i=p[side]
        require(work.exact(i,("bytes","sha256")) and type(i["bytes"]) is int and 0<i["bytes"]<=native.MAX_PLAN
                and work.digest(i["sha256"]),"Exact prior/current raw plan identities required.")
    require(all(isinstance(p[k],str) and views.TOKEN.fullmatch(p[k]) for k in ("prior_view_id","current_view_id")),
            "Explicit exact view pair required.")
    return p


def _bundle(b):
    require(work.exact(b,(*CAPS,"source_name","template_name")) and all(
        isinstance(b[k],bytes) and 0<len(b[k])<=cap for k,cap in CAPS.items()),"Exact six bounded original files required.")
    c,_=native.recipe_inputs(b["source_name"],b["source"],b["inventory"],b["declaration"],b["template"],b["recipe"])
    require(c["native_template"]["name"]==b["template_name"],"Exact original template basename changed.")
    p=work.decode(b["plan"],native.MAX_PLAN)
    require(isinstance(p,dict) and p.get("schema")==native.PLAN and p.get("status") in
            ("ready_for_exact_selected_native_confirmation","blocked")
            and work.canonical(p)==b["plan"]
            and p.get("confirmation_sha256")==proposal_id({k:v for k,v in p.items() if k!="confirmation_sha256"})
            and p.get("source")==c["source"] and p.get("native_template")==c["native_template"]
            and all(p.get(k+"_raw")==_ident(b[k]) for k in ("recipe","inventory","declaration")),
            "Exact selected-native source plan and raw originals required.")
    return p


def _replay(b,p):
    args=(b["source_name"],b["source"],b["inventory"],b["declaration"],b["template"],b["recipe"])
    if p["status"]=="ready_for_exact_selected_native_confirmation":
        # Reproduce the exact plan SHA; no execute or human approval.
        actual,prepared=native.confirmed(*args,b["plan"],p["confirmation_sha256"])
    else:
        raw,actual,prepared=native.prepare(*args)
        require(raw==b["plan"],"Exact blocked selected-native plan changed during replay.")
    del prepared
    return actual,work.decode(b["inventory"],views.MAX_INVENTORY)


def _origin(inv,st):
    rows=[x for x in inv["storeys"] if x["guid"]==st["guid"]]
    if len(rows)!=1 or rows[0]["step_id"]!=st["step_id"] or rows[0]["eligible_explicit_storey"] is not True:return None
    p=rows[0]["placement_origin_m"]
    return p if isinstance(p,list) and len(p)==3 and all(ordinary._number(v) for v in p) else None


def _witness(b,inv,st):
    req={"source":inv["source"],"storey":st,"ifc_schema":inv["ifc_schema"],
         "source_step_entities":inv["source_step_entities"],"unit_evidence":inv["unit_evidence"]}
    try:
        payload=json.dumps(req,ensure_ascii=True,allow_nan=False,separators=(",",":"))
        require(len(payload)<=16*1024,"Selected placement witness request exceeds cap.")
        cmd=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("large_selected_storey_placement_worker.py")),str(os.getpid()),payload]
        with kernel_slot():reply=_capture_worker(cmd,b["source"],50,128*1024+1)
        require(reply[:1]==b"J","Bounded placement witness unavailable.")
        r=work.decode(bytes(reply[1:]),128*1024)
        require(work.exact(r,("schema","source","storey","ifc_schema","unit_evidence_sha256","placement",
                             "geometry_evaluated","alignment_verified","witness_sha256"))
                and r["schema"]==WITNESS and r["source"]==inv["source"] and work.canonical(r["storey"])==work.canonical(st)
                and r["ifc_schema"]==inv["ifc_schema"] and r["unit_evidence_sha256"]==proposal_id(inv["unit_evidence"])
                and r["geometry_evaluated"] is False and r["alignment_verified"] is False
                and r["witness_sha256"]==proposal_id({k:v for k,v in r.items() if k!="witness_sha256"}),
                "Selected placement witness contradicts original source.")
        p=r["placement"]
        if p.get("status")!="explicit_local_chain":
            require(work.exact(p,("status",)) and p["status"] in ("unit_unresolved","missing","unsupported_or_invalid_placement"),
                    "Unrecognized placement witness abstention.")
            return None,r["witness_sha256"]
        require(work.exact(p,("status","origin_m","upright_xy","rotation_deg","chain"))
                and isinstance(p["origin_m"],list) and len(p["origin_m"])==3 and all(ordinary._number(x) for x in p["origin_m"])
                and p["origin_m"]==_origin(inv,st) and type(p["upright_xy"]) is bool
                and ((p["upright_xy"] and ordinary._number(p["rotation_deg"]) and abs(p["rotation_deg"])<=180)
                     or (not p["upright_xy"] and p["rotation_deg"] is None))
                and isinstance(p["chain"],list) and 1<=len(p["chain"])<=64,"Selected placement orientation/origin invalid.")
        require(all(work.exact(c,("local_placement_step_id","relative_placement_step_id","location_step_id",
                                  "ref_direction_step_id","axis_step_id","ifc_default_axes"))
                    and all(views._step(c[k]) for k in ("local_placement_step_id","relative_placement_step_id","location_step_id"))
                    and all(c[k] is None or views._step(c[k]) for k in ("ref_direction_step_id","axis_step_id"))
                    and type(c["ifc_default_axes"]) is bool for c in p["chain"])
                and len({c["local_placement_step_id"] for c in p["chain"]})==len(p["chain"]),
                "Selected placement chain invalid.")
        return p,r["witness_sha256"]
    except (IFCWorkerError,ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError,OverflowError):
        # A valid replay remains valid but no endpoint comparison is allowed
        # with absent, contradictory or unverified placement.
        return None,None


def _scope(p,inv,placement):
    g=p["geometry_proof"];v=g["view"]
    return {"frame_declaration":g["frame_declaration"],"storey":v["storey"],
            "storey_origin_m":_origin(inv,v["storey"]),"storey_placement_witness":placement,
            "ifc_schema":inv["ifc_schema"],"unit_evidence_sha256":proposal_id(inv["unit_evidence"]),
            "unit_semantics_sha256":proposal_id(ordinary._unit_semantics(inv["unit_evidence"])),
            "declared_role":v["declared_role"],"palette_role":v["palette_role"],"mode":v["mode"],
            "plane_z":v["plane_z"],"band_bottom":v["band_bottom"],"band_top":v["band_top"]}


def _scope_reasons(a,b,p,q,pairing):
    reasons=ordinary._scope_reasons(a,b)
    if a["palette_role"]!=b["palette_role"]:reasons.append("different_palette_role")
    if any(s["frame_declaration"]["reference"]!=pairing["common_frame_reference"] for s in (a,b)):
        reasons.append("declared_pair_frame_reference_mismatch")
    if p["status"]=="blocked":reasons.append("prior_native_plan_blocked")
    if q["status"]=="blocked":reasons.append("current_native_plan_blocked")
    return reasons


def _members(inv):
    byguid=defaultdict(list)
    for r in inv["nonopening_elements"]:byguid[r["guid"]].append(r)
    return byguid


def _other(idx,guid,kind):
    rows=idx.get(guid,[])
    if not rows:return {"status":"guid_not_observed_in_nonopening_inventory"}
    if len(rows)!=1 or rows[0]["identity_unique"] is not True:return {"status":"ambiguous_guid_no_match"}
    r=rows[0]
    return {"status":"unique_same_class_not_selected" if r["type"]==kind else "guid_observed_different_class_no_match",
            **{k:r[k] for k in ("step_id","guid","type","membership","storey","space")}}


def _selected(p,inv):
    proof=p["geometry_proof"];byguid=_members(inv);selected={}
    witnesses={x["step_id"]:x for x in proof["selected_space_ancestry"]}
    for r in proof["selected"]:
        rows=byguid[r["guid"]]
        require(len(rows)==1 and rows[0]["identity_unique"] is True and views.ident(rows[0])==views.ident(r)
                and r["guid"] not in selected,"Exact unique selected GUID/class required.")
        m={"membership":r["membership"],"storey_guid":r["storey"]["guid"],"space_guid":None,"ancestry":None}
        if r["space"] is not None:
            witness=witnesses[r["space"]["step_id"]]
            require(proposal_id(witness)==r["space"]["ancestry_sha256"],"Selected authored space witness differs.")
            m["space_guid"]=r["space"]["guid"]
            # Source-local STEP renumbering is not an ancestry change; retain
            # GUID/class of each explicit spatial/relationship hop instead.
            m["ancestry"]=[{key:{k:hop[key][k] for k in ("guid","type")}
                            for key in ("child","aggregation_relationship","parent")} for hop in witness["aggregation_chain"]]
        selected[r["guid"]]=({k:r[k] for k in ("step_id","guid","type","membership","storey","space","containment_relationship",
                        "result","segment_count","reason","endpoint_multiset_sha256","representation_declared") if k in r},m)
    return selected,byguid


def _rows(p,q,inv,j):
    old,oi=_selected(p,inv);new,ni=_selected(q,j);out=[]
    for g in sorted(old.keys()|new.keys()):
        prev,pm=old.get(g,(None,None));cur,cm=new.get(g,(None,None))
        row={"guid":g,"prior":prev,"current":cur,"endpoint_comparison_performed":False}
        if prev is None:row.update(status="current_selection_only",other_inventory=_other(oi,g,cur["type"]))
        elif cur is None:row.update(status="prior_selection_only",other_inventory=_other(ni,g,prev["type"]))
        elif prev["type"]!=cur["type"]:row["status"]="guid_class_changed_no_endpoint_comparison"
        elif work.canonical(pm)!=work.canonical(cm):row["status"]="authored_membership_scope_changed_no_endpoint_comparison"
        else:
            row["containment_relationship_guid_changed"]=prev["containment_relationship"]["guid"]!=cur["containment_relationship"]["guid"]
            if prev["result"]==cur["result"]=="emitted":
                same=(prev["endpoint_multiset_sha256"]==cur["endpoint_multiset_sha256"]
                      and prev["segment_count"]==cur["segment_count"])
                row.update(status="same_observed_selected_endpoints" if same else "changed_observed_selected_endpoints",
                           endpoint_comparison_performed=True)
            else:
                status=("omission_to_emitted" if prev["result"]=="omitted" and cur["result"]=="emitted" else
                        "emitted_to_omission" if prev["result"]=="emitted" and cur["result"]=="omitted" else
                        "both_omitted_reason_changed" if prev["reason"]!=cur["reason"] else "both_omitted_same_reason")
                row["status"]=status
        out.append(row)
    return out


def _nonselected(p):
    g=p["geometry_proof"];rows=g["unselected"]
    return {"count":len(rows),"identity_ledger_sha256":proposal_id(rows),
            "membership_counts":dict(sorted(Counter(x["membership"] for x in rows).items())),
            "reason_counts":dict(sorted(Counter(x["reason"] for x in rows).items())),
            "opening_elements_excluded":g["counts"]["opening_elements_excluded"],
            "geometry_compared":False}


def _presentation(p,q):
    def extract(plan):
        s=plan["sheets"][0] if plan["sheets"] else None
        return {"paper":plan["paper"],"scale":plan["scale"],"template":plan["native_template"],
                "titleblock_spec_sha256":proposal_id(plan["native_titleblock"]),
                "sheet_metadata":s["sheet_metadata"] if s else None,
                "extent_m":s["extent_m"] if s else None,"native_component":s["native_component"] if s else None}
    a,b=extract(p),extract(q)
    return {"prior":a,"current":b,"changed_components":[k for k in a if work.canonical(a[k])!=work.canonical(b[k])],
            "drawing_equivalence_verified":False}


def _inputs(b,p,witness_hash):
    return {"source":p["source"],"inventory_raw":_ident(b["inventory"]),"declaration_raw":_ident(b["declaration"]),
            "native_template":p["native_template"],"recipe_raw":_ident(b["recipe"]),"plan_raw":_ident(b["plan"]),
            "plan_status":p["status"],"plan_confirmation_sha256":p["confirmation_sha256"],
            "geometry_proof_sha256":p["geometry_proof"]["proof_sha256"],"placement_witness_sha256":witness_hash,
            "exact_plan_reproduced":True}


def compare(prior,current,pairing_raw):
    """Pure report bytes; no native write or archive replay."""
    pair=pairing_inputs(pairing_raw)
    require(all(isinstance(b,dict) and all(isinstance(b.get(k),bytes) for k in CAPS) for b in (prior,current))
            and sum(len(b[k]) for b in (prior,current) for k in CAPS)+len(pairing_raw)<=MAX_TOTAL,
            "Exact aggregate selected-native pair exceeds local 240 MiB cap.")
    a,b=_bundle(prior),_bundle(current)
    require(pair["prior_plan"]==_ident(prior["plan"]) and pair["current_plan"]==_ident(current["plan"])
            and a["geometry_proof"]["view"]["view_id"]==pair["prior_view_id"]
            and b["geometry_proof"]["view"]["view_id"]==pair["current_view_id"],
            "Explicit pair does not bind exact raw plans and view IDs.")
    p,inv=_replay(prior,a);q,j=_replay(current,b)
    wp,hp=_witness(prior,inv,p["geometry_proof"]["view"]["storey"])
    wq,hq=_witness(current,j,q["geometry_proof"]["view"]["storey"])
    ps,qs=_scope(p,inv,wp),_scope(q,j,wq)
    reasons=_scope_reasons(ps,qs,p,q,pair)
    rows=[] if reasons else _rows(p,q,inv,j)
    report={"schema":REPORT,"status":"selected_revision_evidence_review_required",
            "pairing_raw":_ident(pairing_raw),"pairing":pair,"prior":_inputs(prior,p,hp),"current":_inputs(current,q,hq),
            "scope_status":"comparison_abstained_scope" if reasons else "explicit_scope_comparable_for_selected_endpoints",
            "scope_abstention_reasons":reasons,"prior_scope":ps,"current_scope":qs,
            "prior_geometry_counts":p["geometry_proof"]["counts"],"current_geometry_counts":q["geometry_proof"]["counts"],
            "selected_comparison_performed":not reasons,"selected_rows":rows,
            "selected_endpoint_comparison_count":sum(r["endpoint_comparison_performed"] for r in rows),
            "selected_status_counts":dict(sorted(Counter(r["status"] for r in rows).items())),
            "prior_nonselected":_nonselected(p),"current_nonselected":_nonselected(q),
            "presentation":_presentation(p,q),"geometry_outside_selection_compared":False,"drawing_written":False,
            "archive_reissue_supported":False,"model_unchanged_verified":False,"sheet_bytes_unchanged_verified":False,
            "alignment_verified":False,"authorship_authenticated":False,"professional_approval":False,
            "submission_performed":False,"limitations":LIMITATIONS}
    report["report_sha256"]=proposal_id(report);raw=work.canonical(report)
    require(len(raw)<=MAX_REPORT,"Selected revision report exceeds bounded output cap.")
    return raw
