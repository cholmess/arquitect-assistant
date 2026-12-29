"""Evidence queue benchmark for a public redacted clinic and explicit synthetic program.
BSI (2020), Medical-Dental Test Files, buildingSMART International, CC BY 4.0.
https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Medical-Dental%20Clinic
No model or output redistributed. No engineering or human-time validation.
"""
import json,sys,time,zipfile,io,csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from app.core.cad_revision import sha
from app.core.anchor_drafting import catalog,schedule_to_rules
from app.api.plan_compiler import schedule_export
from app.core.project_review import build,export

def run(path,output=None):
    p=Path(path);blob=p.read_bytes()
    if sha(blob)!='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880':raise ValueError('Expected licensed redacted clinic fixture.')
    cfg={'levels':[{'level':'N1','section_z':1.2,'band_bottom':0,'band_top':4.57},{'level':'N2','section_z':5.77,'band_bottom':4.57,'band_top':9.25}]}
    c=catalog(p.name,blob,cfg);stream=io.StringIO();w=csv.writer(stream,lineterminator='\n');w.writerow(['level','room','discipline','symbol','template','quantity','source_ref'])
    for a in c['anchors']:w.writerow([a['level'],a['guid'],'electricidad','DEMO','TWO',2,'Synthetic explicit program'])
    w.writerow(['N1','KNOWN_MISSING_FIXTURE','electricidad','DEMO','TWO',2,'Synthetic missing row'])
    rows=stream.getvalue().encode();t={'project':'Clinic QA experiment','revision':'A','scale':200,'paper':'A2','symbols':{'DEMO':[{'kind':'circle','center':[0,0],'radius':.1}]},'templates':{'TWO':[{'offset_m':[-.4,0],'rotation_deg':0},{'offset_m':[.4,0],'rotation_deg':0}]}}
    pr=schedule_to_rules(c,rows,t);start=time.perf_counter();pkg=schedule_export(p.name,blob,cfg,rows,t,pr['confirmation_sha256']);render_s=time.perf_counter()-start
    if output:Path(output).write_bytes(pkg)
    start=time.perf_counter();q=build(pkg);qa_s=time.perf_counter()-start
    start=time.perf_counter();h=export(pkg,q['queue_sha256'],'Synthetic benchmark reviewer',{});export_s=time.perf_counter()-start
    report=json.loads(zipfile.ZipFile(io.BytesIO(h)).read('revision-documental.json'))
    print(json.dumps({'clinic_model_sha256':sha(blob),'sheets':q['sheets'],'raw_evidence_records':q['evidence_count'],'groups':q['item_count'],'priority_counts':q['priority_counts'],'blocked_schedule_rows':len(pr['schedule_blockers']),'blocked_placements':len(pr['placement_proposal']['blocked']),'issue_bytes':len(pkg),'queue_seconds':round(qa_s,3),'checklist_seconds':round(export_s,3),'render_seconds':round(render_s,3),'handoff_bytes':len(h),'professional_approval':report['professional_approval'],'scope':'Public redacted actual geometry + synthetic program; no human review, WTP or engineering validation.'},indent=2))
if __name__=='__main__':run(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else None)
