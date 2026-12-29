"""Exact licensed JSCAD holdout: original-only analysis, not normalized CAD.

See benchmark_cad_holdout.py for source/license and independent refusal.
No real scale validation or technical-design claim. No source redistribution.
"""
import io,json,sys,time,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.core.cad_execution import run
from app.core.cad_base import read_document
from app.core.cad_revision import sha

def benchmark(path):
    source=Path(path).read_bytes()
    digest=sha(source)
    assert digest=='6d761ecb1ab59664425eb1dcc6837a12611536c8e03e3f7855951a76786d159c'
    name='base.dxf';timings={}
    def execute(action,options):
        start=time.perf_counter()
        try:return run(action,options,[source])
        finally:timings[action]=round(time.perf_counter()-start,3)
    try:execute('normalize_preview',{})
    except ValueError as e:assert 'todavía referenciado' in str(e)
    else:raise AssertionError('Unsafe normalization accepted')
    p=execute('source_analysis_preview',{'name':name})
    assert (len(p['metadata_warnings']),len(p['reference_warnings']))==(29,24)
    cert={'source_sha256':digest,'confirmation_sha256':p['confirmation_sha256'],'confirm_analysis_only':True}
    cfg={'level':'N1','unit':'mm','tag_layer':'A-TEXT','confirm_units':True,'source_analysis':cert}
    c=execute('annotation_catalog',{'name':name,'config':cfg})
    ids=[a['anchor_id'] for a in c['anchors'] if a['text']=='2668']
    assert len(ids)==9
    rules={'schema':'cad-text-rule/v1','catalog_sha256':c['catalog_sha256'],'project':'Independent sample marker test','revision':'A','scale':50,'paper':'A3',
           'symbols':{'MARK':[{'kind':'circle','center':[0,0],'radius':.001}]},
           'rule':{'discipline':'electricidad','symbol':'MARK','rotation_deg':0,'offset_m':[0,0],'source_ref':'Illustrative test anchors only','anchor_ids':ids}}
    q=execute('annotation_propose',{'name':name,'config':cfg,'rules':rules})
    out=execute('annotation_export',{'name':name,'config':cfg,'rules':rules,'confirmed':q['confirmation_sha256']})
    with zipfile.ZipFile(io.BytesIO(out)) as a:
        assert a.read('original/base.dxf')==source
        assert a.namelist()==['original/base.dxf','overlays/electricidad.dxf','overlay-contract.json','overlay-review.json']
        d=read_document(a.read('overlays/electricidad.dxf'))
        actual={tuple(round(float(v),3) for v in tuple(e.dxf.insert)[:2]) for e in d.modelspace().query('INSERT')}
        expected={tuple(round(v*1000,3) for v in e['proposed_m']) for e in q['provenance']}
        assert actual==expected and len(actual)==len(ids)
        assert json.loads(a.read('overlay-review.json'))['proposal']['source_analysis']==p
    assert sha(Path(path).read_bytes())==digest
    print(json.dumps({'status':'original_only_overlay_review_required','source_sha256':digest,'original_bytes':len(source),'normalized_bytes_emitted':0,
                      'metadata_warnings':len(p['metadata_warnings']),'retained_reference_warnings':len(p['reference_warnings']),
                      'graphical_entities_checked':p['graphical_entities_checked'],'text_anchors':len(c['anchors']),'selected_duplicate_labels':len(ids),
                      'standalone_native_inserts':len(actual),'positions_match_declared_raw_coordinates':True,'timings_seconds':timings,
                      'scope':'Native metadata problems remain. Source header mm, true scale unknown. Labels selected for illustrative test, not rooms or design.'},indent=2))
if __name__=='__main__':benchmark(sys.argv[1])
