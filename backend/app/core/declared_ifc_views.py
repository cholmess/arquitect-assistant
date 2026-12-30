"""Local experimental source-view evidence, not a drawing compiler or designer.

One exact source, one ordinary bounded geometry pass for explicit views. A
separate existing authored-membership worker supplies the complete population
and direct-storey identities. Filter only returned source-bound occurrences;
never rewrite IFC, duplicate its name, infer discipline, or expand worker caps.
"""
from collections import Counter
import math
import re

from app.core import drawing_production_work_order as work, plan_compiler as compiler, space_membership_worklist
from app.core.cad_revision import proposal_id
from app.core.large_specialty import GUID

INVENTORY="declared-ifc-source-view-inventory/v1"
DECLARATION="declared-ifc-source-views/v1"
PROOF="declared-ifc-source-view-proof/v1"
MAX_JSON=2*1024*1024
MAX_DECLARATION=512*1024
MAX_ELEMENTS=3500
MAX_VIEWS=8
MAX_SEGMENTS=100000
MAX_TRIANGLES=500000
IDENTITY=("step_id","guid","type")
TOKEN=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z",re.ASCII)
LIMITATIONS=[
    "One exact ordinary-size IFC source; explicit unique direct-storey membership only. No inferred classes, discipline, source selection, room membership or level by name.",
    "The existing bounded ordinary worker extracts the whole source for all declared cuts/bands once; this prototype filters the returned identities, not native iterator input. Excluded objects may still consume worker resources.",
    "Section = mesh/plane intersection; projection = clipped mesh silhouette inside the declared SI Z band ending at the reference plane. Neither proves whole object below plane, visibility, design, installations, dimensions, alignment or full-level coverage.",
    "Read-only evidence of selected endpoint sets and omissions. No editable drawing/PDF, titleblock, issue, professional approval, authorship authentication or submission."
]
require=work.require


def ident(row):
    return {k:row[k] for k in IDENTITY}


def hash_rows(rows):
    return proposal_id(rows)


def _source(name,blob):
    require(isinstance(blob,bytes) and work.token(name) and compiler.valid_name(name) and 0<len(blob)<=compiler.MAX_FILE,"Exact ordinary IFC file required.")
    return {"name":name,**work.ident(blob)}


def inventory(name,blob):
    source=_source(name,blob)
    r=space_membership_worklist.read(name,blob,source["sha256"])
    require(r["source"]=={"filename":name,"sha256":source["sha256"]} and r["source_step_identity_inventory_verified"] is True
            and r["geometry_evaluated"] is False and r["model_scope"]["model_elements"]<=MAX_ELEMENTS,
            "Source membership population or ordinary geometry cap not verified.")
    members={};floors=[]
    def add(row,scope,storey=None):
        key=row["step_id"];require(type(key) is int and key>0 and key not in members,"Duplicate or invalid source STEP member.")
        item={**ident(row),"identity_unique":row["identity_unique"],"representation_declared":row["representation_declared"],
              "membership":scope,"storey":storey}
        if "containment_relationship" in row:item["containment_relationship"]=row["containment_relationship"]
        if scope=="unresolved":item["reason"]=row["reason"]
        members[key]=item
    for floor in r["storeys"]:
        floor_id={"step_id":floor["step_id"],"guid":floor["guid"]}
        eligible=(floor["guid_unique"] is True and floor["terminal_storey_guard"]["status"]=="unique_terminal_storey_boundary"
                  and isinstance(floor["placement_origin_m"],list) and len(floor["placement_origin_m"])==3
                  and all(compiler.finite(v) for v in floor["placement_origin_m"]))
        floors.append({**floor_id,"name":floor["name"],"placement_origin_m":floor["placement_origin_m"],
                       "raw_elevation":floor["raw_elevation"],"eligible_explicit_direct_storey":eligible,
                       "direct_members":len(floor["direct_storey_members_unassigned_to_space"])})
        for row in floor["direct_storey_members_unassigned_to_space"]:add(row,"unique_direct_storey",floor_id)
    for room in r["spaces"]:
        floor=room["ancestry"].get("storey")
        for row in room["source_direct_members"]:
            add(row,"space_member_not_admitted",{"step_id":floor["step_id"],"guid":floor["guid"]} if floor else None)
    for row in r["unresolved_elements"]:add(row,"unresolved")
    require(len(members)==r["model_scope"]["model_elements"]==r["counts"]["accounted_elements"],"Incomplete original source element population.")
    report={"schema":INVENTORY,"status":"explicit_occurrence_choices_required","source":source,
            "ifc_schema":r["ifc_schema"],"source_step_entities":r["source_step_entities"],"unit_evidence":r["unit_evidence"],
            "membership_worklist_sha256":r["worklist_sha256"],"storeys":floors,
            "nonopening_elements":[members[k] for k in sorted(members)],
            "counts":{"nonopening_elements":len(members),"opening_elements_excluded":r["model_scope"]["excluded_opening_elements"],
                      "membership":dict(sorted(Counter(m["membership"] for m in members.values()).items()))},
            "geometry_evaluated":False,"selection_inferred":False,"professional_approval":False,"limitations":LIMITATIONS}
    report["inventory_sha256"]=proposal_id(report)
    raw=work.canonical(report);require(len(raw)<=MAX_JSON,"View inventory exceeds local report limit.")
    return raw


def _validate(inv,raw):
    c=work.decode(raw,MAX_DECLARATION)
    require(work.exact(c,("schema","source","inventory_sha256","frame_declaration","views")) and c["schema"]==DECLARATION
            and c["source"]==inv["source"] and c["inventory_sha256"]==inv["inventory_sha256"],"Declaration not bound to exact source inventory.")
    frame=c["frame_declaration"]
    require(work.exact(frame,("reference","confirm_project_si_coordinates_no_transform")) and frame["confirm_project_si_coordinates_no_transform"] is True
            and isinstance(frame["reference"],str) and 0<len(frame["reference"].strip())<=250 and frame["reference"].isprintable(),
            "Explicit SI project-frame/no-transform declaration required.")
    views=c["views"];require(isinstance(views,list) and 1<=len(views)<=MAX_VIEWS,"Declare 1–8 bounded source views.")
    floors={f["step_id"]:f for f in inv["storeys"]};members={r["step_id"]:r for r in inv["nonopening_elements"]}
    ids=set()
    for v in views:
        require(work.exact(v,("view_id","declared_role","storey","mode","plane_z","band_bottom","band_top","selected_occurrences"))
                and isinstance(v["view_id"],str) and TOKEN.fullmatch(v["view_id"]) and v["view_id"].casefold() not in ids
                and isinstance(v["declared_role"],str) and TOKEN.fullmatch(v["declared_role"]),
                "View ID and role must be explicit and unique by ID.")
        ids.add(v["view_id"].casefold())
        s=v["storey"]
        require(work.exact(s,("step_id","guid")) and type(s["step_id"]) is int and isinstance(s["guid"],str) and GUID.fullmatch(s["guid"]),
                "Exact storey GUID/STEP required; names are not selection.")
        f=floors.get(s["step_id"])
        require(f and f["guid"]==s["guid"] and f["eligible_explicit_direct_storey"],"Storey identity is absent or ambiguous.")
        z,lo,hi=(v[k] for k in ("plane_z","band_bottom","band_top"))
        require(all(compiler.finite(x) for x in (z,lo,hi)) and lo<hi and hi-lo<=20
                and ((v["mode"]=="section" and lo<z<hi) or (v["mode"]=="projection" and z==hi)),
                "Explicit absolute SI section plane or projection band ending at reference plane required.")
        rows=v["selected_occurrences"];require(isinstance(rows,list) and 1<=len(rows)<=MAX_ELEMENTS,"Choose exact source occurrences explicitly.")
        seen=set()
        for row in rows:
            require(work.exact(row,IDENTITY) and type(row["step_id"]) is int and isinstance(row["guid"],str) and GUID.fullmatch(row["guid"])
                    and isinstance(row["type"],str) and row["step_id"] not in seen,"Invalid or repeated occurrence declaration.")
            m=members.get(row["step_id"])
            require(m and ident(m)==row and m["identity_unique"] is True and m["membership"]=="unique_direct_storey" and m["storey"]==s,
                    "Selected occurrence does not reproduce exact unique direct-storey GUID/STEP/class.")
            seen.add(row["step_id"])
    return c,members


def _point(p):
    require(isinstance(p,list) and len(p)==2 and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e7 for x in p),
            "Invalid projected endpoint.")
    return tuple(0.0 if x==0 else x for x in p)


def _geometry_rows(result,members,ifc_schema,mode):
    require(work.exact(result,("schema","input_elements","input_rooms","triangles","coordinates","elements","omitted","segments","rooms","room_omissions"))
            and isinstance(result["elements"],list) and isinstance(result["omitted"],list)
            and result["schema"]==ifc_schema and type(result["input_elements"]) is int and result["input_elements"]==len(members)
            and type(result["input_rooms"]) is int and result["input_rooms"]==0
            and result["rooms"]==[] and result["room_omissions"]==[] and result["coordinates"]=="IFC project world coordinates in SI metres, not map/geographic registration"
            and type(result["triangles"]) is int and 0<=result["triangles"]<=MAX_TRIANGLES
            and type(result["segments"]) is int and 0<=result["segments"]<=MAX_SEGMENTS,
            "Geometry worker population/coordinate/cap mismatch.")
    actual={};total=0;coplanar_total=0
    for row in result["elements"]:
        require(work.exact(row,(*IDENTITY,"segments","coplanar_faces_skipped")) and type(row["step_id"]) is int
                and row["step_id"] in members and row["step_id"] not in actual and ident(row)==ident(members[row["step_id"]])
                and members[row["step_id"]]["representation_declared"] is True
                and type(row["coplanar_faces_skipped"]) is int and 0<=row["coplanar_faces_skipped"]<=result["triangles"]
                and (mode=="section" or row["coplanar_faces_skipped"]==0) and result["triangles"]>0,
                "Geometry identity does not reproduce source inventory.")
        require(isinstance(row["segments"],list) and 0<len(row["segments"])<=MAX_SEGMENTS-total,"Invalid geometry segment population.")
        segments=[]
        for line in row["segments"]:
            require(isinstance(line,list) and len(line)==2,"Malformed geometry segment.")
            a,b=map(_point,line);require(a!=b,"Degenerate geometry segment.")
            segments.append(tuple(sorted((a,b))))
        total+=len(segments);coplanar_total+=row["coplanar_faces_skipped"]
        require(len(set(segments))==len(segments),"Duplicate segments within source occurrence.")
        actual[row["step_id"]]=("emitted",len(segments),hash_rows(sorted(segments)),row["coplanar_faces_skipped"])
    reasons={"no_representation","unsupported_geometry","coplanar_or_outside_cut","outside_or_no_section","kernel_no_output"}
    for row in result["omitted"]:
        require(work.exact(row,(*IDENTITY,"reason")) and type(row["step_id"]) is int and row["step_id"] in members
                and row["step_id"] not in actual and ident(row)==ident(members[row["step_id"]]) and row["reason"] in reasons and (mode=="section" or row["reason"]!="coplanar_or_outside_cut")
                and ((row["reason"]=="no_representation")== (members[row["step_id"]]["representation_declared"] is False)),
                "Omission identity or reason does not reproduce source inventory.")
        actual[row["step_id"]]=("omitted",row["reason"])
    require(set(actual)==set(members) and total==result["segments"] and coplanar_total<=result["triangles"],"Geometry result does not account for the complete source element population.")
    return actual,total


def prepare(name,blob,inventory_raw,declaration_raw):
    source=_source(name,blob)
    inv=work.decode(inventory_raw,MAX_JSON)
    require(isinstance(inv,dict) and inv.get("schema")==INVENTORY and inv.get("source")==source and
            inv.get("inventory_sha256")==proposal_id({k:v for k,v in inv.items() if k!="inventory_sha256"}),
            "Source or inventory changed.")
    # A self-hash is not authenticity. Replay the actual original source before
    # any geometry, then validate every explicit occurrence against it.
    require(inventory(name,blob)==inventory_raw,"Source inventory bytes changed or are fabricated.")
    c,members=_validate(inv,declaration_raw)
    views=[{"mode":v["mode"],"z":v["plane_z"],"bottom":v["band_bottom"],"top":v["band_top"]} for v in c["views"]]
    payload=compiler.geometry(blob,{"views":views,"include_rooms":False,"bound_view_evidence":True})
    require(work.exact(payload,("schema","source_sha256","views")) and payload["schema"]=="ifc-bound-geometry-views/v1"
            and payload["source_sha256"]==source["sha256"] and isinstance(payload["views"],list) and len(payload["views"])==len(views),
            "Bounded geometry response does not match exact source and view inventory.")
    proved=[];geometry_by_view={};total=0;triangles=None
    for index,(v,bound) in enumerate(zip(c["views"],payload["views"])):
        require(work.exact(bound,("index","request","result","result_sha256","binding_sha256")) and type(bound["index"]) is int and bound["index"]==index
                and work.canonical(bound["request"])==work.canonical(views[index])
                and work.digest(bound["result_sha256"]) and bound["result_sha256"]==proposal_id(bound["result"])
                and bound["binding_sha256"]==proposal_id({"source_sha256":source["sha256"],**{k:bound[k] for k in ("index","request","result_sha256")}}),
                "Geometry result is not bound to the exact ordered view request.")
        r=bound["result"];actual,count=_geometry_rows(r,members,inv["ifc_schema"],v["mode"]);total+=count
        require(total<=MAX_SEGMENTS and (triangles is None or triangles==r["triangles"]),"Aggregate geometry cap or one-pass triangle evidence mismatch.")
        triangles=r["triangles"];selected=[];excluded=[];wanted={x["step_id"] for x in v["selected_occurrences"]}
        geometry_by_view[v["view_id"]]=[row for row in r["elements"] if row["step_id"] in wanted]
        for step,m in sorted(members.items()):
            if step not in wanted:
                reason=("not_explicitly_selected" if m["membership"]=="unique_direct_storey" and m["storey"]==v["storey"]
                        else "other_direct_storey" if m["membership"]=="unique_direct_storey" else m["membership"])
                excluded.append({**ident(m),"reason":reason})
                continue
            a=actual[step]
            row={**ident(m),"containment_relationship":m["containment_relationship"],"result":a[0],
                 "source_sha256":source["sha256"]}
            if a[0]=="emitted":row.update(segment_count=a[1],endpoint_multiset_sha256=a[2],coplanar_faces_skipped=a[3])
            else:row.update(reason=a[1],segment_count=0)
            selected.append(row)
        counts={"selected_occurrences":len(selected),"emitted_occurrences":sum(row["result"]=="emitted" for row in selected),
                "omitted_occurrences":sum(row["result"]=="omitted" for row in selected),"excluded_nonopening_occurrences":len(excluded),
                "selected_segments":sum(row["segment_count"] for row in selected),"worker_whole_source_segments":count,
                "excluded_by_reason":dict(sorted(Counter(row["reason"] for row in excluded).items())),
                "excluded_by_class":dict(sorted(Counter(row["type"] for row in excluded).items()))}
        status=("no_selected_geometry_emitted" if not counts["emitted_occurrences"] else
                "some_selected_occurrences_omitted" if counts["omitted_occurrences"] else "each_selected_occurrence_has_segments")
        proved.append({"view":v,"status":status,"counts":counts,"selected":selected,"excluded_identity_sha256":hash_rows(excluded),"worker_view_result_sha256":bound["result_sha256"],"worker_view_binding_sha256":bound["binding_sha256"]})
    result={"schema":PROOF,"status":"selected_geometry_evidence_review_required","source":source,
            "source_inventory_raw":work.ident(inventory_raw),"declaration_raw":work.ident(declaration_raw),"frame_declaration":c["frame_declaration"],
            "views":proved,"worker_scope":{"whole_source_nonopening_elements":len(members),"whole_source_triangles":triangles,
            "aggregate_whole_source_segments":total,"opening_elements_excluded":inv["counts"]["opening_elements_excluded"],
            "selected_only_native_extraction":False},"source_identities_rechecked":True,"selection_inferred":False,
            "drawing_written":False,"professional_approval":False,"alignment_verified":False,"limitations":LIMITATIONS}
    result["proof_sha256"]=proposal_id(result)
    raw=work.canonical(result);require(len(raw)<=MAX_JSON,"View proof exceeds local report limit.")
    return raw,geometry_by_view


def prove(name,blob,inventory_raw,declaration_raw):
    return prepare(name,blob,inventory_raw,declaration_raw)[0]
