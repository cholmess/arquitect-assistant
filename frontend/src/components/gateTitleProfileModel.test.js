import {createHash} from 'crypto';
import {TextEncoder as Encoder} from 'util';
import {canExportGateTitleProfile,exportGateTitleProfile,importGateTitleProfile,validateTitleConfig} from './gateTitleProfileModel';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:Encoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const config={pdf_code_box:[.68,.79,.99,.9],pdf_revision_box:[.68,.9,.99,.99],pdf_code_prefix:'SHEET',pdf_revision_prefix:'REV',dxf_block:'TITLE',dxf_code_tag:'SHEET',dxf_revision_tag:'REV'};
const observed={status:'observed',visibility:'strict_native_literal_glyph_font_paint_raster_checks_not_render_proof'};
const report={status:'document_metadata_verified',pdf_identity_policy:'strict-native-literal/v2',counts:{expected:1,metadata_verified:1,review_required:0,unsupported_files:0,unmapped_pages_layouts:0},sheets:[{status:'metadata_verified',expected:{sheet_id:'OLD-SHEET'},evidence:{pdf:{code:observed,revision:observed},dxf:{code:{status:'observed'},revision:{status:'observed'}}}}],input_files:[{filename:'private-old.pdf'}],register_sha256:'a'.repeat(64),config};
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
test('only strict full-package metadata match exports exact seven-field portable config, never old evidence',async()=>{
 expect(canExportGateTitleProfile(report)).toBe(true);
 const raw=await exportGateTitleProfile(report),p=await importGateTitleProfile(raw);
 expect(Object.keys(p).sort()).toEqual(['config','pdf_identity_policy','schema','sha256']);
 expect(p.config).toEqual(config);
 expect(raw).not.toContain('OLD-SHEET');expect(raw).not.toContain('private-old.pdf');expect(raw).not.toContain('metadata_verified');
 expect(canExportGateTitleProfile({...report,status:'document_metadata_review_required'})).toBe(false);
 expect(canExportGateTitleProfile({...report,counts:{...report.counts,unmapped_pages_layouts:1}})).toBe(false);
 expect(canExportGateTitleProfile({...report,pdf_identity_policy:'legacy'})).toBe(false);
});
test('hash tampering, duplicate JSON, rehashed additional source fields and stale policy fail closed',async()=>{
 const raw=await exportGateTitleProfile(report),p=JSON.parse(raw);
 await expect(importGateTitleProfile(canonical({...p,sha256:'0'.repeat(64)}))).rejects.toThrow(/SHA/);
 await expect(importGateTitleProfile(raw.replace('"schema":','"schema":"other","schema":'))).rejects.toThrow(/canónico/);
 const {sha256,...base}=p;
 for(const bad of [{...base,source:'private.pdf'},{...base,config:{...config,pdf_file:'a.pdf'}},{...base,pdf_identity_policy:'legacy'}]){
  const hash=createHash('sha256').update(canonical(bad)).digest('hex');
  await expect(importGateTitleProfile(canonical({...bad,sha256:hash}))).rejects.toThrow();
 }
});
test('strict config mirrors backend normalized boxes, distinct literal CAD tags and precise field set',()=>{
 expect(validateTitleConfig(config)).toEqual(config);
 for(const c of [{...config,pdf_revision_box:[.7,.8,.95,.95]},{...config,pdf_code_box:[0,0,2,1]},{...config,dxf_revision_tag:'sheet'},{...config,dxf_block:' TITLE'},{...config,pdf_code_prefix:'\nSHEET'},{...config,pdf_page:1}]){
  expect(()=>validateTitleConfig(c)).toThrow();
 }
});

test('per-sheet selector profile is explicitly unsupported; no silent global conversion',async()=>{
 const {dxf_block,...rest}=config;
 const perSheet={...rest,dxf_selector_policy:'per-sheet-exact/v1'};
 const selected={...report,config:perSheet};
 expect(canExportGateTitleProfile(selected)).toBe(false);
 await expect(exportGateTitleProfile(selected)).rejects.toThrow();
 expect(()=>validateTitleConfig(perSheet)).toThrow(/sólo admiten bloque DXF global/);
 expect(()=>validateTitleConfig({...perSheet,dxf_block})).toThrow(/sólo admiten bloque DXF global/);
});

test('explicit PDF v3 cannot export or import as original v2 profile',async()=>{
 const c={...config,pdf_identity_policy:'strict-native-literal-first-outline/v3'};
 const selected={...report,pdf_identity_policy:c.pdf_identity_policy,config:c};
 expect(canExportGateTitleProfile(selected)).toBe(false);
 expect(canExportGateTitleProfile({...selected,pdf_identity_policy:'strict-native-literal/v2'})).toBe(false);
 await expect(exportGateTitleProfile(selected)).rejects.toThrow();
 expect(()=>validateTitleConfig(c)).toThrow(/sólo admiten política PDF v2 original/);
});
