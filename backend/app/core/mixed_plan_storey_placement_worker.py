"""Exact source-local storey placement witness; no model geometry or alignment."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import sys
from collections import Counter


def require(ok,msg):
    if not ok:raise ValueError(msg)


if __name__=="__main__":
    try:
        require(sys.platform.startswith("linux") and len(sys.argv)==3 and sys.argv[1].isdigit(),"Invalid placement witness parent.")
        pid=int(sys.argv[1]);require(pid>1 and pid==os.getppid(),"Placement witness parent changed.")
        require(ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)==0 and pid==os.getppid(),"Placement witness parent guard unavailable.")
        resource.setrlimit(resource.RLIMIT_CPU,(45,45))
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except Exception:sys.exit(70)

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from app.core import declared_ifc_views as views, large_specialty_worker as dedicated
from app.core.ifc_products_worker import project_unit,placement
from app.core.cad_revision import proposal_id

SCHEMA="mixed-native-storey-placement-witness/v1"
MAX_OUTPUT=128*1024


def exact(obj,keys):return isinstance(obj,dict) and set(obj)==set(keys)


def witness(raw,request):
    require(exact(request,("source","storeys","ifc_schema","source_step_entities","unit_evidence")),"Invalid placement witness request.")
    source=request["source"]
    require(source==views._source(source["name"],raw),"Exact placement witness source changed.")
    require(b"\x00" not in raw and raw.count(b"#")<=dedicated.MAX_MARKERS,"Source STEP markers exceed bound.")
    text=raw.decode("utf-8-sig")
    require(text.lstrip().startswith("ISO-10303-21;") and text.rstrip().endswith("END-ISO-10303-21;"),"Only text STEP admitted.")
    declared=dedicated.declared_step_ids(text)
    import ifcopenshell
    model=ifcopenshell.file.from_string(text);del text
    parsed=model.wrapped_data.entity_names()
    require(len(parsed)==len(declared) and set(parsed)==declared and len(declared)==request["source_step_entities"]
            and model.schema==request["ifc_schema"],"Source STEP inventory differs.")
    del parsed,declared
    roots=model.by_type("IfcRoot");require(len(roots)<=dedicated.MAX_ROOTS,"Source root limit exceeded.")
    guids=Counter(r.GlobalId for r in roots)
    _,unit=project_unit(model)
    require(unit==request["unit_evidence"] and unit["status"]=="explicit","Source unit evidence changed.")
    storeys=request["storeys"]
    require(isinstance(storeys,list) and 1<=len(storeys)<=views.MAX_VIEWS
            and all(exact(s,("step_id","guid")) and type(s["step_id"]) is int and s["step_id"]>0
                    and isinstance(s["guid"],str) and views.GUID.fullmatch(s["guid"]) for s in storeys)
            and len({s["step_id"] for s in storeys})==len({s["guid"] for s in storeys})==len(storeys),"Invalid placement storey selection.")
    records=[]
    for s in storeys:
        e=model.by_id(s["step_id"])
        require(e.is_a("IfcBuildingStorey") and e.GlobalId==s["guid"] and guids[e.GlobalId]==1,
                "Storey placement identity changed or is ambiguous.")
        p=placement(e,unit["metres_per_unit"])
        records.append({**s,"placement":p})
    report={"schema":SCHEMA,"source":source,"ifc_schema":model.schema,"unit_evidence_sha256":proposal_id(unit),
            "storeys":records,"geometry_evaluated":False,"alignment_verified":False}
    report["witness_sha256"]=proposal_id(report)
    return report


def main():
    request=json.loads(sys.argv[2]);raw=sys.stdin.buffer.read(views.compiler.MAX_FILE+1)
    report=witness(raw,request);data=json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    require(0<len(data)<=MAX_OUTPUT,"Placement witness exceeds output limit.")
    sys.stdout.buffer.write(b"J"+data)


if __name__=="__main__":
    try:main()
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,UnicodeError,OSError,RecursionError):
        sys.stdout.buffer.write(b"E"+b'{"error":"Bounded storey placement witness unavailable."}')
    except Exception:sys.stdout.buffer.write(b"E"+b'{"error":"Bounded storey placement witness unavailable."}')
