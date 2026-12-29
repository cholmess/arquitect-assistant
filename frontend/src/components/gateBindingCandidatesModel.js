import {readFile,sha256Bytes} from './dossierModel';
import {validateTitleConfig,GATE_TITLE_POLICY} from './gateTitleProfileModel';
import {buildSheetBinding,emptySheetBinding,inspectBindingInputs} from './sheetBindingModel';
const req=(ok,msg)=>{if(!ok)throw new Error(msg);};
const hash=/^[a-f0-9]{64}$/,token=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$/;
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const equal=(a,b)=>canonical(a)===canonical(b);
const fmt=name=>name.toLowerCase().endsWith('.pdf')?'pdf':'dxf';
const position=(name,loc)=>JSON.stringify([name,loc]);
const exact=(x,f)=>x&&f&&x.filename===f.filename&&x.sha256===f.sha256&&x.format===f.format;
export const CANDIDATE_REASON={
 incomplete_global_scan:'Hay una fuente o una posición cuyo código no se pudo observar; no se puede establecer unicidad global.',
 duplicate_literal_code:'Más de una posición tiene ese código literal.',
 missing_literal_code:'No hay una pareja exacta PDF/DXF para ese código.',
 unique_literal_pair:'Pareja literal única; el control de revisión sigue pendiente.'
};
export const CANDIDATE_WARN={
 revision_unverified:'Revisión no verificable',
 revision_mismatch:'Revisión observada distinta de la esperada',
 file_hash_mismatch:'Hash distinto del declarado en el registro'
};
// Transport identity and candidate algebra are rechecked from explicit local
// selection. Strict observation itself comes from the bounded server parser;
// the final gate will independently reread the actual files.
export async function validateCandidateScan(report,{info,register,files,config,guard=()=>true}){
 const {ids}=inspectBindingInputs(info,files);
 const check=()=>req(guard(),'Las fuentes o la configuración cambiaron; repite el barrido.');
 req(report?.schema==='strict-gate-binding-candidates/v1'&&report.pdf_identity_policy===GATE_TITLE_POLICY&&report.human_confirmation_required===true&&report.gate_verification_performed===false&&equal(validateTitleConfig(report.config),validateTitleConfig(config)),'Respuesta de barrido incompatible.');
 const registerHash=await sha256Bytes(await readFile(register));check();
 req(report.register_sha256===registerHash&&info.register_sha256===registerHash,'El registro exacto no coincide con el barrido.');
 req(Array.isArray(report.input_files)&&report.input_files.length===files.length,'Fuentes del barrido incompletas.');
 const original=new Map();
 for(const file of files){
  const sha256=await sha256Bytes(await readFile(file));check();
  const match=report.input_files.find(f=>f.filename===file.name);
  req(match&&hash.test(match.sha256)&&match.sha256===sha256&&match.format===fmt(file.name),'La huella de una fuente no coincide con el barrido.');
  original.set(file.name,match);
 }
 req(Array.isArray(report.inventory)&&report.inventory.length===files.length&&new Set(report.inventory.map(f=>f.filename)).size===files.length,'Inventario del barrido incompleto.');
 const targets=new Map(),coverage={pdf:true,dxf:true};
 for(const inv of report.inventory){
  const f=original.get(inv.filename);
  req(exact(inv,f)&&['parsed','unsupported'].includes(inv.status),'Inventario de origen no coincide.');
  if(inv.status==='unsupported'){coverage[f.format]=false;continue;}
  let locations;
  if(f.format==='pdf'){
   req(Number.isInteger(inv.page_count)&&inv.page_count>=1&&inv.page_count<=100,'Inventario PDF inválido.');
   locations=Array.from({length:inv.page_count},(_,i)=>i+1);
  }else{
   req(Array.isArray(inv.layouts)&&Array.isArray(inv.issued_layouts)&&inv.layouts.length<=101&&inv.layouts.every(l=>typeof l==='string')&&new Set(inv.layouts).size===inv.layouts.length&&inv.issued_layouts.every(l=>inv.layouts.includes(l))&&new Set(inv.issued_layouts).size===inv.issued_layouts.length,'Inventario DXF inválido.');
   locations=inv.issued_layouts;
  }
  for(const loc of locations)targets.set(position(f.filename,loc),f);
 }
 req(targets.size<=80&&Array.isArray(report.observations)&&report.observations.length===targets.size,'Barrido fuera de límites o incompleto.');
 const seen=new Set(),by={pdf:new Map(),dxf:new Map()};
 for(const o of report.observations){
  const loc=o.format==='pdf'?o.page:o.layout,k=position(o.filename,loc),f=targets.get(k);
  req(exact(o,f)&&!seen.has(k),'Posición repetida o no vinculada al inventario.');seen.add(k);
  for(const field of ['code','revision']){
   req(typeof o[field+'_status']==='string'&&(o[field+'_status']==='observed'?typeof o[field]==='string'&&token.test(o[field]):o[field]===null),'Evidencia literal incompatible.');
  }
  if(o.code===null)coverage[o.format]=false;
  else if(ids.includes(o.code)){
   if(!by[o.format].has(o.code))by[o.format].set(o.code,[]);
   by[o.format].get(o.code).push(o);
  }
 }
 req(equal(coverage,report.coverage),'Cobertura global del barrido no coincide.');
 req(Array.isArray(report.rows)&&report.rows.length===ids.length,'Filas candidatas incompatibles.');
 const seed=Object.fromEntries(ids.map(id=>[id,emptySheetBinding()]));
 const notes={};let pairs=0;
 for(let i=0;i<ids.length;i++){
  const id=ids[i],expected=info.sheets[i],r=report.rows[i];
  req(equal(r.expected,expected),'El código/revisión esperados no corresponden al registro.');
  const p=by.pdf.get(id)||[],d=by.dxf.get(id)||[],counts={pdf:p.length,dxf:d.length};
  req(equal(r.counts,counts),'Conteo literal incompatible.');
  const reason=!coverage.pdf||!coverage.dxf?'incomplete_global_scan':p.length>1||d.length>1?'duplicate_literal_code':p.length!==1||d.length!==1?'missing_literal_code':'unique_literal_pair';
  const candidate=reason==='unique_literal_pair'?{pdf:p[0],dxf:d[0]}:null;
  const warnings=[];
  if(candidate)for(const format of ['pdf','dxf']){
   const value=candidate[format];
   if(value.revision_status!=='observed')warnings.push({format,reason:'revision_unverified'});
   else if(value.revision!==expected.revision)warnings.push({format,reason:'revision_mismatch'});
   if(expected[format+'_sha256']&&expected[format+'_sha256']!==value.sha256)warnings.push({format,reason:'file_hash_mismatch'});
  }
  req(r.reason===reason&&equal(r.candidate,candidate)&&equal(r.warnings,warnings),'Sugerencia literal no coincide con el inventario exacto.');
  notes[id]={reason,warnings,candidate};
  if(candidate){pairs++;seed[id]={pdf_file:p[0].filename,pdf_page:String(p[0].page),dxf_file:d[0].filename,dxf_layout:d[0].layout};}
 }
 req(pairs===report.unique_pairs&&report.unregistered_observations===report.observations.filter(o=>o.code!==null&&!ids.includes(o.code)).length,'Totales de barrido incompatibles.');
 // Avoid proposing unsafe CSV names/layouts or any duplicate mapping.
 const preview=buildSheetBinding({info,files,rows:seed});
 req(preview.total-preview.unresolved===pairs,'Las sugerencias no forman una tabla válida.');
 check();return {report,seed,notes,pairs};
}
