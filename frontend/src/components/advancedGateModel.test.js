import {advancedTitleConfig,advancedTemplate,readAdvancedBindings,validateAdvancedReport,V2,V3,PER_SHEET} from './advancedGateModel';
import {gateLexical} from './agentConfigExport';
import {createHash} from 'crypto';
import {TextEncoder} from 'util';

const digest=b=>createHash('sha256').update(b).digest('hex');
const regText='sheet_id,discipline,sheet_revision\nA101,arquitectura,B\n';
const csvText='sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout,dxf_block\nA101,a.pdf,1,a.dxf,Model,OFFICE_01\n';
const configBase={pdf_code_box:[.1,.1,.2,.2],pdf_revision_box:[.3,.3,.4,.4],pdf_code_prefix:'SHEET',pdf_revision_prefix:'REV',dxf_block:'TITLE',dxf_code_tag:'SHEET',dxf_revision_tag:'REV'};
const info={register_sha256:digest(regText),sheets:[{sheet_id:'A101',discipline:'arquitectura',revision:'B'}]};
const files=[new File(['p'],'a.pdf'),new File(['d'],'a.dxf')];
const bindings=new File([csvText],'bindings.csv'),register=new File([regText],'register.csv');

let desc,previous;
beforeEach(()=>{
 desc=Object.getOwnPropertyDescriptor(globalThis,'crypto');previous=globalThis.TextEncoder;
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:TextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b.buffer||b,b.byteOffset||0,b.byteLength)).digest()).buffer}}});
});
afterEach(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:previous});
 if(desc)Object.defineProperty(globalThis,'crypto',desc);else delete globalThis.crypto;
});

function evidence(key,outline){
 const x=key==='code'?{value:'A101',text:'SHEET A101'}:{value:'B',text:'REV B'};
 const isCode=key==='code',bbox=isCode?[12,12,18,18]:[32,32,38,38];
 return {...x,status:'observed',bbox_pt:bbox,bbox_display_pt:isCode?[10,10,20,20]:[30,30,40,40],text_bbox_display_pt:bbox,
  visibility:outline?'experimental_first_outline_nonintersecting_not_render_proof':'strict_native_literal_glyph_font_paint_raster_checks_not_render_proof',
  ...(outline?{outline_witness:{schema:'experimental-pdf-first-outline-clearance/v1',stroke_seqno:0,rectangle_pt:[0,0,100,100],whole_glyph_envelope_pt:[11.5,11.5,18.5,18.5],width_pt:1,minimum_edge_clearance_pt:11.5,required_clearance_pt:10.5,rendered_visibility_proven:false}}:{})};
}
async function fixture(){
 const rows=await readAdvancedBindings(bindings,info,files,true),config=advancedTitleConfig(configBase,V3,true);
 const r={status:'document_metadata_verified',pdf_identity_policy:V3,register_sha256:digest(regText),bindings_sha256:digest(csvText),bindings_source_base64:btoa(csvText),config,
  input_files:[{filename:'a.pdf',sha256:digest('p')},{filename:'a.dxf',sha256:digest('d')}],
  artifact_inventory:[{filename:'a.pdf',sha256:digest('p'),format:'pdf',status:'parsed',page_count:1},{filename:'a.dxf',sha256:digest('d'),format:'dxf',status:'parsed',issued_layouts:['Model'],layouts:['Model']}],
  sheets:[{expected:info.sheets[0],binding:{...rows[0],pdf_page:1},status:'metadata_verified',issues:[],evidence:{pdf:{status:'observed_fields',filename:'a.pdf',file_sha256:digest('p'),page:1,page_width_pt:100,page_height_pt:100,page_rotation:0,code:evidence('code',true),revision:evidence('revision',false)},dxf:{status:'observed_fields',filename:'a.dxf',file_sha256:digest('d'),layout:'Model',block:'OFFICE_01',block_handle:'1A',code:{status:'observed',tag:'SHEET',value:'A101',text:'A101',attribute_handle:'1B'},revision:{status:'observed',tag:'REV',value:'B',text:'B',attribute_handle:'1C'}}}}],
  counts:{expected:1,metadata_verified:1,review_required:0,unmapped_pages_layouts:0,unsupported_files:0},unmapped:[],unsupported:[],limitations:['Metadata only']};
 const args={config,policy:V3,register,registerInfo:info,bindings,files,rows,guard:()=>true};
 const run=async(report=r,opts=args)=>{
  report.report_sha256=digest(gateLexical(JSON.stringify(report)).body);
  await validateAdvancedReport(report,{...opts,rawReport:JSON.stringify(report)});
 };
 return {r,args,run};
}

test('explicit config and CSV preserve two independent policies without a fallback block',async()=>{
 expect(advancedTitleConfig(configBase,V2,false)).toEqual(configBase);
 expect(advancedTitleConfig(configBase,V3,false)).toEqual({...configBase,pdf_identity_policy:V3});
 const {dxf_block,...rest}=configBase;
 expect(advancedTitleConfig(configBase,V2,true)).toEqual({...rest,dxf_selector_policy:PER_SHEET});
 expect(advancedTemplate(info,true)).toBe('sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout,dxf_block\nA101,,,,,\n');
 expect((await readAdvancedBindings(bindings,info,files,true))[0].dxf_block).toBe('OFFICE_01');
 for(const raw of [csvText.replace(',OFFICE_01',''),csvText.replace('OFFICE_01','TITLE*'),csvText.replace('OFFICE_01',' TITLE'),csvText.replace('OFFICE_01','')]){
  await expect(readAdvancedBindings(new File([raw],'bad.csv'),info,files,true)).rejects.toThrow();
 }
 await expect(readAdvancedBindings(bindings,info,files,false)).rejects.toThrow();
});

test('accepts exact advanced receipt including typed bounded witness; rejects changed policy, source, selector, witness and stale state',async()=>{
 const {r,args,run}=await fixture();await run();
 const clone=()=>JSON.parse(JSON.stringify(r));
 for(const edit of [
  x=>{x.pdf_identity_policy=V2;},
  x=>{x.config.dxf_selector_policy='wildcard';},
  x=>{x.sheets[0].binding.dxf_block='OTHER';},
  x=>{x.sheets[0].evidence.dxf.block='OTHER';},
  x=>{x.sheets[0].evidence.dxf.block='ＯＦＦＩＣＥ_01';},
  x=>{x.sheets[0].evidence.dxf.code.tag='ＳＨＥＥＴ';},
  x=>{x.sheets[0].evidence.pdf.code.outline_witness.rendered_visibility_proven=true;},
  x=>{x.sheets[0].evidence.pdf.code.outline_witness.minimum_edge_clearance_pt=99;},
  x=>{x.sheets[0].evidence.pdf.code.outline_witness.width_pt=20;},
  x=>{x.sheets[0].evidence.pdf.code.outline_witness.stroke_seqno=1;},
  x=>{x.sheets[0].evidence.pdf.code.outline_witness.extra=true;},
  x=>{delete x.sheets[0].evidence.pdf.code.outline_witness;},
  x=>{x.artifact_inventory[0].page_count=2;},
  x=>{x.artifact_inventory[1].layouts.push('ARCH');x.artifact_inventory[1].issued_layouts.push('ARCH');},
  x=>{x.sheets[0].evidence.pdf.revision.bbox_pt=[70,70,80,80];x.sheets[0].evidence.pdf.revision.text_bbox_display_pt=[70,70,80,80];},
  x=>{x.sheets[0].evidence.pdf.revision.bbox_display_pt=[0,0,100,100];},
  x=>{x.sheets[0].evidence.dxf.revision.attribute_handle='1b';},
  x=>{x.sheets[0].evidence.dxf.revision.text='WRONG';},
  x=>{x.sheets[0].evidence.dxf.code.attribute_handle='NOHEX';},
  x=>{x.sheets[0].evidence.pdf.code.value='WRONG';x.sheets[0].evidence.pdf.code.text='SHEET WRONG';},
  x=>{x.sheets[0].issues=[{format:'pdf',reason:'unknown'}];x.sheets[0].status='review_required';x.counts.metadata_verified=0;x.counts.review_required=1;x.status='document_metadata_review_required';}
 ]){const bad=clone();edit(bad);await expect(run(bad)).rejects.toThrow();}
 await expect(run(clone(),{...args,files:[new File(['changed'],'a.pdf'),files[1]]})).rejects.toThrow();
 await expect(run(clone(),{...args,guard:()=>false})).rejects.toThrow();
});

test('partial/abstention remains review required and cannot carry outline witness',async()=>{
 const {r,run}=await fixture();r.status='document_metadata_review_required';r.counts.metadata_verified=0;r.counts.review_required=1;r.sheets[0].status='review_required';r.sheets[0].issues=[{format:'pdf',reason:'code_visibility_unverified'}];
 r.sheets[0].evidence.pdf.code={status:'visibility_unverified',detail:'background_stroke_unverified'};
 await run();
 r.sheets[0].evidence.pdf.code.outline_witness={schema:'experimental-pdf-first-outline-clearance/v1'};
 await expect(run()).rejects.toThrow();
});

test('declared register hashes come from exact CSV bytes and mismatches must remain pending',async()=>{
 const {r,args,run}=await fixture();
 const wrong='f'.repeat(64),claimed={...info.sheets[0],pdf_sha256:wrong};
 r.sheets[0].expected=claimed;
 await expect(run(r,{...args,registerInfo:{...info,sheets:[claimed]}})).rejects.toThrow();
 const text=regText.replace('sheet_revision','sheet_revision,pdf_sha256').replace('arquitectura,B','arquitectura,B,'+wrong);
 const actualRegister=new File([text],'register.csv'),actualInfo={...info,sheets:[claimed],register_sha256:digest(text)};
 r.register_sha256=actualInfo.register_sha256;
 const opts={...args,register:actualRegister,registerInfo:actualInfo};
 await expect(run(r,opts)).rejects.toThrow();
 r.sheets[0].status='review_required';r.sheets[0].issues=[{format:'pdf',reason:'file_hash_mismatch'}];
 r.status='document_metadata_review_required';r.counts.metadata_verified=0;r.counts.review_required=1;
 await run(r,opts);
});
test('correctly declared unmapped pages/layouts and early source refusal remain review-required',async()=>{
 const {r,run}=await fixture();
 r.artifact_inventory[0].page_count=2;r.artifact_inventory[1].layouts.push('ARCH');r.artifact_inventory[1].issued_layouts.push('ARCH');
 r.unmapped=[{filename:'a.pdf',page:2},{filename:'a.dxf',layout:'ARCH'}];r.counts.unmapped_pages_layouts=2;r.status='document_metadata_review_required';
 await run();
 r.sheets[0].evidence.pdf={status:'unverified_pdf_content_stream_storage',filename:'a.pdf',file_sha256:digest('p'),page:1};
 r.sheets[0].issues=[{format:'pdf',reason:'unverified_pdf_content_stream_storage'}];r.sheets[0].status='review_required';r.counts.metadata_verified=0;r.counts.review_required=1;
 await run();
});
