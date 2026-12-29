"""Offline benchmark of exact CC BY 4.0 BSI Medical-Dental structural IFC.

Use local exact licensed source; no download or source/derived publication.
Actual dedicated endpoint in ASGI with capacity recheck, worker PIDs/timing/RSS,
independent DXF/PDF readback and sampled original IFC identity + mesh bounds.
"""
import asyncio
import collections
import hashlib
import io
import json
import math
import os
from pathlib import Path
import resource
import secrets
import sys
import threading
import time
import zipfile

import ezdxf
import fitz
import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.core import large_ifc,ifc_runtime
from app.core.cad_revision import proposal_id
from app.core.plan_compiler import PAPERS,PT,PDF_COLORS,MAX_FILE
from large_ifc_main import create_app

MODELS={
    "duplex_plumbing":{"filename":"Duplex_Plumbing_20121113.ifc","sha256":"abfaf5c0979b6b4b05182aec7ada8945374bdb414db76c763724d549b41b212b","size":31556138,
                  "discipline":"otra","storey_step_id":65,"storey_guid":"0o8nNAbaT5OQLV8C9mNFlV","storey_name":"Level 2","full_band":(3.1,6.0,4.2),"narrow_band":(3.1,3.8,3.45)},
    "electrical":{"filename":"Clinic_Electrical.ifc","sha256":"70c436de1f1e8a860acfba61b68da1c9243d18dcbbddb98b88b550a642d95d32","size":6800204,
                  "discipline":"electricidad","storey_step_id":2792,"storey_guid":"1VB9G8xuL3MArqCPoqhSDK","storey_name":"Level 2"},
    "structural":{"filename":"Clinic_Structural.ifc","sha256":"325287b375f154dc79504c4bbf67b40c501f458f23a8c4ba13b27171e00533d8","size":19058175,
                  "discipline":"estructura","storey_step_id":5568,"storey_guid":"050AJY0PT2cvfLDNQneXtu"},
    "hvac":{"filename":"Clinic_HVAC.ifc","sha256":"39c88a79f48fbe56da86afb0fb3ebd188f8930df3df7dbfbd9ecaa535aaeab9b","size":26914597,
            "discipline":"hvac","storey_step_id":6766,"storey_guid":"3bBuD8vl95iwV9GcGhnykT"},
    "plumbing":{"filename":"Clinic_Plumbing.ifc","sha256":"e662a8d0273694b745a313fc18ee8d4916db03453caa8f9d00d4d80b62bb6e23","size":55834520,
                "discipline":"otra","storey_step_id":26418,"storey_guid":"1VB9G8xuL3MArqCPoqhSDK","storey_name":"Level 2"}
}
BASE="/api/v1/large-ifc/specialty"


def sha(b):return hashlib.sha256(b).hexdigest()


def rss(pid):
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):return int(line.split()[1])
    except OSError:pass
    return 0


def verify_package(blob,source,report_config):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        assert set(z.namelist())=={"specialty.dxf","specialty.pdf","manifest.json"}
        uncompressed=sum(x.file_size for x in z.infolist());assert uncompressed<=48*1024**2
        r=json.loads(z.read("manifest.json"));dxf=z.read("specialty.dxf");pdf=z.read("specialty.pdf")
    source_sha=sha(source)
    assert r["source"]["sha256"]==source_sha and r["manifest_sha256"]==proposal_id({k:v for k,v in r.items() if k!="manifest_sha256"})
    assert r["config"]==report_config and r["artifacts"]=={"specialty.dxf":sha(dxf),"specialty.pdf":sha(pdf)}
    assert r["status"]=="documentary_draft_review_required" and not r["professional_approval"] and not r["design_inferred"] and not r["whole_level_coverage_verified"]
    c=r["coverage"];assert c["included_elements"]+c["selected_omitted"]+c["unselected_elements"]==r["model_scope"]["model_elements"]
    assert c["included_elements"]+c["selected_omitted"]==c["selected_elements"]
    doc=ezdxf.read(io.StringIO(dxf.decode()));assert doc.units==6
    lines=doc.modelspace().query("LINE");assert len(lines)==len(doc.modelspace())==c["segments"]
    provenance={x["step_id"]:x for x in r["included"]};groups={}
    for line in lines:
        tags=line.get_xdata("ARQUITECT")
        assert len(tags)==3 and tags[0].value==source_sha
        step=tags[2].value;assert provenance[step]["guid"]==tags[1].value
        assert line.dxf.layer==report_config["discipline"]+"_"+provenance[step]["type"].upper()
        assert line.dxf.start.z==line.dxf.end.z==0
        groups.setdefault(step,[]).append([list(line.dxf.start)[:2],list(line.dxf.end)[:2]])
    assert set(groups)==set(provenance)
    assert all(len(v)==provenance[k]["segments"] for k,v in groups.items())
    signature=proposal_id([{"guid":provenance[k]["guid"],"step_id":k,"type":provenance[k]["type"],"segments":v} for k,v in groups.items()])
    assert signature==r["segment_content_sha256"]
    pw,ph=PAPERS[report_config["paper"]];scale=report_config["scale"]
    viewport=[v for v in doc.layouts.get("LAMINA").query("VIEWPORT") if v.dxf.id>1]
    assert len(viewport)==1 and math.isclose(viewport[0].dxf.view_height,(ph-72)*scale/1000)
    ex=r["extent_m"];x0,y0,x1,y1=ex;factor=1000*PT/scale
    offset_x=15*PT+((pw-30)*PT-(x1-x0)*factor)/2
    offset_y=42*PT+((ph-72)*PT-(y1-y0)*factor)/2
    def map_point(p):return (offset_x+(p[0]-x0)*factor,offset_y+(y1-p[1])*factor)
    # Use adequate numeric bins with neighboring-bin matching if serialized
    # PDF decimal precision differs at a 0.01 pt rounding boundary.
    expected_float=[tuple(sorted((map_point(a),map_point(b)))) for v in groups.values() for a,b in v]
    color=PDF_COLORS[report_config["discipline"]]
    actual=[]
    with fitz.open(stream=pdf,filetype="pdf") as d:
        assert len(d)==1 and "BORRADOR DOCUMENTAL" in d[0].get_text()
        assert "REV UNVERIFIED" in d[0].get_text()
        assert abs(d[0].rect.width-pw*PT)<.01 and abs(d[0].rect.height-ph*PT)<.01
        for path in d[0].get_drawings():
            if path.get("color") is None or any(abs(a-b)>.001 for a,b in zip(path["color"],color)):continue
            if path["rect"].y0>(ph-24)*PT:continue # dedicated legend outside viewport
            for item in path["items"]:
                if item[0]=="l":
                    a,b=item[1:];actual.append(tuple(sorted((tuple(a),tuple(b)))))
                elif item[0]=="re":
                    rect=item[1];points=[rect.tl,rect.tr,rect.br,rect.bl]
                    actual.extend(tuple(sorted((tuple(a),tuple(b)))) for a,b in zip(points,points[1:]+points[:1]))
                else:raise AssertionError("Unexpected generated path item: "+item[0])
    assert len(actual)==len(expected_float),(len(actual),len(expected_float))
    # Match exact multiplicities within 0.02 pt (PDF float serialization),
    # never compare visual equivalence or infer a CAD path outside this draft.
    af=sorted(actual);ef=sorted(expected_float)
    # Sorting by floating x can differ for ties due PDF quantization; use
    # spatial bins for the first endpoint then nearest exact pair.
    bins=collections.defaultdict(list)
    for pair in af:bins[(round(pair[0][0]*40),round(pair[0][1]*40))].append(pair)
    max_error=0.
    for pair in ef:
        bx,by=round(pair[0][0]*40),round(pair[0][1]*40)
        found=None
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                key=(bx+dx,by+dy)
                for i,other in enumerate(bins[key]):
                    diff=max(abs(a-b) for p,q in zip(pair,other) for a,b in zip(p,q))
                    if diff<=.02 and (found is None or diff<found[0]):found=(diff,key,i)
        assert found is not None,"Generated PDF path not mapped to DXF exposed line"
        err,key,i=found;max_error=max(max_error,err);bins[key].pop(i)
    assert not any(bins.values())
    # Independent original source spot-check: exact STEP/GUID/class, unique
    # relation target and raw mesh XY/z envelope; not full geometric fidelity.
    import ifcopenshell,ifcopenshell.geom
    model=ifcopenshell.file.from_string(source.decode("utf-8-sig"))
    settings=ifcopenshell.geom.settings();settings.set("use-world-coords",True);settings.set("convert-back-units",False)
    # Independent source relation inventory for every emitted element; this
    # verifies selected literal containment/ancestry, not geometry completeness.
    containment=collections.defaultdict(list);parents=collections.defaultdict(list)
    for rel in model.by_type("IfcRelContainedInSpatialStructure"):
        for elem in rel.RelatedElements:containment[elem.id()].append(rel)
    for rel in model.by_type("IfcRelAggregates"):
        for elem in rel.RelatedObjects:parents[elem.id()].append(rel)
    source_entities={}
    expanded=report_config["schema"]=="large-specialty-storey-spaces-draft/v1"
    if expanded:
        terminal=r["storey"]["terminal_storey_guard"];assert terminal["status"]=="unique_terminal_storey_boundary"
        ancestor=model.by_id(report_config["storey_step_id"])
        for hop in terminal["aggregation_chain"]:
            assert (ancestor.id(),ancestor.GlobalId)==(hop["child"]["step_id"],hop["child"]["guid"])
            rs=parents[ancestor.id()];assert len(rs)==1
            assert (rs[0].id(),rs[0].GlobalId)==(hop["aggregation_relationship"]["step_id"],hop["aggregation_relationship"]["guid"])
            ancestor=rs[0].RelatingObject
            assert (ancestor.id(),ancestor.GlobalId,ancestor.is_a())==(hop["parent"]["step_id"],hop["parent"]["guid"],hop["parent"]["type"])
        assert not parents[ancestor.id()]
    for step,p in provenance.items():
        e=model.by_id(step);source_entities[step]=e
        assert e.GlobalId==p["guid"] and e.is_a()==p["type"]
        rels=containment[step]
        assert len(rels)==1 and rels[0].id()==p["containment_relation_step_id"]
        target=rels[0].RelatingStructure
        if expanded:
            assert (rels[0].id(),rels[0].GlobalId,rels[0].is_a())==(p["containment_relationship"]["step_id"],p["containment_relationship"]["guid"],p["containment_relationship"]["type"])
            assert (target.id(),target.GlobalId,target.is_a())==(p["containment_target"]["step_id"],p["containment_target"]["guid"],p["containment_target"]["type"])
        if p.get("selection_scope")=="explicit_space_descendant":
            seen=set()
            for hop in p["aggregation_chain"]:
                assert target.is_a("IfcSpace") and target.id() not in seen
                seen.add(target.id())
                assert (target.id(),target.GlobalId)==(hop["child"]["step_id"],hop["child"]["guid"])
                rs=parents[target.id()]
                assert len(rs)==1 and (rs[0].id(),rs[0].GlobalId)==(hop["aggregation_relationship"]["step_id"],hop["aggregation_relationship"]["guid"])
                target=rs[0].RelatingObject
                assert (target.id(),target.GlobalId,target.is_a())==(hop["parent"]["step_id"],hop["parent"]["guid"],hop["parent"]["type"])
            assert seen
        else:
            if expanded:assert p["selection_scope"]=="direct_storey" and not p["aggregation_chain"]
        assert target.is_a("IfcBuildingStorey") and target.id()==report_config["storey_step_id"] and target.GlobalId==report_config["storey_guid"]
    sampled=sorted(groups);sample={sampled[i] for i in {0,len(sampled)//2,len(sampled)-1}}
    if expanded:
        descendant=[k for k in sampled if provenance[k].get("selection_scope")=="explicit_space_descendant"]
        direct=[k for k in sampled if provenance[k].get("selection_scope")=="direct_storey"]
        for subset in (direct,descendant):
            if subset:sample.add(subset[len(subset)//2])
    for step in sorted(sample):
        e=source_entities[step]
        source_shape=ifcopenshell.geom.create_shape(settings,e)
        verts=list(source_shape.geometry.verts)
        xs,ys,zs=verts[0::3],verts[1::3],verts[2::3]
        assert xs and min(zs)<=report_config["band_top"] and max(zs)>=report_config["band_bottom"]
        for line in groups[step]:
            for x,y in line:assert min(xs)-1e-4<=x<=max(xs)+1e-4 and min(ys)-1e-4<=y<=max(ys)+1e-4
    return {"coverage":c,"omission_reasons":dict(collections.Counter(x["reason"] for x in r["selected_omitted"])),
            "unselected_reasons":dict(collections.Counter(x["reason"] for x in r["unselected"])),
            "extent_m":r["extent_m"],"package_bytes":len(blob),"uncompressed_package_bytes":uncompressed,"segment_content_sha256":signature,
            "dxf_lines_rechecked":len(lines),"pdf_lines_rechecked":len(actual),"max_pdf_endpoint_deviation_pt":max_error,
            "source_identities_and_ancestry_rechecked":len(source_entities),"source_elements_spot_checked":len(sample),"source_spot_check":"exact all emitted GUID/STEP/containment/ancestry, sampled mesh envelope only","professional_approval":False}


async def main(path,full_band,model_name,with_spaces=False):
    model_meta=MODELS[model_name];source_sha=model_meta["sha256"];source_size=model_meta["size"]
    source=Path(path).read_bytes();assert len(source)==source_size and sha(source)==source_sha
    assert large_ifc.capacity_check(),"Dedicated host capacity not verified"
    token=secrets.token_urlsafe(32);auth={"Authorization":"Bearer "+token,"Content-Type":"application/octet-stream",
        "Content-Length":str(len(source)),"X-IFC-Name":model_meta["filename"],"X-IFC-SHA256":source_sha}
    app=create_app(sha(token.encode()),recheck_capacity=True,enable_specialty=True)
    processes=[];lock=threading.Lock();stop=threading.Event();peaks={"parent_rss_kib":0,"worker_rss_kib":0,"simultaneous_rss_kib":0}
    original=ifc_runtime.subprocess.Popen
    def tracked(*a,**kw):
        p=original(*a,**kw)
        with lock:processes.append(p)
        return p
    def monitor():
        while not stop.is_set():
            with lock:running=[p.pid for p in processes if p.poll() is None]
            parent=rss(os.getpid());children=sum(rss(p) for p in running)
            peaks["parent_rss_kib"]=max(peaks["parent_rss_kib"],parent)
            peaks["worker_rss_kib"]=max(peaks["worker_rss_kib"],children)
            peaks["simultaneous_rss_kib"]=max(peaks["simultaneous_rss_kib"],parent+children)
            stop.wait(.025)
    ifc_runtime.subprocess.Popen=tracked
    t=threading.Thread(target=monitor,daemon=True);t.start()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",1234)),base_url="http://localhost",trust_env=False) as c:
            start=time.monotonic();cpu0=resource.getrusage(resource.RUSAGE_CHILDREN)
            x=await c.post(BASE+("/storeys-with-spaces" if with_spaces else "/storeys"),content=source,headers={**auth,**({"X-Confirm-Space-Ancestry":"true"} if with_spaces else {})})
            if x.status_code!=200:
                print(json.dumps({"status":"catalog_abstained","http_status":x.status_code,"source_sha256":source_sha,"source_bytes":source_size,"discipline":model_meta["discipline"],"reason":x.text,"catalog_seconds":time.monotonic()-start,"sampled_peaks":peaks,"worker_children":len(processes),"unreaped":sum(p.poll() is None for p in processes)},indent=2))
                return
            catalog=x.json();cat_seconds=time.monotonic()-start
            print(f"catalog complete {cat_seconds:.2f}s",file=sys.stderr,flush=True)
            s=next(s for s in catalog["storeys"] if s["name"]==model_meta.get("storey_name","Second Floor"))
            assert s["step_id"]==model_meta["storey_step_id"] and s["guid"]==model_meta["storey_guid"]
            lo,hi,z=model_meta.get("full_band",(4.57,9.25,5.77)) if full_band else model_meta.get("narrow_band",(4.3,4.9,4.57))
            config={"schema":"large-specialty-storey-spaces-draft/v1" if with_spaces else "large-specialty-draft/v1","storey_guid":s["guid"],"storey_step_id":s["step_id"],"level":model_meta.get("storey_name","Second Floor"),
                    "discipline":model_meta["discipline"],"mode":"projection","section_z":z,"band_bottom":lo,"band_top":hi,"scale":200,"paper":"A2",
                    "confirm_explicit_storey_scope":True}
            if with_spaces:config["confirm_explicit_space_ancestry"]=True
            start=time.monotonic();r=await c.post(BASE+"/generate",content=source,headers={**auth,"X-Draft-Config":json.dumps(config,separators=(",",":"))})
            gen_seconds=time.monotonic()-start;cpu1=resource.getrusage(resource.RUSAGE_CHILDREN)

            if r.status_code!=200:
                # Explicit bounded failure is a useful falsification, not a
                # reason to quietly change floor band or resource caps.
                print(json.dumps({"source_sha256":source_sha,"source_bytes":source_size,"discipline":model_meta["discipline"],
                    "status":"generation_abstained","http_status":r.status_code,"reason":r.text,
                    "catalog_seconds":cat_seconds,"generation_seconds":gen_seconds,"child_cpu_seconds_total":(cpu1.ru_utime+cpu1.ru_stime)-(cpu0.ru_utime+cpu0.ru_stime),"worker_exit_codes":[p.poll() for p in processes],"selected_direct_elements":s["explicit_direct_elements"],"selected_space_descendants":s.get("explicit_unique_space_descendant_elements",0),"scope_catalog_storey_guard":s.get("terminal_storey_guard",{}).get("status"),
                    "model_scope":catalog["model_scope"],"unit_evidence":catalog["unit_evidence"],
                    "sampled_peaks":peaks,"worker_children":len(processes),"unreaped":sum(p.poll() is None for p in processes),
                    "band_m":[lo,hi],"professional_approval":False},indent=2))
                return
            print(f"generation complete {gen_seconds:.2f}s; package {len(r.content)}B",file=sys.stderr,flush=True)
            assert len(processes)==2 and all(p.poll() is not None for p in processes)
    finally:
        stop.set();t.join(timeout=2);ifc_runtime.subprocess.Popen=original
    print("independent source/DXF/PDF readback",file=sys.stderr,flush=True)
    verified=verify_package(r.content,source,config)
    print(json.dumps({"source_sha256":source_sha,"source_bytes":source_size,"discipline":model_meta["discipline"],"scope":"explicit direct + unique aggregated IfcSpace ancestors; existing geometry only" if with_spaces else "explicit direct containment; existing geometry only",
        "catalog_seconds":cat_seconds,"generation_seconds":gen_seconds,"child_cpu_seconds_total":(cpu1.ru_utime+cpu1.ru_stime)-(cpu0.ru_utime+cpu0.ru_stime),
        "sampled_peaks":peaks,"children":len(processes),"unreaped":sum(p.poll() is None for p in processes),
        "band_m":[lo,hi],"scale":200,"paper":"A2","scope_catalog_storey_guard":s.get("terminal_storey_guard",{}).get("status"),**verified},indent=2))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument("source",type=Path);parser.add_argument("--full-band",action="store_true")
    parser.add_argument("--model",choices=MODELS,default="structural")
    parser.add_argument("--with-spaces",action="store_true",help="Explicit separate uniformly bound IfcSpace descendant scope.")
    args=parser.parse_args();asyncio.run(main(args.source,args.full_band,args.model,args.with_spaces))
