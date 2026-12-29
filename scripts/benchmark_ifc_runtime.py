"""Compare sequential vs bounded parallel IFC kernel execution without changing output order.
Source: BSI (2020) Medical-Dental Test Files, CC BY 4.0; see benchmark_anchor_drafting.py.
Only synthetic metadata revision; input model and artifacts never redistributed.
"""
import json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import ifcopenshell
from app.core.cad_revision import sha,proposal_id
from app.core.plan_compiler import geometry,model_geometry_config
from app.core.ifc_runtime import prefetch_views,geometry_key,MAX_KERNELS

def run(path):
    original=Path(path).read_bytes()
    assert sha(original)=='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880'
    levels=[{'level':'N1','section_z':1.2,'band_bottom':0,'band_top':4.57},{'level':'N2','section_z':5.77,'band_bottom':4.57,'band_top':9.25}]
    cfg=model_geometry_config(levels,'arquitectura')
    rooms_cfg={**cfg,'rooms_only':True}
    t=time.perf_counter();rooms=geometry(original,rooms_cfg)['views'];room_s=time.perf_counter()-t
    model=ifcopenshell.file.from_string(original.decode())
    model.by_guid(rooms[0]['rooms'][0]['guid']).LongName='Synthetic revised room label'
    revised=model.to_string().encode()
    jobs=[(original,cfg),(revised,cfg)]
    t=time.perf_counter()
    sequential={geometry_key(blob,c):geometry(blob,c)['views'] for blob,c in jobs}
    sequential_s=time.perf_counter()-t
    t=time.perf_counter();parallel={};prefetch_views(geometry,jobs,parallel);parallel_s=time.perf_counter()-t
    assert parallel==sequential,"Parallel extraction changed output; never sort or reorder to mask this."
    full=sequential[geometry_key(original,cfg)]
    room_exact=all(a['rooms']==b['rooms'] and a['room_omissions']==b['room_omissions'] for a,b in zip(rooms,full))
    print(json.dumps({'source_sha256':sha(original),'kernel_limit':MAX_KERNELS,'room_only_seconds':round(room_s,3),
        'room_only_vs_full_exact_room_records':room_exact,
        'sequential_two_full_seconds':round(sequential_s,3),'bounded_two_full_seconds':round(parallel_s,3),
        'speedup':round(sequential_s/parallel_s,3),'exact_all_views_equal':True,
        'full_view_sha256':[proposal_id(v) for v in full],
        'triangles':full[0]['triangles'],'elements_by_level':[len(v['elements']) for v in full],'rooms_by_level':[len(v['rooms']) for v in full],
        'scope':'Single run, same local runtime, public geometry + synthetic metadata modification. No professional drawing QA or production concurrency SLA.'},indent=2))
if __name__=='__main__':run(sys.argv[1])
