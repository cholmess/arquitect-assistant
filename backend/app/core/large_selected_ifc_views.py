"""Experimental bounded Linux selected-occurrence geometry preparation.

Separate from ordinary native drawing and large full-storey drafts. The
isolated kernel is asked only for explicitly selected authored occurrences
in one view. Output is geometry preparation evidence, NOT a native drawing.
"""
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import struct
import sys

from app.core import drawing_production_work_order as work, large_specialty as dedicated
from app.core import space_membership_worklist, plan_compiler as compiler
from app.core.cad_revision import proposal_id
from app.core.ifc_runtime import IFCWorkerError, _capture_worker, kernel_slot
from app.core.large_selected_worker_errors import SelectedOperationFailure, WORKER_REJECTIONS

INVENTORY="large-selected-ifc-occurrence-inventory/v1"
DECLARATION="large-selected-ifc-view-declaration/v1"
WORKER="large-selected-ifc-geometry-worker/v1"
PLAN="large-selected-ifc-geometry-preparation/v1"
MAX_SOURCE=dedicated.MAX_SOURCE
MAX_INVENTORY=2*1024**2
MAX_DECLARATION=512*1024
MAX_PLAN=2*1024**2
MAX_REPLY=16*1024**2
MAX_ELEMENTS=10000
MAX_SELECTED=3500
MAX_TRIANGLES=500000
MAX_SEGMENTS=50000
MAX_STEP=2147483647
MAX_WALL=90
TOKEN=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z",re.ASCII)
CLASS=re.compile(r"Ifc[A-Za-z0-9]{1,100}\Z",re.ASCII)
IDENTITY=("step_id","guid","type")
MEMBERSHIP=("unique_direct_storey","unique_explicit_space_descendant")
OMISSIONS={"no_representation","unsupported_geometry","outside_declared_cut_or_band",
           "coplanar_or_no_section","no_extracted_segments","kernel_no_output"}
LIMITATIONS=[
 "Local experimental selected-occurrence geometry preparation only; neither ordinary native source-view plan nor a large full-storey draft.",
 "Exact unchanged IFC text and lexical STEP population, explicit unit and authored containment: unique direct storey or unique explicit IfcSpace aggregate ancestry. No inferred room or system membership.",
 "One declared view, no context or source duplication. Native iterator receives only selected represented occurrences. Internal kernel dependencies may still be evaluated; no complete level or excluded geometry coverage.",
 "Source coordinates in SI metres; section or clipped projection only, not whole-object geometry, visibility, installation design, quantities, alignment or professional authority.",
 "No native DXF/PDF/office stationery, archive, reissue, signing, approval or submission. Any native generation needs a separate verified workflow and explicit confirmation.",
]
require=work.require


def ident(row):
    return {k:row[k] for k in IDENTITY}


def _finite(v):
    return type(v) in (int,float) and abs(v)<=1e6 and math.isfinite(v)


def _step(v):
    return type(v) is int and 0<v<=MAX_STEP


def _guid(v):
    return isinstance(v,str) and bool(dedicated.GUID.fullmatch(v))


def _identity(row,*,unique=False):
    require(work.exact(row,IDENTITY) and _step(row["step_id"]) and isinstance(row["type"],str)
            and bool(CLASS.fullmatch(row["type"])) and (row["guid"] is None or isinstance(row["guid"],str)
            and len(row["guid"])<=22 and row["guid"].isprintable())
            and (not unique or _guid(row["guid"])),"Invalid source occurrence identity.")
    return row


def source(name,blob):
    require(isinstance(blob,bytes) and 0<len(blob)<=MAX_SOURCE and compiler.valid_name(name),"Exact original IFC within local dedicated source cap required.")
    return {"name":name,**work.ident(blob)}


def _storey_ref(row):
    ref={k:row[k] for k in ("step_id","guid")}
    require(_step(ref["step_id"]) and (ref["guid"] is None or isinstance(ref["guid"],str)),
            "Invalid source storey identity.")
    return ref


def inventory_from_worklist(src,r):
    """Compact, complete source population from the independently guarded worklist."""
    require(r["schema"]==space_membership_worklist.SCHEMA and r["source"]=={"filename":src["name"],"sha256":src["sha256"]}
            and r["source_step_identity_inventory_verified"] is True and r["geometry_evaluated"] is False
            and r["worklist_sha256"]==proposal_id({k:v for k,v in r.items() if k!="worklist_sha256"}),
            "Exact source membership evidence not reproduced.")
    unit=r["unit_evidence"]
    require(unit["status"]=="explicit" and _finite(unit["metres_per_unit"]) and unit["metres_per_unit"]>0
            and (unit["ifc_class"]=="IfcSIUnit" or unit["ifc_class"]=="IfcConversionBasedUnit"
            and len(unit.get("conversion_chain",[]))==2 and unit["conversion_chain"][-1]["ifc_class"]=="IfcSIUnit"),
            "Only explicit SI or a single conversion to SI is admitted.")
    members={};floors={};spaces={}
    def add(row,membership,storey=None,space=None,reason=None):
        info=_identity(ident(row),unique=membership in MEMBERSHIP)
        require(info["step_id"] not in members and type(row["identity_unique"]) is bool
                and type(row["representation_declared"]) is bool,"Duplicate or invalid original member.")
        rel=row.get("containment_relationship")
        if membership in MEMBERSHIP:
            require(row["identity_unique"] is True and _identity(rel,unique=True)["type"]=="IfcRelContainedInSpatialStructure",
                    "Member containment relationship not uniquely evidenced.")
        members[info["step_id"]]={**info,"identity_unique":row["identity_unique"],
                  "representation_declared":row["representation_declared"],"membership":membership,
                  "storey":storey,"space":space,"containment_relationship":rel,"reason":reason}
    for f in r["storeys"]:
        ref=_storey_ref(f)
        require(ref["step_id"] not in floors,"Duplicate storey identity.")
        ready=(f["guid_unique"] is True and _guid(ref["guid"]) and
               f["terminal_storey_guard"]["status"]=="unique_terminal_storey_boundary" and
               isinstance(f["placement_origin_m"],list) and len(f["placement_origin_m"])==3 and
               all(_finite(v) for v in f["placement_origin_m"]))
        floors[ref["step_id"]]={**ref,"name":f["name"],"placement_origin_m":f["placement_origin_m"],
                               "eligible_explicit_storey":ready,"terminal_storey_guard":f["terminal_storey_guard"]}
        for row in f["direct_storey_members_unassigned_to_space"]:
            add(row,"unique_direct_storey",ref)
    for s in r["spaces"]:
        for row in s["source_direct_members"]:
            require(s["identity_unique"] is True and s["ancestry"]["status"]=="unique_explicit_storey_ancestor",
                    "Unverified authored space ancestry.")
            ref=_storey_ref(s["ancestry"]["storey"])
            require(ref["step_id"] in floors and _storey_ref(floors[ref["step_id"]])==ref,"Space storey identity changed.")
            # Complete authored aggregation chain remains in the underlying
            # worklist hash; preserve exact relation nodes for selected review.
            witness={**_identity(ident(s),unique=True),"storey":ref,"aggregation_chain":s["ancestry"]["aggregation_chain"]}
            spaces[s["step_id"]]=witness
            space={**ident(witness),"ancestry_sha256":proposal_id(witness)}
            add(row,"unique_explicit_space_descendant",ref,space)
    for row in r["unresolved_elements"]:
        require(isinstance(row["reason"],str),"Unresolved membership reason missing.")
        add(row,"unresolved",reason=row["reason"])
    count=len(members);scope=r["model_scope"]
    require(0<count<=MAX_ELEMENTS and count==scope["model_elements"]==r["counts"]["accounted_elements"]
            and type(scope["excluded_opening_elements"]) is int and scope["excluded_opening_elements"]>=0
            and scope["model_ifc_elements_total"]==count+scope["excluded_opening_elements"],
            "Source element population incomplete or exceeds dedicated limit.")
    report={"schema":INVENTORY,"status":"explicit_occurrence_selection_required","source":src,
            "ifc_schema":r["ifc_schema"],"source_step_entities":r["source_step_entities"],"unit_evidence":unit,
            "membership_worklist_sha256":r["worklist_sha256"],"storeys":[floors[k] for k in sorted(floors)],
            "spaces":[spaces[k] for k in sorted(spaces)],"nonopening_elements":[members[k] for k in sorted(members)],"counts":{"nonopening_elements":count,
            "opening_elements_excluded":scope["excluded_opening_elements"],"membership":dict(sorted(Counter(
            m["membership"] for m in members.values()).items()))},
            "geometry_evaluated":False,"selection_inferred":False,"professional_approval":False,"limitations":LIMITATIONS}
    report["inventory_sha256"]=proposal_id(report)
    raw=work.canonical(report);require(len(raw)<=MAX_INVENTORY,"Selected occurrence inventory exceeds local report cap.")
    return raw


def inventory(name,blob):
    src=source(name,blob)
    r=space_membership_worklist.read(name,blob,src["sha256"])
    return inventory_from_worklist(src,r)


def selection(inv,declaration_raw):
    c=work.decode(declaration_raw,MAX_DECLARATION)
    require(work.exact(c,("schema","source","inventory_sha256","frame_declaration","view")) and c["schema"]==DECLARATION
            and c["source"]==inv["source"] and c["inventory_sha256"]==inv["inventory_sha256"],
            "Declaration not bound to exact source inventory.")
    frame=c["frame_declaration"]
    require(work.exact(frame,("reference","confirm_project_si_coordinates_no_transform"))
            and frame["confirm_project_si_coordinates_no_transform"] is True
            and isinstance(frame["reference"],str) and 1<=len(frame["reference"].strip())<=250
            and frame["reference"].isprintable(),"Explicit SI frame/no-transform declaration required.")
    v=c["view"]
    require(work.exact(v,("view_id","declared_role","palette_role","storey","mode","plane_z","band_bottom","band_top","selected_occurrences"))
            and all(isinstance(v[k],str) and TOKEN.fullmatch(v[k]) for k in ("view_id","declared_role"))
            and isinstance(v["palette_role"],str) and v["palette_role"] in compiler.COLORS,"Explicit view/presentation role required.")
    st=v["storey"]
    require(work.exact(st,("step_id","guid")) and _step(st["step_id"]) and _guid(st["guid"]),"Exact authored storey GUID/STEP required.")
    matches=[f for f in inv["storeys"] if _storey_ref(f)==st and f["eligible_explicit_storey"] is True]
    require(len(matches)==1,"Selected storey missing, ambiguous or unverified.")
    z,lo,hi=(v[k] for k in ("plane_z","band_bottom","band_top"))
    require(all(_finite(x) for x in (z,lo,hi)) and lo<hi and hi-lo<=20
            and ((v["mode"]=="section" and lo<z<hi) or (v["mode"]=="projection" and z==hi)),
            "Explicit SI section or projection band ending at reference plane required.")
    idx={r["step_id"]:r for r in inv["nonopening_elements"]}
    require(len(idx)==inv["counts"]["nonopening_elements"]<=MAX_ELEMENTS,"Source membership inventory incomplete.")
    rows=v["selected_occurrences"]
    require(isinstance(rows,list) and 1<=len(rows)<=MAX_SELECTED,"Explicit bounded selected occurrences required.")
    wanted={}
    for row in rows:
        require(work.exact(row,(*IDENTITY,"membership")) and row["membership"] in MEMBERSHIP,"Explicit authored membership kind required.")
        info=_identity(ident(row),unique=True)
        m=idx.get(info["step_id"])
        require(m is not None and m["step_id"] not in wanted and ident(m)==info and m["identity_unique"] is True
                and m["membership"]==row["membership"] and m["storey"]==st,
                "Selected occurrence does not reproduce unique GUID/STEP/class and authored storey membership.")
        wanted[m["step_id"]]=m
    return c,idx,wanted


def _point(p):
    require(isinstance(p,list) and len(p)==2 and all(type(x) in (int,float) and abs(x)<=1e7 and math.isfinite(x) for x in p),
            "Invalid selected projected endpoint.")
    return tuple(0.0 if x==0 else x for x in p)


def _validate_result(result,src,inv,decl,wanted):
    keys=("schema","source","inventory_sha256","declaration_raw","source_step_entities","unit_evidence_sha256",
          "selected_iterator_count","triangles","segments","elements","omitted","result_sha256")
    require(work.exact(result,keys) and result["schema"]==WORKER and result["source"]==src
            and result["inventory_sha256"]==inv["inventory_sha256"] and result["declaration_raw"]==work.ident(decl)
            and type(result["source_step_entities"]) is int and result["source_step_entities"]==inv["source_step_entities"]
            and result["unit_evidence_sha256"]==proposal_id(inv["unit_evidence"])
            and result["result_sha256"]==proposal_id({k:v for k,v in result.items() if k!="result_sha256"})
            and type(result["selected_iterator_count"]) is int
            and result["selected_iterator_count"]==sum(r["representation_declared"] for r in wanted.values())
            and type(result["triangles"]) is int and 0<=result["triangles"]<=MAX_TRIANGLES
            and type(result["segments"]) is int and 0<=result["segments"]<=MAX_SEGMENTS
            and isinstance(result["elements"],list) and isinstance(result["omitted"],list),
            "Selected geometry worker response not bound to exact input and limits.")
    actual={};segments=triangles=0;geometry=[]
    for row in result["elements"]:
        require(work.exact(row,(*IDENTITY,"segments","mesh_triangles","coplanar_faces_skipped"))
                and _step(row["step_id"]) and row["step_id"] in wanted and row["step_id"] not in actual
                and ident(row)==ident(wanted[row["step_id"]]) and wanted[row["step_id"]]["representation_declared"] is True
                and type(row["mesh_triangles"]) is int and 0<row["mesh_triangles"]<=MAX_TRIANGLES-triangles
                and type(row["coplanar_faces_skipped"]) is int and 0<=row["coplanar_faces_skipped"]<=row["mesh_triangles"]
                and isinstance(row["segments"],list) and 0<len(row["segments"])<=MAX_SEGMENTS-segments,
                "Unexpected selected geometry occurrence/segment population.")
        canonical=[]
        for line in row["segments"]:
            require(isinstance(line,list) and len(line)==2,"Malformed selected segment.")
            a,b=map(_point,line);require(a!=b,"Degenerate selected segment.")
            canonical.append(tuple(sorted((a,b))))
        require(len(set(canonical))==len(canonical),"Duplicate selected occurrence segments.")
        segments+=len(canonical);triangles+=row["mesh_triangles"]
        actual[row["step_id"]]={**wanted[row["step_id"]],"result":"emitted","segment_count":len(canonical),
                               "mesh_triangles":row["mesh_triangles"],"coplanar_faces_skipped":row["coplanar_faces_skipped"],
                               "endpoint_multiset_sha256":proposal_id(sorted(canonical))}
        geometry.append({**ident(row),"segments":[list(s) for s in sorted(canonical)]})
    for row in result["omitted"]:
        require(work.exact(row,(*IDENTITY,"reason","mesh_triangles")) and _step(row["step_id"])
                and row["step_id"] in wanted and row["step_id"] not in actual and ident(row)==ident(wanted[row["step_id"]])
                and isinstance(row["reason"],str) and row["reason"] in OMISSIONS and type(row["mesh_triangles"]) is int
                and 0<=row["mesh_triangles"]<=MAX_TRIANGLES-triangles
                and ((row["reason"]=="no_representation")== (wanted[row["step_id"]]["representation_declared"] is False))
                and (row["reason"] not in ("no_representation","kernel_no_output") or row["mesh_triangles"]==0),
                "Selected omission contradicts exact source identity or reason.")
        triangles+=row["mesh_triangles"]
        actual[row["step_id"]]={**wanted[row["step_id"]],"result":"omitted","reason":row["reason"],
                                "segment_count":0,"mesh_triangles":row["mesh_triangles"]}
    require(set(actual)==set(wanted) and segments==result["segments"] and triangles==result["triangles"],
            "Selected geometry/omission ledger incomplete.")
    return actual,sorted(geometry,key=lambda x:x["step_id"])


def prepare(name,blob,inventory_raw,declaration_raw):
    """Return exact reviewable plan and ephemeral source-selected geometry; no drawing."""
    src=source(name,blob)
    inv=work.decode(inventory_raw,MAX_INVENTORY)
    require(isinstance(inv,dict) and inv.get("schema")==INVENTORY and inv.get("source")==src
            and inv.get("inventory_sha256")==proposal_id({k:v for k,v in inv.items() if k!="inventory_sha256"})
            and work.canonical(inv)==inventory_raw,"Exact canonical source inventory required.")
    c,idx,wanted=selection(inv,declaration_raw)
    options=json.dumps({"source":src,"inventory_sha256":inv["inventory_sha256"]},ensure_ascii=True,
                       separators=(",",":"),allow_nan=False)
    cmd=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("large_selected_ifc_worker.py")),str(os.getpid()),options]
    # Compact header in argv; bounded declaration framing in stdin, not an
    # unbounded single argv string. Only original source bytes are parsed IFC.
    try:
        with kernel_slot():
            reply=_capture_worker(cmd,struct.pack("!I",len(declaration_raw))+declaration_raw+blob,MAX_WALL,MAX_REPLY+1)
    except IFCWorkerError as exc:
        raise SelectedOperationFailure(exc.reason_code) from None
    try:
        require(isinstance(reply,(bytes,bytearray)) and 1<len(reply)<=MAX_REPLY+1,"Invalid selected worker frame.")
        if reply[:1]==b"E":
            rejection=work.decode(bytes(reply[1:]),512)
            require(work.exact(rejection,("reason_code",)) and isinstance(rejection["reason_code"],str)
                    and rejection["reason_code"] in WORKER_REJECTIONS,"Invalid selected worker rejection.")
            raise SelectedOperationFailure(rejection["reason_code"])
        require(reply[:1]==b"J","Unexpected selected geometry worker output.")
        result=work.decode(bytes(reply[1:]),MAX_REPLY)
        actual,geometry=_validate_result(result,src,inv,declaration_raw,wanted)
    except SelectedOperationFailure:raise
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,RecursionError):
        raise SelectedOperationFailure("invalid_response") from None
    v=c["view"]
    excluded=[]
    for step,m in sorted(idx.items()):
        if step in wanted:continue
        reason=("not_explicitly_selected" if m["membership"] in MEMBERSHIP and m["storey"]==v["storey"]
                else "other_authored_storey" if m["membership"] in MEMBERSHIP else m["reason"])
        excluded.append({**ident(m),"membership":m["membership"],"reason":reason})
    require(len(excluded)+len(actual)==len(idx),"Selected and unselected population mismatch.")
    if v["mode"]=="projection":
        require(all(r.get("coplanar_faces_skipped",0)==0 and not(r["result"]=="omitted" and r["reason"]=="coplanar_or_no_section")
                    for r in actual.values()),"Projection cannot carry section-only evidence.")
    for r in geometry:r.update(discipline=v["palette_role"],source_sha256=src["sha256"])
    selected_spaces={r["space"]["step_id"]:r["space"] for r in actual.values() if r["space"] is not None}
    witnesses=[s for s in inv["spaces"] if s["step_id"] in selected_spaces]
    require(len(witnesses)==len(selected_spaces) and all(
        proposal_id(s)==selected_spaces[s["step_id"]]["ancestry_sha256"] for s in witnesses
    ),"Selected authored space witness differs from exact inventory.")
    plan={"schema":PLAN,"status":"ready_for_selected_native_preparation" if geometry else "blocked",
          "source":src,"inventory_raw":work.ident(inventory_raw),"inventory_sha256":inv["inventory_sha256"],
          "declaration_raw":work.ident(declaration_raw),"frame_declaration":c["frame_declaration"],"view":v,
          "source_step_entities":inv["source_step_entities"],"unit_evidence":inv["unit_evidence"],
          "worker_result_sha256":result["result_sha256"],"counts":{"selected":len(actual),"emitted":len(geometry),
          "selected_omitted":len(actual)-len(geometry),"unselected":len(excluded),"triangles":result["triangles"],
          "segments":result["segments"],"selected_iterator_count":result["selected_iterator_count"],
          "opening_elements_excluded":inv["counts"]["opening_elements_excluded"]},
          "selected":[actual[k] for k in sorted(actual)],"selected_space_ancestry":witnesses,"unselected":excluded,
          "source_inventory_reproduced":True,"geometry_requested_only_selected":True,"drawing_written":False,
          "professional_approval":False,"design_inferred":False,"alignment_verified":False,"limitations":LIMITATIONS}
    plan["proof_sha256"]=proposal_id(plan)
    raw=work.canonical(plan);require(len(raw)<=MAX_PLAN,"Selected geometry plan exceeds local report cap.")
    return raw,geometry


def plan(name,blob,inventory_raw,declaration_raw):
    return prepare(name,blob,inventory_raw,declaration_raw)[0]
