"""Exact worklist reproduction and isolated authored-space subset geometry."""
import hashlib
import json
from pathlib import Path
import resource
import sys

# Reuse dedicated worker guard before heavy imports via lightweight equivalent.
import ctypes, os, signal
if __name__=="__main__":
    try:
        if not (sys.platform.startswith("linux") and len(sys.argv)==3 and sys.argv[1].isdigit()):raise ValueError()
        expected=int(sys.argv[1])
        if expected<=1 or os.getppid()!=expected:raise ValueError()
        if ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=expected:raise ValueError()
        resource.setrlimit(resource.RLIMIT_CPU,(75,75))
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except Exception:sys.exit(70)

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from app.core import large_specialty_worker as dedicated, selected_space_draft as api
from app.core.space_membership_worker import worklist
from app.core.space_membership_worklist import MAX_REPORT

require=dedicated.require


def select(report,config):
    require(report["worklist_sha256"]==config["worklist_sha256"],"Exact source worklist changed; reconfirm selection.")
    g=config["geometry_config"]
    known={r["step_id"]:r for r in report["spaces"]}
    target_steps=set();member_steps=set();refs=[]
    for r in config["spaces"]:
        row=known.get(r["step_id"])
        require(row is not None and row["guid"]==r["guid"] and row["identity_unique"],"Selected space is absent or ambiguous.")
        outcome=row["ancestry"]
        require(outcome["status"]=="unique_explicit_storey_ancestor"
                and (outcome["storey"]["step_id"],outcome["storey"]["guid"])==(g["storey_step_id"],g["storey_guid"]),
                "Selected space has unresolved or different storey ancestry.")
        require(row["source_direct_members"],"Selected space has no uniquely contained direct members.")
        target_steps.add(r["step_id"])
        member_steps.update(m["step_id"] for m in row["source_direct_members"])
        refs.append({"step_id":r["step_id"],"guid":r["guid"],"ancestry":outcome,
                     "exact_direct_member_count":len(row["source_direct_members"])})
    for unresolved in report["unresolved_elements"]:
        require(not any(d["target"] is not None and d["target"]["step_id"] in target_steps
                        for d in unresolved["containment_declarations"]),"Unresolved element containment targets a selected space.")
    return {"target_steps":target_steps,"member_steps":member_steps,"model_scope":report["model_scope"],
            "scope":{"request":config,"selected_space_evidence":refs,"policy":"explicit_direct_members_of_selected_spaces_only",
                     "surrounding_context_scope_included":False,"implicit_nested_space_members_included":False,
                     "geometry_clipped_to_space_boundary":False,"whole_space_coverage_verified":False,"source_membership_worklist_reproduced":True}}


def main():
    options=json.loads(sys.argv[2]);require(set(options)=={"filename","sha256","request"},"Invalid worker request.")
    config=api.validate(options["request"]);source={"filename":options["filename"],"sha256":options["sha256"]}
    raw=sys.stdin.buffer.read(api.draft.MAX_SOURCE+1)
    require(0<len(raw)<=api.draft.MAX_SOURCE and hashlib.sha256(raw).hexdigest()==source["sha256"],"Exact source SHA mismatch.")
    require(b"\x00" not in raw and raw.count(b"#")<=dedicated.MAX_MARKERS,"Source STEP markers exceed bound.")
    text=raw.decode("utf-8-sig");del raw
    require(text.lstrip().startswith("ISO-10303-21;") and text.rstrip().endswith("END-ISO-10303-21;"),"Only STEP text admitted.")
    declared=dedicated.declared_step_ids(text)
    import ifcopenshell
    model=ifcopenshell.file.from_string(text);del text
    parsed=model.wrapped_data.entity_names()
    require(len(parsed)==len(declared) and set(parsed)==declared,"Parsed STEP inventory differs.")
    step_count=len(declared);del declared,parsed
    report=worklist(model,source,step_count)
    require(len(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode())<=MAX_REPORT,
            "Source worklist exceeds report cap.")
    partial=select(report,config);del report
    raw=dedicated.extract(model,{"name":source["filename"],"source_sha256":source["sha256"],
                      "config":config["geometry_config"],"space_catalog":False},step_count,partial=partial)
    sys.stdout.buffer.write(b"Z"+raw)


if __name__=="__main__":
    try:main()
    except ValueError as exc:sys.stdout.buffer.write(b"E"+json.dumps({"error":str(exc)[:220]}).encode())
    except Exception:sys.stdout.buffer.write(b'E{"error":"Bounded selected-space draft unavailable."}')
