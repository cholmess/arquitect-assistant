"""Licensed external DXF parser sample, no claimed project scale or professional QA.
Source: https://github.com/jscad/sample-files/blob/master/dxf/dxf-parser/floorplan.dxf
License: MIT per https://github.com/jscad/sample-files/blob/master/README.md
No source or derived files redistributed. Markers are illustrative only.
"""
import io,json,sys,time,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.core.cad_execution import run
from app.core.cad_base import read_document
from app.core.cad_revision import sha

def benchmark(path):
    source=Path(path).read_bytes()
    assert sha(source)=='6d761ecb1ab59664425eb1dcc6837a12611536c8e03e3f7855951a76786d159c'
    start=time.perf_counter();p=run('normalize_preview',{},[source]);preview_s=time.perf_counter()-start
    start=time.perf_counter();z=run('normalize_export',{'confirmed':p['confirmation_sha256']},[source]);normalize_s=time.perf_counter()-start
    with zipfile.ZipFile(io.BytesIO(z)) as a:
        b=a.read('normalizado/base.dxf');assert a.read('original/base.dxf')==source
    name='base.dxf';cfg={'level':'N1','unit':'mm','tag_layer':'A-TEXT','confirm_units':True}
    start=time.perf_counter();c=run('annotation_catalog',{'name':name,'config':cfg},[b]);catalog_s=time.perf_counter()-start
    # Duplicate text intentionally selected by exact distinct handles, not floorplan semantics.
    ids=[a['anchor_id'] for a in c['anchors'] if a['text']=='2668']
    rules={'schema':'cad-text-rule/v1','catalog_sha256':c['catalog_sha256'],'project':'Independent sample marker test','revision':'A','scale':50,'paper':'A3',
           'symbols':{'MARK':[{'kind':'circle','center':[0,0],'radius':.001}]},
           'rule':{'discipline':'electricidad','symbol':'MARK','rotation_deg':0,'offset_m':[0,0],'source_ref':'Illustrative test anchors only','anchor_ids':ids}}
    start=time.perf_counter();q=run('annotation_propose',{'name':name,'config':cfg,'rules':rules},[b]);proposal_s=time.perf_counter()-start
    start=time.perf_counter();out=run('annotation_export',{'name':name,'config':cfg,'rules':rules,'confirmed':q['confirmation_sha256']},[b]);export_s=time.perf_counter()-start
    with zipfile.ZipFile(io.BytesIO(out)) as a:
        assert a.read('original/base.dxf')==b
        d=read_document(a.read('overlays/electricidad.dxf'))
        actual={tuple(round(float(v),3) for v in tuple(e.dxf.insert)[:2]) for e in d.modelspace().query('INSERT')}
        expected={tuple(round(v*1000,3) for v in e['proposed_m']) for e in q['provenance']}
        assert actual==expected and len(actual)==len(ids)
    print(json.dumps({'original_bytes':len(source),'normalized_bytes':len(b),'audit_fixes':len(p['changes']),
        'graphical_entities_verified':p['original_graphical_entities_verified'],'text_anchors':len(c['anchors']),'selected_duplicate_labels':len(ids),
        'standalone_native_inserts':len(actual),'positions_match_declared_raw_coordinates':True,'preview_normalization_seconds':round(preview_s,3),
        'normalization_export_seconds':round(normalize_s,3),'catalog_seconds':round(catalog_s,3),'proposal_seconds':round(proposal_s,3),'overlay_export_seconds':round(export_s,3),
        'scope':'Source header INSUNITS mm, true architectural scale is unknown and NOT validated. Selected labels are exact text handles, not rooms nor electrical design.'},indent=2))
if __name__=='__main__':benchmark(sys.argv[1])
