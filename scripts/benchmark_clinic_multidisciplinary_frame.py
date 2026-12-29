"""Licensed BSI Clinic same-project five-source frame diagnostic; no combined package.

Exact research-selected source/storey/space IDs; zero automatic cross-source
mapping. Mesh XY controls are evidence only, not professional registration.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import stat
import subprocess
import sys
import time

# Source/license pinned in accompanying report; the caller supplies local files.
# Exact STEP/GUID mapping is a research declaration, NOT a product suggestion.
SOURCES={
    "architecture":("2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880",3955,"3eM8WbY_59RR5TDWs3wwJN",
                    [(142,"0ClPCUC7jCQRnj1dhupHXo"),(161,"0ClPCUC7jCQRnj1dhupHXA"),(461,"0uLn6BSvvEB8kgChiujNr3"),(230,"1KgZQG_2r6VuMR28$3QMLM")]),
    "electrical":("70c436de1f1e8a860acfba61b68da1c9243d18dcbbddb98b88b550a642d95d32",2792,"1VB9G8xuL3MArqCPoqhSDK",
                  [(3017,"30C8Tgpln5Khj3mpxiujeN"),(3030,"30C8Tgpln5Khj3mpxiujfn"),(2967,"30C8Tgpln5Khj3mpxiujhp"),(3485,"30C8Tgpln5Khj3mpxiujhn")]),
    "hvac":("39c88a79f48fbe56da86afb0fb3ebd188f8930df3df7dbfbd9ecaa535aaeab9b",6766,"3bBuD8vl95iwV9GcGhnykT",
             [(6872,"22wRXcsxb3fOQ$v31Iubl0"),(6894,"22wRXcsxb3fOQ$v31Iubgf"),(7017,"22wRXcsxb3fOQ$v31Iubls"),(9535,"22wRXcsxb3fOQ$v31Iubet")]),
    "structural":("325287b375f154dc79504c4bbf67b40c501f458f23a8c4ba13b27171e00533d8",5568,"050AJY0PT2cvfLDNQneXtu",[]),
    "plumbing":("e662a8d0273694b745a313fc18ee8d4916db03453caa8f9d00d4d80b62bb6e23",26418,"1VB9G8xuL3MArqCPoqhSDK",[]),
}
MAX_SOURCE=96*1024**2
EPS=1e-6  # diagnostic tolerance only: 1 micrometre
MAX_CONTROL_VERTICES=10000


def source_audit(role,path):
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(55,55))
    start=time.monotonic()
    expected,sid,sguid,controls=SOURCES[role]
    with path.open("rb") as f:
        s=os.fstat(f.fileno());assert stat.S_ISREG(s.st_mode) and 0<s.st_size<=MAX_SOURCE
        raw=f.read(MAX_SOURCE+1);assert len(raw)==s.st_size and hashlib.sha256(raw).hexdigest()==expected
    import ifcopenshell,ifcopenshell.geom
    from ifcopenshell.util.placement import get_axis2placement,get_local_placement
    from ifcopenshell.util.unit import calculate_unit_scale
    import numpy as np
    from collections import Counter
    # Compare explicit unit declaration with an independent native API factor.
    m=ifcopenshell.file.from_string(raw.decode("utf-8-sig"));del raw
    projects=m.by_type("IfcProject");assert len(projects)==1
    project=projects[0]
    length=[u for u in project.UnitsInContext.Units if getattr(u,"UnitType",None)=="LENGTHUNIT"]
    assert len(length)==1 and length[0].is_a()=="IfcSIUnit" and length[0].Name=="METRE"
    prefix=length[0].Prefix
    assert prefix in (None,"MILLI")
    factor=1. if prefix is None else .001
    assert calculate_unit_scale(m)==factor
    def normalized(matrix):
        matrix=np.asarray(matrix,dtype=float).copy()
        assert matrix.shape==(4,4) and np.isfinite(matrix).all()
        matrix[:3,3]*=factor
        return matrix.tolist()
    contexts=[]
    for c in project.RepresentationContexts:
        contexts.append({"type":c.ContextType,"dimension":c.CoordinateSpaceDimension,
                         "wcs_m":normalized(get_axis2placement(c.WorldCoordinateSystem)),
                         "true_north_raw":list(c.TrueNorth.DirectionRatios) if c.TrueNorth else None})
    models=[c for c in contexts if c["type"]=="Model"]
    assert len(models)==1 and models[0]["dimension"]==3
    storey=m.by_id(sid);assert storey.is_a("IfcBuildingStorey") and storey.GlobalId==sguid
    root_count=Counter(r.GlobalId for r in m.by_type("IfcRoot"))
    assert root_count[sguid]==root_count[project.GlobalId]==1
    # Explicit aggregate chain only; no name/elevation matching.
    def ancestry(child):
        result=[];visited=set()
        while child.is_a()!="IfcProject":
            assert child.id() not in visited and len(visited)<32 and root_count[child.GlobalId]==1
            visited.add(child.id())
            candidates=[r for r in m.get_inverse(child) if r.is_a("IfcRelAggregates") and child in r.RelatedObjects]
            assert len(candidates)==1 and root_count[candidates[0].GlobalId]==1
            child=candidates[0].RelatingObject;assert child is not None
            result.append(child)
        assert child.id()==project.id()
        return result
    ancestors=ancestry(storey)
    records=[]
    settings=ifcopenshell.geom.settings();settings.set("use-world-coords",True);settings.set("convert-back-units",False)
    spaces=m.by_type("IfcSpace");names=Counter(x.Name for x in spaces)
    for step,guid in controls:
        e=m.by_id(step);assert e.is_a("IfcSpace") and e.GlobalId==guid and root_count[guid]==1
        assert names[e.Name]==1 and ancestry(e)[0].id()==sid
        try:
            shape=ifcopenshell.geom.create_shape(settings,e)
            values=np.asarray(shape.geometry.verts,dtype=float)
            assert len(values)%3==0 and 0<len(values)//3<=MAX_CONTROL_VERTICES and np.isfinite(values).all()
            vertices=values.reshape(-1,3)
            low,high=vertices.min(axis=0),vertices.max(axis=0)
            # Retain exact unique XY observations only in transient subprocess output.
            xy=sorted(set((float(x),float(y)) for x,y in vertices[:,:2]))
            records.append({"name":e.Name,"long_name":e.LongName,"vertices":len(vertices),
                            "xy":xy,"low":low.tolist(),"high":high.tolist()})
        except Exception:
            records.append({"name":e.Name,"long_name":e.LongName,"abstained":True})
    return {"source_sha256":expected,"source_bytes":s.st_size,"ifc_schema":m.schema,"project_guid":project.GlobalId,
            "storey_guid":sguid,"storey_step_id":sid,"storey_name":storey.Name,
            "unit_prefix":prefix,"metres_per_unit":factor,"contexts":contexts,
            "storey_matrix_m":normalized(get_local_placement(storey.ObjectPlacement)),
            "storey_raw_elevation_m":storey.Elevation*factor if storey.Elevation is not None else None,
            "spatial_ancestor_types":[x.is_a() for x in ancestors],
            "space_count":len(spaces),"controls":records,
            "source_audit_seconds":time.monotonic()-start}


def hausdorff(a,b):
    # Control vertex sets are tiny, bounded, no nearest-neighbour identity mapping.
    if not a or not b:return None
    return max(max(min(math.dist(x,y) for y in b) for x in a),
               max(min(math.dist(y,x) for x in a) for y in b))


def combine(results):
    architecture=results["architecture"]
    diagnostics={}
    for role,data in results.items():
        if role=="architecture":continue
        controls=[]
        for i,(a,b) in enumerate(zip(architecture["controls"],data["controls"])):
            if a.get("abstained") or b.get("abstained"):
                controls.append({"control_index":i,"abstained":True});continue
            xy=hausdorff(a["xy"],b["xy"])
            controls.append({"control_index":i,"name_exact_equal":a["name"]==b["name"],
                 "long_name_exact_equal":a["long_name"]==b["long_name"],
                 "xy_unique_vertex_counts":[len(a["xy"]),len(b["xy"])],
                 "xy_vertex_set_hausdorff_m":xy,
                 "xy_within_diagnostic_tolerance":xy is not None and xy<=EPS,
                 "z_min_delta_m":b["low"][2]-a["low"][2],"z_max_delta_m":b["high"][2]-a["high"][2]})
        ac=next(c for c in architecture["contexts"] if c["type"]=="Model")
        bc=next(c for c in data["contexts"] if c["type"]=="Model")
        diagnostics[role]={"project_guid_exact_equal":architecture["project_guid"]==data["project_guid"],
                           "storey_guid_exact_equal":architecture["storey_guid"]==data["storey_guid"],
                           "model_wcs_exact_equal":ac["wcs_m"]==bc["wcs_m"],
                           "true_north_raw_exact_equal":ac["true_north_raw"]==bc["true_north_raw"],
                           "normalized_storey_matrix_max_delta":max(abs(x-y) for xr,yr in zip(architecture["storey_matrix_m"],data["storey_matrix_m"]) for x,y in zip(xr,yr)),
                           "controls":controls}
    # Non-collinearity of the first three control envelope centers is necessary
    # for useful diagnostic distribution, not proof of physical correspondence.
    centers=[[(r["low"][j]+r["high"][j])/2 for j in (0,1)] for r in architecture["controls"][:3]]
    a,b,c=centers
    area=abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/2
    summary={role:{k:v for k,v in data.items() if k!="controls"} for role,data in results.items()}
    return {"schema":"private-clinic-multidisciplinary-frame-holdout/v1",
            "sources":summary,"relative_to_architecture":diagnostics,"diagnostic_xy_tolerance_m":EPS,
            "three_control_center_triangle_area_m2":area,"combined_package_generated":False,
            "per_source_disposition":{"architecture":"reference_candidate_only_existing_specialty_operator_excludes_architecture",
                                      "electrical":"three_xy_control_candidates_fourth_disagrees_vertical_envelope_differs",
                                      "hvac":"three_xy_control_candidates_fourth_disagrees_vertical_envelope_differs",
                                      "structural":"zero_authored_spaces_no_corresponding_room_selection",
                                      "plumbing":"zero_authored_spaces_no_corresponding_room_selection_prior_full_geometry_abstention"},
            "common_frame_authenticated":False,"level_equivalence_approved":False,"automatic_cross_source_mapping":False,
            "source_authority_verified":False,"professional_approval":False,
            "decision":"no_five_source_package_or_overlay_unverified_scope_and_frame"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--worker",choices=SOURCES);p.add_argument("--path",type=Path)
    for role in SOURCES:p.add_argument("--"+role,type=Path)
    args=p.parse_args()
    if args.worker:
        print(json.dumps(source_audit(args.worker,args.path),allow_nan=False));return
    results={}
    for role in SOURCES:
        path=getattr(args,role)
        if not path:p.error("Supply all five exact licensed source paths.")
        env={"LANG":"C.UTF-8","LC_ALL":"C.UTF-8","OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1"}
        result=subprocess.run([sys.executable,"-E","-s","-B",__file__,"--worker",role,"--path",str(path)],
                              timeout=75,env=env,capture_output=True,check=True)
        if len(result.stdout)>2*1024**2:raise ValueError("Diagnostic output cap exceeded.")
        results[role]=json.loads(result.stdout)
    print(json.dumps(combine(results),indent=2,allow_nan=False))

if __name__=="__main__":main()
