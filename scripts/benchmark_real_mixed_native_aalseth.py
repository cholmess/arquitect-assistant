"""One pinned licensed Aalseth A mixed-scope experiment; aggregate output only.

No download, source mutation, file artifacts, approval, or full-level claim.
The selected STEP identifiers and view/annotation choices are explicit research
inputs, not production defaults. Uses original synthetic training stationery.
"""
import argparse
import sys, pathlib, json, time
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'scripts')]
from app.core import mixed_native_composer as composer, declared_ifc_native as native, drawing_production_work_order as work
from generate_mixed_native_training import make_template
from app.core.cad_revision import sha
from declared_ifc_views import read
args=argparse.ArgumentParser(description=__doc__)
args.add_argument('source',help='Local pinned Aalseth revision A IFC; no downloads.')
args=args.parse_args()
path=pathlib.Path(args.source)
source=read(path,16368508,work.require)
work.require(len(source)==16368508 and sha(source)=='25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b','Expected exact pinned Aalseth source.')
template,request,placement=make_template()
name='A.ifc'; tname='research-paper.dxf'
def timing(label,func):
 start=time.monotonic()
 try:return func()
 finally:print(label,round(time.monotonic()-start,2),flush=True)
try:
 inv=timing('inventory',lambda:composer.inventory(name,source,tname,template,include_tag_catalog=True,combined_selection={'layout':request['layout'],'layers':['TRAIN_FRAME','TRAIN_TITLE','TRAIN_GUIDE']}))
 j=json.loads(inv);print('inventory status',j['status'],len(inv),flush=True)
 def sheet(id,title):return {'level':'STEP145','sheet_id':id,'title':title,'revision':'RESEARCH-R0','date':'2000-01-01','prepared_by':'Research operator'}
 c={'schema':composer.CHOICES,'inventory_sha256':j['inventory_sha256'],'recipe_id':'LICENSED-RESEARCH','frame_declaration':{'reference':'Source project SI axes unchanged; research only, no alignment assertion','confirm_project_si_coordinates_no_transform':True},'paper':'A3','scale':100,'project':{'project_code':'RESEARCH','project_title':'Licensed source scope','office':'Synthetic stationery','purpose':'RESEARCH ONLY'},'views':[
 {'view_id':'AR','declared_role':'selected-wall-cut','storey_step_id':145,'mode':'section','plane_z':1.260325,'band_bottom':.060325,'band_top':2.460325,'selected_step_ids':[31848,125356,132378],'palette_role':'arquitectura','context_view_ids':[],'sheet':sheet('R-A01','Selected wall cut'),'literal_tag_labels':[]},
 {'view_id':'EQ','declared_role':'selected-furnishing-projection','storey_step_id':145,'mode':'projection','plane_z':1.260325,'band_bottom':.060325,'band_top':1.260325,'selected_step_ids':[16826],'palette_role':'otra','context_view_ids':['AR'],'sheet':sheet('R-E01','Selected furnishing projection'),'literal_tag_labels':[{'step_id':16826,'placement':{'mode':'bbox_center_offset','offset_m':[0,.5]},'height_m':.25}]}],
 'template_selection':{'name':tname,'sample_sheet_id':'R-A01','request':request,'placement':placement}}
 choice=work.canonical(c)
 r=timing('composition preview',lambda:composer.compose(name,source,tname,template,inv,choice))
 q=json.loads(r);print('preview status',q['status'],flush=True)
 bundle=timing('composition confirm',lambda:composer.compose(name,source,tname,template,inv,choice,q['required_composition_confirmation_sha256']))
 a,b,d=composer.bundle_inputs(bundle)
 p=timing('source plan',lambda:native.plan(name,source,a,b,template,d))
 plan=json.loads(p);print('plan status',plan['status'],len(p),sha(p),flush=True)
 print('worker scope',plan['geometry_proof']['worker_scope'],flush=True)
 for v in plan['geometry_proof']['views']:print('view counts',v['view']['view_id'],v['counts'],flush=True)
 if plan['status']!='ready_for_exact_native_draft_confirmation':raise ValueError('Source plan blocked')
 arc,receipt=timing('execute with receipt',lambda:native.execute_with_receipt(name,source,a,b,template,d,p,plan['confirmation_sha256']))
 proof=timing('independent verify',lambda:native.verify(name,source,a,b,template,d,p,plan['confirmation_sha256'],arc))
 work.require(proof==receipt,'Independent receipt mismatch.')
 work.require(sha(read(path,16368508,work.require))==sha(source),'Original source changed.')
 print('verified',len(arc),sha(arc),len(proof),sha(proof),json.loads(proof)['counts'],flush=True)
except Exception as e:
 print('STOP',type(e).__name__,str(e),flush=True);raise SystemExit(1)
