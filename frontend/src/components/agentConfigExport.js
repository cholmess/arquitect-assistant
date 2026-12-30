import {readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {canonicalClosure,parseClosureReceiptJSON,sameClosurePreview} from './closureArchiveSource';
import {parseRegisterCsv} from './registerIntakeModel';
import {canExportGateTitleProfile,validateTitleConfig} from './gateTitleProfileModel';

const H=/^[a-f0-9]{64}$/;
const fail=()=>{throw new Error('La configuración, la revisión o los archivos exactos ya no coinciden. Verifica nuevamente antes de descargar.');};
const need=v=>{if(!v)fail();};
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const hashObject=v=>sha256Bytes(new TextEncoder().encode(canonical(v)));
const sameKeys=(a,b)=>a.length===b.length&&new Set(a).size===a.length&&new Set(b).size===b.length&&a.every(x=>b.includes(x));
const hashFile=async f=>sha256Bytes(await readFile(f));

const fields=(o,keys)=>o&&typeof o==='object'&&!Array.isArray(o)&&sameKeys(Object.keys(o),keys.split(' '));
const equal=(a,b)=>canonical(a)===canonical(b);
const shaText=v=>sha256Bytes(new TextEncoder().encode(v));
const exactDigest=async(v,key)=>{const { [key]:own,...body}=v;need(H.test(own)&&await shaText(canonicalClosure(body))===own);};
// Gate uses Python-native floating point coordinates. Retain raw numeric
// lexemes after the bounded duplicate-free JSON parse; never round them.
export function gateLexical(text){
 const value=parseReleaseJSON(text,8*1024*1024);
 const tokens=text.match(/"(?:[^"\\]|\\[\s\S])*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null|[{}[\],:]/g)||[];
 let i=0;
 function node(v,root=false){
  const t=tokens[i++];
  if(t==='{'){
   const entries=[];
   while(tokens[i]!=='}'){const k=JSON.parse(tokens[i++]);need(tokens[i++]===':');const raw=node(v[k]);if(!root||k!=='report_sha256')entries.push([k,raw]);if(tokens[i]!=='}')need(tokens[i++]===',');}i++;
   return '{'+entries.sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0).map(([k,v])=>JSON.stringify(k)+':'+v).join(',')+'}';
  }
  if(t==='['){const a=[];while(tokens[i]!==']'){a.push(node(v[a.length]));if(tokens[i]!==']')need(tokens[i++]===',');}i++;return '['+a.join(',')+']';}
  if(typeof v==='number'){need(Object.is(Number(t),v));return t;}
  return JSON.stringify(v);
 }
 const body=node(value,true);need(i===tokens.length);return {value,body};
}
const csvRows=async f=>{const {headers,rows}=parseRegisterCsv(await readFile(f,true));return rows.map(r=>{need(r.length===headers.length);return Object.fromEntries(headers.map((k,i)=>[k,r[i]]));});};
// Exact strings sent to the current HTTP preview; never regenerate from an
// editable form or use a downloaded receipt as declaration authority.
export async function closureConfigBytes(form,report,guard,rawReport){
 const check=()=>need(guard());check();
 need(typeof rawReport==='string');
 const parsed=parseClosureReceiptJSON('{"preview":'+rawReport+'}');need(sameClosurePreview(parsed.value.preview,report));await exactDigest(parsed.exact.preview,'preview_sha256');check();
 need(fields(report,'status contract_sha256 sources proposals blockers coverage warnings approval limitations preview_sha256')&&fields(report.approval,'declared_by reference identity_verified')&&Array.isArray(report.warnings)&&Array.isArray(report.limitations));
 const c=form.get('contract'),m=form.get('mappings'),files=form.getAll('files');
 const contract=JSON.parse(c),maps=JSON.parse(m);
 need(report?.status==='review_required'&&Array.isArray(report.blockers)&&report.blockers.length===0&&Array.isArray(report.coverage)&&Array.isArray(report.proposals)&&H.test(report.preview_sha256)&&H.test(report.contract_sha256)&&contract.approved===true&&report.approval?.identity_verified===false&&report.approval.declared_by===contract.approved_by&&report.approval.reference===contract.approval_ref);
 need(await hashObject(contract)===report.contract_sha256);check();
 const names=files.map(f=>f.name);need(sameKeys(names,Object.keys(maps))&&sameKeys(names,Object.keys(report.sources||{})));
 for(const f of files){const s=report.sources[f.name],map=maps[f.name],ext=f.name.split('.').pop().toLowerCase(),extra={csv:'',xlsx:' format worksheet header_row',docx:' format table_index header_row',dxf:' format layout block matching_blocks_outside_layout'}[ext];need(extra!==undefined&&fields(s,'sha256 mapping_sha256 role'+extra)&&s.role===map.role&&await hashObject(map)===s.mapping_sha256&&await hashFile(f)===s.sha256);check();}
 const key=(id,field,role)=>JSON.stringify([id,field,role]);
 const expected=new Map(contract.changes.flatMap(c=>c.required_roles.map(role=>[key(c.id,c.field,role),c])));
 need(expected.size===report.coverage.length);
 const proposalIds=[],targets=new Set();
 for(const row of report.coverage){const k=key(row.canonical_id,row.field,row.role),c=expected.get(k);need(c&&row.old===c.old&&row.new===c.new&&row.unit===c.unit&&row.observed_unit===c.unit&&maps[row.file]?.role===row.role&&row.sha256===report.sources[row.file]?.sha256&&row.mapping_sha256===report.sources[row.file]?.mapping_sha256);expected.delete(k);
  const map=maps[row.file],binding=map.fields[row.field];need(binding&&row.local_id===(map.aliases[c.id]??c.id)&&(row.format==='dxf'?row.column.toLowerCase()===binding.attribute_tag.toLowerCase():row.column===binding.value_column)&&row.unit_source===(binding.unit_column??binding.unit_tag??'declared_fixed_unit'));
  const extra={csv:'',xlsx:' worksheet_row cell_reference value_kind',docx:' table_row cell_column cell_reference value_kind',dxf:' insert_handle id_attribute_handle attribute_handle attribute_tag unit_attribute_handle position group_index value_kind'}[row.file.split('.').pop().toLowerCase()];
  need(extra!==undefined&&fields(row,'canonical_id field role old new unit file local_id record column observed observed_unit unit_source status '+Object.keys(report.sources[row.file]).filter(k=>k!=='role').join(' ')+extra+(row.status==='proposed'?' proposal_id':'')));
  if(row.status==='proposed'){need(row.observed===c.old&&H.test(row.proposal_id));proposalIds.push(row.proposal_id);}else need(row.status==='already_current'&&row.observed===c.new);
 }
 need(expected.size===0&&sameKeys(proposalIds,report.proposals.map(p=>p.proposal_id)));
 for(const [i,p] of report.proposals.entries()){
  const row=report.coverage.find(r=>r.proposal_id===p.proposal_id);need(row&&p.contract_sha256===report.contract_sha256);
  const {contract_sha256,proposal_id,...entry}=p,{status,proposal_id:rowId,...rowEntry}=row;need(sameClosurePreview(entry,rowEntry));
  await exactDigest(parsed.exact.preview.proposals[i],'proposal_id');check();
  const target=JSON.stringify([p.file,p.record,p.column]);need(!targets.has(target));targets.add(target);
 }
 check();
 const raw='{"contract":'+c+',"mappings":'+m+'}';need(new Blob([raw]).size<=512*1024);return raw;
}

export async function gateConfigBytes(form,report,guard,rawReport){
 const check=()=>need(guard());check();
 need(typeof rawReport==='string');const parsed=gateLexical(rawReport);need(sameClosurePreview(parsed.value,report)&&await shaText(parsed.body)===report.report_sha256);check();
 need(fields(report,'status pdf_identity_policy register_sha256 bindings_sha256 bindings_source_base64 config input_files artifact_inventory sheets counts unmapped unsupported limitations report_sha256')&&fields(report.counts,'expected metadata_verified review_required unmapped_pages_layouts unsupported_files')&&Array.isArray(report.limitations));
 const raw=form.get('config'),config=JSON.parse(raw),files=form.getAll('files');validateTitleConfig(config);
 need(canExportGateTitleProfile(report)&&H.test(report.report_sha256)&&canonical(config)===canonical(report.config)&&Array.isArray(report.unmapped)&&report.unmapped.length===0&&Array.isArray(report.unsupported)&&report.unsupported.length===0&&report.sheets.every(s=>Array.isArray(s.issues)&&s.issues.length===0));
 need(await hashFile(form.get('register'))===report.register_sha256&&await hashFile(form.get('bindings'))===report.bindings_sha256);check();
 need(Array.isArray(report.input_files)&&sameKeys(files.map(f=>f.name),report.input_files.map(f=>f.filename)));
 for(const f of files){const x=report.input_files.find(x=>x.filename===f.name);need(fields(x,'filename sha256')&&await hashFile(f)===x.sha256);check();}
 const regs=await csvRows(form.get('register')),binds=await csvRows(form.get('bindings'));check();
 need(regs.length===report.sheets.length&&binds.length===regs.length&&sameKeys(regs.map(r=>r.sheet_id),report.sheets.map(s=>s.expected.sheet_id)));
 const actualBinding=new Uint8Array(await readFile(form.get('bindings')));need(atob(report.bindings_source_base64)===Array.from(actualBinding,b=>String.fromCharCode(b)).join(''));check();
 need(Array.isArray(report.artifact_inventory)&&sameKeys(files.map(f=>f.name),report.artifact_inventory.map(f=>f.filename)));
 const used=new Set();
 for(const s of report.sheets){
  const reg=regs.find(r=>r.sheet_id===s.expected.sheet_id),bind=binds.find(r=>r.sheet_id.toLowerCase()===s.expected.sheet_id.toLowerCase());
  need(reg&&bind&&fields(s,'expected binding evidence issues status')&&fields(s.evidence,'pdf dxf'));
  const expected={sheet_id:reg.sheet_id,discipline:reg.discipline,revision:reg.sheet_revision,...(reg.pdf_sha256?{pdf_sha256:reg.pdf_sha256}:{}),...(reg.dxf_sha256?{dxf_sha256:reg.dxf_sha256}:{})};
  need(equal(expected,s.expected)&&equal({...bind,pdf_page:Number(bind.pdf_page)},s.binding));
  for(const fmt of ['pdf','dxf']){
   const e=s.evidence[fmt],source=report.input_files.find(f=>f.filename===e.filename),inv=report.artifact_inventory.find(f=>f.filename===e.filename);
   const locator=fmt==='pdf'?e.page:e.layout,unique=JSON.stringify([e.filename.toLowerCase(),fmt,typeof locator==='string'?locator.toLowerCase():locator]);
   need(!used.has(unique)&&e.status==='observed_fields'&&source?.sha256===e.file_sha256&&inv?.sha256===source.sha256&&inv.format===fmt&&inv.status==='parsed'&&e.filename.toLowerCase()===bind[fmt+'_file'].toLowerCase()&&e.code.value===expected.sheet_id&&e.revision.value===expected.revision&&(!expected[fmt+'_sha256']||expected[fmt+'_sha256']===source.sha256));
   if(fmt==='pdf')need(fields(e,'status page page_width_pt page_height_pt page_rotation code revision filename file_sha256')&&['code','revision'].every(k=>fields(e[k],'status value text bbox_pt bbox_display_pt text_bbox_display_pt visibility'))&&e.page===Number(bind.pdf_page)&&Number.isInteger(e.page)&&e.page>=1&&e.page<=inv.page_count);
   else need(fields(e,'status layout block block_handle code revision filename file_sha256')&&['code','revision'].every(k=>fields(e[k],'status value text attribute_handle tag'))&&e.layout.toLowerCase()===bind.dxf_layout.toLowerCase()&&inv.issued_layouts.includes(e.layout)&&e.block.toLowerCase()===config.dxf_block.toLowerCase()&&e.code.tag.toLowerCase()===config.dxf_code_tag.toLowerCase()&&e.revision.tag.toLowerCase()===config.dxf_revision_tag.toLowerCase());
   used.add(unique);
  }
 }
 for(const inv of report.artifact_inventory){
  if(inv.format==='pdf'){need(fields(inv,'filename sha256 format status page_count')&&Number.isInteger(inv.page_count)&&inv.page_count>=1&&inv.page_count<=100);for(let p=1;p<=inv.page_count;p++)need(used.has(JSON.stringify([inv.filename.toLowerCase(),'pdf',p])));}
  else{need(fields(inv,'filename sha256 format status layouts issued_layouts')&&inv.format==='dxf'&&Array.isArray(inv.issued_layouts)&&Array.isArray(inv.layouts)&&new Set(inv.issued_layouts.map(x=>x.toLowerCase())).size===inv.issued_layouts.length);for(const layout of inv.issued_layouts)need(inv.layouts.includes(layout)&&used.has(JSON.stringify([inv.filename.toLowerCase(),'dxf',layout.toLowerCase()])));}
 }
 check();return raw;
}
export function downloadConfig(raw,name){const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
