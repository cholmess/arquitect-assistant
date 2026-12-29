"""Bounded offline class-stratified profile; not a full-level draft.

Run with timeout -k 2s 90s python scripts/benchmark_large_specialty_profile.py Clinic_Plumbing.ifc
Exact CC BY 4.0 BSI source only; no source or derivative output.
"""
import sys,resource,time,hashlib,collections,json
from pathlib import Path
resource.setrlimit(resource.RLIMIT_CPU,(75,75));resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
if len(sys.argv)!=2:raise SystemExit('Supply exact local Clinic_Plumbing.ifc path')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.core import large_specialty_worker as w
from app.core.plan_geometry import EPS,clip_polygon,segment,band_outline,validate_vertices
from shapely.geometry import Polygon
from shapely.ops import unary_union

def candidate(vertices,faces,bottom,top):
    polys=[];lines=set()
    for face in faces:
        pts=[vertices[i] for i in face];low=min(p[2] for p in pts);high=max(p[2] for p in pts)
        if low>top+EPS or high<bottom-EPS:continue
        pts=pts if low>=bottom-EPS else clip_polygon(pts,bottom,True)
        # Prior clipping may produce new points, only skip if original max was already inside.
        if high>top+EPS:pts=clip_polygon(pts,top,False)
        if len(pts)<2:continue
        xy=[p[:2] for p in pts];poly=Polygon(xy) if len(xy)>=3 else None
        if poly is not None and poly.is_valid and poly.area>EPS*EPS:polys.append(poly)
        else:
            for i,a in enumerate(xy):
                s=segment(a,xy[(i+1)%len(xy)])
                if s:lines.add(s)
    if polys:
        union=unary_union(polys)
        def rings(g):
            if g.geom_type=='Polygon':
                yield g.exterior.coords
                for p in g.interiors:yield p.coords
            elif hasattr(g,'geoms'):
                for item in g.geoms:yield from rings(item)
        lines=set()
        for ring in rings(union):
            for a,b in zip(ring,ring[1:]):
                s=segment(a,b)
                if s:lines.add(s)
    return sorted(lines)

stats=collections.defaultdict(lambda:[0.,0.]);start=time.monotonic()
def timed(key,fn,*args,**kwargs):
    a,b=time.monotonic(),time.process_time();result=fn(*args,**kwargs);stats[key][0]+=time.monotonic()-a;stats[key][1]+=time.process_time()-b;return result
raw=timed('source_read',lambda:Path(sys.argv[1]).read_bytes());digest=timed('sha256',lambda:hashlib.sha256(raw).hexdigest());assert len(raw)==55834520 and digest=='e662a8d0273694b745a313fc18ee8d4916db03453caa8f9d00d4d80b62bb6e23';assert raw.count(b'#')<=w.MAX_MARKERS
text=raw.decode('utf-8-sig');del raw
declared=timed('step_scan',w.declared_step_ids,text)
import ifcopenshell,ifcopenshell.geom
model=timed('parse',ifcopenshell.file.from_string,text);del text
assert timed('step_parsed_identity',lambda:len(model.wrapped_data.entity_names())==len(declared) and set(model.wrapped_data.entity_names())==declared);del declared
elems,rels,storeys,counts,unit,guids=timed('inventory',w.inventory,model)
assert any(s['step_id']==26418 and s['guid']=='1VB9G8xuL3MArqCPoqhSDK' and s['guid_unique'] for s in storeys)
by_type=collections.defaultdict(list)
for k,e in sorted(elems.items()):
    if len(rels[k])==1 and rels[k][0][1].id()==26418 and e.Representation:by_type[e.is_a()].append(e)
selected=[]
for k,es in sorted(by_type.items()):
    n=max(1,round(len(es)*.1));selected.extend(es[min(len(es)-1,int((i+.5)*len(es)/n))] for i in range(n))
assert 0<len(selected)<=160
cfg=dict(level='Level 2',discipline='otra',scale=200,paper='A2',mode='projection',section_z=5.5,band_bottom=4.57,band_top=9.25)
settings=ifcopenshell.geom.settings();settings.set('use-world-coords',True);settings.set('convert-back-units',False)
iterator=timed('native_iterator',ifcopenshell.geom.iterator,settings,model,1,include=selected)
tris=0;elements=[];n=0
if timed('native_iterator',iterator.initialize):
    while True:
        shape=timed('native_iterator',iterator.get);n+=1
        def mesh():
            vs0,fs0=shape.geometry.verts,shape.geometry.faces;vs=[tuple(vs0[i:i+3]) for i in range(0,len(vs0),3)];fs=[tuple(fs0[i:i+3]) for i in range(0,len(fs0),3)];assert validate_vertices(vs) and all(0<=v<len(vs) for f in fs for v in f);return vs,fs
        vs,fs=timed('mesh_validation',mesh);tris+=len(fs);assert tris<=w.MAX_TRIANGLES
        # alternate order to mitigate warm-cache bias; both compute same complete list
        if n%2:
            a=timed('baseline_projection',band_outline,vs,fs,4.57,9.25);b=timed('candidate_projection',candidate,vs,fs,4.57,9.25)
        else:
            b=timed('candidate_projection',candidate,vs,fs,4.57,9.25);a=timed('baseline_projection',band_outline,vs,fs,4.57,9.25)
        assert a==b,(n,len(a),len(b))
        if a:elements.append({**w.element_info(elems[shape.id]),'segments':a,'discipline':'otra','source_sha256':digest})
        if not timed('native_iterator',iterator.next):break
segments=sum(len(e['segments']) for e in elements);assert segments<=w.MAX_SEGMENTS
ex=timed('bounds',w.bounds,elements)
meta={'sheet_id':'DRAFT','title':'Existing model projection','revision':'UNVERIFIED','project_code':'LOCAL-OPERATOR','project_title':'Profile subset only','office':'No office attribution','discipline':'otra','level':'Level 2','date':'NOT DECLARED','purpose':'Profile subset only','prepared_by':'Local operator draft, not professional'}
dxf=timed('dxf_emit_readback',w.generate_dxf,elements,ex,'Level 2','otra',200,'A2',sheet_meta=meta)
pdf=timed('pdf_emit_readback',w.documentary_pdf,elements,ex,cfg,meta)
print(json.dumps({'subset_classes':dict(collections.Counter(e.is_a() for e in selected)),'population_classes':{k:len(v) for k,v in by_type.items()},'selected':len(selected),'native_output':n,'included':len(elements),'triangles':tris,'segments':segments,'stats_wall_cpu':stats,'equal_all':True,'rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'wall':time.monotonic()-start,'artifact_bytes':[len(dxf),len(pdf)]},indent=2))
