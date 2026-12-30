"""Local process for bounded IFC mesh extraction and documentary projection."""
import json
import hashlib
import sys
from plan_geometry import cut_triangles,band_outline,validate_vertices,room_polygon

MAX_ELEMENTS=3500
MAX_TRIANGLES=500_000
MAX_SEGMENTS=100_000

def run():
    # Fail closed if this host cannot enforce the worker resource ceilings.
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(75,75))
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    import ifcopenshell
    import ifcopenshell.geom
    cfg=json.loads(sys.stdin.buffer.readline(4096))
    raw=sys.stdin.buffer.read(16*1024*1024+1)
    if len(raw)>16*1024*1024:raise ValueError
    text=raw.decode('utf-8-sig')
    if not text.lstrip().startswith('ISO-10303-21;') or not text.rstrip().endswith('END-ISO-10303-21;'):raise ValueError
    model=ifcopenshell.file.from_string(text)
    candidates=[] if cfg.get('rooms_only') else [x for x in model.by_type('IfcElement') if not x.is_a('IfcOpeningElement')]
    if len(candidates)>MAX_ELEMENTS:return {'error':'Máximo 3500 elementos IFC por modelo.'}
    rooms=model.by_type('IfcSpace') if cfg.get('include_rooms') else []
    if len(rooms)>2000:return {'error':'Máximo 2000 recintos IFC por modelo.'}
    eligible=[x for x in [*candidates,*rooms] if x.Representation]
    omitted=[{'step_id':x.id(),'guid':x.GlobalId,'type':x.is_a(),'reason':'no_representation'} for x in candidates if not x.Representation]
    settings=ifcopenshell.geom.settings()
    settings.set('use-world-coords',True)
    settings.set('convert-back-units',False)
    bound=cfg.get('bound_view_evidence') is True
    views=cfg.get('views') or [cfg]
    if bound and (set(cfg)!={'views','include_rooms','bound_view_evidence'} or cfg['include_rooms'] is not False
                  or not isinstance(views,list) or not all(isinstance(v,dict) and set(v)=={'mode','z','bottom','top'} and v['mode'] in ('section','projection') for v in views)):
        raise ValueError("Invalid bound-view extraction request.")
    if not 1<=len(views)<=8:return {'error':'Máximo ocho niveles por modelo.'}
    results=[{'elements':[],'omitted':list(omitted),'segments':0,'rooms':[],'room_omissions':[{'guid':x.GlobalId,'step_id':x.id(),'reason':'no_representation'} for x in rooms if not x.Representation]} for _ in views]
    seen=set();triangles=0;total_segments=0
    if eligible:
        iterator=ifcopenshell.geom.iterator(settings,model,1,include=eligible)
        if iterator.initialize():
            while True:
                shape=iterator.get()
                entity=model.by_id(shape.id)
                seen.add(entity.id())
                info={'step_id':entity.id(),'guid':entity.GlobalId,'type':entity.is_a()}
                is_room=entity.is_a('IfcSpace')
                try:
                    v=shape.geometry.verts;f=shape.geometry.faces
                    verts=[tuple(v[i:i+3]) for i in range(0,len(v),3)]
                    faces=[tuple(f[i:i+3]) for i in range(0,len(f),3)]
                    triangles+=len(faces)
                    if triangles>MAX_TRIANGLES:return {'error':'Límite de triángulos IFC excedido.'}
                    if not verts or not faces or not validate_vertices(verts):raise ValueError
                    extent=(min(p[2] for p in verts),max(p[2] for p in verts))
                except Exception:
                    for result in results:result['room_omissions' if is_room else 'omitted'].append({**info,'reason':'unsupported_geometry'})
                else:
                    for view,result in zip(views,results):
                        try:
                            if view['mode']=='section':
                                z=view['z']
                                lines,coplanar=cut_triangles(verts,faces,z) if extent[0]-1e-6<=z<=extent[1]+1e-6 else ([],0)
                            else:
                                lo,hi=view['bottom'],view['top']
                                lines=band_outline(verts,faces,lo,hi) if extent[0]<=hi and extent[1]>=lo else []
                                coplanar=0
                            if is_room:
                                if not lines:
                                    result['room_omissions'].append({**info,'reason':'outside_or_no_section'})
                                    continue
                                poly=room_polygon(lines)
                                if not poly:
                                    result['room_omissions'].append({**info,'reason':'room_cut_not_unique_closed_polygon'})
                                else:
                                    result['rooms'].append({**info,'name':entity.Name,'label':entity.LongName,'polygon':poly})
                                continue
                            result['segments']+=len(lines);total_segments+=len(lines)
                            if total_segments>MAX_SEGMENTS:return {'error':'Límite agregado de segmentos de plano excedido.'}
                            if lines:result['elements'].append({**info,'segments':lines,'coplanar_faces_skipped':coplanar})
                            else:result['omitted'].append({**info,'reason':'coplanar_or_outside_cut' if coplanar else 'outside_or_no_section'})
                        except Exception:
                            result['room_omissions' if is_room else 'omitted'].append({**info,'reason':'unsupported_geometry'})
                if not iterator.next():break
    for ent in eligible:
        if ent.id() not in seen:
            for result in results:result['room_omissions' if ent.is_a('IfcSpace') else 'omitted'].append({'step_id':ent.id(),'guid':ent.GlobalId,'type':ent.is_a(),'reason':'kernel_no_output'})
    for result in results:
        result.update({'schema':model.schema,'input_elements':len(candidates),'input_rooms':len(rooms),'triangles':triangles,'coordinates':'IFC project world coordinates in SI metres, not map/geographic registration'})
    if bound:
        # Optional evidence-only transport. The legacy geometry/direct
        # compiler result is unchanged. Bind the actual raw source and each
        # returned result to its request/ordinal; no additional kernel pass.
        def digest(result):
            return hashlib.sha256(json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        source_sha256=hashlib.sha256(raw).hexdigest()
        bound_views=[]
        for i,(v,result) in enumerate(zip(views,results)):
            binding={'index':i,'request':v,'result_sha256':digest(result)}
            bound_views.append({**binding,'result':result,'binding_sha256':digest({'source_sha256':source_sha256,**binding})})
        return {'schema':'ifc-bound-geometry-views/v1','source_sha256':source_sha256,'views':bound_views}
    return {'views':results} if 'views' in cfg else results[0]

if __name__=='__main__':
    try:
        print(json.dumps(run(),ensure_ascii=False,allow_nan=False))
    except Exception:
        print(json.dumps({'error':'IFC STEP inválido, geometría no compatible o límite del motor.'}))
