"""Public architectural IFC + synthetic explicit equipment schedule.
BSI (2020) "Medical-Dental Test Files," buildingSMART International, CC BY 4.0.
Source: https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Medical-Dental%20Clinic
No models or outputs redistributed. Device symbols are illustrative, not design.
"""
import csv,io,json,sys,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.core.anchor_drafting import catalog,make_overlay,schedule_to_rules
from app.core.plan_compiler import compile_plans
from app.core.cad_revision import sha

def run(path,build=False):
    p=Path(path);blob=p.read_bytes()
    assert sha(blob)=='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880'
    cfg={'levels':[{'level':'N1','section_z':1.2,'band_bottom':0,'band_top':4.57},{'level':'N2','section_z':5.77,'band_bottom':4.57,'band_top':9.25}]}
    start=time.perf_counter();c=catalog(p.name,blob,cfg);cat_time=time.perf_counter()-start
    library={'DEMO':[{'kind':'circle','center':[0,0],'radius':.1}]}
    r={'schema':'anchor-rules/v1','catalog_sha256':c['catalog_sha256'],'project':'Public Clinic Demo','revision':'A','scale':200,'paper':'A2',
       'symbols':library,'rules':[{'id_prefix':'DEMO','kind':'symbol','discipline':'electricidad','anchor_ids':[a['anchor_id'] for a in c['anchors']],'offset_m':[0,0],'symbol':'DEMO','rotation_deg':0,'source_ref':'Synthetic explicit marker'}]}
    a=make_overlay(c,r)
    out=io.StringIO();w=csv.writer(out,lineterminator='\n');w.writerow(['level','room','discipline','symbol','template','quantity','source_ref'])
    for x in c['anchors']:w.writerow([x['level'],x['guid'],'electricidad','DEMO','TWO',2,'Synthetic repeated schedule'])
    templates={'project':'Public Clinic Demo','revision':'A','scale':200,'paper':'A2','symbols':library,
               'templates':{'TWO':[{'offset_m':[-.4,0],'rotation_deg':0},{'offset_m':[.4,0],'rotation_deg':0}]}}
    start=time.perf_counter();s=schedule_to_rules(c,out.getvalue().encode(),templates);rule_time=time.perf_counter()-start
    result={'anchors':len(c['anchors']),'omitted_records':len(c['omitted']),'catalog_seconds':round(cat_time,3),'one_rule_placements':a['proposed'],
            'schedule_rows':s['input_rows'],'schedule_requested':s['requested_placements'],'schedule_proposals':s['proposed'],'geometry_blockers':len(s['placement_proposal']['blocked']),
            'grouped_rules':s['rules_count'],'rule_seconds':round(rule_time,3),'scope':'Synthetic authorized program, geometry of public real redacted architecture. No engineering design, human-time or ROI validation.'}
    if build:
        spec=s['placement_proposal']['overlay_contract'];start=time.perf_counter()
        z=compile_plans([(p.name,blob)],{**cfg,'scale':200,'paper':'A2','disciplines':{p.name:'arquitectura'},'confirm_common_coordinates':True},spec,s['placement_proposal']['overlay_spec_sha256'])
        with zipfile.ZipFile(io.BytesIO(z)) as archive:
            report=json.loads(archive.read('manifest.json'))
            result['sheets']=len(report['sheets']);result['output_operations']=sum(len(x['overlay_operation_ids']) for x in report['sheets'])
            result['build_seconds']=round(time.perf_counter()-start,3)
            assert result['output_operations']==s['proposed']
    print(json.dumps(result,indent=2))
if __name__=='__main__':run(sys.argv[1],'--build' in sys.argv)
