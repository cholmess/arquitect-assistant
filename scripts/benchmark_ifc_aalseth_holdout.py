"""Licensed independent IFC2X3 pair: inspect units/placements and compare metadata.

Supply pinned local files; never fetch or redistribute originals. No engineering
ground truth or coordinate-frame confirmation is presumed.
"""
import hashlib,json,sys,time
from pathlib import Path
import ifcopenshell
from ifcopenshell.util import placement,unit

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.core.ifc_products import inspect
from app.core.ifc_product_delta import compare

PINS=("25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b",
      "16890fd7fd4e2cbc23afebdd1b387e97d05bf189db574ceb2fb6f5c6c9d0abd3")

def read(path,pin):
    blob=Path(path).read_bytes()
    assert hashlib.sha256(blob).hexdigest()==pin,"Unpinned source"
    return blob

def analyze(name,raw):
    start=time.perf_counter();r=inspect(name,raw);seconds=time.perf_counter()-start
    model=ifcopenshell.file.from_string(raw.decode("utf-8-sig"))
    scale=unit.calculate_unit_scale(model)
    max_error=0.;matched_origins=0;available_origins=0;matched_facts=0;available_facts=0
    for p in r["products"]:
        e=model.by_id(p["step_id"])
        if p["placement"]["status"]=="explicit_local_chain":
            available_origins+=1
            xyz=placement.get_local_placement(e.ObjectPlacement)[:3,3]*scale
            err=max(abs(float(a)-b) for a,b in zip(xyz,p["placement"]["origin_m"]))
            max_error=max(max_error,err);matched_origins+=int(err<1e-8)
        for d in p["dimensions"]:
            if d["value_m"] is None:continue
            available_facts+=1
            if d["kind"]=="attribute":value=getattr(model.by_id(d["value_step_id"]),d["name"])
            elif d["kind"]=="quantity_length":value=model.by_id(d["value_step_id"]).LengthValue
            else:value=model.by_id(d["value_step_id"]).NominalValue.wrappedValue
            own_unit=model.by_id(d["unit_step_id"])
            # Native utility gives project scale; this fixture's measures use
            # project length unit. Other explicit units are not silently compared.
            project_unit=unit.get_project_unit(model,"LENGTHUNIT")
            if own_unit.id()!=project_unit.id():continue
            matched_facts+=int(abs(value*scale-d["value_m"])<1e-8)
    return {"source_sha256":r["source_sha256"],"bytes":len(raw),"schema":r["ifc_schema"],"unit":r["length_unit"],
            "native_utility_scale_m":scale,"coverage":r["coverage"],"inspect_seconds":round(seconds,3),
            "origins_matched_to_independent_IFC_placement":matched_origins,"origins_available":available_origins,
            "max_origin_error_m":max_error if available_origins else None,
            "converted_facts_matched_to_independent_IFC_project_scale":matched_facts,"converted_facts_available":available_facts}

def run(a,b):
    old,new=read(a,PINS[0]),read(b,PINS[1]);first=analyze("A.ifc",old);second=analyze("B.ifc",new)
    t=time.perf_counter();r=compare("A.ifc",old,"B.ifc",new,False);seconds=time.perf_counter()-t
    from collections import Counter
    return {"scope":"Pinned CC BY-SA OpeningDesign Aalseth independent IFC pair; no original distribution; no coordinate-frame confirmation, engineering or change ground truth.",
            "before":first,"after":second,"compare":{"coverage":r["coverage"],"changed_facts":r["changed_facts"],"unresolved_comparisons":r["unresolved_comparisons"],
            "unresolved_reasons":dict(Counter(u["reason"] for p in r["products"] for u in p["unresolved"])),
            "coordinate_frame_confirmed":False,"seconds":round(seconds,3)}}

if __name__=="__main__":print(json.dumps(run(sys.argv[1],sys.argv[2]),indent=2,ensure_ascii=False))
