"""Reissue on a local synthetic edit to public redacted clinic architecture.
Source attribution: BSI (2020) Medical-Dental Test Files, CC BY 4.0.
See benchmark_anchor_drafting.py. Does not redistribute source/derived models.
"""
import sys,time,json,io,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import ifcopenshell
from app.core.anchor_drafting import catalog,make_overlay
from app.core.anchor_revision import baseline_recipe,reconcile,reissue
from app.core.cad_revision import sha

def run(path):
    source=Path(path);blob=source.read_bytes()
    assert sha(blob)=='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880'
    cfg={'levels':[{'level':'N1','section_z':1.2,'band_bottom':0,'band_top':4.57},{'level':'N2','section_z':5.77,'band_bottom':4.57,'band_top':9.25}]}
    c=catalog(source.name,blob,cfg)
    rules={'schema':'anchor-rules/v1','catalog_sha256':c['catalog_sha256'],'project':'Clinic revision benchmark','revision':'A','scale':200,'paper':'A2',
        'symbols':{'DEMO':[{'kind':'circle','center':[0,0],'radius':.1}]},
        'rules':[{'id_prefix':'DEMO','kind':'symbol','discipline':'electricidad','anchor_ids':[a['anchor_id'] for a in c['anchors']],'offset_m':[0,0],'rotation_deg':0,'symbol':'DEMO','source_ref':'Synthetic explicit marker'},
                 {'id_prefix':'LAB','kind':'label','discipline':'electricidad','anchor_ids':[next(a['anchor_id'] for a in c['anchors'] if a['level']=='N1' and a['name'] and a['label'])],'offset_m':[0,0],'template':'{label}','source_ref':'Synthetic explicit text'}]}
    p=make_overlay(c,rules);r=baseline_recipe(c,cfg,p)
    target=next(a for a in c['anchors'] if a['anchor_id']==rules['rules'][1]['anchor_ids'][0])
    f=ifcopenshell.file.from_string(blob.decode());room=f.by_guid(target['guid']);room.LongName='Synthetic revised room label'
    new=f.to_string().encode()
    start=time.perf_counter();result=reconcile(source.name,blob,'clinic-rev.ifc',new,r,cfg,'B');preview=time.perf_counter()-start
    assert result['can_export'],result['unresolved_selections']
    assert any(x['status']=='keep_prior' and x['level']=='N2' for x in result['sheet_delta']),result['sheet_delta']
    start=time.perf_counter();pack=reissue(source.name,blob,'clinic-rev.ifc',new,r,cfg,'B',result['confirmation_sha256']);export=time.perf_counter()-start
    with zipfile.ZipFile(io.BytesIO(pack)) as z:artifacts=[n for n in z.namelist() if n.endswith(('.dxf','.pdf'))]
    print(json.dumps({'rooms':len(c['anchors']),'old_placements':p['proposed'],'reissued_placements':result['counts']['current_placements'],'changed_rooms':sum(x['status']=='changed' for x in result['changes']),
        'sheet_delta':result['sheet_delta'],'generated_artifacts':artifacts,'preview_seconds':round(preview,2),'export_seconds_including_recalculation':round(export,2),
        'scope':'Synthetic room metadata edit in actual redacted IFC geometry, not a real issued revision, timing of local software only.'},indent=2))
if __name__=='__main__':run(sys.argv[1])
