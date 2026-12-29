"""Integrated full issue benchmark on public redacted architecture geometry.
Source: BSI (2020) Medical-Dental Test Files, CC BY 4.0; attribution and URL
in benchmark_anchor_drafting.py. Synthetic metadata change, not issued design.
No redistribution of source or output files.
"""
import time,sys,json,io,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import ifcopenshell
from app.core.anchor_drafting import catalog,make_overlay
from app.api.plan_compiler import anchor_export
from app.core.project_reissue import inspect_project,compute,export
from app.core.issue_assembly import inspect
from app.core.cad_revision import sha

def run(path):
    name=Path(path).name;blob=Path(path).read_bytes()
    assert sha(blob)=='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880'
    cfg={'levels':[{'level':'N1','section_z':1.2,'band_bottom':0,'band_top':4.57},{'level':'N2','section_z':5.77,'band_bottom':4.57,'band_top':9.25}]}
    c=catalog(name,blob,cfg)
    target=next(a for a in c['anchors'] if a['level']=='N1' and a['name'] and a['label'])
    rules={'schema':'anchor-rules/v1','catalog_sha256':c['catalog_sha256'],'project':'Clinic project benchmark','revision':'A','scale':200,'paper':'A2',
        'symbols':{'DEMO':[{'kind':'circle','center':[0,0],'radius':.1}]},
        'rules':[{'id_prefix':'DEMO','kind':'symbol','discipline':'electricidad','anchor_ids':[a['anchor_id'] for a in c['anchors']],'offset_m':[0,0],'symbol':'DEMO','rotation_deg':0,'source_ref':'Synthetic explicit marker'},
                 {'id_prefix':'LAB','kind':'label','discipline':'electricidad','anchor_ids':[target['anchor_id']],'offset_m':[0,0],'template':'{label}','source_ref':'Synthetic explicit text'}]}
    p=make_overlay(c,rules)
    start=time.perf_counter();previous=anchor_export(name,blob,cfg,rules,p['confirmation_sha256'],True);baseline_s=time.perf_counter()-start
    start=time.perf_counter();info=inspect_project(previous);inspect_s=time.perf_counter()-start
    f=ifcopenshell.file.from_string(blob.decode());f.by_guid(target['guid']).LongName='Synthetic revised room label';new=f.to_string().encode()
    start=time.perf_counter();r=compute(previous,name,blob,'clinic-rev.ifc',new,info['config'],'B');review_s=time.perf_counter()-start
    assert r['counts']=={'retained':3,'regenerate':1,'new':0,'retired_review':0},r['counts']
    start=time.perf_counter();full=export(previous,name,blob,'clinic-rev.ifc',new,info['config'],'B',r['confirmation_sha256']);export_s=time.perf_counter()-start
    start=time.perf_counter();report=inspect(full);verify_s=time.perf_counter()-start
    with zipfile.ZipFile(io.BytesIO(previous)) as a,zipfile.ZipFile(io.BytesIO(full)) as b:
        all_files=[n for n in b.namelist() if n.endswith(('.dxf','.pdf'))]
        retained=[n for n in all_files if n in a.namelist() and a.read(n)==b.read(n)]
        assert len(all_files)==8 and len(retained)==6,len(retained)
    print(json.dumps({'rooms':len(c['anchors']),'placements':p['proposed'],'sheet_delta':r['counts'],'active_sheets':len(report['sheets']),
        'byte_exact_retained_artifacts':len(retained),'total_active_artifacts':len(all_files),'initial_issue_seconds':round(baseline_s,2),
        'inspect_seconds':round(inspect_s,2),'review_seconds':round(review_s,2),'integrated_export_seconds':round(export_s,2),'verify_seconds':round(verify_s,2),
        'previous_zip_bytes':len(previous),'complete_zip_bytes':len(full),'scope':'Synthetic metadata edit using real redacted geometry; not human time, ROI or actual issued drawing.'},indent=2))
if __name__=='__main__':run(sys.argv[1])
