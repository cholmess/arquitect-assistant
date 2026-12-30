"""Read-only register comparing two exact independently replayed typed native plans.

No artifact generation, reuse, assembly, authority, geometry outside selection,
or cross-frame transformation. Endpoint observations are not visual equivalence.
"""
from collections import Counter, defaultdict
import math
import json
import os
from pathlib import Path
import sys
from app.core import declared_ifc_native as native, drawing_production_work_order as work
from app.core.ifc_runtime import IFCWorkerError,_capture_worker,kernel_slot

PAIRING = "mixed-native-plan-pairing/v1"
REPORT = "mixed-native-plan-revision-register/v1"
MAX_PAIRING = 32 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_REPORT = 8 * 1024 * 1024
CAPS = {"source":native.compiler.MAX_FILE,"inventory":native.views.MAX_JSON,
        "declaration":native.views.MAX_DECLARATION,"template":native.MAX_DXF,
        "recipe":native.MAX_RECIPE,"plan":native.MAX_PLAN}
LIMITATIONS = [
    "Two exact typed native first-draft plans independently replayed against original source, inventory, declaration, template and recipe. No archive or emitted artifact inspected, generated, reused, retired or assembled.",
    "Pairing and common project frame are explicit human declarations, not authenticated identity, independent orientation/georegistration, alignment or intent. No coordinate transformations, matching by names/locations or engineering inference.",
    "Independently re-read the selected original storeys' bounded local placement chains: observed SI origin, upright XY and rotation only. Changed or unverified/nonupright placements abstain; equality of this limited witness is not source frame or georegistration verification.",
    "Only exact globally unique authored occurrence GUID and identical IFC class within comparable explicitly paired direct-storey scopes may match; STEP IDs are source-local evidence, not cross-revision identity.",
    "Endpoint hashes compare only emitted 2D selected native projection/section segments; omission never means geometry unchanged. Excluded identities/counts do not prove omitted geometry, visual fidelity, model equality or full-level coverage.",
    "Labels, context, presentation, titleblock and revision declarations are reported separately from endpoint comparison. Equal selected endpoints do not imply unchanged DXF/PDF bytes, appearance, sheet contents or technical design.",
    "A new current typed draft must be separately produced and professionally reviewed; no authorization, professional approval, native reissue compatibility, issuance or submission."
]
require=work.require


def pairing_inputs(raw):
    p=work.decode(raw,MAX_PAIRING)
    require(work.exact(p,("schema","prior_plan","current_plan","confirm_same_project_frame_no_transform","view_pairs"))
            and p["schema"]==PAIRING and p["confirm_same_project_frame_no_transform"] is True,
            "Explicit same-project no-transform pairing declaration required.")
    for side in ("prior_plan","current_plan"):
        i=p[side]
        require(work.exact(i,("bytes","sha256")) and type(i["bytes"]) is int and 0<i["bytes"]<=native.MAX_PLAN
                and work.digest(i["sha256"]),"Exact prior/current plan identities required.")
    pairs=p["view_pairs"]
    require(isinstance(pairs,list) and 1<=len(pairs)<=native.views.MAX_VIEWS
            and all(work.exact(x,("prior_view_id","current_view_id")) and isinstance(x["prior_view_id"],str)
                    and isinstance(x["current_view_id"],str) and native.views.TOKEN.fullmatch(x["prior_view_id"])
                    and native.views.TOKEN.fullmatch(x["current_view_id"]) for x in pairs),
            "Explicit nonempty bounded view pairs required.")
    require(all(len({x[k].casefold() for x in pairs})==len(pairs) for k in ("prior_view_id","current_view_id")),
            "View pairing must be one-to-one; no duplicate or automatic join.")
    return p


def bundle_inputs(b):
    require(work.exact(b,(*CAPS,"source_name","template_name")) and all(isinstance(b[k],bytes) and 0<len(b[k])<=cap for k,cap in CAPS.items()),
            "Exact six original typed bundle files within ordinary limits required.")
    c,_,_,_=native.recipe_inputs(b["source_name"],b["source"],b["inventory"],b["declaration"],b["template"],b["recipe"])
    require(b["template_name"]==c["native_template"]["name"],"Exact native template basename changed.")
    p=work.decode(b["plan"],native.MAX_PLAN)
    require(isinstance(p,dict) and p.get("schema") in (native.PLAN,native.TAG_PLAN)
            and p.get("status")=="ready_for_exact_native_draft_confirmation" and p.get("blockers")==[]
            and p.get("confirmation_sha256")==native.proposal_id({k:v for k,v in p.items() if k!="confirmation_sha256"})
            and p.get("source")==c["source"] and p.get("native_template")==c["native_template"]
            and p.get("recipe_raw")==work.ident(b["recipe"]) and p.get("inventory_raw")==work.ident(b["inventory"])
            and p.get("declaration_raw")==work.ident(b["declaration"]),"Unblocked exact native plan and original identities required.")
    return p


def _replay(b,p):
    # This is only a replay of the exact hash, NOT a human execution confirmation.
    verified,prepared=native.confirmed(b["source_name"],b["source"],b["inventory"],b["declaration"],b["template"],b["recipe"],
                                       b["plan"],p["confirmation_sha256"])
    del prepared
    inv=work.decode(b["inventory"],native.views.MAX_JSON)
    return verified,inv


def _number(v):
    return type(v) in (int,float) and math.isfinite(v)


def _origin(inv,storey):
    rows=[r for r in inv["storeys"] if r["guid"]==storey["guid"]]
    if len(rows)!=1 or rows[0]["step_id"]!=storey["step_id"] or rows[0]["eligible_explicit_direct_storey"] is not True:
        return None
    xyz=rows[0]["placement_origin_m"]
    return xyz if isinstance(xyz,list) and len(xyz)==3 and all(_number(x) for x in xyz) else None


def _eq(a,b):
    # All values come from replayed proof. Compare nested structures via
    # canonical bytes except exact numbers in geometrical scope, where 1=1.0.
    return work.canonical(a)==work.canonical(b)


def _unit_semantics(unit):
    # Replay validates the exact unit record. Ignore only documented source-
    # local STEP reference fields, not the unit class/prefix/conversion values.
    local_ids={"assignment_step_id","unit_step_id","dimensions_step_id","conversion_factor_step_id","component_unit_step_id"}
    value={k:v for k,v in unit.items() if k not in local_ids}
    if "conversion_chain" in value:
        value["conversion_chain"]=[{k:v for k,v in r.items() if k not in local_ids} for r in value["conversion_chain"]]
    return value


def _placement_witness(bundle, inv, paired_views):
    """Independently inspect actual selected original placements, no meshes.
    Failure is explicit missing evidence, never a presumed common orientation.
    """
    wanted={v["storey"]["step_id"]:v["storey"] for v in paired_views}
    rows=[wanted[k] for k in sorted(wanted)]
    request={"source":inv["source"],"storeys":rows,"ifc_schema":inv["ifc_schema"],
             "source_step_entities":inv["source_step_entities"],"unit_evidence":inv["unit_evidence"]}
    try:
        options=json.dumps(request,ensure_ascii=True,separators=(",",":"),allow_nan=False)
        require(len(options)<=16*1024,"Placement witness request cap exceeded.")
        cmd=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("mixed_plan_storey_placement_worker.py")),str(os.getpid()),options]
        with kernel_slot():
            response=_capture_worker(cmd,bundle["source"],50,128*1024+1)
        require(response[:1]==b"J","Placement witness unavailable.")
        r=work.decode(bytes(response[1:]),128*1024)
        require(work.exact(r,("schema","source","ifc_schema","unit_evidence_sha256","storeys","geometry_evaluated","alignment_verified","witness_sha256"))
                and r["schema"]=="mixed-native-storey-placement-witness/v1" and r["source"]==inv["source"]
                and r["ifc_schema"]==inv["ifc_schema"] and r["unit_evidence_sha256"]==native.proposal_id(inv["unit_evidence"])
                and r["geometry_evaluated"] is False and r["alignment_verified"] is False
                and r["witness_sha256"]==native.proposal_id({k:v for k,v in r.items() if k!="witness_sha256"})
                and isinstance(r["storeys"],list) and len(r["storeys"])==len(rows),"Placement witness contradicted source.")
        records={}
        for a,b in zip(r["storeys"],rows):
            require(work.exact(a,("step_id","guid","placement")) and type(a["step_id"]) is int and isinstance(a["guid"],str)
                    and {k:a[k] for k in ("step_id","guid")}==b,
                    "Placement witness storey changed.")
            p=a["placement"]
            if p.get("status")!="explicit_local_chain":
                require(work.exact(p,("status",)) and p["status"] in ("unit_unresolved","missing","unsupported_or_invalid_placement"),"Invalid placement witness status.")
                records[a["step_id"]]=None;continue
            require(work.exact(p,("status","origin_m","upright_xy","rotation_deg","chain")) and p["origin_m"]==_origin(inv,b)
                    and isinstance(p["origin_m"],list) and len(p["origin_m"])==3 and all(_number(v) for v in p["origin_m"])
                    and type(p["upright_xy"]) is bool and ((p["upright_xy"] and _number(p["rotation_deg"]) and abs(p["rotation_deg"])<=180)
                     or (not p["upright_xy"] and p["rotation_deg"] is None))
                    and isinstance(p["chain"],list) and 1<=len(p["chain"])<=64,"Placement witness origin or orientation changed.")
            require(all(work.exact(c,("local_placement_step_id","relative_placement_step_id","location_step_id","ref_direction_step_id","axis_step_id","ifc_default_axes"))
                        and all(type(c[k]) is int and c[k]>0 for k in ("local_placement_step_id","relative_placement_step_id","location_step_id"))
                        and all(c[k] is None or type(c[k]) is int and c[k]>0 for k in ("ref_direction_step_id","axis_step_id"))
                        and type(c["ifc_default_axes"]) is bool for c in p["chain"])
                    and len({c["local_placement_step_id"] for c in p["chain"]})==len(p["chain"]),"Invalid local placement chain witness.")
            records[a["step_id"]]=p
        return records,r["witness_sha256"]
    except (IFCWorkerError,ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError):
        # Replayed plans remain exact, but no orientation comparison is
        # permitted for either missing or contradictory placement evidence.
        return {},None


def _scope(p,inv,v,placements):
    return {"frame_declaration":p["geometry_proof"]["frame_declaration"],"storey":v["storey"],
            "storey_origin_m":_origin(inv,v["storey"]),"storey_placement_witness":placements.get(v["storey"]["step_id"]),"ifc_schema":inv["ifc_schema"],
            "unit_evidence_sha256":native.proposal_id(inv["unit_evidence"]),
            "unit_semantics_sha256":native.proposal_id(_unit_semantics(inv["unit_evidence"])),
            "declared_role":v["declared_role"],"mode":v["mode"],"plane_z":v["plane_z"],
            "band_bottom":v["band_bottom"],"band_top":v["band_top"]}


def _scope_reasons(a,b):
    reasons=[]
    if not _eq(a["frame_declaration"],b["frame_declaration"]):reasons.append("different_explicit_frame_declaration")
    if a["storey"]["guid"]!=b["storey"]["guid"]:reasons.append("different_authored_storey_guid")
    if a["storey_origin_m"] is None or b["storey_origin_m"] is None:reasons.append("storey_origin_unverified")
    elif a["storey_origin_m"]!=b["storey_origin_m"]:reasons.append("different_observed_storey_origin")
    pa,pb=a["storey_placement_witness"],b["storey_placement_witness"]
    if not pa or not pb or pa["upright_xy"] is not True or pb["upright_xy"] is not True:
        reasons.append("storey_orientation_unverified")
    elif pa["rotation_deg"]!=pb["rotation_deg"] and abs(pa["rotation_deg"]-pb["rotation_deg"])!=360:
        reasons.append("different_observed_storey_orientation")
    for key in ("ifc_schema","unit_semantics_sha256","declared_role","mode"):
        if a[key]!=b[key]:reasons.append("different_"+key)
    for key in ("plane_z","band_bottom","band_top"):
        if not (_number(a[key]) and _number(b[key]) and a[key]==b[key]):reasons.append("different_"+key)
    return reasons


def _index(inv):
    byguid=defaultdict(list)
    for item in inv["nonopening_elements"]:byguid[item["guid"]].append(item)
    return byguid


def _other_inventory(index,guid,kind):
    rows=index.get(guid,[])
    if not rows:return {"status":"guid_not_observed_in_nonopening_inventory"}
    if len(rows)!=1 or rows[0]["identity_unique"] is not True:return {"status":"ambiguous_guid_no_match"}
    r=rows[0]
    return {"status":"unique_same_class_not_selected" if r["type"]==kind else "guid_observed_different_class_no_match",
            **{k:r[k] for k in ("guid","type","step_id","membership","storey")}}


def _selected(row,index):
    hits=index.get(row["guid"],[])
    require(len(hits)==1 and hits[0]["identity_unique"] is True
            and native.views.ident(hits[0])==native.views.ident(row),
            "Selected occurrence lacks globally unique authored GUID/class in replayed inventory.")
    return {k:row[k] for k in ("guid","type","step_id","result","segment_count","containment_relationship",
                               "endpoint_multiset_sha256","coplanar_faces_skipped","reason") if k in row}


def _labels(sheet):
    # Plan labels are already checked against exact selected globally unique
    # authored Tags; don't compare source SHA, source-local STEP or view ID as text.
    out={}
    for row in sheet.get("literal_tag_labels",[]):
        ident=row["occurrence"];key=(ident["guid"],ident["type"])
        require(key not in out,"Duplicate selected label after plan replay.")
        out[key]={"occurrence":ident,**{k:row[k] for k in ("tag","tag_utf8_sha256","placement","emitted_bbox_m","anchor_m","height_m")}}
    return out


def _label_comparison(old,new):
    if old is None and new is None:return None
    if old is None:return {"status":"current_label_declaration_only","prior":None,"current":new}
    if new is None:return {"status":"prior_label_declaration_only","prior":old,"current":None}
    fields=("tag","tag_utf8_sha256","placement","emitted_bbox_m","anchor_m","height_m")
    changed=[k for k in fields if not _eq(old[k],new[k])]
    return {"status":"label_evidence_differs" if changed else "same_observed_label_evidence",
            "changed_fields":changed,"prior":old,"current":new}


def _presentation(p,q,s,t):
    # Independently compare declared metadata/presentation; source-tagged
    # hashes include source SHA and are not cross-revision geometry evidence.
    a={"paper":p["paper"],"scale":p["scale"],"palette_role":s["palette_role"],"sheet_metadata":s["sheet_metadata"],
       "template":p["native_template"],"titleblock_spec_sha256":native.proposal_id(p["native_titleblock"]),
       "extent_m":s["extent_m"],"native_component":s["native_component"],"planned_paths":s["paths"]}
    b={"paper":q["paper"],"scale":q["scale"],"palette_role":t["palette_role"],"sheet_metadata":t["sheet_metadata"],
       "template":q["native_template"],"titleblock_spec_sha256":native.proposal_id(q["native_titleblock"]),
       "extent_m":t["extent_m"],"native_component":t["native_component"],"planned_paths":t["paths"]}
    changed=[k for k in a if not _eq(a[k],b[k])]
    return {"changed_components":changed,
            "sheet_metadata_changed_fields":[k for k in sorted(set(a["sheet_metadata"])|set(b["sheet_metadata"]))
                                             if not _eq(a["sheet_metadata"].get(k),b["sheet_metadata"].get(k))],
            "native_component_changed_fields":[k for k in sorted(set(a["native_component"])|set(b["native_component"]))
                                               if not _eq(a["native_component"].get(k),b["native_component"].get(k))],
            "prior":a,"current":b}


def _compare_pair(p,q,inv,j,w,x,s,t,index,other,placements,other_placements):
    a,b=_scope(p,inv,w["view"],placements),_scope(q,j,x["view"],other_placements)
    reasons=_scope_reasons(a,b)
    result={"prior_view_id":w["view"]["view_id"],"current_view_id":x["view"]["view_id"],
            "scope_status":"comparison_abstained_scope" if reasons else "explicit_scope_comparable_for_selected_endpoints",
            "scope_abstention_reasons":reasons,"prior_scope":a,"current_scope":b,
            "prior_counts":w["counts"],"current_counts":x["counts"],
            "prior_excluded_identity_sha256":w["excluded_identity_sha256"],"current_excluded_identity_sha256":x["excluded_identity_sha256"],
            "excluded_geometry_compared":False,"presentation":_presentation(p,q,s,t),
            "prior_label_count":len(s.get("literal_tag_labels",[])),"current_label_count":len(t.get("literal_tag_labels",[])),
            "prior_context_view_ids":s["context_view_ids"],"current_context_view_ids":t["context_view_ids"]}
    if reasons:
        return {**result,"selected_comparison_performed":False,"selected_rows":[],"selected_status_counts":{}}
    old={};new={}
    for rows,idx,d in ((w["selected"],index,old),(x["selected"],other,new)):
        for row in rows:
            key=(row["guid"],row["type"])
            require(key not in d,"Duplicate selected GUID/class after replay.")
            d[key]=_selected(row,idx)
    ol,nl=_labels(s),_labels(t)
    rows=[]
    for key in sorted(set(old)|set(new)):
        prev,cur=old.get(key),new.get(key)
        row={"guid":key[0],"type":key[1],"prior":prev,"current":cur}
        if prev is None:
            row.update(status="current_selection_only",other_inventory=_other_inventory(index,*key),endpoint_comparison_performed=False)
        elif cur is None:
            row.update(status="prior_selection_only",other_inventory=_other_inventory(other,*key),endpoint_comparison_performed=False)
        elif prev["result"]=="emitted" and cur["result"]=="emitted":
            same=prev["endpoint_multiset_sha256"]==cur["endpoint_multiset_sha256"] and prev["segment_count"]==cur["segment_count"]
            row.update(status="same_observed_selected_endpoints" if same else "changed_observed_selected_endpoints",
                       endpoint_comparison_performed=True)
        else:
            status=("omission_to_emitted" if prev["result"]=="omitted" and cur["result"]=="emitted" else
                    "emitted_to_omission" if prev["result"]=="emitted" and cur["result"]=="omitted" else
                    "both_omitted_reason_changed" if prev["reason"]!=cur["reason"] else "both_omitted_same_reason")
            row.update(status=status,endpoint_comparison_performed=False)
        label=_label_comparison(ol.get(key),nl.get(key))
        if label is not None:row["label_observation"]=label
        rows.append(row)
    return {**result,"selected_comparison_performed":True,"selected_rows":rows,
            "selected_status_counts":dict(sorted(Counter(r["status"] for r in rows).items()))}


def _context(row,pairs,reverse,by_pair):
    old=row["prior_context_view_ids"];new=row["current_context_view_ids"]
    unmapped_old=[v for v in old if v not in pairs]
    unmapped_new=[v for v in new if v not in reverse]
    mapped=[pairs[v] for v in old if v in pairs]
    matched=[{"prior_view_id":v,"current_view_id":pairs[v],"scope_status":by_pair[v]["scope_status"],
              "selected_status_counts":by_pair[v]["selected_status_counts"]}
             for v in old if v in pairs and pairs[v] in new]
    return {"status":"context_pairing_incomplete" if unmapped_old or unmapped_new else
              "same_declared_context_pairing_order" if mapped==new else "declared_context_pairing_order_or_selection_changed",
            "prior_unpaired_context_view_ids":unmapped_old,"current_unpaired_context_view_ids":unmapped_new,
            "paired_context_observations":matched,"any_paired_context_scope_abstained":any(x["scope_status"]=="comparison_abstained_scope" for x in matched),"context_sheet_content_equivalence_verified":False}


def _inputs_record(b,p,witness_sha):
    return {"source":p["source"],"inventory":work.ident(b["inventory"]),"declaration":work.ident(b["declaration"]),
            "template":p["native_template"],"recipe":work.ident(b["recipe"]),"plan":work.ident(b["plan"]),
            "plan_schema":p["schema"],"plan_confirmation_sha256":p["confirmation_sha256"],
            "geometry_proof_sha256":p["geometry_proof"]["proof_sha256"],"storey_placement_witness_sha256":witness_sha,"exact_plan_reproduced":True}


def compare(prior,current,pairing_raw):
    pairing=pairing_inputs(pairing_raw)
    require(all(isinstance(b,dict) and all(isinstance(b.get(k),bytes) for k in CAPS) for b in (prior,current))
            and sum(len(b[k]) for b in (prior,current) for k in CAPS)+len(pairing_raw)<=MAX_TOTAL,
            "Combined exact input bytes exceed 64 MiB.")
    a,b=bundle_inputs(prior),bundle_inputs(current)
    require(pairing["prior_plan"]==work.ident(prior["plan"]) and pairing["current_plan"]==work.ident(current["plan"]),
            "View pairing not bound to exact prior/current plan bytes.")
    aid={s["view_id"] for s in a["sheets"]};bid={s["view_id"] for s in b["sheets"]}
    pairs={x["prior_view_id"]:x["current_view_id"] for x in pairing["view_pairs"]}
    reverse={v:k for k,v in pairs.items()}
    require(set(pairs)<=aid and set(reverse)<=bid,"Explicit pairing references absent view ID.")
    # Sequential exact plan replays using existing native workers and caps.
    p,inv=_replay(prior,a)
    q,j=_replay(current,b)
    pviews={v["view"]["view_id"]:v for v in p["geometry_proof"]["views"]};qviews={v["view"]["view_id"]:v for v in q["geometry_proof"]["views"]}
    ps={s["view_id"]:s for s in p["sheets"]};qs={s["view_id"]:s for s in q["sheets"]}
    index,other=_index(inv),_index(j)
    placements,witness_a=_placement_witness(prior,inv,[pviews[k]["view"] for k in pairs])
    other_placements,witness_b=_placement_witness(current,j,[qviews[v]["view"] for v in pairs.values()])
    rows=[_compare_pair(p,q,inv,j,pviews[k],qviews[v],ps[k],qs[v],index,other,placements,other_placements) for k,v in pairs.items()]
    by_pair={r["prior_view_id"]:r for r in rows}
    for r in rows:r["context_comparison"]=_context(r,pairs,reverse,by_pair)
    up=sorted(aid-set(pairs));uc=sorted(bid-set(reverse))
    report={"schema":REPORT,"status":"explicit_selected_revision_evidence_review_required",
            "pairing_raw":work.ident(pairing_raw),"pairing_declared_same_project_frame_no_transform":True,
            "prior":_inputs_record(prior,p,witness_a),"current":_inputs_record(current,q,witness_b),"view_pairs":rows,
            "unpaired_prior_view_ids":up,"unpaired_current_view_ids":uc,
            "counts":{"paired_views":len(rows),"comparable_selected_scope_pairs":sum(r["selected_comparison_performed"] for r in rows),
                      "scope_abstained_pairs":sum(not r["selected_comparison_performed"] for r in rows),
                      "unpaired_prior_views":len(up),"unpaired_current_views":len(uc)},
            "current_draft_separate_generation_and_review_required":True,"geometry_outside_selection_compared":False,
            "model_unchanged_verified":False,"sheet_bytes_unchanged_verified":False,"rendered_equivalence_verified":False,
            "alignment_verified":False,"source_replaced":False,"drawing_written":False,"archive_reissue_supported":False,
            "professional_approval":False,"authorship_authenticated":False,"submission_performed":False,
            "limitations":LIMITATIONS}
    report["report_sha256"]=native.proposal_id(report)
    raw=work.canonical(report);require(len(raw)<=MAX_REPORT,"Revision register exceeds 8 MiB output cap.")
    return raw
