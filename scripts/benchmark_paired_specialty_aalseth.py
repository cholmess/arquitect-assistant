"""Paired, licensed actual Aalseth IFC existing documentary projection.

Source A/B pinned from OpeningDesign; no source/derivative persisted.
"""
import collections,hashlib,json,os,resource,sys,threading,time
from pathlib import Path
from benchmark_large_specialty_draft import verify_package,rss
from app.core import large_specialty as draft,large_specialty_compare as compare,ifc_runtime
import ifcopenshell
from ifcopenshell.util.placement import get_axis2placement,get_local_placement
A=("25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b",16368508)
B=("16890fd7fd4e2cbc23afebdd1b387e97d05bf189db574ceb2fb6f5c6c9d0abd3",16515675)
GUID="0fnU52hGXBsOesFaOVJqr6"
BAND=(-2.321,0.061, -1.1)
def sha(b):return hashlib.sha256(b).hexdigest()

def frame(raw):
    model=ifcopenshell.file.from_string(raw.decode("utf-8-sig"))
    storey=model.by_guid(GUID)
    contexts=[]
    for c in model.by_type("IfcGeometricRepresentationContext",include_subtypes=False):
        contexts.append({"type":c.ContextType,"dimension":c.CoordinateSpaceDimension,
                        "wcs_matrix":get_axis2placement(c.WorldCoordinateSystem).tolist(),
                        "true_north":list(c.TrueNorth.DirectionRatios) if c.TrueNorth else None})
    def row(e):
        tag=getattr(e,"Tag",None)
        return (e.GlobalId,e.is_a(),tag if isinstance(tag,str) and tag.strip() else None)
    all_rows=[row(e) for e in model.by_type("IfcElement") if not e.is_a("IfcOpeningElement")]
    direct_rows=[row(e) for r in model.by_type("IfcRelContainedInSpatialStructure") if r.RelatingStructure==storey
                 for e in r.RelatedElements if e.is_a("IfcElement") and not e.is_a("IfcOpeningElement")]
    return {"storey_guid":storey.GlobalId,"storey_name":storey.Name,
            "storey_raw_placement_matrix":get_local_placement(storey.ObjectPlacement).tolist(),
            "contexts":contexts},(all_rows,direct_rows)

def tag_candidates(a,b):
    aa,bb={x[0] for x in a[0]},{x[0] for x in b[0]}
    ad,bd=[x for x in a[1] if x[0] not in bb],[x for x in b[1] if x[0] not in aa]
    ac,bc=collections.Counter(x[2] for x in a[0] if x[2]),collections.Counter(x[2] for x in b[0] if x[2])
    pairs=[(x,y) for x in ad for y in bd if x[2] and x[2]==y[2] and x[1]==y[1] and ac[x[2]]==bc[y[2]]==1]
    return {"scope":"source-level direct selected globally unmatched GUID only; not restricted to emitted","old":len(ad),"new":len(bd),
            "old_no_tag":sum(x[2] is None for x in ad),"new_no_tag":sum(x[2] is None for x in bd),
            "old_global_tag_collision":sum(x[2] is not None and ac[x[2]]>1 for x in ad),
            "new_global_tag_collision":sum(x[2] is not None and bc[x[2]]>1 for x in bd),
            "exact_unique_compatible_tag_candidates":len(pairs)}

def run(paths,tag_worklist=False):
    data=[Path(path).read_bytes() for path in paths]
    for raw,(digest,size) in zip(data,(A,B)):assert sha(raw)==digest and len(raw)==size
    framed=[frame(raw) for raw in data];frames=[f[0] for f in framed]
    tags=tag_candidates(framed[0][1],framed[1][1])
    assert frames[0]==frames[1],"Explicit selected level/context placement matrices differ; do not compare"
    packages=[];bench=[]
    original=ifc_runtime.subprocess.Popen
    for side,raw in zip(("A","B"),data):
        children=[];stop=threading.Event();peaks={"parent_rss_kib":0,"worker_rss_kib":0,"simultaneous_rss_kib":0}
        def tracked(*a,**kw):
            p=original(*a,**kw);children.append(p);return p
        def monitor():
            while not stop.is_set():
                parent=rss(os.getpid());child=sum(rss(p.pid) for p in children if p.poll() is None)
                for k,v in zip(peaks,(parent,child,parent+child)):peaks[k]=max(peaks[k],v)
                stop.wait(.025)
        ifc_runtime.subprocess.Popen=tracked;t=threading.Thread(target=monitor,daemon=True);t.start()
        start=time.perf_counter();cpu0=resource.getrusage(resource.RUSAGE_CHILDREN)
        try:
            cat=draft.run(side+".ifc",raw,sha(raw),space_catalog=True)
            s=next(s for s in cat["storeys"] if s["guid"]==GUID)
            assert s["name"]=="BASEMENT" and s["guid_unique"] and s["terminal_storey_guard"]["status"]=="unique_terminal_storey_boundary"
            assert cat["unit_evidence"]["metres_per_unit"]==.3048
            catalog_seconds=time.perf_counter()-start;start=time.perf_counter()
            cfg={"schema":draft.SPACE_SCHEMA,"storey_guid":GUID,"storey_step_id":s["step_id"],"level":"BASEMENT",
                 "discipline":"otra","mode":"projection","section_z":BAND[2],"band_bottom":BAND[0],"band_top":BAND[1],
                 "scale":200,"paper":"A2","confirm_explicit_storey_scope":True,"confirm_explicit_space_ancestry":True}
            try:blob=draft.run(side+".ifc",raw,sha(raw),cfg)
            except ValueError as e:
                print(json.dumps({"status":"abstained","side":side,"reason":str(e),"source_sha256":sha(raw),"catalog_seconds":catalog_seconds,"generation_seconds":time.perf_counter()-start,"sampled_peaks":peaks},indent=2));return
            seconds=time.perf_counter()-start
        finally:
            stop.set();t.join();ifc_runtime.subprocess.Popen=original
        cpu1=resource.getrusage(resource.RUSAGE_CHILDREN)
        evidence=verify_package(blob,raw,cfg)
        packages.append(blob);bench.append({"side":side,"source_sha256":sha(raw),"source_bytes":len(raw),"catalog_seconds":catalog_seconds,"generation_seconds":seconds,
            "child_cpu_seconds_total":cpu1.ru_utime+cpu1.ru_stime-cpu0.ru_utime-cpu0.ru_stime,"sampled_peaks":peaks,"worker_children":len(children),"unreaped":sum(p.poll() is None for p in children),**evidence})
    report=compare.compare(*packages,confirm_common_project_coordinates=True)
    observed=collections.Counter()
    for row in report["guid_rows"]:
        if row["status"] in ("only_observed_previous","only_observed_current"):
            obs=row["previous"] or row["current"]
            observed[row["status"]+":"+obs["observed_state"]]+=1
    changed=[r for r in report["guid_rows"] if r["status"]=="emitted_paths_differ"]
    matched=[r for r in report["guid_rows"] if r["status"]=="emitted_paths_exact_match"]
    bridge_summary={}
    if tag_worklist:
        from app.core import ifc_cross_guid as cross,specialty_candidate_bridge as bridge
        from app.core.ifc_product_delta import compare_registers
        a,ia=cross._read("A.ifc",data[0],"authored_elements");b,ib=cross._read("B.ifc",data[1],"authored_elements")
        candidates=cross._candidate_report(a,b,ia,ib,compare_registers(a,b,False,"authored_elements"),"authored_elements")
        start=time.perf_counter()
        work=bridge.bridge("A.ifc",data[0],"B.ifc",data[1],*packages,compare.canonical(candidates),confirm_common_project_coordinates=True)
        bridge_summary={"source_report_sha256":candidates["candidate_report_sha256"],"worklist_sha256":work["worklist_sha256"],
            "counts":work["counts"],"eligible_classes":dict(collections.Counter(x["before"]["ifc_class"] for x in work["candidates"])),
            "excluded_reasons":dict(collections.Counter(x["reason"] for x in work["excluded"])),
            "reproduction_and_binding_seconds":time.perf_counter()-start,"automatic_pairs":0,"source_geometry_replayed_by_bridge":False}
    print(json.dumps({"status":"actual_paired_documentary_comparison","source_frame_exact_raw_matrices_equal":frames[0],"band_m":BAND[:2],"section_parameter_m":BAND[2],"runs":bench,
        "unaccepted_source_tag_candidates":tags,"tag_worklist":bridge_summary,"comparison":{"counts":report["counts"],"observed_only_by_state":dict(observed),"changed_emitted_by_class":dict(collections.Counter(r["previous"]["type"] for r in changed)),
                      "exact_match_by_class":dict(collections.Counter(r["previous"]["type"] for r in matched)),
                      "declared_membership_changed_among_emitted_pairs":sum(r["declared_membership_changed"] for r in changed+matched),
                      "previous_only_segment_occurrences":sum(r["previous_only_segment_occurrences"] for r in changed),
                      "current_only_segment_occurrences":sum(r["current_only_segment_occurrences"] for r in changed),
                      "cross_guid_automatic_pairings":0,"previous_artifacts_identical_to_current_and_same_source":report["previous_artifacts_identical_to_current_and_same_source"],
                      "professional_approval":False,"comparison_sha256":report["comparison_sha256"]}},indent=2))
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("before");p.add_argument("after");p.add_argument("--tag-worklist",action="store_true")
    args=p.parse_args();run([args.before,args.after],args.tag_worklist)
