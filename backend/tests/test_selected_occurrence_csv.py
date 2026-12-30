"""Exercise actual pure browser export helper from app.js; synthetic pins only.

The actual portal smoke separately validates the backend artifact and real CSV.
"""
import csv,io,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
JS=ROOT/'backend/app/local_large_selected_portal_assets/app.js'
SCRIPT=r'''
const fs=require('fs'),crypto=require('node:crypto').webcrypto;
const rawCode=fs.readFileSync(process.argv[1],'utf8');
const section=rawCode.split('// PURE_SELECTED_OCCURRENCE_CSV_START\n')[1].split('// PURE_SELECTED_OCCURRENCE_CSV_END')[0];
const exportCsv=eval(section+'\nselectedOccurrenceCsv');
const enc=new TextEncoder(), dec=new TextDecoder(), sha=async b=>Buffer.from(await crypto.subtle.digest('SHA-256',b)).toString('hex');
const bytes=x=>enc.encode(JSON.stringify(x)), pin=async b=>({bytes:b.length,sha256:await sha(b)});
const H='a'.repeat(64), ref={bytes:20,sha256:H}, scope='PARTIAL SELECTED OCCURRENCES';
function fixture(){
 const source={name:'Synthetic.ifc',bytes:100,sha256:H},a={step_id:10,guid:'0'+'A'.repeat(21),type:'IfcWall',membership:'unique_direct_storey'},b={step_id:20,guid:'1'+'B'.repeat(21),type:'IfcFurnishingElement',membership:'unique_explicit_space_descendant'};
 const v={view_id:'AR',declared_role:'selected-authored',palette_role:'arquitectura',selected_occurrences:[a,b]};
 const rows=[{...a,result:'emitted',reason:null,segment_count:8,endpoint_multiset_sha256:H},{...b,result:'omitted',reason:'outside_declared_cut_or_band',segment_count:0}];
 const g={schema:'large-selected-ifc-geometry-preparation/v1',status:'ready_for_selected_native_preparation',source,inventory_raw:ref,declaration_raw:ref,view:v,selected:rows,unselected:[{step_id:30}],counts:{selected:2,emitted:1,selected_omitted:1,unselected:1,segments:8},proof_sha256:H,professional_approval:false,design_inferred:false,alignment_verified:false,drawing_written:false};
 const sh={sheet_metadata:{sheet_id:'A01',discipline:'arquitectura',purpose:scope},view_id:'AR',palette_role:'arquitectura',primary_view:v,source_tagged_endpoint_sha256:H,segments:8,element_occurrences:1};
 const p={schema:'large-selected-ifc-native-plan/v1',status:'ready_for_exact_selected_native_confirmation',source,geometry_proof:g,geometry_proof_raw:ref,recipe_raw:ref,inventory_raw:ref,declaration_raw:ref,native_template:ref,sheets:[sh],confirmation_sha256:H,professional_approval:false,design_inferred:false,alignment_verified:false,drawing_written:false};
 const r={schema:'large-selected-ifc-native-receipt/v1',status:'received_documentary_review_required',source,geometry_proof_sha256:H,geometry_proof_raw:ref,recipe_raw:ref,inventory_raw:ref,declaration_raw:ref,native_template:ref,confirmation_sha256:H,receipt_sha256:H,partial_scope:scope,professional_approval:false,design_inferred:false,alignment_verified:false,submission_performed:false,source_plan_reproduced:true,source_tagged_endpoints_rechecked:true,native_artifacts_semantically_rechecked:true,sheet:{view_id:'AR',sheet_id:'A01',source_tagged_endpoint_sha256:H,segments:8,native_pdf_emission:{line_occurrences:8}},counts:{verified_sheets:1,verified_artifacts:2,source_tagged_segments:8}};
 return {p,r};
}
async function pack(p,r){const plan=bytes(p),archive=enc.encode('fictional test bytes only');r.plan_raw=await pin(plan);r.archive=await pin(archive);const receipt=bytes(r);return {plan,receipt,archive,pins:{plan:await pin(plan),receipt:await pin(receipt),archive:await pin(archive)}};}
async function invoke(x,current=()=>true){return dec.decode(await exportCsv(x.plan,x.receipt,x.archive,x.pins,current));}
(async()=>{
 const {p,r}=fixture(),base=await pack(p,r),csv=await invoke(base),results={};
 async function reject(name,fn){try{await fn();results[name]=false;}catch(e){results[name]=true;}}
 for(const part of ['plan','receipt','archive']){const a=await pack(...Object.values(fixture()));a[part][0]^=1;await reject('tamper-'+part,()=>invoke(a));}
 await reject('stale-permission',()=>invoke(base,()=>false));let n=0;await reject('stale-during-hash',()=>invoke(base,()=>++n<3));
 for(const part of ['plan','receipt']){const a=await pack(...Object.values(fixture()));await reject('same-buffer-race-'+part,()=>{const pending=invoke(a);a[part][0]^=1;return pending;});}
 for(const [name,edit] of Object.entries({
  'duplicate-selected':(p,r)=>{p.geometry_proof.selected[1].step_id=10;},
  'redistributed-total':(p,r)=>{p.geometry_proof.selected[0].segment_count=7;},
  'omission-with-endpoint':(p,r)=>{p.geometry_proof.selected[1].endpoint_multiset_sha256=H;},
  'omission-reason':(p,r)=>{p.geometry_proof.selected[1].reason='invented';},
  'unknown-selection':(p,r)=>{p.geometry_proof.selected[1].guid='2'+'Q'.repeat(21);},
  'unselected-overlap':(p,r)=>{p.geometry_proof.unselected[0].step_id=10;},
  'formula-sheet':(p,r)=>{p.sheets[0].sheet_metadata.sheet_id='-A01';r.sheet.sheet_id='-A01';},
  'formula-fullwidth':(p,r)=>{p.sheets[0].sheet_metadata.sheet_id='＝CMD';r.sheet.sheet_id='＝CMD';},
  'control-guid':(p,r)=>{p.geometry_proof.selected[0].guid='0\nBAD';},
  'receipt-count':(p,r)=>{r.counts.source_tagged_segments=9;},
  'false-approval':(p,r)=>{r.professional_approval=true;},
  'receipt-not-replayed':(p,r)=>{r.source_plan_reproduced=false;},
  'wrong-confirmation':(p,r)=>{r.confirmation_sha256='b'.repeat(64);},
  'wrong-source':(p,r)=>{r.source={...p.source,sha256:'b'.repeat(64)};},
  'blocked-plan':(p,r)=>{p.status='blocked';},
 })){const {p,r}=fixture();edit(p,r);const a=await pack(p,r);await reject(name,()=>invoke(a));}
 // Receipt is rehashed, but it points at wrong archive, not the original pin.
 const a=await pack(...Object.values(fixture()));let rr=JSON.parse(dec.decode(a.receipt));rr.archive={...rr.archive,sha256:'b'.repeat(64)};a.receipt=bytes(rr);a.pins.receipt=await pin(a.receipt);await reject('wrong-archive-link',()=>invoke(a));
 console.log(JSON.stringify({csv,results}));
})().catch(e=>{console.error(e);process.exit(1)});
'''


def test_pure_selected_occurrence_register_exact_csv_and_adversarial_pins():
    out=subprocess.run(['node','-e',SCRIPT,str(JS)],capture_output=True,text=True,timeout=30)
    assert out.returncode==0,out.stderr
    r=json.loads(out.stdout);assert len(r['results'])==23 and all(r['results'].values()),r['results']
    assert r['csv'].endswith('\r\n') and r['csv'].count('\r\n')==3
    rows=list(csv.DictReader(io.StringIO(r['csv'],newline='')));assert len(rows)==2
    assert [x['source_step_id'] for x in rows]==['10','20']
    assert [x['emitted_line_count'] for x in rows]==['8','0'] and [x['result'] for x in rows]==['emitted','omitted']
    assert rows[0]['omission_reason']=='' and rows[1]['omission_reason']=='outside_declared_cut_or_band' and rows[1]['endpoint_multiset_sha256']==''
    assert all(x['professional_approval']=='false' and x['partial_scope']=='PARTIAL SELECTED OCCURRENCES' for x in rows)
