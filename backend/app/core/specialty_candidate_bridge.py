"""Source-reproduced, read-only unmatched-tag worklist for documentary drafts."""
import io,json,zipfile,os,struct,sys
from pathlib import Path
from app.core.ifc_runtime import _capture_worker,kernel_slot,IFCWorkerError
from app.core import ifc_cross_guid as cross,large_specialty_compare as specialty,release_ledger as ledger
from app.core.cad_revision import proposal_id

def require(ok,msg):
    if not ok:raise ValueError(msg)
def manifest(raw):
    # Only after specialty.compare has validated these identical archive bytes.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:return json.loads(z.read("manifest.json"))

def replay_source_membership(raw,m):
    # No IFC native parse in the coordinator; bounded stdin/stdout and
    # parent-death worker, metadata only. Never write input files or meshes.
    require(isinstance(raw,bytes) and 0<len(raw)<=cross.MAX_BYTES,"Bounded exact IFC source required.")
    meta=specialty.canonical(m)
    require(0<len(meta)<=specialty.MAX_PACKAGE,"Source membership manifest exceeds bounds.")
    payload=struct.pack("!I",len(meta))+meta+raw
    command=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("specialty_candidate_membership_worker.py")),str(os.getpid())]
    try:
        with kernel_slot():result=_capture_worker(command,payload,50,4096)
        data=json.loads(result[1:])
        if result[:1]==b"E" and isinstance(data,dict) and isinstance(data.get("error"),str):
            raise ValueError(data["error"])
        require(result[:1]==b"J" and data=={"status":"source_membership_exact"},"Unverified source membership worker response.")
    except (IFCWorkerError,UnicodeError,RecursionError,json.JSONDecodeError) as exc:
        raise ValueError("Source membership replay failed within bounds.") from exc

def spatial_matches(product,emitted,m):
    spatial=product["spatial"];storey=spatial.get("storey") or {}
    if spatial.get("status")!="explicit" or storey.get("identity_status")!="unique" or (storey.get("guid"),storey.get("step_id"))!=(m["config"]["storey_guid"],m["config"]["storey_step_id"]):return False
    refs=spatial.get("containment",[])
    if len(refs)!=1 or refs[0]["relation_step_id"]!=emitted["containment_relation_step_id"]:return False
    target=refs[0]["target"]
    if target.get("identity_status")!="unique":return False
    chain=spatial.get("storey_ancestry",[])
    if m["schema"]==specialty.DIRECT:
        return target.get("ifc_class")=="IfcBuildingStorey" and (target.get("guid"),target.get("step_id"))==(storey["guid"],storey["step_id"]) and not chain
    declared=emitted["containment_target"]
    if (target["guid"],target["step_id"],target["ifc_class"])!=(declared["guid"],declared["step_id"],declared["type"]):return False
    return chain==[{"relation_step_id":h["aggregation_relationship"]["step_id"],"from_step_id":h["child"]["step_id"],"to_step_id":h["parent"]["step_id"]} for h in emitted["aggregation_chain"]]

def bridge(before_name,before,after_name,after,before_package,after_package,candidate_blob,*,confirm_common_project_coordinates=False):
    require(isinstance(candidate_blob,bytes) and 0<len(candidate_blob)<=cross.MAX_REPORT,"Bounded source candidate report required.")
    declared=ledger.decode(candidate_blob)
    require(isinstance(declared,dict) and declared.get("schema")=="ifc-cross-guid-candidates/v1","Exact source candidate report required.")
    try:
        refs=declared["sources"];a,b,ia,ib,source_delta=cross._checked_sources(before_name,before,after_name,after,declared["scope_profile"],
            declared["common_coordinates_confirmed_in_original_ledger"],refs["baseline"]["register_sha256"],refs["current"]["register_sha256"],refs["comparison_sha256"])
        regenerated=cross._candidate_report(a,b,ia,ib,source_delta,declared["scope_profile"])
        require(specialty.canonical(regenerated)==specialty.canonical(declared),"Source candidate report does not reproduce exactly.")
    except (KeyError,TypeError,AttributeError,RecursionError) as e:raise ValueError("Invalid source candidate report.") from e
    comparison=specialty.compare(before_package,after_package,confirm_common_project_coordinates=confirm_common_project_coordinates)
    for side,src in (("previous",a),("current",b)):
        ref=comparison["references"][side]["source"]
        require(ref=={"filename":src["source_file"],"sha256":src["source_sha256"]},"Package source reference differs from reproduced IFC source.")
    ma,mb=manifest(before_package),manifest(after_package)
    replay_source_membership(before,ma);replay_source_membership(after,mb)
    old={r["guid"]:r for r in a["products"]};new={r["guid"]:r for r in b["products"]}
    pa={r["guid"]:r for r in ma["included"]};pb={r["guid"]:r for r in mb["included"]}
    observed={r["guid"]:r for r in comparison["guid_rows"]}
    pairs=[];excluded=[]
    for candidate in regenerated["candidates"]:
        p,q=candidate["before"],candidate["after"];left,right=p["guid"],q["guid"]
        op,np=pa.get(left),pb.get(right)
        if op is None or np is None:reason="not_emitted_in_both_declared_packages"
        elif observed.get(left,{}).get("status")!="only_observed_previous" or observed.get(right,{}).get("status")!="only_observed_current":
            reason="not_exclusively_observed_across_package_inventories"
        elif (op["step_id"],op["type"])!=(p["step_id"],p["ifc_class"]) or (np["step_id"],np["type"])!=(q["step_id"],q["ifc_class"]):
            reason="package_identity_does_not_match_source_candidate"
        elif not spatial_matches(old[left],op,ma) or not spatial_matches(new[right],np,mb):
            reason="source_membership_not_exactly_supported"
        else:
            pairs.append({"candidate_sha256":candidate["candidate_sha256"],"tag":candidate["tag"],
                          "before":{"guid":left,"step_id":p["step_id"],"ifc_class":p["ifc_class"],"emitted_segment_occurrences":op["segments"]},
                          "after":{"guid":right,"step_id":q["step_id"],"ifc_class":q["ifc_class"],"emitted_segment_occurrences":np["segments"]},
                          "status":"candidate_requires_human_review_not_geometry_equivalence"})
            continue
        excluded.append({"candidate_sha256":candidate["candidate_sha256"],"reason":reason})
    report={"schema":"specialty-source-tag-worklist/v1","status":"human_candidate_review_required","candidate_report_sha256":regenerated["candidate_report_sha256"],
            "package_comparison_sha256":comparison["comparison_sha256"],"scope":comparison["scope"],"references":comparison["references"],
            "source_scope_profile":regenerated["scope_profile"],"source_candidate_report_reproduced":True,"source_candidate_membership_rechecked":True,
            "counts":{"source_candidates":len(regenerated["candidates"]),"eligible_emitted_candidates":len(pairs),"excluded_candidates":len(excluded)},
            "candidates":pairs,"excluded":excluded,"automatic_identity_mapping":False,"cross_guid_geometry_comparison_performed":False,
            "previous_output_carried_forward":False,"source_geometry_replayed":False,"source_authorship_authenticated":False,"professional_approval":False,
            "limitations":["Exact source report independently reproduced; source catalog, units, STEP population and declared selected containment/ancestry metadata replayed against IFC originals, not source geometry or PDF visual representation.",
                           "Only exact unique Tag and class candidates observed separately in both package scopes. Human review required; no automatic mapping, creation/deletion, geometry equivalence, approval or carry-forward."]}
    report["worklist_sha256"]=proposal_id(report)
    return cross._bounded(report)
