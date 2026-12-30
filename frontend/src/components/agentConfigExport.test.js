import {createHash} from 'crypto';
import {TextEncoder} from 'util';
import {closureConfigBytes,gateConfigBytes} from './agentConfigExport';
const sha=s=>createHash('sha256').update(s).digest('hex');
const canon=v=>Array.isArray(v)?'['+v.map(canon).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canon(v[k])).join(',')+'}':JSON.stringify(v);
beforeAll(()=>{global.TextEncoder=TextEncoder;Object.defineProperty(global,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});});
const h='f'.repeat(64),guard=()=>true;
function seal(r,k){delete r[k];r[k]=sha(canon(r));return JSON.stringify(r);}
function closure(){
 const c={approved:true,approved_by:'Responsable ficticio',approval_ref:'DEMO-1',changes:[{id:'FX-1',field:'model',old:'α',new:'β',unit:'text',required_roles:['schedule']}]};
 const a={'original.csv':{role:'schedule',delimiter:',',id_column:'ID',fields:{model:{value_column:'Model',fixed_unit:'text'}},aliases:{}}};
 const f=new FormData();f.append('contract',JSON.stringify(c));f.append('mappings',JSON.stringify(a));f.append('files',new File(['raw bytes'],'original.csv'));
 const source={role:'schedule',sha256:sha('raw bytes'),mapping_sha256:sha(canon(a['original.csv']))};
 const row={canonical_id:'FX-1',field:'model',old:'α',new:'β',unit:'text',observed_unit:'text',observed:'α',file:'original.csv',...source,local_id:'FX-1',record:2,column:'Model',unit_source:'declared_fixed_unit'};
 const proposal={...row,contract_sha256:sha(canon(c))};seal(proposal,'proposal_id');const r={status:'review_required',contract_sha256:sha(canon(c)),approval:{declared_by:c.approved_by,reference:c.approval_ref,identity_verified:false},sources:{'original.csv':source},blockers:[],warnings:[],limitations:[],coverage:[{...row,status:'proposed',proposal_id:proposal.proposal_id}],proposals:[proposal]};return [f,r,seal(r,'preview_sha256')];
}
function gate(){
 const config={pdf_code_box:[0.1,0.1,0.2,0.2],pdf_revision_box:[0.3,0.3,0.4,0.4],pdf_code_prefix:'CODE',pdf_revision_prefix:'REV',dxf_block:'TITLE',dxf_code_tag:'CODE',dxf_revision_tag:'REV'};
 const reg='sheet_id,discipline,sheet_revision\nP1,electricidad,A\n',bindings='sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout\nP1,p.pdf,1,d.dxf,L1\n';
 const f=new FormData();f.append('config',JSON.stringify(config));f.append('register',new File([reg],'r.csv'));f.append('bindings',new File([bindings],'b.csv'));f.append('files',new File(['pdf'],'p.pdf'));f.append('files',new File(['dxf'],'d.dxf'));
 const input_files=[{filename:'p.pdf',sha256:sha('pdf')},{filename:'d.dxf',sha256:sha('dxf')}],visibility='strict_native_literal_glyph_font_paint_raster_checks_not_render_proof';
 const obs=(value)=>({status:'observed',value,text:value,bbox_pt:[1,2,3,4],bbox_display_pt:[1,2,3,4],text_bbox_display_pt:[1,2,3,4],visibility});
 const pdf={status:'observed_fields',page:1,page_width_pt:420,page_height_pt:300,page_rotation:0,filename:'p.pdf',file_sha256:input_files[0].sha256,code:obs('P1'),revision:obs('A')};
 const d=(value,tag)=>({status:'observed',value,text:value,attribute_handle:'AA',tag});
 const dxf={status:'observed_fields',layout:'L1',block:'TITLE',block_handle:'AB',filename:'d.dxf',file_sha256:input_files[1].sha256,code:d('P1','CODE'),revision:d('A','REV')};
 const r={status:'document_metadata_verified',pdf_identity_policy:'strict-native-literal/v2',register_sha256:sha(reg),bindings_sha256:sha(bindings),bindings_source_base64:btoa(bindings),config,input_files,artifact_inventory:[{...input_files[0],format:'pdf',status:'parsed',page_count:1},{...input_files[1],format:'dxf',status:'parsed',layouts:['Model','L1'],issued_layouts:['L1']}],counts:{expected:1,metadata_verified:1,review_required:0,unsupported_files:0,unmapped_pages_layouts:0},sheets:[{expected:{sheet_id:'P1',discipline:'electricidad',revision:'A'},binding:{sheet_id:'P1',pdf_file:'p.pdf',pdf_page:1,dxf_file:'d.dxf',dxf_layout:'L1'},status:'metadata_verified',issues:[],evidence:{pdf,dxf}}],unmapped:[],unsupported:[],limitations:[]};return [f,r,seal(r,'report_sha256')];
}
test('closure and gate return exact submitted JSON strings only',async()=>{const [f,r,raw]=closure(),[g,s,rawGate]=gate();await expect(closureConfigBytes(f,r,guard,raw)).resolves.toBe('{"contract":'+f.get('contract')+',"mappings":'+f.get('mappings')+'}');await expect(gateConfigBytes(g,s,guard,rawGate)).resolves.toBe(g.get('config'));});
test.each([r=>r.status='blocked',r=>r.approval.identity_verified=true,r=>r.approval.declared_by='Otro',r=>r.contract_sha256=h,r=>r.sources['original.csv'].mapping_sha256=h,r=>r.coverage=[],r=>r.coverage[0].observed='β',r=>r.proposals[0].new='otro'])("inconsistent closure report (%#) rejected",async mutate=>{const [f,r]=closure();mutate(r);await expect(closureConfigBytes(f,r,guard,seal(r,'preview_sha256'))).rejects.toThrow();});
test.each([r=>r.status='document_metadata_review_required',r=>r.counts.expected=2,r=>r.bindings_sha256=h,r=>r.config.dxf_block='OTHER',r=>r.input_files[0].sha256=h,r=>r.sheets[0].evidence.pdf.code.value='P2',r=>r.sheets[0].evidence.dxf.file_sha256=h])("inconsistent gate report (%#) rejected",async mutate=>{const [f,r]=gate();mutate(r);await expect(gateConfigBytes(f,r,guard,seal(r,'report_sha256'))).rejects.toThrow();});
test('same-name replaced bytes and in-flight stale guard refuse both downloads',async()=>{const [f,r]=closure();f.set('files',new File(['altered'],'original.csv'));await expect(closureConfigBytes(f,r,guard,seal(r,'preview_sha256'))).rejects.toThrow();const [g,s]=gate();g.set('bindings',new File(['altered'],'b.csv'));await expect(gateConfigBytes(g,s,guard,seal(s,'report_sha256'))).rejects.toThrow();for(const [maker,verify] of [[closure,closureConfigBytes],[gate,gateConfigBytes]]){const [f,r,raw]=maker();let n=0;await expect(verify(f,r,()=>++n<2,raw)).rejects.toThrow();}});

test.each([[closure,closureConfigBytes,'preview_sha256'],[gate,gateConfigBytes,'report_sha256']])('raw duplicate, digest and rehashed authority claims rejected',async(maker,verify,key)=>{const [f,r,raw]=maker();await expect(verify(f,r,guard,raw.replace('{','{"status":"fake",'))).rejects.toThrow();r[key]=h;await expect(verify(f,r,guard,JSON.stringify(r))).rejects.toThrow();r.professional_approval=true;await expect(verify(f,r,guard,seal(r,key))).rejects.toThrow();});
test.each([r=>r.sheets[0].expected.revision='OLD',r=>r.sheets[0].evidence.pdf.page=2,r=>r.sheets[0].evidence.dxf.layout='L2',r=>r.artifact_inventory[0].page_count=2,r=>r.sheets[0].evidence.pdf.professional_approval=true])('rehashed inconsistent gate locator (%#)',async mutate=>{const[f,r]=gate();mutate(r);await expect(gateConfigBytes(f,r,guard,seal(r,'report_sha256'))).rejects.toThrow();});

test('per-sheet selector cannot be silently exported as global agent config',async()=>{
 const [f,r]=gate();
 const {dxf_block,...rest}=r.config;
 r.config={...rest,dxf_selector_policy:'per-sheet-exact/v1'};
 f.set('config',JSON.stringify(r.config));
 await expect(gateConfigBytes(f,r,guard,seal(r,'report_sha256'))).rejects.toThrow(/sólo admiten bloque DXF global/);
});

test('explicit PDF v3 fails before any downgrade to original policy',async()=>{
 const [f,r]=gate();
 r.config={...r.config,pdf_identity_policy:'strict-native-literal-first-outline/v3'};
 r.pdf_identity_policy=r.config.pdf_identity_policy;f.set('config',JSON.stringify(r.config));
 await expect(gateConfigBytes(f,r,guard,seal(r,'report_sha256'))).rejects.toThrow(/sólo admiten política PDF v2 original/);
});
