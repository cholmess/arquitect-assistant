import {sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';

export const TRIAGE_MAX_BYTES=1024*1024;
const MAX_RESPONSE=512*1024,MAX_SELECTION=32*1024,HASH=/^[0-9a-f]{64}$/;
const object=v=>!!v&&typeof v==='object'&&!Array.isArray(v);
const integer=v=>Number.isSafeInteger(v)&&v>=0;
const text=v=>typeof v==='string';
const optionalText=v=>v===null||text(v);
const entries=(v,n,test)=>Array.isArray(v)&&v.length<=n&&v.every(test);
const numbers=(v,keys)=>keys.every(k=>integer(v[k]));
const keys=(v,expected)=>object(v)&&Object.keys(v).length===expected.length&&expected.every(k=>Object.hasOwn(v,k));
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const mismatch=()=>new Error('La inspección no coincide con los bytes y el alcance seleccionado.');
const exact=(a,b)=>canonical(a)===canonical(b);

export function parseTriageMapping(raw){
 const mapping=parseReleaseJSON(raw,MAX_SELECTION);
 if(!object(mapping)||!object(mapping.fields)||!object(mapping.aliases))throw new Error('El mapeo debe ser un objeto JSON de un rol, con fields y aliases explícitos.');
 // The server validates the native mapping contract and exact field names.
 // Limit the whole transmitted selection as well as the pasted text.
 if(new TextEncoder().encode(JSON.stringify({mapping})).byteLength>MAX_SELECTION)throw new Error('Selección de mapeo supera 32 KiB.');
 return mapping;
}
export function locatorForSelection(selection,fmt){
 if(!selection.mapping)return selection.locator??null;
 const keys={csv:['delimiter'],xlsx:['worksheet','header_row'],docx:['table_index','header_row'],dxf:['layout','block']}[fmt];
 if(!keys||!keys.every(k=>Object.hasOwn(selection.mapping,k)))throw new Error('Declara un localizador exacto para el formato.');
 return Object.fromEntries(keys.map(k=>[k,selection.mapping[k]]));
}
export async function boundedTriageResponse(response,current=()=>true){
 const reader=response.body?.getReader();
 if(!reader)throw new Error('Respuesta de inventario no disponible.');
 const chunks=[];let size=0;
 try{
  for(;;){
   if(!current())throw mismatch();
   const {done,value}=await reader.read();if(done)break;
   size+=value.byteLength;if(size>MAX_RESPONSE)throw new Error('Inventario supera 512 KiB.');
   chunks.push(value);
  }
 }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
 const bytes=new Uint8Array(size);let offset=0;
 for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
 const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
 return {raw,data:parseReleaseJSON(raw,MAX_RESPONSE)};
}
function validInventory(inv,fmt){
 if(!object(inv))return false;
 if(!Object.keys(inv).length)return true; // explicit backend abstention
 if(fmt==='csv')return keys(inv,['delimiter_required'])&&inv.delimiter_required===true||
  keys(inv,['row_records','header_width','ragged_rows'])&&numbers(inv,['row_records','header_width','ragged_rows']);
 if(fmt==='xlsx')return keys(inv,['worksheets','defined_names'])&&integer(inv.defined_names)&&entries(inv.worksheets,64,s=>
  keys(s,['worksheet','state','row_records','last_row','last_column','populated_cells','formula_cells','merged_ranges','hidden_rows','other_dependency_markers'])&&optionalText(s.worksheet)&&text(s.state)&&numbers(s,['row_records','last_row','last_column','populated_cells','formula_cells','merged_ranges','hidden_rows','other_dependency_markers']));
 if(fmt==='docx')return keys(inv,['direct_tables','direct_paragraphs','dependency_markers'])&&numbers(inv,['direct_paragraphs','dependency_markers'])&&entries(inv.direct_tables,100,t=>
  keys(t,['table_index','row_records','grid_columns','merged_cells','rows_with_omitted_columns','nonrectangular_rows'])&&numbers(t,['table_index','row_records','grid_columns','merged_cells','rows_with_omitted_columns','nonrectangular_rows']));
 if(fmt==='dxf'){
  if(!optionalText(inv.dxf_version))return false;
  if(inv.native_layout_inventory===false)return keys(inv,['binary_header_observed','dxf_version','native_layout_inventory'])&&inv.binary_header_observed===true||
    keys(inv,['dxf_version','native_layout_inventory','raw_record_counts','raw_entities_records'])&&
    [inv.raw_record_counts,inv.raw_entities_records].every(r=>keys(r,['INSERT','ATTRIB','ATTDEF'])&&numbers(r,['INSERT','ATTRIB','ATTDEF']));
  return inv.native_layout_inventory===true&&keys(inv,['dxf_version','native_layout_inventory','layouts'])&&entries(inv.layouts,64,l=>
   keys(l,['layout','insert_groups'])&&optionalText(l.layout)&&entries(l.insert_groups,100,b=>
    keys(b,['block','instances','attributed_instances','observed_tags'])&&optionalText(b.block)&&numbers(b,['instances','attributed_instances'])&&entries(b.observed_tags,100,text)));
 }
 return false;
}
function validHeader(h,loc,fmt,inv,mapping,issues){
 if(h===null)return loc===null||issues.some(i=>['scope_not_verified','unsupported_dxf_native'].includes(i.code));
 if(!loc||!object(h))return false;
 const hasCounts=h.declared_id_counts!==undefined;
 if(hasCounts){
  const c=h.declared_id_counts,n=['records','token_safe','missing_or_complex','non_token','duplicate_occurrences','omitted_issue_coordinates'];
  if(!mapping||!keys(c,[...n,'sample_issue_coordinates','read_only_counts_not_approval'])||!numbers(c,n)||!entries(c.sample_issue_coordinates,20,text)||c.read_only_counts_not_approval!==true)return false;
 }
 const base=fmt==='dxf'?['observed_tags','instances','attributed_instances']:['cells','omitted_cells','non_literal_or_empty','duplicate_labels'];
 if(!keys(h,hasCounts?[...base,'declared_id_counts']:base))return false;
 if(fmt==='dxf'){
  const b=inv.layouts?.find(l=>l.layout===loc.layout)?.insert_groups?.find(b=>b.block===loc.block);
  return !!b&&entries(h.observed_tags,100,text)&&exact(h.observed_tags,b.observed_tags)&&h.instances===b.instances&&h.attributed_instances===b.attributed_instances;
 }
 const row=fmt==='csv'?1:loc.header_row;
 if(!Number.isSafeInteger(row)||row<1||row>5000)return false;
 if(fmt==='xlsx'&&!inv.worksheets?.some(s=>s.worksheet===loc.worksheet)||fmt==='docx'&&!inv.direct_tables?.some(t=>t.table_index===loc.table_index))return false;
 const coord=fmt==='docx'?new RegExp('^T'+loc.table_index+':R'+row+'C[1-9][0-9]*$'):new RegExp('^[A-Z]{1,3}'+row+'$');
 return entries(h.cells,100,c=>keys(c,['coordinate','kind','label'])&&text(c.coordinate)&&coord.test(c.coordinate)&&text(c.kind)&&optionalText(c.label))&&
  new Set(h.cells.map(c=>c.coordinate)).size===h.cells.length&&numbers(h,['omitted_cells','non_literal_or_empty','duplicate_labels']);
}
export async function verifyTriage(data,{file,fmt,sha,selection}){
 const loc=locatorForSelection(selection,fmt),mapping=selection.mapping;
 const mappingSha=mapping?await sha256Bytes(new TextEncoder().encode(canonical(mapping))):null;
 const check=data?.selected_mapping_check,issues=data?.issues,targets=selection.targets;
 if(!keys(data,['schema','format','source_sha256','source_bytes','package','inventory','selected_locator','selected_mapping_sha256','selected_header_or_tags','selected_mapping_check','issues','read_only','approval_inferred','role_inferred','source_modified',...(targets?['selected_target_observations']:[])])||data.schema!=='office-format-triage/v1'||data.format!==fmt||!HASH.test(sha)||data.source_sha256!==sha||data.source_bytes!==file.size||
    data.read_only!==true||data.approval_inferred!==false||data.role_inferred!==false||data.source_modified!==false||
    !exact(data.selected_locator,loc)||data.selected_mapping_sha256!==mappingSha||
    !entries(issues,64,i=>keys(i,['code','next_action'])&&text(i.code)&&text(i.next_action))||new Set(issues.map(i=>i.code)).size!==issues.length||
    !validInventory(data.inventory,fmt)||!validHeader(data.selected_header_or_tags,loc,fmt,data.inventory,mapping,issues)||
    !(data.package===null||['xlsx','docx'].includes(fmt)&&keys(data.package,['members','uncompressed_bytes','relationship_count','external_relationships','unsupported_relationships','binary_or_active_parts','printer_settings_parts'])&&numbers(data.package,['members','uncompressed_bytes','relationship_count','external_relationships','unsupported_relationships','binary_or_active_parts','printer_settings_parts']))||
    !keys(check,check?.status==='mapped_structure_verified'?['status','reason','schema_sha256','counts']:['status','reason'])||!text(check.reason)||(!mapping?check.status!=='not_declared':!['mapped_structure_verified','mapped_structure_blocked'].includes(check.status))||
    (check.status==='mapped_structure_verified'&&(!HASH.test(check.schema_sha256)||!object(check.counts)||issues.some(i=>i.code==='scope_not_verified')||!data.selected_header_or_tags))||
    (check.status!=='mapped_structure_verified'&&(check.schema_sha256!==undefined||check.counts!==undefined)))throw mismatch();
 if(targets){
  const t=data.selected_target_observations,rows=t?.observations,header=data.selected_header_or_tags,ws=data.inventory.worksheets?.find(s=>s.worksheet===loc.worksheet);
  if(fmt!=='xlsx'||!Array.isArray(targets)||targets.length<1||targets.length>100||!keys(t,['request_sha256','observations','cell_kind_only','formula_evaluated','writeability_verified','required_role_removed'])||t.request_sha256!==await sha256Bytes(new TextEncoder().encode(canonical(targets)))||t.cell_kind_only!==true||t.formula_evaluated!==false||t.writeability_verified!==false||t.required_role_removed!==false||!Array.isArray(rows)||rows.length!==targets.length)throw mismatch();
  const allSheets=data.inventory.worksheets||[],counts=header?.declared_id_counts;
  if(allSheets.some(s=>s.last_row>1048576||s.last_column>16384||s.row_records>s.last_row||s.hidden_rows>s.row_records||s.populated_cells>s.row_records*s.last_column||s.formula_cells>s.populated_cells)||
   new Set(allSheets.map(s=>s.worksheet).filter(s=>s!==null)).size!==allSheets.filter(s=>s.worksheet!==null).length||
   (check.status==='mapped_structure_verified'&&(data.inventory.defined_names>0||allSheets.some(s=>s.formula_cells>0||s.other_dependency_markers>0)||data.package&&(data.package.external_relationships>0||data.package.binary_or_active_parts>0||data.package.unsupported_relationships>0))))throw mismatch();
  if(counts&&(counts.records!==counts.token_safe+counts.missing_or_complex+counts.non_token||counts.duplicate_occurrences>counts.token_safe||counts.sample_issue_coordinates.length+counts.omitted_issue_coordinates!==counts.missing_or_complex+counts.non_token+counts.duplicate_occurrences))throw mismatch();
  const seen=new Set(),rowByLocal=new Map(),localByRow=new Map();let formulas=0;
  for(let i=0;i<rows.length;i++){
   const r=rows[i],q=targets[i],local=Object.hasOwn(mapping.aliases,q.id)?mapping.aliases[q.id]:q.id;
   if(!keys(r,['id','field','local_id','status','coordinate'])||r.id!==q.id||r.field!==q.field||r.local_id!==local||!['target_scope_unverified','formula_observed','literal_scalar_observed','nonliteral_or_empty_observed'].includes(r.status))throw mismatch();
   if(r.status==='target_scope_unverified'){if(r.coordinate!==null)throw mismatch();continue;}
   const col=header?.cells?.find(c=>c.label===mapping.fields[q.field].value_column)?.coordinate?.replace(/[0-9]+$/,'');const m=typeof r.coordinate==='string'&&/^([A-Z]{1,3})([1-9][0-9]*)$/.exec(r.coordinate),n=m&&Number(m[2]);
   const colNumber=m&&[...m[1]].reduce((v,c)=>26*v+c.charCodeAt(0)-64,0);
   if(!ws||ws.state!=='visible'||ws.merged_ranges||!counts||counts.missing_or_complex||counts.non_token||counts.duplicate_occurrences||header.omitted_cells||header.non_literal_or_empty||header.duplicate_labels||
    !m||!col||m[1]!==col||colNumber>ws.last_column||!Number.isSafeInteger(n)||n<=loc.header_row||n>ws.last_row||seen.has(r.coordinate)||
    rowByLocal.has(local)&&rowByLocal.get(local)!==n||localByRow.has(n)&&localByRow.get(n)!==local||
    r.status==='formula_observed'&&(!ws.formula_cells||check.status!=='mapped_structure_blocked'||!issues.some(x=>x.code==='non_scalar_dependencies')))throw mismatch();
   seen.add(r.coordinate);rowByLocal.set(local,n);localByRow.set(n,local);if(r.status==='formula_observed')formulas++;
  }
  if(formulas>(ws?.formula_cells??0)||rowByLocal.size>(counts?.token_safe??0))throw mismatch();
 }
 return true;
}
