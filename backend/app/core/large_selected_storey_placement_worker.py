"""Exact larger-source local storey placement witness, no mesh or alignment."""
import ctypes
import json
import os
from pathlib import Path
import resource
import signal
import sys
from collections import Counter

if __name__=="__main__":
    try:
        if not(sys.platform.startswith("linux") and len(sys.argv)==3 and sys.argv[1].isdigit()):raise ValueError()
        pid=int(sys.argv[1])
        if pid<=1 or os.getppid()!=pid:raise ValueError()
        if ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=pid:raise ValueError()
        resource.setrlimit(resource.RLIMIT_CPU,(45,45))
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except Exception:sys.exit(70)

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from app.core import large_selected_ifc_views as views,large_specialty_worker as dedicated
from app.core.ifc_products_worker import project_unit,placement
from app.core.cad_revision import proposal_id

SCHEMA="large-selected-storey-placement-witness/v1"
MAX_OUTPUT=128*1024
require=views.require


def witness(raw,req):
    require(views.work.exact(req,("source","storey","ifc_schema","source_step_entities","unit_evidence")),
            "Invalid selected placement witness request.")
    src=req["source"];st=req["storey"]
    require(src==views.source(src["name"],raw) and views.work.exact(st,("step_id","guid"))
            and views._step(st["step_id"]) and views._guid(st["guid"]), "Exact original/selected storey identity changed.")
    require(b"\x00" not in raw and raw.count(b"#")<=dedicated.MAX_MARKERS,"Source STEP markers exceed bound.")
    text=raw.decode("utf-8-sig")
    require(text.lstrip().startswith("ISO-10303-21;") and text.rstrip().endswith("END-ISO-10303-21;"),
            "Only exact STEP text admitted.")
    declared=dedicated.declared_step_ids(text)
    import ifcopenshell
    model=ifcopenshell.file.from_string(text);del text
    parsed=model.wrapped_data.entity_names()
    require(len(parsed)==len(declared) and set(parsed)==declared and len(declared)==req["source_step_entities"]
            and model.schema==req["ifc_schema"],"Exact lexical source STEP inventory differs.")
    del parsed,declared
    roots=model.by_type("IfcRoot");require(len(roots)<=dedicated.MAX_ROOTS,"Source roots exceed limit.")
    guids=Counter(r.GlobalId for r in roots)
    _,unit=project_unit(model)
    require(unit==req["unit_evidence"] and unit["status"]=="explicit","Exact source unit differs.")
    e=model.by_id(st["step_id"])
    require(e.is_a("IfcBuildingStorey") and e.GlobalId==st["guid"] and guids[e.GlobalId]==1,
            "Selected authored storey placement identity ambiguous.")
    report={"schema":SCHEMA,"source":src,"storey":st,"ifc_schema":model.schema,
            "unit_evidence_sha256":proposal_id(unit),"placement":placement(e,unit["metres_per_unit"]),
            "geometry_evaluated":False,"alignment_verified":False}
    report["witness_sha256"]=proposal_id(report)
    return report


def main():
    req=json.loads(sys.argv[2]);raw=sys.stdin.buffer.read(views.MAX_SOURCE+1)
    out=views.work.canonical(witness(raw,req));require(0<len(out)<=MAX_OUTPUT,"Placement witness reply exceeds cap.")
    sys.stdout.buffer.write(b"J"+out)


if __name__=="__main__":
    try:main()
    except Exception:sys.stdout.buffer.write(b'E{"error":"Bounded selected storey placement witness unavailable."}')
