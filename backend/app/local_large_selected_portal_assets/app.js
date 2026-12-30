'use strict';
(()=>{
const $=id=>document.getElementById(id),M=1024*1024,CAPS={source:96*M,template:15*M,inventory:2*M,declaration:512*1024,recipe:512*1024,request:512*1024,plan:2*M,archive:48*M,prior_inventory:2*M,current_inventory:2*M,prior_declaration:512*1024},PARTIAL='PARTIAL SELECTED OCCURRENCES';
const token=location.hash.slice(1),access=/^[A-Za-z0-9_-]{43}$/.test(token)&&location.hostname==='127.0.0.1'&&location.protocol==='http:'&&!!crypto.subtle&&!navigator.serviceWorker?.controller;
history.replaceState(null,'','/');$('access').textContent=access?'Sesión local de selección parcial habilitada.':'Sesión no habilitada. Usa el enlace del operador en un perfil limpio.';
const enc=new TextEncoder(),decode=b=>new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(b),check=(v,m='Evidencia exacta no verificable.')=>{if(!v)throw Error(m);};
const sha=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('');
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x),keys=(x,k)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===k.length&&k.every(a=>Object.hasOwn(x,a));
const eq=(a,b)=>Object.is(a,b)||a!==null&&b!==null&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&eq(a[k],b[k]));
const compare=(a,b)=>{const x=Array.from(a,c=>c.codePointAt(0)),y=Array.from(b,c=>c.codePointAt(0));for(let i=0;i<Math.min(x.length,y.length);i++)if(x[i]!==y[i])return x[i]-y[i];return x.length-y.length;};
const stable=x=>Array.isArray(x)?'['+x.map(stable).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort(compare).map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}':JSON.stringify(x);
const int=(n,max=2147483647)=>Number.isSafeInteger(n)&&n>=0&&n<=max,step=n=>int(n)&&n>0,guid=x=>typeof x==='string'&&/^[0-9A-Za-z_$]{22}$/.test(x),text=(x,n=250)=>typeof x==='string'&&x.length>0&&x.length<=n&&x.trim()===x&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(x),handle=x=>typeof x==='string'&&/^[a-fA-F0-9]{1,16}$/.test(x);
const plain=(x,n=250)=>text(x,n)&&!/(?:firm[aa]|signatur|signed|aprob|approv|certific|timbre|sello|seal|revisad[oa]|reviewed|checked|verificad[oa]|verified|autorizad[oa]|authorized|vistobueno|visto[ _-]+bueno)/i.test(x);
const tuple=(x,n)=>Array.isArray(x)&&x.length===n&&x.every(v=>typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=1e7),TOKEN=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/,CODE=/^[A-Za-z0-9_.-]{1,48}$/;
const integerKeys=new Set(['bytes','step_id','source_step_entities','assignment_step_id','unit_step_id','dimensions_step_id','conversion_factor_step_id','component_unit_step_id','segments','selected','emitted','selected_omitted','unselected','triangles','selected_iterator_count','opening_elements_excluded','nonopening_elements','segment_count','mesh_triangles','coplanar_faces_skipped','element_occurrences','source_tagged_segments','verified_sheets','verified_artifacts','line_occurrences','original_entities_verified','editable_attributes','selected_geometry','selected_labels','selected_fields','omitted_unselected_text','omitted_unbound_fields','scale','hop_index']);
// Exact canonical lexical Python JSON, including float tokens. No lossy
// stringify of returned plan/digest fields, no duplicate keys or extra data.
function parse(raw){
 const s=typeof raw==='string'?raw:decode(raw);let at=0;const fields=new Map();
 function quoted(){const start=at++;while(at<s.length){const c=s[at++];if(c==='\\'){at++;continue;}if(c==='"'){const v=JSON.parse(s.slice(start,at));check(JSON.stringify(v)===s.slice(start,at),'Cadena no canónica.');return v;}}throw Error('Cadena incompleta.');}
 function node(depth,key){
  check(depth<=32,'JSON demasiado profundo.');const start=at,c=s[at];
  if(c==='{'){at++;let prev;while(s[at]!=='}'){check(s[at]==='"');const k=quoted();check((prev===undefined||compare(prev,k)<0)&&s[at++]===':','Clave repetida o no canónica.');prev=k;const raw=node(depth+1,k);if(depth===0)fields.set(k,raw);if(s[at]!=='}')check(s[at++]===',');}at++;}
  else if(c==='['){at++;while(s[at]!==']'){node(depth+1,null);if(s[at]!==']')check(s[at++]===',');}at++;}
  else if(c==='"')quoted();
  else{const re=/(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:e[+-]\d+)?)/y;re.lastIndex=at;const m=re.exec(s);check(m,'Literal JSON inválido.');at=re.lastIndex;
   const t=m[0];if(!['true','false','null'].includes(t)){const v=Number(t);check(Number.isFinite(v));if(!/[.e]/.test(t))check(Number.isSafeInteger(v)&&String(v)===t);else{check(!integerKeys.has(key),'Conteo o identidad no entero.');if(Object.is(v,-0))check(t==='-0.0');else if(v===0)check(t==='0.0');else if(Math.abs(v)<1e-4||Math.abs(v)>=1e16)check(/^-?[1-9](?:\.\d*[1-9])?e[+-](?:0[1-9]|[1-9]\d{1,2})$/.test(t));else check(/^-?(?:0|[1-9]\d*)\.(?:0|\d*[1-9])$/.test(t));}}
  }return s.slice(start,at);
 }
 check(s[0]==='{');node(0,null);check(at===s.length);const value=JSON.parse(s);
 return {value,fields,text:s,without:k=>'{'+[...fields].filter(([x])=>x!==k).map(([x,v])=>JSON.stringify(x)+':'+v).join(',')+'}'};
}
const self=async(p,k)=>hex(p.value[k])&&await sha(enc.encode(p.without(k)))===p.value[k],ident=async b=>({bytes:b.byteLength,sha256:await sha(b)}),ref=r=>({step_id:r.step_id,guid:r.guid}),occ=r=>({step_id:r.step_id,guid:r.guid,type:r.type}),member=r=>({...occ(r),membership:r.membership});
const eligible=['unique_direct_storey','unique_explicit_space_descendant'],MEM_KEYS=['step_id','guid','type','identity_unique','representation_declared','membership','storey','space','containment_relationship','reason'];
const PALETTES=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'],ROLES=['project_code','project_title','office','sheet_id','title','revision','date','prepared_by','discipline','level','scale','purpose'],PAPERS={A3:[420,297],A2:[594,420],A1:[841,594]};
const addOpt=(sel,value,label)=>{const e=document.createElement('option');e.value=value;e.textContent=label;sel.append(e);};
const resetSelect=(el,label)=>{el.replaceChildren();addOpt(el,'',label);};
PALETTES.forEach(x=>addOpt($('palette'),x,x));[20,25,50,75,100,150,200,250,500].forEach(x=>addOpt($('scale'),String(x),'1:'+x));
for(const region of ['reserved','viewport'])for(const [i,axis] of ['X mín','Y mín','X máx','Y máx'].entries()){
 const l=document.createElement('label');l.textContent=(region==='reserved'?'Viñeta reservada':'Viewport')+' · '+axis+' (mm)';const input=document.createElement('input');input.id=region+'-'+i;input.inputMode='decimal';l.append(input);$('regions').append(l);
}
let permission=false,sourceFile=null,templateFile=null,inventory=null,catalog=null,selected=new Set(),page=0,preview=null,plan=null,result=null,epoch=0,controller=null,busy=false;
const PAGE_SIZE=50,MAX_SELECTED=3500;
let displayedScope=null;
let profilePermission=false,profileFile=null,profileCandidate=null;
let transferPermission=false,priorInventoryFile=null,priorDeclarationFile=null,transferReport=null,transferChoices=new Set(),transferPage=0;
const show=(id,yes)=>$(id).hidden=!yes;
function controls(){
 $('permission').disabled=!access;$('source').disabled=!access||!permission;$('template').disabled=!access||!permission;
 $('inventory-read').disabled=!access||!permission||!sourceFile||!templateFile||busy;$('forget').disabled=!permission&&!sourceFile&&!templateFile;$('cancel').disabled=!busy;
 $('template-preview').disabled=!access||!permission||!inventory||!catalog||busy;
 $('prepare').disabled=!preview||!$('preview-confirm').checked||busy;
 $('execute').disabled=!plan||plan.value.status!=='ready_for_exact_selected_native_confirmation'||!$('confirm').checked||busy;
 $('download-occurrence-register').disabled=!access||!permission||!plan||!result||busy;
 profileControls();transferControls();bulkControls();
}
function clearPlan(){clearViewportDiagnostic();plan=null;result=null;show('plan-section',false);show('result-section',false);$('confirm').checked=false;$('plan-json').textContent='';$('plan-ledger').replaceChildren();$('plan-summary').textContent='';$('plan-confirm-sha').textContent='';$('result-summary').textContent='';}
function clearPreview(){preview=null;show('preview-section',false);$('preview-confirm').checked=false;$('preview-json').textContent='';$('preview-summary').textContent='';clearPlan();}
function invalidate(){epoch++;controller?.abort();controller=null;busy=false;clearPreview();clearProfilePreview();clearTransferResult();$('operation').textContent='';$('error').textContent='';controls();}
function clearAll(){invalidate();clearProfileSelection();clearTransferSelection();inventory=null;catalog=null;selected.clear();displayedScope=null;page=0;show('selection',false);show('stationery',false);$('inventory-json').textContent='';$('inventory-summary').textContent='';$('template-json').textContent='';$('storey-summary').textContent='';$('occurrences').replaceChildren();$('selected-rows').textContent='';$('selection-count').textContent='';$('mapping').replaceChildren();resetSelect($('storey'),'Elige un GUID/STEP exacto');resetSelect($('insert'),'Elige explícitamente');for(const el of document.querySelectorAll('#selection input,#selection select,#stationery input,#stationery select')){if(el.type==='checkbox')el.checked=false;else el.value='';}controls();}
function withdraw(){permission=false;$('permission').checked=false;sourceFile=null;templateFile=null;$('source').value='';$('template').value='';$('pins').textContent='';clearAll();}
$('permission').addEventListener('change',()=>{if(!access)return;if(!$('permission').checked){withdraw();return;}permission=true;controls();});
$('forget').addEventListener('click',withdraw);$('cancel').addEventListener('click',()=>{invalidate();$('operation').textContent='Operación cancelada. No se conserva resultado ni confirmación.';});
for(const [id,setter] of [['source',f=>{sourceFile=f;}],['template',f=>{templateFile=f;}]])$(id).addEventListener('change',e=>{if(!permission)return;const replaced=!!(id==='source'?sourceFile:templateFile);setter(e.target.files.length===1?e.target.files[0]:null);if(replaced){permission=false;$('permission').checked=false;}clearAll();$('pins').textContent=[sourceFile,templateFile].filter(Boolean).map(f=>f.name+' · '+f.size+' bytes').join(' / ');if(replaced)$('pins').textContent+=' · Selección cambiada; vuelve a declarar permiso antes de leer.';controls();});
const filesOK=()=>permission&&sourceFile&&templateFile;
function run(message,fn){
 if(busy||!access||!permission)return;
 const v=++epoch,c=new AbortController();controller=c;busy=true;$('error').textContent='';$('operation').textContent=message;controls();
 const current=()=>epoch===v&&!c.signal.aborted&&permission&&access;
 Promise.resolve().then(()=>fn(current,c.signal)).catch(e=>{if(current())$('error').textContent=e.message||'Operación local no verificable.';}).finally(()=>{if(current()){busy=false;controller=null;$('operation').textContent='';controls();}});
}
async function responseBytes(response,cap,current,mime){
 const length=response.headers.get('content-length'),declared=length===null?null:Number(length);
 if(!(current()&&response.headers.get('content-type')===mime&&(declared===null||(/^[1-9]\d*$/.test(length)&&Number.isSafeInteger(declared)&&declared>0&&declared<=cap)))){
  try{await response.body?.cancel?.();}catch{}throw Error('Encuadre de respuesta local no verificable.');
 }
 check(response.body?.getReader,'Navegador sin lectura acotada.');const reader=response.body.getReader(),chunks=[];let size=0;
 try{for(;;){check(current(),'Respuesta obsoleta.');const {done,value}=await reader.read();check(current(),'Respuesta obsoleta.');if(done)break;check(value instanceof Uint8Array);size+=value.byteLength;check(size<=cap&&(declared===null||size<=declared),'Respuesta fuera de límite.');chunks.push(value);}check(size>0&&(declared===null||size===declared)&&current());const raw=new Uint8Array(size);let at=0;for(const b of chunks){raw.set(b,at);at+=b.length;}return raw;}
 finally{try{await reader.cancel();}catch{}reader.releaseLock();}
}
const FAILURE_TEXT=Object.freeze({
 unknown:'El operador local no pudo completar la operación acotada; causa no determinada. No hay resultado verificable.',
 wall_timeout:'El operador alcanzó su límite de tiempo. Revisa un ámbito explícito menor; no hay resultado verificable.',
 response_too_large:'La respuesta excedió su límite de bytes. Revisa un ámbito explícito menor; no hay resultado verificable.',
 nonzero_exit:'El proceso terminó sin éxito; no se conoce la causa subyacente. No hay resultado verificable.',
 signal_exit:'El proceso terminó por una señal; no se conoce la causa subyacente. No hay resultado verificable.',
 cpu_limit_signal:'El proceso recibió la señal de límite de CPU (SIGXCPU). Revisa un ámbito explícito menor.',
 empty_response:'El proceso terminó sin respuesta. No hay resultado verificable.',
 cancelled:'La operación local fue cancelada. No hay resultado verificable.',
 transport_failed:'Falló el proceso o canal local. No hay resultado verificable.',
 worker_rejected:'El operador acotado rechazó o no pudo interpretar el ámbito. Revisa el original y la selección explícita.',
 source_inventory_changed:'Cambió el inventario exacto de la fuente. Reproduce el inventario actual y declara la selección.',
 triangle_limit:'Se excedió el límite de triángulos. Revisa un ámbito explícito menor.',
 segment_limit:'Se excedió el límite de segmentos. Revisa un ámbito explícito menor.',
 worker_reply_limit:'La prueba del operador excedió su límite de respuesta. Revisa un ámbito explícito menor.',
 memory_error:'El operador de geometría comunicó un fallo de asignación de memoria. Revisa un ámbito explícito menor.',
 invalid_response:'La respuesta del operador no es verificable. No se ha generado un resultado válido.'
});
const COORDINATOR_FAILURES=new Set(['unknown','wall_timeout','response_too_large','nonzero_exit','signal_exit','cpu_limit_signal','empty_response','cancelled','transport_failed','invalid_response']);
function operationFailure(raw,status){
 const generic='Operación local no verificable.';
 try{
  const e=JSON.parse(decode(raw));
  if(e&&typeof e==='object'&&(Object.hasOwn(e,'reason_code')||Object.hasOwn(e,'stage'))){
   // Only fixed enumerated guidance from the locally known protocol. Never
   // display arbitrary worker detail, identifiers or unknown category text.
   if(status!==422||!keys(e,['detail','reason_code','stage'])||typeof e.detail!=='string'||typeof e.reason_code!=='string'||
      !Object.hasOwn(FAILURE_TEXT,e.reason_code)||!['selected_geometry','portal_coordinator'].includes(e.stage)||
      (e.stage==='portal_coordinator'&&!COORDINATOR_FAILURES.has(e.reason_code)))return generic;
   const stage=e.stage==='selected_geometry'?'geometría seleccionada':'coordinador local';
   return FAILURE_TEXT[e.reason_code]+' ['+stage+' · '+e.reason_code+']';
  }
  return typeof e?.detail==='string'?e.detail:generic;
 }catch{return generic;}
}
const input=(name,raw)=>({name,raw,size:raw instanceof Blob?raw.size:raw.byteLength});
async function post(route,parts,current,signal,confirmation=null){
 const transfer=route==='selection-transfer',totalCap=transfer?4.5*M+20*1024:166*M;
 check(current()&&Object.entries(parts).every(([k,x])=>CAPS[k]&&x.size>0&&x.size<=(transfer&&k==='request'?4096:CAPS[k])),'Archivo vacío o fuera del límite de su rol.');
 const sum=Object.values(parts).reduce((a,x)=>a+x.size,0);check(sum+4096<=totalCap,'Selección agregada fuera del límite de la operación.');
 const identities={},raws=[];for(const [k,x] of Object.entries(parts)){
  check(current());const b=x.raw instanceof Blob?await x.raw.arrayBuffer():x.raw;check(current()&&b.byteLength===x.size);
  const digest=await sha(b);check(current());identities[k]={name:x.name,bytes:x.size,sha256:digest};raws.push(x.raw);
 }
 const metadata={schema:'large-selected-local-inputs/v1',parts:identities};if(confirmation!==null)metadata.confirmation_sha256=confirmation;
 const declared=enc.encode(stable(metadata));check(declared.byteLength+sum<=totalCap&&declared.byteLength<=16*1024&&current());
 const response=await fetch('/'+route,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/octet-stream','X-Large-Selected-Meta-Length':String(declared.byteLength)},body:new Blob([declared,...raws],{type:'application/octet-stream'}),signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
 const raw=await responseBytes(response,response.ok?(route==='execute'?48*M+128*1024+4:route==='verify'?128*1024:route==='selection-transfer'?4*M:2*M):65536,current,response.ok&&route==='execute'?'application/octet-stream':'application/json');
 if(!response.ok)throw Error(operationFailure(raw,response.status));
 return {raw,identities};
}
const sourcePart=()=>input(sourceFile.name,sourceFile),templatePart=()=>input(templateFile.name,templateFile);
const rawPart=(name,raw)=>input(name,raw);
function identity(r){return keys(r,['step_id','guid','type'])&&step(r.step_id)&&guid(r.guid)&&typeof r.type==='string'&&/^Ifc[A-Za-z0-9]{1,100}$/.test(r.type);}
function storeyRef(r){return keys(r,['step_id','guid'])&&step(r.step_id)&&guid(r.guid);}
const unitOK=u=>u?.status==='explicit'&&typeof u.metres_per_unit==='number'&&Number.isFinite(u.metres_per_unit)&&u.metres_per_unit>0&&step(u.assignment_step_id)&&step(u.unit_step_id)&&(u.ifc_class==='IfcSIUnit'||u.ifc_class==='IfcConversionBasedUnit'&&Array.isArray(u.conversion_chain)&&u.conversion_chain.length===2&&u.conversion_chain[1].ifc_class==='IfcSIUnit');
async function validateInventory(raw,pin){
 const p=parse(raw),r=p.value;
 check(keys(r,['schema','status','source','ifc_schema','source_step_entities','unit_evidence','membership_worklist_sha256','storeys','spaces','nonopening_elements','counts','geometry_evaluated','selection_inferred','professional_approval','limitations','inventory_sha256'])&&r.schema==='large-selected-ifc-occurrence-inventory/v1'&&r.status==='explicit_occurrence_selection_required'&&eq(r.source,pin)&&typeof r.ifc_schema==='string'&&step(r.source_step_entities)&&unitOK(r.unit_evidence)&&hex(r.membership_worklist_sha256)&&['geometry_evaluated','selection_inferred','professional_approval'].every(k=>r[k]===false)&&eq(r.limitations,VIEW_LIMITATIONS)&&await self(p,'inventory_sha256'),'Inventario de fuente exacta no verificable.');
 check(Array.isArray(r.storeys)&&r.storeys.length<=10000&&Array.isArray(r.spaces)&&r.spaces.length<=10000&&Array.isArray(r.nonopening_elements)&&r.nonopening_elements.length>=1&&r.nonopening_elements.length<=10000&&keys(r.counts,['nonopening_elements','opening_elements_excluded','membership'])&&r.counts.nonopening_elements===r.nonopening_elements.length&&int(r.counts.opening_elements_excluded)&&r.counts.nonopening_elements+r.counts.opening_elements_excluded<=r.source_step_entities);
 const storeys=new Map(),spaces=new Map(),rows=new Map(),rootIDs=new Map(),countBy={};
 function seenRoot(x,unique){check(step(x.step_id)&&!rootIDs.has(x.step_id));rootIDs.set(x.step_id,{guid:x.guid,unique});}
 for(const st of r.storeys){
  check(keys(st,['step_id','guid','name','placement_origin_m','eligible_explicit_storey','terminal_storey_guard'])&&step(st.step_id)&&st.step_id<=2147483647&&typeof st.eligible_explicit_storey==='boolean'&&typeof st.terminal_storey_guard?.status==='string');
  if(st.eligible_explicit_storey)check(guid(st.guid)&&tuple(st.placement_origin_m,3)&&st.terminal_storey_guard.status==='unique_terminal_storey_boundary'&&Array.isArray(st.terminal_storey_guard.aggregation_chain));
  seenRoot(st,st.eligible_explicit_storey);storeys.set(st.step_id,st);
 }
 for(const sp of r.spaces){check(keys(sp,['step_id','guid','type','storey','aggregation_chain'])&&identity(occ(sp))&&sp.type==='IfcSpace'&&storeyRef(sp.storey)&&storeys.has(sp.storey.step_id)&&eq(ref(storeys.get(sp.storey.step_id)),sp.storey)&&Array.isArray(sp.aggregation_chain)&&sp.aggregation_chain.length>0);
  seenRoot(sp,true);spaces.set(sp.step_id,{row:sp,sha:await sha(enc.encode(stable(sp)))});
 }
 let prev=0;
 for(const m of r.nonopening_elements){
  check(keys(m,MEM_KEYS)&&step(m.step_id)&&m.step_id>prev&&typeof m.type==='string'&&/^Ifc[A-Za-z0-9]{1,100}$/.test(m.type)&&(m.guid===null||typeof m.guid==='string'&&m.guid.length<=22)&&typeof m.identity_unique==='boolean'&&typeof m.representation_declared==='boolean'&&[...eligible,'unresolved'].includes(m.membership));prev=m.step_id;
  seenRoot(m,m.identity_unique);rows.set(m.step_id,m);countBy[m.membership]=(countBy[m.membership]||0)+1;
  if(eligible.includes(m.membership)){
   check(identity(occ(m))&&m.identity_unique===true&&storeyRef(m.storey)&&storeys.has(m.storey.step_id)&&eq(ref(storeys.get(m.storey.step_id)),m.storey)&&identity(m.containment_relationship)&&m.containment_relationship.type==='IfcRelContainedInSpatialStructure'&&m.reason===null);
   if(m.membership===eligible[0])check(m.space===null);
   else{const s=spaces.get(m.space?.step_id);check(s&&keys(m.space,['step_id','guid','type','ancestry_sha256'])&&eq(occ(s.row),occ(m.space))&&m.space.ancestry_sha256===s.sha&&eq(s.row.storey,m.storey));}
  }else check(typeof m.reason==='string'&&m.reason.length>0&&m.storey===null&&m.space===null);
 }
 const guids=new Map();for(const row of rootIDs.values())if(row.guid!==null){const a=guids.get(row.guid)||[];a.push(row);guids.set(row.guid,a);}check([...guids.values()].every(a=>a.length===1||!a.some(x=>x.unique)),'GUID afirmado único con identidades duplicadas.');
 check(eq(r.counts.membership,countBy));return {...p,raw,storeys,rows,spaces};
}
function validateCatalog(raw,pin){
 const p=parse(raw),r=p.value;
 check(keys(r,['source_sha256','schema','flat_schema','candidates','flat_layouts','limitations'])&&r.schema==='office-native-titleblock/v1'&&r.flat_schema==='office-native-titleblock-flat/v1'&&r.source_sha256===pin.sha256&&Array.isArray(r.candidates)&&r.candidates.length<=300&&Array.isArray(r.flat_layouts)&&eq(r.limitations,TEMPLATE_LIMITATIONS));
 const choices=[];for(const c of r.candidates){
  check(typeof c.candidate_flat_block==='boolean'&&text(c.layout,160)&&handle(c.insert_handle)&&text(c.block_name,160));
  if(!c.candidate_flat_block)continue;
  check(keys(c,['layout','insert_handle','block_name','types','field_tags','text_labels','candidate_flat_block','reason'])&&c.reason===null&&Array.isArray(c.field_tags)&&c.field_tags.length<=48&&Array.isArray(c.text_labels)&&c.text_labels.length<=1500&&c.field_tags.every(f=>keys(f,['handle','tag'])&&handle(f.handle)&&typeof f.tag==='string'&&/^[A-Za-z0-9_.-]{1,64}$/.test(f.tag))&&c.text_labels.every(t=>keys(t,['handle','text'])&&handle(t.handle)&&typeof t.text==='string')&&new Set(c.field_tags.map(x=>x.tag.toUpperCase())).size===c.field_tags.length&&new Set(c.text_labels.map(x=>x.handle.toUpperCase())).size===c.text_labels.length);
  const layout=r.flat_layouts.filter(l=>l.layout===c.layout);check(layout.length===1&&tuple(layout[0].paper_mm,2));choices.push({...c,paper_mm:layout[0].paper_mm});
 }
 check(new Set(choices.map(c=>c.layout+'|'+c.insert_handle.toUpperCase())).size===choices.length);return {...p,raw,pin,choices};
}
function currentStorey(){return inventory?.storeys.get(Number($('storey').value));}
function eligibleRows(){const st=currentStorey();return st?.eligible_explicit_storey?[...inventory.rows.values()].filter(r=>r.identity_unique&&eligible.includes(r.membership)&&eq(r.storey,ref(st))):[];}
function selectionFingerprint(){return stable([...selected].sort((a,b)=>a-b));}
function pageRows(){
 const st=currentStorey(),filterRaw=$('filter').value,filter=filterRaw.trim().toLowerCase();
 const all=eligibleRows(),rows=all.filter(x=>[x.step_id,x.guid,x.type].some(v=>String(v).toLowerCase().includes(filter)));
 return {st,filterRaw,rows};
}
function pageScope(st,filterRaw,rows,index){
 const slice=rows.slice(index*PAGE_SIZE,(index+1)*PAGE_SIZE);
 return {inventory,st,filterRaw,page:index,rows:slice,total:rows.length,
  fingerprint:stable({source:inventory?.value.source??null,inventory_sha256:inventory?.value.inventory_sha256??null,storey:st?ref(st):null,filter:filterRaw,page:index,total:rows.length,visible:slice.map(member)}),
  selection:selectionFingerprint()};
}
function bulkControls(){
 const s=displayedScope,available=!!(access&&permission&&filesOK()&&inventory&&s?.inventory===inventory&&s.st&&s.rows.length&&!busy);
 const visible=s?.rows||[],included=visible.filter(r=>selected.has(r.step_id)).length,missing=visible.length-included;
 const add=$('bulk-add-page'),remove=$('bulk-remove-page');
 add.textContent='Añadir '+missing+' no seleccionadas de esta página';
 remove.textContent='Quitar '+included+' seleccionadas de esta página';
 add.disabled=!available||!missing||selected.size+missing>MAX_SELECTED;remove.disabled=!available||!included;
 $('bulk-scope').textContent=s?.st&&visible.length?'Nivel STEP #'+s.st.step_id+' · página '+(s.page+1)+' de '+Math.ceil(s.total/PAGE_SIZE)+' · '+visible.length+' filas visibles · '+included+' seleccionadas aquí; '+selected.size+' en total. Filtro: '+(s.filterRaw.trim()||'sin filtro')+'.':'Sin filas elegibles visibles; no hay selección masiva.';
 $('bulk-limit').textContent=(selected.size+missing>MAX_SELECTED&&missing?'El límite de 3500 no admite añadir toda esta página de una vez. Quita otras ocurrencias o marca individualmente. ':'')+'Sólo afecta las filas de esta página (máx. 50); conserva las demás selecciones, incluso filtradas u ocultas en otras páginas. No selecciona el nivel completo ni genera un plan.';
}
function bulkApply(add){
 const s=displayedScope,button=$(add?'bulk-add-page':'bulk-remove-page');
 if(!access||!permission||!filesOK()||!inventory||busy||!s||button.disabled)return;
 const current=pageRows(),candidate=pageScope(current.st,current.filterRaw,current.rows,page);
 const shown=[...$('occurrences').querySelectorAll('input[data-step]')];
 const matches=s.inventory===inventory&&s.fingerprint===candidate.fingerprint&&s.selection===candidate.selection&&
  shown.length===s.rows.length&&shown.every((el,i)=>el.dataset.step===String(s.rows[i].step_id)&&el.checked===selected.has(s.rows[i].step_id));
 if(!matches){renderSelection();$('error').textContent='La página o selección mostrada cambió. Revisa las identidades actuales y vuelve a pulsar la acción; no se modificó ninguna selección.';return;}
 const delta=candidate.rows.filter(r=>selected.has(r.step_id)!==add).map(r=>r.step_id);
 if(!delta.length)return;
 if(add&&selected.size+delta.length>MAX_SELECTED){$('error').textContent='Máximo 3500 ocurrencias explícitas. No se añadió ninguna de esta página.';bulkControls();return;}
 const hadFocus=document.activeElement===button;
 // Exactly one existing invalidation: abort/revoke preview, plan, result and
 // transfer/profile candidates before applying this explicit, all-or-none delta.
 invalidate();for(const n of delta){if(add)selected.add(n);else selected.delete(n);}
 renderSelection();$('operation').textContent=(add?'Añadidas ':'Quitadas ')+delta.length+' ocurrencias de la página revisada. Las otras selecciones permanecen; prepara y confirma un nuevo plan exacto.';
 if(hadFocus&&button.disabled){const other=$(add?'bulk-remove-page':'bulk-add-page');if(!other.disabled)other.focus();}
}
$('bulk-add-page').addEventListener('click',()=>bulkApply(true));
$('bulk-remove-page').addEventListener('click',()=>bulkApply(false));
function renderSelection(){
 const {st,filterRaw,rows}=pageRows();
 page=Math.max(0,Math.min(page,Math.max(0,Math.ceil(rows.length/PAGE_SIZE)-1)));
 displayedScope=pageScope(st,filterRaw,rows,page);
 $('storey-summary').textContent=st?'Nivel observado '+String(st.name??'sin nombre')+' · STEP #'+st.step_id+' · GUID '+st.guid+' · origen SI '+st.placement_origin_m.join(', ')+' m (no corte sugerido).':'Elige el nivel por GUID y STEP, no por nombre.';
 $('occurrences').replaceChildren();
 for(const r of displayedScope.rows){
  const wrap=document.createElement('div');wrap.className='occurrence';const l=document.createElement('label'),c=document.createElement('input');c.type='checkbox';c.checked=selected.has(r.step_id);c.dataset.step=String(r.step_id);
  l.append(c,document.createTextNode(' #'+r.step_id+' · '+r.type+' · '+r.guid));const note=document.createElement('small');note.textContent=r.membership+(r.space?' · espacio exacto #'+r.space.step_id+' '+r.space.guid:'')+(r.representation_declared?'':' · Sin representación declarada; posible omisión.');
  c.addEventListener('change',()=>{invalidate();if(c.checked){if(selected.size>=MAX_SELECTED){c.checked=false;$('error').textContent='Máximo 3500 ocurrencias explícitas.';}else selected.add(r.step_id);}else selected.delete(r.step_id);renderCount();});
  wrap.append(l,note);$('occurrences').append(wrap);
 }
 $('page-summary').textContent=rows.length?((page*PAGE_SIZE+1)+'–'+Math.min(rows.length,(page+1)*PAGE_SIZE)+' de '+rows.length+' visibles'):'Sin ocurrencias visibles';$('prev-page').disabled=page===0;$('next-page').disabled=(page+1)*PAGE_SIZE>=rows.length;renderCount();
}
function renderCount(){
 $('selection-count').textContent=selected.size+' seleccionadas explícitamente; '+(inventory.value.counts.nonopening_elements-selected.size)+' no seleccionadas (no se evalúa su geometría). '+inventory.value.counts.opening_elements_excluded+' aperturas excluidas por separado.';
 $('selected-rows').textContent=[...selected].sort((a,b)=>a-b).map(n=>{const r=inventory.rows.get(n);return '#'+n+' · '+r.guid+' · '+r.type+' · '+r.membership;}).join('\n');
 if(displayedScope)displayedScope.selection=selectionFingerprint();bulkControls();
}
$('storey').addEventListener('change',()=>{invalidate();selected.clear();page=0;$('filter').value='';renderSelection();});
$('filter').addEventListener('input',()=>{page=0;renderSelection();});$('prev-page').addEventListener('click',()=>{page--;renderSelection();});$('next-page').addEventListener('click',()=>{page++;renderSelection();});
const TRANSFER_REQUEST='large-selected-ifc-selection-transfer-request/v1',TRANSFER_REPORT='large-selected-ifc-selection-transfer-worklist/v2';
const TRANSFER_LIMITATIONS=[
 'Supplied canonical inventory records and prior declaration only. Original IFC bytes were not reread or authenticated; hashes bind supplied records, not source truth.',
 'Candidate requires a unique exact GUID/class and authored storey and membership ancestry. Source-local STEP may differ; GUID continuity is not proof of object equivalence.',
 'No geometry, alignment, frame, engineering, or revision equality comparison. Missing means not observed in supplied inventory, not deleted.',
 'No selection or new declaration is generated. Individually review each candidate and explicitly declare fresh source, storey, role, frame, cut/band and plan. No approval or prior decisions transfer.'
];
const TRANSFER_REASONS={
 candidate_requires_individual_review:'Candidata compatible en los registros; requiere revisión individual',
 chosen_storey_guid_differs:'El GUID del nivel actual elegido es distinto',
 authored_storey_ancestry_changed:'Cambió la ascendencia escrita del nivel',
 guid_not_observed:'GUID no observado en inventario actual (no prueba eliminación)',
 ambiguous_guid:'GUID ambiguo o no único en inventario actual',
 class_changed:'Cambió la clase literal IFC',
 membership_unresolved:'Pertenencia actual no resuelta o ascendencia no única',
 other_authored_storey:'Ocurrencia en otro nivel escrito',
 authored_membership_scope_changed:'Cambió el ámbito de pertenencia escrita'
};
function transferControls(){
 const ready=access&&permission&&!!inventory;
 $('transfer-permission').disabled=!ready;
 for(const id of ['transfer-inventory','transfer-declaration'])$(id).disabled=!ready||!transferPermission||busy;
 const complete=ready&&transferPermission&&priorInventoryFile&&priorDeclarationFile&&currentStorey()?.eligible_explicit_storey;
 $('transfer-confirm').disabled=!complete||busy;$('transfer-run').disabled=!complete||!$('transfer-confirm').checked||busy;
 $('transfer-forget').disabled=!transferPermission&&!priorInventoryFile&&!priorDeclarationFile;
 $('transfer-apply').disabled=!ready||!transferPermission||!transferReport||!transferChoices.size||busy;
}
function clearTransferResult(){
 transferReport=null;transferChoices.clear();transferPage=0;show('transfer-result',false);$('transfer-confirm').checked=false;
 for(const id of ['transfer-status','transfer-summary','transfer-json','transfer-count','transfer-page'])$(id).textContent='';
 $('transfer-rows').replaceChildren();$('transfer-ancestry-differences').replaceChildren();show('transfer-ancestry',false);
}
function clearTransferSelection(){
 clearTransferResult();transferPermission=false;priorInventoryFile=null;priorDeclarationFile=null;$('transfer-permission').checked=false;$('transfer-inventory').value='';$('transfer-declaration').value='';
}
$('transfer-permission').addEventListener('change',()=>{
 if(!permission||!inventory)return;
 const yes=$('transfer-permission').checked;invalidate();transferPermission=yes;
 if(!yes){priorInventoryFile=null;priorDeclarationFile=null;$('transfer-inventory').value='';$('transfer-declaration').value='';}controls();
});
$('transfer-forget').addEventListener('click',()=>{invalidate();clearTransferSelection();controls();});
for(const id of ['transfer-inventory','transfer-declaration'])$(id).addEventListener('change',e=>{
 if(!permission||!inventory||!transferPermission)return;
 const inventoryFile=id==='transfer-inventory',replaced=!!(inventoryFile?priorInventoryFile:priorDeclarationFile);invalidate();
 const f=e.target.files.length===1?e.target.files[0]:null;if(inventoryFile)priorInventoryFile=f;else priorDeclarationFile=f;
 if(replaced){transferPermission=false;$('transfer-permission').checked=false;$('transfer-status').textContent='Registro anterior reemplazado: vuelve a declarar permiso antes de leer ambos.';}controls();
});
$('transfer-confirm').addEventListener('change',()=>{if(!$('transfer-confirm').checked)invalidate();controls();});
function priorDeclaration(raw){
 // Prior declaration may be the raw CLI or browser exported JSON, not a
 // canonical Python response. Reject duplicate keys, excessive depth, unsafe
 // numbers, and trailing bytes before any matching; preserve original bytes.
 const s=decode(raw);let at=0;const ws=()=>{while(at<s.length&&/[ \t\r\n]/.test(s[at]))at++;};
 function string(){check(s[at]==='"');const start=at++;while(at<s.length){const c=s[at++];if(c==='\\'){at++;continue;}if(c==='"')return JSON.parse(s.slice(start,at));}throw Error('Cadena incompleta.');}
 function node(depth,key){check(depth<=32,'Declaración anterior demasiado profunda.');ws();const c=s[at];
  if(c==='{'){at++;ws();const seen=new Set();if(s[at]==='}'){at++;return;}while(true){ws();const k=string();check(!seen.has(k),'Clave duplicada en declaración anterior.');seen.add(k);ws();check(s[at++]===':');node(depth+1,k);ws();if(s[at]==='}'){at++;return;}check(s[at++]===',');}}
  if(c==='['){at++;ws();if(s[at]===']'){at++;return;}while(true){node(depth+1,null);ws();if(s[at]===']'){at++;return;}check(s[at++]===',');}}
  if(c==='"'){string();return;}
  const re=/(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/y;re.lastIndex=at;const m=re.exec(s);check(m);at=re.lastIndex;
  if(!['true','false','null'].includes(m[0])){const n=Number(m[0]);check(Number.isFinite(n)&&(!integerKeys.has(key)||Number.isSafeInteger(n)&&!/[.eE]/.test(m[0])));}
 }
 node(0,null);ws();check(at===s.length);return JSON.parse(s);
}
const sourceRecord=x=>keys(x,['name','bytes','sha256'])&&typeof x.name==='string'&&/^[\p{L}\p{N}_ .()\-]{1,120}\.ifc$/iu.test(x.name)&&int(x.bytes,CAPS.source)&&x.bytes>0&&hex(x.sha256);
const semantic=x=>({guid:x.guid,type:x.type});
// Conservative union of the IFC2X3/IFC4/IFC4X3 spatial parent classes;
// the worker validates the exact declared IFC schema hierarchy independently.
const TERMINAL_PARENT_TYPES=new Set(['IfcBuilding','IfcBuildingStorey','IfcProject','IfcSite','IfcSpatialStructureElement','IfcExternalSpatialElement','IfcExternalSpatialStructureElement','IfcSpatialElement','IfcBridge','IfcBridgePart','IfcFacility','IfcFacilityPart','IfcFacilityPartCommon','IfcMarineFacility','IfcMarinePart','IfcRailway','IfcRailwayPart','IfcRoad','IfcRoadPart']);
function transferEvidence(inv){
 // Independently reproduce the core's visible STEP/global GUID registry,
 // terminal/space authored aggregation chain and containment target guards.
 // This checks supplied records only, not the actual prior IFC.
 const steps=new Map(),guidsteps=new Map(),byGuid=new Map(),ancestry=new Map(),terminal=new Map(),targets=new Map(),relationParents=new Map(),childParents=new Map(),terminalRoots=new Set();
 function record(r,unique=false){
  check(keys(r,['step_id','guid','type'])&&step(r.step_id)&&typeof r.type==='string'&&/^Ifc[A-Za-z0-9]{1,100}$/.test(r.type)&&(r.guid===null||typeof r.guid==='string'&&r.guid.length<=22)&&(!unique||guid(r.guid)),'Nodo de identidad no verificable.');
  const old=steps.get(r.step_id);check(!old||eq(old,r),'Identidad STEP contradictoria en registro.');steps.set(r.step_id,r);
  const g=guidsteps.get(r.guid)||new Set();g.add(r.step_id);guidsteps.set(r.guid,g);
 }
 function chain(rows,start,end=null){
  check(Array.isArray(rows)&&rows.length<=31&&(!end||rows.length>0),'Cadena escrita no verificable.');
  let current=start;const seen=new Set([start.step_id]),out=[];
  for(const hop of rows){
   check(keys(hop,['child','aggregation_relationship','parent']),'Salto de ascendencia inválido.');
   for(const node of Object.values(hop))record(node,true);
   const {child,aggregation_relationship:rel,parent}=hop;
   check(eq(child,current)&&rel.type==='IfcRelAggregates'&&!seen.has(parent.step_id)&&parent.step_id!==rel.step_id&&child.step_id!==rel.step_id,'Cadena de ascendencia contradictoria.');
   if(end)check(child.type==='IfcSpace'&&['IfcSpace','IfcBuildingStorey'].includes(parent.type),'Ascendencia de espacio no admitida.');
   else check(TERMINAL_PARENT_TYPES.has(parent.type),'Ascendencia terminal de nivel no admitida.');
   check((!relationParents.has(rel.step_id)||relationParents.get(rel.step_id)===parent.step_id)&&(!childParents.has(child.step_id)||eq(childParents.get(child.step_id),[rel.step_id,parent.step_id])),'Relación o padre de agregación contradictorio.');
   relationParents.set(rel.step_id,parent.step_id);childParents.set(child.step_id,[rel.step_id,parent.step_id]);
   seen.add(parent.step_id);current=parent;out.push({child:semantic(child),aggregation_relationship:semantic(rel),parent:semantic(parent)});
  }
  check(!end||eq(current,end),'Ascendencia no termina en nivel declarado.');if(!end)terminalRoots.add(current.step_id);return out;
 }
 for(const st of inv.storeys.values()){
  const start={...ref(st),type:'IfcBuildingStorey'};record(start);
  if(st.eligible_explicit_storey){check(keys(st.terminal_storey_guard,['status','aggregation_chain'])&&st.terminal_storey_guard.status==='unique_terminal_storey_boundary');terminal.set(st.step_id,chain(st.terminal_storey_guard.aggregation_chain,start));}
 }
 for(const {row:s} of inv.spaces.values()){record(occ(s),true);ancestry.set(s.step_id,chain(s.aggregation_chain,occ(s),{...s.storey,type:'IfcBuildingStorey'}));}
 check([...terminalRoots].every(x=>!childParents.has(x)),'Límite terminal de nivel contradictorio.');
 for(const r of inv.rows.values()){
  record(occ(r));const matches=byGuid.get(r.guid)||[];matches.push(r);byGuid.set(r.guid,matches);
  if(!eligible.includes(r.membership))continue;
  record(r.containment_relationship,true);
  const target=r.membership===eligible[0]?r.storey:r.space,prior=targets.get(r.containment_relationship.step_id);
  check(target&&step(target.step_id)&&(prior===undefined||prior===target.step_id),'Relación de pertenencia contradictoria.');targets.set(r.containment_relationship.step_id,target.step_id);
 }
 const unique=g=>guidsteps.get(g)?.size===1;
 function uniqueMembership(r){
  const nodes=[r.containment_relationship,r.storey];if(r.space!==null){const s=inv.spaces.get(r.space.step_id)?.row;check(s);for(const hop of s.aggregation_chain)nodes.push(...Object.values(hop));}
  return nodes.every(x=>x&&unique(x.guid));
 }
 const scope=r=>[r.membership,r.storey.guid,r.space===null?null:[r.space.guid,ancestry.get(r.space.step_id)]];
 return {byGuid,unique,terminal,uniqueMembership,scope};
}
function declaredPrior(d,old,evidence){
 check(keys(d,['schema','source','inventory_sha256','frame_declaration','view'])&&d.schema==='large-selected-ifc-view-declaration/v1'&&eq(d.source,old.value.source)&&d.inventory_sha256===old.value.inventory_sha256,'La declaración anterior no corresponde al inventario anterior exacto.');
 const f=d.frame_declaration,v=d.view;
 check(keys(f,['reference','confirm_project_si_coordinates_no_transform'])&&typeof f.reference==='string'&&f.reference.trim().length>=1&&f.reference.trim().length<=250&&f.confirm_project_si_coordinates_no_transform===true);
 check(keys(v,['view_id','declared_role','palette_role','storey','mode','plane_z','band_bottom','band_top','selected_occurrences'])&&typeof v.view_id==='string'&&TOKEN.test(v.view_id)&&typeof v.declared_role==='string'&&TOKEN.test(v.declared_role)&&PALETTES.includes(v.palette_role)&&storeyRef(v.storey));
 const st=old.storeys.get(v.storey.step_id);check(st?.eligible_explicit_storey&&eq(ref(st),v.storey)&&evidence.unique(v.storey.guid),'Nivel anterior no verificable.');
 const z=v.plane_z,lo=v.band_bottom,hi=v.band_top;check([z,lo,hi].every(x=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x)<=1e6)&&lo<hi&&hi-lo<=20&&(v.mode==='section'&&lo<z&&z<hi||v.mode==='projection'&&z===hi));
 check(Array.isArray(v.selected_occurrences)&&v.selected_occurrences.length>=1&&v.selected_occurrences.length<=3500);
 const out=[],seen=new Set();
 for(const r of v.selected_occurrences){const m=old.rows.get(r.step_id);check(keys(r,['step_id','guid','type','membership'])&&identity(occ(r))&&m&&m.identity_unique&&eligible.includes(m.membership)&&eq(member(m),r)&&eq(m.storey,v.storey)&&!seen.has(r.step_id)&&evidence.byGuid.get(r.guid)?.length===1&&evidence.unique(r.guid)&&evidence.uniqueMembership(m),'Selección anterior no corresponde a identidad/pertenencia única.');seen.add(r.step_id);out.push(m);}
 return out.sort((a,b)=>a.step_id-b.step_id);
}
function expectedTransfer(old,dec,newInv,currentRef){
 const a=transferEvidence(old),b=transferEvidence(newInv),prior=declaredPrior(dec,old,a),oldSt=dec.view.storey,st=newInv.storeys.get(currentRef.step_id);
 check(st?.eligible_explicit_storey&&eq(ref(st),currentRef)&&b.unique(currentRef.guid),'Nivel actual declarado no único.');
 const priorChain=old.storeys.get(oldSt.step_id).terminal_storey_guard.aggregation_chain,currentChain=st.terminal_storey_guard.aggregation_chain;
 check(priorChain.every(h=>Object.values(h).every(n=>a.unique(n.guid)))&&currentChain.every(h=>Object.values(h).every(n=>b.unique(n.guid))),'Ascendencia terminal elegida ambigua.');
 const sameTerminal=eq(a.terminal.get(oldSt.step_id),b.terminal.get(currentRef.step_id)),counts={},rows=[];
 let storey_ancestry_abstention=null;
 if(currentRef.guid===oldSt.guid&&!sameTerminal){
  const differences=[];
  for(let hop_index=0;hop_index<Math.max(priorChain.length,currentChain.length);hop_index++){
   const x=priorChain[hop_index],y=currentChain[hop_index];let categories=[];
   if(!y)categories=['prior_hop_not_observed_at_current_index'];
   else if(!x)categories=['current_hop_not_observed_at_prior_index'];
   else for(const k of ['child','aggregation_relationship','parent']){
    if(x[k].guid!==y[k].guid)categories.push(k+'_guid_changed');
    if(k!=='aggregation_relationship'&&x[k].type!==y[k].type)categories.push(k+'_class_changed');
   }
   if(categories.length)differences.push({hop_index,categories});
  }
  check(differences.length>0,'Abstención sin diferencia literal de ascendencia.');
  storey_ancestry_abstention={schema:'large-selected-ifc-authored-storey-ancestry-abstention/v1',comparison:'ordered_hops_from_storey_no_equivalence',prior_chain:priorChain,current_chain:currentChain,differences};
 }
 for(const p of prior){
  const matches=b.byGuid.get(p.guid)||[],r=matches[0],row={prior_occurrence:{...member(p),storey:p.storey,space:p.space},current_candidate:null,individual_confirmation_required:true};let status;
  if(currentRef.guid!==oldSt.guid)status='chosen_storey_guid_differs';
  else if(!sameTerminal)status='authored_storey_ancestry_changed';
  else if(!matches.length)status='guid_not_observed';
  else if(matches.length!==1||!b.unique(p.guid)||r.identity_unique!==true)status='ambiguous_guid';
  else if(r.type!==p.type)status='class_changed';
  else if(!eligible.includes(r.membership)||!b.uniqueMembership(r))status='membership_unresolved';
  else if(!eq(r.storey,currentRef))status='other_authored_storey';
  else if(!eq(a.scope(p),b.scope(r)))status='authored_membership_scope_changed';
  else{status='candidate_requires_individual_review';row.current_candidate={...member(r),storey:r.storey,space:r.space,containment_relationship:r.containment_relationship};row.containment_relationship_guid_changed=p.containment_relationship.guid!==r.containment_relationship.guid;}
  row.status=status;rows.push(row);counts[status]=(counts[status]||0)+1;
 }
 return {rows,counts,storey_ancestry_abstention};
}
async function authorizedRecord(f,cap,current){
 check(current()&&f instanceof File&&f.size>0&&f.size<=cap&&/\.json$/i.test(f.name)&&(!f.type||f.type==='application/json'),'Registro JSON vacío, formato no admitido o fuera del límite.');
 const raw=new Uint8Array(await f.arrayBuffer());check(current()&&raw.byteLength===f.size,'Registro o permiso anterior cambió.');return raw;
}
async function validateTransferResponse(raw,expected,old,dec,inv,currentRef,inputs){
 const p=parse(raw),r=p.value;
 check(keys(r,['schema','status','inputs','prior_source_record','current_source_record','prior_storey','current_storey','storey_ancestry_abstention','rows','counts','original_sources_reread','selection_created','geometry_compared','alignment_verified','professional_approval','limitations','report_sha256'])&&r.schema===TRANSFER_REPORT&&r.status==='individual_candidate_review_required'&&eq(r.inputs,inputs)&&eq(r.prior_source_record,old.value.source)&&eq(r.current_source_record,inv.value.source)&&eq(r.prior_storey,dec.view.storey)&&eq(r.current_storey,currentRef)&&eq(r.storey_ancestry_abstention,expected.storey_ancestry_abstention)&&eq(r.rows,expected.rows)&&eq(r.counts,expected.counts)&&['original_sources_reread','selection_created','geometry_compared','alignment_verified','professional_approval'].every(k=>r[k]===false)&&eq(r.limitations,TRANSFER_LIMITATIONS)&&await self(p,'report_sha256'),'Informe de candidatas no reproduce los registros, ámbito, filas o límites exactos.');
 return p;
}
const ANCESTRY_REASONS={
 child_guid_changed:'Cambió el GUID del hijo escrito',child_class_changed:'Cambió la clase del hijo escrito',
 aggregation_relationship_guid_changed:'Cambió el GUID de la relación de agregación',
 parent_guid_changed:'Cambió el GUID del padre escrito',parent_class_changed:'Cambió la clase del padre escrito',
 prior_hop_not_observed_at_current_index:'Salto anterior no observado en este índice actual',
 current_hop_not_observed_at_prior_index:'Salto actual no observado en este índice anterior'
};
function renderAncestryWitness(witness){
 const container=$('transfer-ancestry-differences');container.replaceChildren();show('transfer-ancestry',!!witness);
 if(!witness)return;
 const describe=hop=>hop?['Hijo '+hop.child.type+' · '+hop.child.guid,'Relación '+hop.aggregation_relationship.type+' · '+hop.aggregation_relationship.guid,'Padre '+hop.parent.type+' · '+hop.parent.guid].join(' / '):'No observado en este índice';
 for(const row of witness.differences){
  const block=document.createElement('div');block.className='occurrence';
  const heading=document.createElement('strong');heading.textContent='Salto '+(row.hop_index+1)+' desde el nivel';block.append(heading);
  const reason=document.createElement('p');reason.textContent=row.categories.map(k=>ANCESTRY_REASONS[k]).join(' · ');block.append(reason);
  for(const [label,hop] of [['Anterior',witness.prior_chain[row.hop_index]],['Actual',witness.current_chain[row.hop_index]]]){
   const text=document.createElement('p');text.textContent=label+': '+describe(hop);block.append(text);
  }
  container.append(block);
 }
}
function renderTransferRows(){
 const p=transferReport;if(!p)return;const rows=p.value.rows,size=50;
 transferPage=Math.min(transferPage,Math.max(0,Math.ceil(rows.length/size)-1));$('transfer-rows').replaceChildren();
 for(const row of rows.slice(transferPage*size,(transferPage+1)*size)){
  const wrap=document.createElement('div');wrap.className='occurrence';const prior=document.createElement('p'),old=row.prior_occurrence;
  prior.textContent='Anterior: #'+old.step_id+' · '+old.type+' · '+old.guid+' · '+old.membership;wrap.append(prior);
  const status=document.createElement('p');status.textContent=TRANSFER_REASONS[row.status];status.className=row.current_candidate?'':'warning';wrap.append(status);
  const m=row.current_candidate;
  if(m){
   const l=document.createElement('label'),c=document.createElement('input'),existing=selected.has(m.step_id);c.type='checkbox';c.dataset.currentStep=String(m.step_id);c.checked=transferChoices.has(m.step_id);c.disabled=existing;
   l.append(c,document.createTextNode((existing?'Ya declarada explícitamente: ':'Elegir candidata provisional: ')+'#'+m.step_id+' · '+m.type+' · '+m.guid+' · '+m.membership));wrap.append(l);
   if(m.space){const sp=document.createElement('small');sp.textContent='Espacio actual escrito #'+m.space.step_id+' · '+m.space.guid;wrap.append(sp);}
   if(row.containment_relationship_guid_changed){const note=document.createElement('small');note.className='warning';note.textContent='Cambió el GUID de la relación de contención. Es una candidata de ámbito, no equivalencia.';wrap.append(note);}
   c.addEventListener('change',()=>{
    if(!transferReport||transferReport!==p||busy){c.checked=false;return;}
    if(c.checked){if(selected.size+transferChoices.size>=3500){c.checked=false;$('transfer-status').textContent='Máximo 3500 ocurrencias explícitas en la selección actual.';}else transferChoices.add(m.step_id);}else transferChoices.delete(m.step_id);
    renderTransferCount();
   });
  }
  $('transfer-rows').append(wrap);
 }
 $('transfer-page').textContent=rows.length?((transferPage*size+1)+'–'+Math.min(rows.length,(transferPage+1)*size)+' de '+rows.length):'Sin filas';
 $('transfer-prev').disabled=transferPage===0;$('transfer-next').disabled=(transferPage+1)*size>=rows.length;renderTransferCount();
}
function renderTransferCount(){
 $('transfer-count').textContent=transferChoices.size+' candidatas elegidas provisionalmente · '+selected.size+' ocurrencias ya declaradas en la selección actual (sin cambios automáticos).';controls();
}
$('transfer-prev').addEventListener('click',()=>{transferPage--;renderTransferRows();});$('transfer-next').addEventListener('click',()=>{transferPage++;renderTransferRows();});
$('transfer-run').addEventListener('click',()=>{
 if(busy||!permission||!transferPermission||!priorInventoryFile||!priorDeclarationFile||!inventory||!currentStorey()?.eligible_explicit_storey||!$('transfer-confirm').checked)return;
 const inv=inventory,st=ref(currentStorey()),fi=priorInventoryFile,fd=priorDeclarationFile;clearPreview();clearTransferResult();
 run('Comparando únicamente registros anteriores y actuales…',async(current,signal)=>{
  const still=()=>current()&&transferPermission&&priorInventoryFile===fi&&priorDeclarationFile===fd&&inventory===inv&&eq(ref(currentStorey()||{}),st);
  check(still()&&fi.size>0&&fi.size<=CAPS.prior_inventory&&fd.size>0&&fd.size<=CAPS.prior_declaration,'Registros anteriores fuera de sus límites.');
  const a=await authorizedRecord(fi,CAPS.prior_inventory,still),d=await authorizedRecord(fd,CAPS.prior_declaration,still);
  const body=parse(a);check(sourceRecord(body.value.source),'Identidad de registro anterior no verificable.');
  const old=await validateInventory(a,body.value.source),dec=priorDeclaration(d),expected=expectedTransfer(old,dec,inv,st);check(still());
  const req={schema:TRANSFER_REQUEST,prior_inventory:await ident(a),prior_declaration:await ident(d),current_inventory:await ident(inv.raw),current_storey:st,confirm_candidate_review_only:true};
  const request=enc.encode(stable(req)),inputs={prior_inventory:req.prior_inventory,prior_declaration:req.prior_declaration,current_inventory:req.current_inventory,request:await ident(request)};
  check(still()&&request.byteLength<=4096);
  const res=await post('selection-transfer',{prior_inventory:rawPart('prior_inventory.json',a),prior_declaration:rawPart('prior_declaration.json',d),current_inventory:rawPart('current_inventory.json',inv.raw),request:rawPart('request.json',request)},still,signal);
  const checked=await validateTransferResponse(res.raw,expected,old,dec,inv,st,inputs);check(still());
  transferReport={...checked,inventory:inv,currentStorey:st};show('transfer-result',true);
  $('transfer-summary').textContent='Registro anterior '+old.value.source.name+' · SHA '+old.value.source.sha256+' / actual '+inv.value.source.name+' · SHA '+inv.value.source.sha256+' · '+checked.value.rows.length+' filas · '+(checked.value.counts.candidate_requires_individual_review||0)+' candidatas que requieren revisión y selección explícita.';
  renderAncestryWitness(checked.value.storey_ancestry_abstention);$('transfer-json').textContent=checked.text;$('transfer-status').textContent='Informe de registros exacto; no se ha cambiado ninguna selección ni generado declaración o plan.';renderTransferRows();
 });
});
$('transfer-apply').addEventListener('click',()=>{
 if(busy||!permission||!transferPermission||!transferReport||!transferChoices.size)return;
 try{
  const p=transferReport,inv=inventory,st=currentStorey();check(inv===p.inventory&&st&&eq(ref(st),p.currentStorey),'Inventario o nivel actual cambió.');
  const candidates=new Map(p.value.rows.filter(r=>r.status==='candidate_requires_individual_review').map(r=>[r.current_candidate.step_id,r.current_candidate]));
  const add=[...transferChoices];check(add.length>0&&selected.size+add.length<=3500&&add.every(n=>{const c=candidates.get(n),m=inv.rows.get(n);return c&&m&&!selected.has(n)&&eligible.includes(m.membership)&&m.identity_unique===true&&eq({...member(m),storey:m.storey,space:m.space,containment_relationship:m.containment_relationship},c)&&eq(m.storey,ref(st));}),'Una candidata ya no coincide con la ocurrencia vigente.');
  // All individual choices are explicitly declared at this single action.
  // No role, frame, cut, scale, template, consent, prior STEP, or plan is copied.
  invalidate();for(const n of add)selected.add(n);renderSelection();$('transfer-status').textContent='Añadidas '+add.length+' ocurrencias actuales elegidas individualmente. Declara tus demás decisiones actuales y prepara un nuevo plan exacto; no se generó nada.';
 }catch(e){invalidate();$('error').textContent=e.message;}
});
function selectedInsert(){return $('insert').value===''?null:catalog?.choices[Number($('insert').value)];}
function renderMapping(){
 const c=selectedInsert();$('mapping').replaceChildren();$('insert-summary').textContent=c?'Layout '+c.layout+' · INSERT #'+c.insert_handle+' · '+c.block_name+' · papel observado '+c.paper_mm.join(' × ')+' mm.':'Elige la viñeta observada.';
 if(!c)return;
 const fields=document.createElement('fieldset'),fl=document.createElement('legend');fl.textContent='Vincula explícitamente los ATTDEF observados';fields.append(fl);
 for(const f of c.field_tags){const l=document.createElement('label');l.textContent='Tag '+f.tag+' · handle '+f.handle;const sel=document.createElement('select');sel.dataset.tag=f.tag;addOpt(sel,'','No incluir este campo');ROLES.forEach(role=>addOpt(sel,role,role));sel.addEventListener('change',invalidate);l.append(sel);fields.append(l);}
 const labels=document.createElement('fieldset'),ll=document.createElement('legend');ll.textContent='TEXT estático neutro (incluir sólo si corresponde)';labels.append(ll);
 for(const t of c.text_labels){const l=document.createElement('label'),e=document.createElement('input');e.type='checkbox';e.dataset.handle=t.handle;e.addEventListener('change',invalidate);l.append(e,document.createTextNode(' #'+t.handle+' · '+t.text));labels.append(l);}
 $('mapping').append(fields,labels);
}
$('insert').addEventListener('change',()=>{invalidate();renderMapping();});
$('inventory-read').addEventListener('click',()=>{
 if(!filesOK()||busy)return;clearAll();run('Leyendo inventario exacto de IFC y plantilla…',async(current,signal)=>{
  check(/^[\p{L}\p{N}_ .()\-]{1,120}\.ifc$/iu.test(sourceFile.name)&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}\.dxf$/i.test(templateFile.name),'Nombre de original no admitido por el operador local.');
  check(sourceFile.size>0&&sourceFile.size<=CAPS.source&&templateFile.size>0&&templateFile.size<=CAPS.template,'Originales fuera de los límites.');
  const ir=await post('inventory',{source:sourcePart()},current,signal),inv=await validateInventory(ir.raw,ir.identities.source);check(current());
  const tr=await post('template-inventory',{template:templatePart()},current,signal),cat=validateCatalog(tr.raw,tr.identities.template);check(current());
  inventory=inv;catalog=cat;show('selection',true);show('stationery',true);
  $('inventory-summary').textContent=inv.value.source.name+' · '+inv.value.source.bytes+' bytes · SHA '+inv.value.source.sha256+' · '+inv.value.ifc_schema+' · '+inv.value.counts.nonopening_elements+' ocurrencias no apertura. Unidad original '+inv.value.unit_evidence.ifc_class+' '+String(inv.value.unit_evidence.prefix??'')+' '+String(inv.value.unit_evidence.name??'')+' · '+inv.value.unit_evidence.metres_per_unit+' m por unidad; controles SI en metros. No prueba alineación.';
  $('inventory-json').textContent=inv.text;$('template-json').textContent=cat.text;$('pins').textContent='IFC '+inv.value.source.sha256+' / DXF '+cat.pin.sha256;
  resetSelect($('storey'),'Elige un GUID/STEP exacto');for(const st of inv.storeys.values())if(st.eligible_explicit_storey)addOpt($('storey'),String(st.step_id),String(st.name??'sin nombre')+' · #'+st.step_id+' · '+st.guid);
  resetSelect($('insert'),'Elige explícitamente');cat.choices.forEach((c,i)=>addOpt($('insert'),String(i),c.layout+' · '+c.block_name+' · #'+c.insert_handle));
  renderSelection();renderMapping();if(!cat.choices.length)$('error').textContent='No hay INSERT de viñeta de bloque admisible. No se infiere otra plantilla; revisa el original o usa el CLI para una receta explícita compatible.';
 });
});
for(const el of document.querySelectorAll('#selection input,#selection select,#stationery input,#stationery select'))if(!['storey','filter','insert','preview-confirm','profile-permission','profile-file','transfer-permission','transfer-inventory','transfer-declaration','transfer-confirm'].includes(el.id))el.addEventListener(el.type==='checkbox'||el.tagName==='SELECT'?'change':'input',invalidate);
function value(id){return $(id).value.trim();}
function number(id){const s=value(id);check(/^-?(?:\d+(?:\.\d*)?|\.\d+)$/.test(s)&&s.length<=32&&Number.isFinite(Number(s))&&Math.abs(Number(s))<=1e6&&(!/[1-9]/.test(s)||Number(s)!==0),'Número explícito inválido: '+id);return Number(s);}
function code(id,re=TOKEN){const x=value(id);check(re.test(x)&&x!=='.'&&x!=='..','ID explícito sin espacios inválido: '+id);return x;}
function declaredText(id,len){const x=value(id);check(plain(x,len),'Texto explícito inválido o atribuye autoridad: '+id);return x;}
// Compatible block subset of the ordinary/mixed office-native-stationery-profile/v1.
// The ordinary template wrapper is {catalog,flat_selection:null,identity};
// catalogue digest omits only identity. Keep the exact raw catalogue lexemes.
const PROFILE_SCHEMA='office-native-stationery-profile/v1',PROFILE_MAX=128*1024,PROFILE_ROLES=['sheet_id','revision','scale','purpose'];
const profileApproval=/(?:firm[aa]|signatur|signed|aprob|approv|certific|timbre|sello|seal|revisad[oa]|reviewed|checked|verificad[oa]|verified|autorizad[oa]|authorized|vistobueno|visto[ _-]+bueno|(?:^|[^A-Za-z0-9])v[º°o.]?\s*b[º°o.]?(?![A-Za-z0-9]))/i;
function profileCanonical(x){
 if(typeof x==='number'){check(Number.isFinite(x));if(Number.isSafeInteger(x))return String(x);return Math.abs(x)<1e-4||Math.abs(x)>=1e16?x.toExponential().replace(/e([+-])(\d)$/,(m,sign,exp)=>'e'+sign+'0'+exp):String(x);}
 if(Array.isArray(x))return '['+x.map(profileCanonical).join(',')+']';
 if(x!==null&&typeof x==='object')return '{'+Object.keys(x).sort(compare).map(k=>JSON.stringify(k)+':'+profileCanonical(x[k])).join(',')+'}';
 return JSON.stringify(x);
}
function profileControls(){
 const ready=access&&permission&&!!inventory&&!!catalog&&!busy;
 $('profile-export').disabled=!ready;$('profile-permission').disabled=!(access&&permission&&inventory&&catalog);
 $('profile-file').disabled=!ready||!profilePermission;$('profile-inspect').disabled=!ready||!profilePermission||!profileFile;
 $('profile-apply').disabled=!ready||!profilePermission||!profileCandidate;
}
function clearProfilePreview(){profileCandidate=null;show('profile-preview',false);$('profile-json').textContent='';$('profile-status').textContent='';}
function clearProfileSelection(){clearProfilePreview();profilePermission=false;profileFile=null;$('profile-permission').checked=false;$('profile-file').value='';}
const profileCatalogSha=()=>sha(enc.encode('{"catalog":'+catalog.text+',"flat_selection":null}'));
async function verifyCurrentTemplate(current){
 check(current()&&catalog&&templateFile&&templateFile.size===catalog.pin.bytes,'La plantilla vigente cambió.');
 const original=await templateFile.arrayBuffer();check(current()&&original.byteLength===catalog.pin.bytes&&await sha(original)===catalog.pin.sha256&&current(),'La plantilla vigente cambió; vuelve a inventariar.');
}
function profileCoordinates(v){
 // Exact round trip through the numeric editor; do not silently reduce a
 // tiny imported nonzero coordinate to zero or truncate a decimal.
 check(typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1e6);
 let s=String(v);
 if(/[eE]/.test(s)){
  const [base,power]=s.toLowerCase().split('e'),digits=base.replace('.',''),decimal=(base.indexOf('.')===-1?base.length:base.indexOf('.'))+Number(power);
  s=decimal<=0?'0.'+'0'.repeat(-decimal)+digits:decimal>=digits.length?digits+'0'.repeat(decimal-digits.length):digits.slice(0,decimal)+'.'+digits.slice(decimal);
 }
 check(s.length<=32&&Number(s)===v,'Coordenada de perfil no representable exactamente en el editor.');return s;
}
function validateNeutralProfile(request,placement){
 check(keys(request,['schema','layout','insert_handle','static_text_handles','fields'])&&request.schema==='office-native-titleblock/v1'&&keys(placement,['schema','reserved_rect_mm','viewport_rect_mm'])&&placement.schema==='office-sheet-placement/v1','Perfil contiene otros datos, valores, permisos, modo o decisiones no admitidas.');
 const candidates=catalog.choices.filter(c=>c.layout===request.layout&&c.insert_handle===request.insert_handle);
 check(candidates.length===1,'INSERT/layout de perfil no observado exactamente.');
 const c=candidates[0],fields=request.fields,labels=request.static_text_handles;
 check(Array.isArray(fields)&&fields.length>=4&&fields.length<=48&&fields.every(f=>keys(f,['tag','role'])&&typeof f.tag==='string'&&/^[A-Za-z0-9_.-]{1,64}$/.test(f.tag)&&!profileApproval.test(f.tag)&&ROLES.includes(f.role))&&new Set(fields.map(f=>f.tag.toUpperCase())).size===fields.length&&new Set(fields.map(f=>f.role)).size===fields.length&&PROFILE_ROLES.every(r=>fields.some(f=>f.role===r)),'Mapeo de perfil inválido, repetido o sin propósito parcial editable.');
 check(Array.isArray(labels)&&labels.length<=1500&&labels.every(handle)&&new Set(labels.map(x=>x.toUpperCase())).size===labels.length,'TEXT estático del perfil ambiguo.');
 const tags=fields.map(f=>f.tag);check(eq(tags,c.field_tags.map(f=>f.tag).filter(t=>tags.includes(t)))&&eq(labels,c.text_labels.map(t=>t.handle).filter(h=>labels.includes(h))),'Tags/handles de perfil no corresponden exactamente al catálogo y orden actuales.');
 const wh=c.paper_mm;check(tuple(wh,2)&&wh.every(x=>x>0&&x<=2000));
 const rect=r=>tuple(r,4)&&r[0]>=0&&r[1]>=0&&r[0]<r[2]&&r[1]<r[3]&&r[2]<=wh[0]&&r[3]<=wh[1],a=placement.reserved_rect_mm,b=placement.viewport_rect_mm;
 check(rect(a)&&rect(b)&&Math.hypot(Math.max(0,a[0]-b[2],b[0]-a[2]),Math.max(0,a[1]-b[3],b[1]-a[3]))>=1,'Regiones de perfil no válidas o sin separación de 1 mm.');
 [...a,...b].forEach(profileCoordinates);return c;
}
function neutralStationery(){
 const c=selectedInsert();check(c,'Elige una viñeta de bloque observada.');
 const request={schema:'office-native-titleblock/v1',layout:c.layout,insert_handle:c.insert_handle,static_text_handles:Array.from($('mapping').querySelectorAll('input[data-handle]:checked')).map(x=>x.dataset.handle),fields:Array.from($('mapping').querySelectorAll('select[data-tag]')).filter(x=>x.value).map(x=>({tag:x.dataset.tag,role:x.value}))};
 const placement={schema:'office-sheet-placement/v1',reserved_rect_mm:Array.from({length:4},(_,i)=>number('reserved-'+i)),viewport_rect_mm:Array.from({length:4},(_,i)=>number('viewport-'+i))};
 validateNeutralProfile(request,placement);return {request,placement};
}
async function inspectProfile(raw,current){
 check(raw instanceof Uint8Array&&raw.byteLength>0&&raw.byteLength<=PROFILE_MAX,'Perfil fuera de 128 KiB.');
 await verifyCurrentTemplate(current);const p=parse(raw),v=p.value;
 check(keys(v,['schema','template_identity','mode','catalog_sha256','request','placement','profile_sha256'])&&v.schema===PROFILE_SCHEMA&&v.mode==='block'&&eq(v.template_identity,{bytes:catalog.pin.bytes,sha256:catalog.pin.sha256})&&v.catalog_sha256===await profileCatalogSha()&&current(),'Perfil no coincide con plantilla, modo o catálogo exactos actuales.');
 check(p.text===profileCanonical(v)&&await self(p,'profile_sha256')&&current(),'Perfil no conserva sus campos/huella canónica exactos.');
 validateNeutralProfile(v.request,v.placement);return {profile:v,raw};
}
$('profile-permission').addEventListener('change',()=>{
 if(!permission||!catalog)return;invalidate();profilePermission=$('profile-permission').checked;
 if(!profilePermission){profileFile=null;$('profile-file').value='';}
 controls();
});
$('profile-file').addEventListener('change',e=>{
 if(!profilePermission||!permission||!catalog)return;const replaced=!!profileFile;invalidate();
 profileFile=e.target.files.length===1?e.target.files[0]:null;if(replaced){profilePermission=false;$('profile-permission').checked=false;$('profile-status').textContent='Selección de perfil cambiada: declara nuevamente permiso antes de leer.';}controls();
});
$('profile-export').addEventListener('click',()=>{
 if(busy||!permission||!catalog)return;let neutral;try{neutral=neutralStationery();}catch(e){$('profile-status').textContent=e.message;return;}
 run('Vinculando perfil neutro a la plantilla exacta…',async(current)=>{
  await verifyCurrentTemplate(current);const profile={schema:PROFILE_SCHEMA,template_identity:{bytes:catalog.pin.bytes,sha256:catalog.pin.sha256},mode:'block',catalog_sha256:await profileCatalogSha(),...neutral};
  profile.profile_sha256=await sha(enc.encode(profileCanonical(profile)));const raw=enc.encode(profileCanonical(profile));await inspectProfile(raw,current);check(current());
  const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='perfil-papeleria-neutra.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  $('profile-status').textContent='Perfil neutro sin confirmar descargado · SHA '+profile.profile_sha256+'. No contiene valores ni decisiones de proyecto.';
 });
});
$('profile-inspect').addEventListener('click',()=>{
 if(busy||!permission||!profilePermission||!profileFile||!catalog)return;
 const f=profileFile;invalidate();run('Revisando perfil local autorizado…',async(current)=>{
  check(profilePermission&&profileFile===f&&f.size>0&&f.size<=PROFILE_MAX&&/\.json$/i.test(f.name)&&(!f.type||f.type==='application/json'),'Selecciona un único perfil JSON de hasta 128 KiB.');
  const raw=new Uint8Array(await f.arrayBuffer());check(raw.byteLength===f.size&&current()&&profilePermission&&profileFile===f,'Selección de perfil cambió.');
  const inspected=await inspectProfile(raw,current);check(current()&&profilePermission&&profileFile===f);
  profileCandidate={...inspected,file:f};$('profile-json').textContent=profileCanonical(inspected.profile);show('profile-preview',true);$('profile-status').textContent='Perfil exacto verificado para esta plantilla. Aún no aplicado.';
 });
});
$('profile-apply').addEventListener('click',()=>{
 if(busy||!permission||!profilePermission||!profileCandidate||profileCandidate.file!==profileFile)return;
 const snap=profileCandidate;clearPreview();clearTransferResult();run('Comprobando plantilla y perfil antes de aplicar…',async(current)=>{
  const inspected=await inspectProfile(snap.raw,current);check(current()&&profilePermission&&profileFile===snap.file);
  const {request,placement}=inspected.profile,c=validateNeutralProfile(request,placement),index=catalog.choices.indexOf(c),values=new Map(request.fields.map(x=>[x.tag,x.role])),labels=new Set(request.static_text_handles);
  const coords=[...placement.reserved_rect_mm,...placement.viewport_rect_mm].map(profileCoordinates);check(index>=0&&current());
  clearProfilePreview();$('insert').value=String(index);renderMapping();
  for(const s of $('mapping').querySelectorAll('select[data-tag]'))s.value=values.get(s.dataset.tag)||'';
  for(const e of $('mapping').querySelectorAll('input[data-handle]'))e.checked=labels.has(e.dataset.handle);
  for(let i=0;i<4;i++){$('reserved-'+i).value=coords[i];$('viewport-'+i).value=coords[i+4];}
  for(const id of ['neutral','mm','reserved','partial','preview-confirm','confirm'])$(id).checked=false;
  try{const readback=neutralStationery();check(eq(readback,{request,placement}),'El formulario no conserva exactamente el perfil.');}
  catch(e){$('insert').value='';renderMapping();for(let i=0;i<4;i++){$('reserved-'+i).value='';$('viewport-'+i).value='';}throw e;}
  $('profile-status').textContent='Aplicadas sólo las vinculaciones y regiones neutras: '+request.fields.length+' campos, '+request.static_text_handles.length+' textos estáticos y 8 coordenadas. Declara nuevamente propósito parcial, papel/escala y permisos de papelería y revisa una nueva muestra y plan.';
 });
});
function decisions(){
 check(inventory&&catalog&&filesOK(),'Primero inventaría los originales vigentes.');
 const st=currentStorey(),rows=eligibleRows(),picked=[...selected].sort((a,b)=>a-b).map(n=>inventory.rows.get(n));
 check(st?.eligible_explicit_storey&&picked.length>=1&&picked.length<=3500&&picked.every(r=>rows.includes(r)),'Elige al menos una ocurrencia exacta de este nivel.');
 const mode=value('mode'),z=number('plane'),lo=number('bottom'),hi=number('top'),palette=value('palette');
 check(PALETTES.includes(palette)&&lo<hi&&hi-lo<=20&&(mode==='section'&&lo<z&&z<hi||mode==='projection'&&z===hi),'Declara paleta, corte/banda o proyección compatibles sin ajuste automático.');
 check($('frame-confirm').checked&&$('partial').checked,'Declara marco SI sin transformación y propósito parcial literal.');
 const declaration={schema:'large-selected-ifc-view-declaration/v1',source:inventory.value.source,inventory_sha256:inventory.value.inventory_sha256,frame_declaration:{reference:declaredText('frame',250),confirm_project_si_coordinates_no_transform:true},view:{view_id:code('view-id'),declared_role:code('role'),palette_role:palette,storey:ref(st),mode,plane_z:z,band_bottom:lo,band_top:hi,selected_occurrences:picked.map(member)}};
 const paper=value('paper'),scale=Number(value('scale')),paperMm=PAPERS[paper],c=selectedInsert();check(paperMm&&[20,25,50,75,100,150,200,250,500].includes(scale)&&c&&eq(c.paper_mm,paperMm),'Elige papel/escala y viñeta exacta compatibles con el layout observado.');
 const date=value('date');check(/^\d{4}-\d{2}-\d{2}$/.test(date)&&Number.isFinite(Date.parse(date+'T00:00:00Z'))&&new Date(date+'T00:00:00Z').toISOString().slice(0,10)===date,'Fecha literal válida requerida.');
 const sheet={level:declaredText('level',40),discipline:palette,sheet_id:code('sheet-id',CODE),title:declaredText('title',95),revision:code('revision',CODE),date,prepared_by:declaredText('prepared-by',60)};
 const profile={schema:'office-sheet-profile/v1',project_code:code('project-code',CODE),project_title:declaredText('project-title',90),office:declaredText('office',60),purpose:PARTIAL,sheets:[sheet]},meta={...sheet,project_code:profile.project_code,project_title:profile.project_title,office:profile.office,purpose:PARTIAL},vals={...meta,scale:'1:'+scale};
 check($('neutral').checked&&$('mm').checked&&$('reserved').checked,'Confirma explícitamente papelería neutra, milímetros y regiones.');
 const fields=Array.from($('mapping').querySelectorAll('select[data-tag]')).filter(x=>x.value).map(x=>({tag:x.dataset.tag,role:x.value,value:vals[x.value]}));
 check(fields.every(f=>ROLES.includes(f.role)&&plain(f.tag,64)&&plain(f.value,95))&&new Set(fields.map(x=>x.role)).size===fields.length&&['sheet_id','revision','scale','purpose'].every(role=>fields.some(f=>f.role===role)),'Vincula una sola vez los campos obligatorios: sheet_id, revision, scale y purpose. No se admiten campos de firma/aprobación.');
 const staticText=Array.from($('mapping').querySelectorAll('input[data-handle]:checked')).map(x=>x.dataset.handle);
 const request={schema:'office-native-titleblock/v1',source_sha256:catalog.pin.sha256,layout:c.layout,insert_handle:c.insert_handle,static_text_handles:staticText,fields,confirm_blank_stationery:true,confirm_paper_mm:true};
 const reserved=Array.from({length:4},(_,i)=>number('reserved-'+i)),viewport=Array.from({length:4},(_,i)=>number('viewport-'+i));
 const rect=r=>r[0]>=0&&r[1]>=0&&r[0]<r[2]&&r[1]<r[3]&&r[2]<=paperMm[0]&&r[3]<=paperMm[1];
 check(rect(reserved)&&rect(viewport)&&Math.hypot(Math.max(0,reserved[0]-viewport[2],viewport[0]-reserved[2]),Math.max(0,reserved[1]-viewport[3],viewport[1]-reserved[3]))>=1,'Regiones de papel inválidas o sin separación de 1 mm.');
 return {declaration,profile,meta,paper,scale,recipeId:code('recipe-id'),request,placement:{schema:'office-sheet-placement/v1',reserved_rect_mm:reserved,viewport_rect_mm:viewport,confirm_reserved_area:true}};
}
async function validatePreview(raw,d,pin){
 const p=parse(raw),r=p.value,t=r.template,q=d.request;
 check(keys(r,['status','source_sha256','template','selected_geometry','selected_labels','selected_fields','limitations','confirmation_sha256'])&&r.status==='office_titleblock_review_required'&&r.source_sha256===pin.sha256&&await self(p,'confirmation_sha256')&&eq(r.limitations,TEMPLATE_LIMITATIONS));
 check(keys(t,['schema','source_sha256','layout','insert_handle','source_block','paper_mm','block_base','insertion_mm','entities','omitted_unselected_text','omitted_unbound_fields'])&&t.schema===q.schema&&t.source_sha256===pin.sha256&&t.layout===q.layout&&t.insert_handle===q.insert_handle&&eq(t.paper_mm,PAPERS[d.paper])&&tuple(t.block_base,2)&&tuple(t.insertion_mm,2)&&Array.isArray(t.entities)&&t.entities.length>0&&t.entities.length<=1500&&int(t.omitted_unselected_text)&&int(t.omitted_unbound_fields));
 const fs=t.entities.filter(e=>e.kind==='ATTDEF'),ls=t.entities.filter(e=>e.kind==='TEXT'),gs=t.entities.filter(e=>!['ATTDEF','TEXT'].includes(e.kind));
 const byRole=new Map(q.fields.map(f=>[f.role,f])),labels=new Set(q.static_text_handles);
 check(fs.length===q.fields.length&&new Set(fs.map(x=>x.role)).size===fs.length&&fs.every(e=>{const f=byRole.get(e.role);return f&&e.tag.toUpperCase()===f.tag.toUpperCase()&&e.value===f.value&&handle(e.source_handle)&&e.rotation===0&&e.width===1&&e.oblique===0;})&&ls.length===labels.size&&ls.every(e=>labels.has(e.source_handle))&&new Set(ls.map(e=>e.source_handle)).size===ls.length&&gs.length>=1&&gs.every(e=>['LINE','LWPOLYLINE','CIRCLE','ARC'].includes(e.kind))&&r.selected_fields===fs.length&&r.selected_labels===ls.length&&r.selected_geometry===gs.length&&fs.some(e=>e.role==='purpose'&&e.value===PARTIAL),'Muestra no reproduce los campos/handles declarados.');
 return {...p,raw};
}
$('template-preview').addEventListener('click',()=>{
 if(busy)return;let d;try{d=decisions();}catch(e){invalidate();$('error').textContent=e.message;return;}
 invalidate();run('Revisando campos y muestra exacta de viñeta…',async(current,signal)=>{
  const q=enc.encode(stable(d.request)),a=await post('template-preview',{template:templatePart(),request:rawPart('request.json',q)},current,signal);
  check(eq(a.identities.template,catalog.pin),'Plantilla actual cambió.');
  const p=await validatePreview(a.raw,d,a.identities.template);check(current());
  preview={...p,d};show('preview-section',true);$('preview-summary').textContent='Viñeta observada · '+p.value.selected_geometry+' geometrías · '+p.value.selected_labels+' textos · '+p.value.selected_fields+' campos editables (incluye propósito parcial). SHA de revisión '+p.value.confirmation_sha256+'. La región se comprobará en el plan; no se ha generado borrador.';
  $('preview-json').textContent=stable(d.request)+'\n'+stable(d.placement)+'\n'+p.text;controls();
 });
});
$('preview-confirm').addEventListener('change',()=>{if(busy){invalidate();return;}clearPlan();controls();});
const proofKeys=['schema','status','source','inventory_raw','inventory_sha256','declaration_raw','frame_declaration','view','source_step_entities','unit_evidence','worker_result_sha256','counts','selected','selected_space_ancestry','unselected','source_inventory_reproduced','geometry_requested_only_selected','drawing_written','professional_approval','design_inferred','alignment_verified','limitations','proof_sha256'];
const planKeys=['schema','status','recipe_id','recipe_raw','source','inventory_raw','declaration_raw','native_template','paper','scale','native_titleblock','geometry_proof','geometry_proof_raw','sheets','blockers','professional_approval','design_inferred','alignment_verified','drawing_written','limitations','confirmation_sha256'];
const VIEW_LIMITATIONS=["Local experimental selected-occurrence geometry preparation only; neither ordinary native source-view plan nor a large full-storey draft.","Exact unchanged IFC text and lexical STEP population, explicit unit and authored containment: unique direct storey or unique explicit IfcSpace aggregate ancestry. No inferred room or system membership.","One declared view, no context or source duplication. Native iterator receives only selected represented occurrences. Internal kernel dependencies may still be evaluated; no complete level or excluded geometry coverage.","Source coordinates in SI metres; section or clipped projection only, not whole-object geometry, visibility, installation design, quantities, alignment or professional authority.","No native DXF/PDF/office stationery, archive, reissue, signing, approval or submission. Any native generation needs a separate verified workflow and explicit confirmation."],PLAN_LIMITATIONS=["Separate local experimental native first draft of one exact explicitly selected authored IFC view. Not whole-level, system, room coverage, or ordinary native reissue input.","Original source, inventory, exact selection/frame declaration and plan are independently replayed for each execution and verification. Native kernel iterator is requested only for selected represented occurrences; internal dependencies may still be evaluated.","Selected omissions and all nonselected identities are evidence, not geometry comparison or technical judgment. No automatic context, source transforms, installation design, quantities, safety, supervision or professional approval.","Actual editable DXF source SHA/GUID/STEP/class and endpoint multiset, reviewed office template, paper and viewport, and actual PDF endpoint/stationery proof. Not CAD plot/pixel equivalence or writer byte reproduction.","Partial scope visibly stated in the explicit purpose field. No source rewriting, authority, alignment, issue, submission, signature or historical reissue compatibility."],TEMPLATE_LIMITATIONS=["Un INSERT plano o entidades de papel seleccionadas explícitamente en layout milimétrico 1:1, sin márgenes/desplazamiento ni rotación; no se importa el dibujo fuente ni sus configuraciones de impresión.","Subset nativo: líneas, polilíneas rectas sin ancho, círculos, arcos, TEXT y ATTDEF seleccionados. Solo estilo Standard/txt, o sustitución de fuente explícitamente confirmada para entidades planas; sin MTEXT, HATCH, logos raster, XREF, bloques anidados o dinámicos.","Los valores de atributos/campos fuente nunca se trasladan; se construyen atributos editables exclusivamente de las vinculaciones declaradas. XDATA de entidades planas solo se descarta con confirmación explícita, sin transportar datos ocultos.","Fidelidad de coordenadas del subset y relectura verificadas; no se verifica ajuste de texto en celdas, apariencia, fuentes/CTB, impresión CAD, DWG, normativa o firma profesional.","El usuario debe confirmar que la geometría es papelería neutra autorizada y revisar visualmente la salida en su CAD. No contiene firmas ni aprobación generada."];
const falseFlags=['professional_approval','design_inferred','alignment_verified','drawing_written'];
const OMIT=['no_representation','unsupported_geometry','outside_declared_cut_or_band','coplanar_or_no_section','no_extracted_segments','kernel_no_output'];
async function validateProof(raw,s,inv){
 const p=parse(raw),r=p.value,d=s.declaration,view=d.view;
 check(keys(r,proofKeys)&&r.schema==='large-selected-ifc-geometry-preparation/v1'&&eq(r.source,s.recipe.source)&&eq(r.inventory_raw,s.recipe.inventory_raw)&&r.inventory_sha256===inv.value.inventory_sha256&&eq(r.declaration_raw,s.recipe.declaration_raw)&&eq(r.frame_declaration,d.frame_declaration)&&eq(r.view,view)&&r.source_step_entities===inv.value.source_step_entities&&eq(r.unit_evidence,inv.value.unit_evidence)&&hex(r.worker_result_sha256)&&r.source_inventory_reproduced===true&&r.geometry_requested_only_selected===true&&falseFlags.every(k=>r[k]===false)&&eq(r.limitations,inv.value.limitations)&&await self(p,'proof_sha256'));
 const selectedSteps=new Set(view.selected_occurrences.map(m=>m.step_id)),actual=r.selected,excluded=r.unselected;check(Array.isArray(actual)&&Array.isArray(excluded)&&actual.length===selectedSteps.size&&actual.length+excluded.length===inv.rows.size);
 let emitted=0,segments=0,triangles=0,represented=0;const selectedSpaces=new Set(),seen=new Set();
 for(const row of actual){const m=inv.rows.get(row.step_id);check(m&&selectedSteps.has(row.step_id)&&!seen.has(row.step_id)&&MEM_KEYS.filter(k=>k!=='reason').every(k=>eq(row[k],m[k]))&&int(row.mesh_triangles,500000));seen.add(row.step_id);triangles+=row.mesh_triangles;if(m.representation_declared)represented++;if(m.space)selectedSpaces.add(m.space.step_id);
  if(row.result==='emitted'){check(keys(row,[...MEM_KEYS,'result','segment_count','mesh_triangles','coplanar_faces_skipped','endpoint_multiset_sha256'])&&row.reason===m.reason&&m.representation_declared&&int(row.segment_count,50000)&&row.segment_count>0&&row.mesh_triangles>0&&int(row.coplanar_faces_skipped,row.mesh_triangles)&&hex(row.endpoint_multiset_sha256)&&(view.mode!=='projection'||row.coplanar_faces_skipped===0));emitted++;segments+=row.segment_count;}
  else{check(keys(row,[...MEM_KEYS,'result','reason','segment_count','mesh_triangles'].filter((x,i,a)=>a.indexOf(x)===i))&&row.result==='omitted'&&row.segment_count===0&&OMIT.includes(row.reason)&&(row.reason==='no_representation')===!m.representation_declared&&(!['no_representation','kernel_no_output'].includes(row.reason)||row.mesh_triangles===0)&&(view.mode!=='projection'||row.reason!=='coplanar_or_no_section'));}
 }
 // Omission replaces the member's neutral reason (null) by the exact
 // geometry diagnostic. All other source fields must still match.
 for(const row of excluded){const m=inv.rows.get(row.step_id);check(m&&!seen.has(row.step_id)&&!selectedSteps.has(row.step_id)&&keys(row,['step_id','guid','type','membership','reason'])&&eq(member(row),member(m)));seen.add(row.step_id);const expected=eligible.includes(m.membership)?eq(m.storey,view.storey)?'not_explicitly_selected':'other_authored_storey':m.reason;check(row.reason===expected);}
 check(seen.size===inv.rows.size&&segments<=50000&&triangles<=500000&&eq(r.counts,{selected:actual.length,emitted,selected_omitted:actual.length-emitted,unselected:excluded.length,triangles,segments,selected_iterator_count:represented,opening_elements_excluded:inv.value.counts.opening_elements_excluded})&&r.status===(emitted?'ready_for_selected_native_preparation':'blocked'));
 check(Array.isArray(r.selected_space_ancestry)&&eq(r.selected_space_ancestry,[...inv.spaces.values()].filter(x=>selectedSpaces.has(x.row.step_id)).map(x=>x.row)));
 return p;
}
async function validatePlan(raw,s,inv){
 const p=parse(raw),r=p.value,b=s.recipe,d=s.declaration;
 check(keys(r,planKeys)&&r.schema==='large-selected-ifc-native-plan/v1'&&r.recipe_id===b.recipe_id&&eq(r.recipe_raw,s.recipeIdent)&&eq(r.source,b.source)&&eq(r.inventory_raw,b.inventory_raw)&&eq(r.declaration_raw,b.declaration_raw)&&eq(r.native_template,b.native_template)&&r.paper===b.paper&&r.scale===b.scale&&eq(r.native_titleblock,b.native_titleblock)&&falseFlags.every(k=>r[k]===false)&&eq(r.limitations,PLAN_LIMITATIONS)&&await self(p,'confirmation_sha256'));
 const g=await validateProof(p.fields.get('geometry_proof'),s,inv),proof=g.value;
 check(eq(r.geometry_proof_raw,await ident(enc.encode(g.text)))&&Array.isArray(r.sheets)&&Array.isArray(r.blockers));
 const ready=proof.counts.emitted>0;
 check(r.status===(ready?'ready_for_exact_selected_native_confirmation':'blocked')&&eq(r.blockers,ready?[]:[{view_id:d.view.view_id,reason:'no_selected_geometry_emitted'}])&&r.sheets.length===(ready?1:0));
 if(ready){
  const sh=r.sheets[0],meta=s.meta,layout=sh.native_component,v=d.view,c=b.native_titleblock,ex=sh.extent_m;
  const vals=Object.fromEntries(c.request.fields.map(x=>[x.role,x.value]));
  check(keys(sh,['view_id','palette_role','sheet_metadata','storey','primary_view','extent_m','segments','element_occurrences','native_component','native_model_sha256','source_tagged_endpoint_sha256','paths'])&&sh.view_id===v.view_id&&sh.palette_role===v.palette_role&&eq(sh.sheet_metadata,meta)&&eq(sh.storey,v.storey)&&eq(sh.primary_view,v)&&tuple(ex,4)&&ex[0]<=ex[2]&&ex[1]<=ex[3]&&sh.segments===proof.counts.segments&&sh.element_occurrences===proof.counts.emitted&&hex(sh.native_model_sha256)&&hex(sh.source_tagged_endpoint_sha256)&&eq(sh.paths,[`views/${v.view_id}/${meta.sheet_id}.dxf`,`views/${v.view_id}/${meta.sheet_id}.pdf`]));
  check(keys(layout,['schema','source_sha256','template_geometry_sha256','reserved_rect_mm','viewport_rect_mm','scale','values','template_request_sha256','template_confirmation_sha256','view_center_m'])&&layout.schema===c.placement.schema&&layout.source_sha256===b.native_template.sha256&&hex(layout.template_geometry_sha256)&&eq(layout.reserved_rect_mm,c.placement.reserved_rect_mm)&&eq(layout.viewport_rect_mm,c.placement.viewport_rect_mm)&&layout.scale===b.scale&&eq(layout.values,vals)&&layout.template_confirmation_sha256===c.confirmation_sha256&&layout.template_request_sha256===await sha(enc.encode(stable(c.request)))&&eq(layout.view_center_m,[(ex[0]+ex[2])/2,(ex[1]+ex[3])/2]));
  check((ex[2]-ex[0])*1000/b.scale<=layout.viewport_rect_mm[2]-layout.viewport_rect_mm[0]-1&&(ex[3]-ex[1])*1000/b.scale<=layout.viewport_rect_mm[3]-layout.viewport_rect_mm[1]-1,'Extensión seleccionada no cabe en el viewport declarado.');
 }
 return {...p,raw,rawIdent:await ident(raw),s};
}
function planParts(s){return {source:sourcePart(),inventory:rawPart('inventory.json',s.inventoryRaw),declaration:rawPart('declaration.json',s.declarationRaw),template:templatePart(),recipe:rawPart('recipe.json',s.recipeRaw)};}
// This is a display-only geometric diagnostic, not a gate or recommendation.
function clearViewportDiagnostic(){
 show('viewport-diagnostic',false);
 for(const id of ['vp-extent','vp-viewport','vp-paper','vp-axes','vp-area','vp-attention'])$(id).textContent='';
 $('vp-attention').className='';$('vp-alternatives').replaceChildren();
}
const vpFormat=new Intl.NumberFormat('es-CL',{maximumFractionDigits:6});
function renderViewportDiagnostic(report){
 clearViewportDiagnostic();
 if(report.status!=='ready_for_exact_selected_native_confirmation'||report.sheets.length!==1)return;
 const sheet=report.sheets[0],e=sheet.extent_m,r=sheet.native_component.viewport_rect_mm,scale=report.scale;
 const w=e[2]-e[0],h=e[3]-e[1],vw=r[2]-r[0],vh=r[3]-r[1];
 if(![w,h,vw,vh,scale].every(Number.isFinite)||w<0||h<0||vw<=0||vh<=0||scale<=0)return;
 const paperWidth=w*1000/scale,paperHeight=h*1000/scale,xp=paperWidth/vw*100,yp=paperHeight/vh*100;
 const pair=(x,y)=>vpFormat.format(x)+' × '+vpFormat.format(y);
 $('vp-extent').textContent=pair(w,h);$('vp-viewport').textContent=pair(vw,vh);
 $('vp-paper').textContent=pair(paperWidth,paperHeight)+' · 1:'+scale;
 $('vp-axes').textContent=vpFormat.format(xp)+'% / '+vpFormat.format(yp)+'%';
 $('vp-area').textContent=vpFormat.format(xp*yp/100)+'% (sólo caja envolvente)';
 const small=xp<25&&yp<25;
 $('vp-attention').className=small?'warning':'';
 $('vp-attention').textContent=small?'Atención: la caja ocupa menos del 25% en ambos ejes del viewport. Es un umbral heurístico de atención, no un fallo, evaluación de lectura ni recomendación de escala.':'Umbral heurístico informativo: menos del 25% en ambos ejes marcaría una caja pequeña; superarlo no implica legibilidad.';
 if(w===0||h===0)$('vp-attention').textContent+=' Una dimensión de la caja es cero: no equivale a ausencia de trazos ni a cobertura.';
 const alternatives=[20,25,50,75,100,150,200,250,500].filter(n=>n!==scale&&w*1000/n<=vw-1&&h*1000/n<=vh-1);
 for(const n of alternatives){const li=document.createElement('li');li.textContent='1:'+n+' · '+pair(w*1000/n,h*1000/n)+' mm';$('vp-alternatives').append(li);}
 if(!alternatives.length){const li=document.createElement('li');li.textContent='Ninguna otra escala admitida cabe con el margen del plan.';$('vp-alternatives').append(li);}
 show('viewport-diagnostic',true);
}
function showPlan(p){
 plan=p;show('plan-section',true);$('plan-json').textContent=p.text;renderViewportDiagnostic(p.value);const r=p.value,g=r.geometry_proof,ready=r.status==='ready_for_exact_selected_native_confirmation';
 $('plan-summary').textContent=(ready?'Plan exacto listo para revisión explícita.':'Plan bloqueado, no se habilita generación.')+' · '+g.counts.selected+' seleccionadas, '+g.counts.emitted+' emitidas, '+g.counts.selected_omitted+' omitidas, '+g.counts.unselected+' no seleccionadas, '+g.counts.opening_elements_excluded+' aperturas excluidas · '+g.counts.segments+' segmentos.';
 $('plan-confirm-sha').textContent='SHA-256 de confirmación exacta: '+r.confirmation_sha256;
 const ledger=$('plan-ledger');ledger.replaceChildren();
 function group(label,rows){const detail=document.createElement('details'),sum=document.createElement('summary'),pre=document.createElement('pre');sum.textContent=label+' · '+rows.length;pre.textContent=rows.map(m=>'#'+m.step_id+' · '+m.guid+' · '+m.type+' · '+m.membership+(m.result?' · '+m.result:'')+(m.reason?' · '+m.reason:'')+(m.segment_count?' · '+m.segment_count+' segmentos':'')).join('\n');detail.append(sum,pre);ledger.append(detail);}
 group('Seleccionadas con emisión',g.selected.filter(x=>x.result==='emitted'));group('Omisiones seleccionadas (revisión pendiente)',g.selected.filter(x=>x.result==='omitted'));group('No seleccionadas (sin geometría evaluada)',g.unselected);
 if(ready){const sh=r.sheets[0],p=document.createElement('p');p.textContent='Lámina '+sh.sheet_metadata.sheet_id+' rev '+sh.sheet_metadata.revision+' · '+PARTIAL+' · '+r.paper+' · 1:'+r.scale+' · extensión '+sh.extent_m.join(', ')+' m.';ledger.prepend(p);}
 show('confirm-label',ready);$('confirm').checked=false;controls();
}
$('prepare').addEventListener('click',()=>{
 if(!preview||!$('preview-confirm').checked||busy)return;const snap=preview;clearPlan();run('Preparando plan exacto de vista parcial (sin dibujo)…',async(current,signal)=>{
  const d=snap.d,inventoryRaw=inventory.raw,declarationRaw=enc.encode(stable(d.declaration)),recipe={schema:'large-selected-ifc-native-recipe/v1',recipe_id:d.recipeId,source:inventory.value.source,inventory_raw:await ident(inventoryRaw),declaration_raw:await ident(declarationRaw),native_template:catalog.pin,paper:d.paper,scale:d.scale,view_id:d.declaration.view.view_id,native_titleblock:{schema:'ifc-office-template/v1',request:d.request,confirmation_sha256:snap.value.confirmation_sha256,placement:d.placement},sheet_profile:d.profile};
  const recipeRaw=enc.encode(stable(recipe)),s={recipe,recipeRaw,recipeIdent:await ident(recipeRaw),inventoryRaw,declarationRaw,declaration:d.declaration,meta:d.meta};
  const res=await post('plan',planParts(s),current,signal);check(eq(res.identities.source,recipe.source)&&eq(res.identities.template,recipe.native_template),'Original vigente no coincide con composición.');
  const p=await validatePlan(res.raw,s,inventory);check(current());showPlan(p);
 });
});
$('confirm').addEventListener('change',()=>{if(busy){invalidate();return;}result=null;show('result-section',false);controls();});
const CRC=Uint32Array.from({length:256},(_,i)=>{let n=i;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n;});
function crc(b){let n=0xffffffff;for(const x of b)n=CRC[(n^x)&255]^(n>>>8);return(n^0xffffffff)>>>0;}
const ascii=b=>Array.from(b,c=>String.fromCharCode(c)).join('');
async function inflate(b,size,method,current){
 if(method===0){check(b.length===size);return b;}check(method===8&&typeof DecompressionStream==='function');
 const reader=new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(),out=new Uint8Array(size);let pos=0;
 try{for(;;){check(current());const {done,value}=await reader.read();if(done)break;check(pos+value.byteLength<=size);out.set(value,pos);pos+=value.byteLength;}check(pos===size);return out;}
 finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
// Narrow generated native member checks, not a general CAD/PDF parser,
// rendering, endpoint or source authentication. Native source replay and
// actual artifact semantics remain with the isolated local backend.
function selectedDxf(bytes,plan){
 // Bound the number of split entries before allocating decoded strings or
 // an array: a small compressed member can expand to millions of LF bytes.
 // CRLF counts once; a final LF has no retained empty line.
 const maxLines=2600000;let count=0;
 for(let i=0;i<bytes.length;i++)if(bytes[i]===10)check(++count<=maxLines,'Miembro DXF excede límite de líneas.');
 check(count+(bytes.length>0&&bytes[bytes.length-1]!==10?1:0)<=maxLines,'Miembro DXF excede límite de líneas.');
 const text=decode(bytes),lines=text.split(/\r?\n/);if(lines.at(-1)==='')lines.pop();
 check(lines.length%2===0&&lines.length<=maxLines&&!text.includes('\0'));
 const rows=new Map(plan.geometry_proof.selected.filter(r=>r.result==='emitted').map(r=>[r.step_id,{row:r,n:0}]));
 const sh=plan.sheets[0],purpose=plan.native_titleblock.request.fields.find(f=>f.role==='purpose');
 check(purpose&&purpose.value===PARTIAL);
 let section=null,cur=null,inside=false,sections=0,modelCount=0,partialCount=0,unitCount=0,unitValue=null,owner=null;const handles=new Set();
 function flush(){
  if(!cur)return;const [kind,...e]=cur;cur=null;
  if(inside&&section==='ENTITIES'){
   check(kind[1]==='LINE','Miembro DXF parcial contiene entidades de espacio modelo no declaradas.');
   const expected=[5,330,100,8,100,10,20,30,11,21,31,1001,1000,1000,1071];
   check(eq(e.map(x=>x[0]),expected)&&handle(e[0][1])&&!handles.has(e[0][1])&&handle(e[1][1])&&e[2][1]==='AcDbEntity'&&e[4][1]==='AcDbLine');
   handles.add(e[0][1]);if(owner===null)owner=e[1][1];check(owner===e[1][1]);
   const nums=e.slice(5,11).map(x=>{check(/^-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(x[1]));return Number(x[1]);});
   check(nums.every(Number.isFinite)&&nums[2]===0&&nums[5]===0&&(nums[0]!==nums[3]||nums[1]!==nums[4]));
   const stepId=Number(e[14][1]),x=rows.get(stepId);check(step(stepId)&&String(stepId)===e[14][1]&&x&&e[11][1]==='ARQUITECT'&&e[12][1]===plan.source.sha256&&e[13][1]===x.row.guid&&e[3][1]===sh.palette_role+'_'+x.row.type.toUpperCase(),'Trazos DXF no coinciden con identidades seleccionadas.');
   x.n++;modelCount++;check(x.n<=x.row.segment_count&&modelCount<=sh.segments);
  }
  if(kind[1]==='ATTRIB'&&e.some(x=>x[0]===2&&x[1].toUpperCase()===purpose.tag.toUpperCase())){
   if(e.some(x=>x[0]===1&&x[1]===PARTIAL)){check(e.filter(x=>x[0]===1).length===1&&e.filter(x=>x[0]===2).length===1);partialCount++;}
  }
 }
 for(let i=0;i<lines.length;i+=2){const code=lines[i],val=lines[i+1];check(/^ *\d{1,4}$/.test(code));const n=Number(code);
  if(unitValue==='next'){check(n===70&&val==='6');unitCount++;unitValue=null;}
  if(n===9&&val==='$INSUNITS'){check(section==='HEADER'||section===null);unitValue='next';}
  if(n===0){
   flush();if(val==='SECTION'){check(i+3<lines.length&&Number(lines[i+2])===2);section=lines[i+3];inside=true;if(section==='ENTITIES')sections++;}
   else if(val==='ENDSEC'){inside=false;section=null;}
   else if((inside&&section==='ENTITIES')||val==='ATTRIB')cur=[[n,val]];
  }else if(cur){check(cur.length<256);cur.push([n,val]);}
 }
 flush();check(sections===1&&modelCount===sh.segments&&partialCount===1&&unitCount===1&&unitValue===null&&[...rows.values()].every(x=>x.n===x.row.segment_count),'Inventario literal DXF de selección parcial no coincide.');
}
function selectedPdfEnvelope(bytes){
 const tail=ascii(bytes.subarray(Math.max(0,bytes.length-512))),e=/startxref\s+([0-9]{1,10})\s+%%EOF[ \r\n]*$/.exec(tail),at=e?Number(e[1]):-1;
 check(/^%PDF-1\.[0-7]\r?\n/.test(ascii(bytes.subarray(0,12)))&&at>0&&at<bytes.length-20&&bytes.length-at<=1024*1024);
 const xref=ascii(bytes.subarray(at)),lines=xref.split(/\r?\n/),h=/^0 ([1-9]\d{0,5})$/.exec(lines[1]||'');check(lines[0]==='xref'&&h);
 const n=Number(h[1]);check(n>=4&&n<=30000&&/^0000000000 \d{5} f $/.test(lines[2]||''));
 let prev=0;
 for(let i=1;i<n;i++){const m=/^(\d{10}) (\d{5}) n $/.exec(lines[2+i]||'');check(m);const off=Number(m[1]),start=String(i)+' '+Number(m[2])+' obj';check(off>prev&&off<at&&ascii(bytes.subarray(off,off+start.length))===start);prev=off;}
 check(lines[2+n]===''&&lines[3+n]==='trailer'&&xref.includes('/Size '+n)&&/\/Root \d+ 0 R/.test(xref)&&!/(?:\/Prev|\/Encrypt|\/XRefStm)\b/.test(xref));
}
async function zipManifest(zip,expected,current,plan){
 check(zip.byteLength>22&&zip.byteLength<=48*M);const v=new DataView(zip.buffer,zip.byteOffset,zip.byteLength),u16=i=>v.getUint16(i,true),u32=i=>v.getUint32(i,true),end=zip.byteLength-22;
 check(u32(end)===0x06054b50&&u16(end+4)===0&&u16(end+6)===0&&u16(end+8)===3&&u16(end+10)===3&&u16(end+20)===0);
 const dir=u32(end+16);check(dir>0&&dir+u32(end+12)===end);let at=dir,total=0,cursor=0;const records=[];
 for(let i=0;i<3;i++){
  check(at+46<=end&&u32(at)===0x02014b50&&u16(at+8)===0&&u16(at+30)===0&&u16(at+32)===0&&u16(at+34)===0&&[0,0x8000].includes((u32(at+38)>>>16)&0xf000));
  const n=u16(at+28),method=u16(at+10),size=u32(at+24),compressed=u32(at+20),pos=u32(at+42),checksum=u32(at+16);check(n>0&&n<=170&&at+46+n<=end&&[0,8].includes(method)&&size>0&&size<=48*M&&compressed>0);
  const name=ascii(zip.subarray(at+46,at+46+n));check(Object.hasOwn(expected,name)&&!records.some(r=>r.name===name));total+=size;check(total<=120*M&&(name!=='manifest.json'||size<=8*M));records.push({n,method,size,compressed,pos,checksum,name});at+=46+n;
 }
 check(at===end);let manifest;
 for(const {n,method,size,compressed,pos,checksum,name} of records.sort((a,b)=>a.pos-b.pos)){
  const start=pos+30+n;check(current()&&pos===cursor&&pos+30<=dir&&start+compressed<=dir&&u32(pos)===0x04034b50&&u16(pos+6)===0&&u16(pos+8)===method&&u32(pos+14)===checksum&&u32(pos+18)===compressed&&u32(pos+22)===size&&u16(pos+26)===n&&u16(pos+28)===0&&ascii(zip.subarray(pos+30,start))===name);
  const bytes=await inflate(zip.subarray(start,start+compressed),size,method,current);check(crc(bytes)===checksum&&await sha(bytes)===expected[name]&&current());
  if(name==='manifest.json')manifest=parse(bytes);
  else if(name.endsWith('.pdf'))selectedPdfEnvelope(bytes);
  else selectedDxf(bytes,plan);
  cursor=start+compressed;
 }
 check(cursor===dir&&manifest);return manifest;
}
const pdfMarker=(p,n)=>keys(p,['schema','line_occurrences','endpoint_tolerance_pt','endpoint_multiset_rechecked','pixel_visibility_verified'])&&p.schema==='native-ifc-pdf-vector-emission/v2'&&p.line_occurrences===n&&p.endpoint_tolerance_pt===.002&&p.endpoint_multiset_rechecked===true&&p.pixel_visibility_verified===false;
async function validateResult(raw,p,current){
 check(raw.byteLength>4);const len=new DataView(raw.buffer,raw.byteOffset,4).getUint32(0);check(len>0&&len<=128*1024&&raw.byteLength>4+len&&raw.byteLength-4-len<=48*M);
 const receipt=raw.slice(4,4+len),zip=raw.slice(4+len),pr=parse(receipt),r=pr.value,plan=p.value,sh=plan.sheets[0],s=p.s;
 const derived={schema:'large-selected-ifc-native-receipt/v1',status:'received_documentary_review_required',source:plan.source,native_template:plan.native_template,recipe_raw:plan.recipe_raw,inventory_raw:plan.inventory_raw,declaration_raw:plan.declaration_raw,plan_raw:p.rawIdent,archive:await ident(zip),confirmation_sha256:plan.confirmation_sha256,geometry_proof_raw:plan.geometry_proof_raw,geometry_proof_sha256:plan.geometry_proof.proof_sha256,partial_scope:PARTIAL,source_tagged_endpoints_rechecked:true,native_artifacts_semantically_rechecked:true,source_plan_reproduced:true,pre_titleblock_source_dxf_hash_reproduced:false,archive_bytes_reproduced:false,professional_approval:false,authorship_authenticated:false,alignment_verified:false,design_inferred:false,legacy_reissue_compatible:false,submission_performed:false,limitations:plan.limitations};
 check(keys(r,[...Object.keys(derived),'manifest_sha256','sheet','counts','receipt_sha256'])&&Object.entries(derived).every(([k,x])=>eq(r[k],x))&&await self(pr,'receipt_sha256')&&hex(r.manifest_sha256)&&eq(r.counts,{verified_sheets:1,verified_artifacts:2,source_tagged_segments:sh.segments}));
 const rs=r.sheet;check(keys(rs,['view_id','sheet_id','segments','source_tagged_endpoint_sha256','files','native_pdf_emission'])&&rs.view_id===sh.view_id&&rs.sheet_id===sh.sheet_metadata.sheet_id&&rs.segments===sh.segments&&rs.source_tagged_endpoint_sha256===sh.source_tagged_endpoint_sha256&&keys(rs.files,sh.paths)&&Object.values(rs.files).every(hex)&&pdfMarker(rs.native_pdf_emission,sh.segments));
 const m=await zipManifest(zip,{...rs.files,'manifest.json':r.manifest_sha256},current,plan),mv=m.value;
 const header={schema:'large-selected-ifc-native-draft/v1',status:'received_documentary_review_required',recipe_raw:plan.recipe_raw,plan_raw:p.rawIdent,confirmation_sha256:plan.confirmation_sha256,source:plan.source,inventory_raw:plan.inventory_raw,declaration_raw:plan.declaration_raw,native_template:plan.native_template,geometry_proof:plan.geometry_proof,geometry_proof_raw:plan.geometry_proof_raw,paper:plan.paper,scale:plan.scale,partial_scope:PARTIAL,professional_approval:false,design_inferred:false,alignment_verified:false,legacy_reissue_compatible:false,limitations:plan.limitations};
 check(keys(mv,[...Object.keys(header),'sheets'])&&Object.entries(header).every(([k,x])=>eq(mv[k],x))&&m.fields.get('geometry_proof')===p.fields.get('geometry_proof')&&Array.isArray(mv.sheets)&&mv.sheets.length===1);
 const ms=mv.sheets[0],audit=ms.native_titleblock;
 check(keys(ms,[...Object.keys(sh),'files','native_titleblock','native_pdf_emission'])&&Object.entries(sh).every(([k,x])=>eq(ms[k],x))&&eq(ms.files,rs.files)&&eq(ms.native_pdf_emission,rs.native_pdf_emission));
 check(keys(audit,['source_dxf_sha256','output_sha256','original_entities_verified','viewport_handle','native_insert_handle','editable_attributes','content_signature_component','template_confirmation_sha256','limitations'])&&hex(audit.source_dxf_sha256)&&audit.output_sha256===rs.files[sh.paths[0]]&&int(audit.original_entities_verified)&&handle(audit.viewport_handle)&&handle(audit.native_insert_handle)&&audit.editable_attributes===s.recipe.native_titleblock.request.fields.length&&eq(audit.content_signature_component,sh.native_component)&&audit.template_confirmation_sha256===s.recipe.native_titleblock.confirmation_sha256&&eq(audit.limitations,['Validación de coordenadas y relectura, no ajuste preciso de texto, apariencia/CTB, impresión, equivalencia visual con PDF, normativa o aprobación.']));
 return {receipt,zip,r,exportPins:Object.freeze({plan:Object.freeze({...p.rawIdent}),receipt:Object.freeze(await ident(receipt)),archive:Object.freeze({...derived.archive})})};
}
$('execute').addEventListener('click',()=>{
 if(!plan||!$('confirm').checked||busy||plan.value.status!=='ready_for_exact_selected_native_confirmation')return;const p=plan;result=null;show('result-section',false);$('confirm').checked=false;
 run('Reproduciendo fuente y verificando los dos artefactos parciales…',async(current,signal)=>{
  const res=await post('execute',{...planParts(p.s),plan:rawPart('plan.json',p.raw)},current,signal,p.value.confirmation_sha256);
  check(eq(res.identities.source,p.value.source)&&eq(res.identities.template,p.value.native_template));const r=await validateResult(res.raw,p,current);check(current());
  result=r;show('result-section',true);$('result-summary').textContent='Un borrador parcial DXF y PDF · '+r.r.counts.source_tagged_segments+' trazos exactos. ZIP SHA '+r.r.archive.sha256+' · recibo SHA '+r.r.receipt_sha256+' · revisión profesional pendiente.';
 });
});
// PURE_SELECTED_OCCURRENCE_CSV_START
// Local export only from the raw byte pins captured after full portal result
// validation. This is not an independent original/receipt authentication route.
async function selectedOccurrenceCsv(planRaw,receiptRaw,archiveRaw,pins,current){
 const need=(ok,msg='Registro: no coincide el plan/recibo/ZIP vigente.')=>{if(!ok)throw new Error(msg);};
 const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x),integer=(x,n=2147483647)=>Number.isSafeInteger(x)&&x>=0&&x<=n;
 const equalId=(a,b)=>a&&b&&Object.keys(a).length===2&&Object.keys(b).length===2&&integer(a.bytes)&&a.bytes===b.bytes&&hex(a.sha256)&&a.sha256===b.sha256;
 const token=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/.test(x);
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const encode=new TextEncoder(),decode=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
 const readPin=async(raw,pin,cap)=>{
  need(current()&&raw instanceof Uint8Array&&raw.byteLength>0&&raw.byteLength<=cap&&pin?.bytes===raw.byteLength&&hex(pin.sha256));
  const h=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),x=>x.toString(16).padStart(2,'0')).join('');
  need(current()&&h===pin.sha256);return h;
 };
 need(planRaw instanceof Uint8Array&&planRaw.length>0&&planRaw.length<=2*1024**2&&receiptRaw instanceof Uint8Array&&receiptRaw.length>0&&receiptRaw.length<=128*1024);
 // The small raw JSON buffers are copied before asynchronous hashing; do
 // not read a changed buffer after the digest resolves. No additional archive
 // copy, parsing or network request is needed for the already verified ZIP.
 const planBytes=planRaw.slice(),receiptBytes=receiptRaw.slice();
 const planSha=await readPin(planBytes,pins.plan,2*1024**2),receiptSha=await readPin(receiptBytes,pins.receipt,128*1024),archiveSha=await readPin(archiveRaw,pins.archive,48*1024**2);
 need(current()&&planBytes.every((x,i)=>planRaw[i]===x)&&receiptBytes.every((x,i)=>receiptRaw[i]===x));
 // The current raw JSON has already passed the full duplicate-key/canonical
 // lexical validators. These exact raw pins prevent substitution after that gate.
 const p=JSON.parse(decode.decode(planBytes)),r=JSON.parse(decode.decode(receiptBytes)),g=p.geometry_proof,v=g?.view;
 need(p.schema==='large-selected-ifc-native-plan/v1'&&p.status==='ready_for_exact_selected_native_confirmation'&&g?.schema==='large-selected-ifc-geometry-preparation/v1'&&g.status==='ready_for_selected_native_preparation'&&r.schema==='large-selected-ifc-native-receipt/v1'&&r.status==='received_documentary_review_required');
 need([p,g,r].every(x=>x.professional_approval===false&&x.design_inferred===false&&x.alignment_verified===false)&&p.drawing_written===false&&g.drawing_written===false&&r.submission_performed===false&&r.partial_scope==='PARTIAL SELECTED OCCURRENCES'&&r.source_plan_reproduced===true&&r.source_tagged_endpoints_rechecked===true&&r.native_artifacts_semantically_rechecked===true);
 need(equalId(r.plan_raw,pins.plan)&&equalId(r.archive,pins.archive)&&hex(p.source?.sha256)&&same(p.source,r.source)&&same(p.source,g.source)&&r.confirmation_sha256===p.confirmation_sha256&&hex(p.confirmation_sha256)&&hex(r.receipt_sha256)&&r.geometry_proof_sha256===g.proof_sha256&&hex(g.proof_sha256)&&equalId(r.geometry_proof_raw,p.geometry_proof_raw));
 for(const k of ['recipe_raw','inventory_raw','declaration_raw'])need(equalId(p[k],r[k]));
 need(same(p.native_template,r.native_template)&&equalId(g.inventory_raw,p.inventory_raw)&&equalId(g.declaration_raw,p.declaration_raw));
 need(Array.isArray(p.sheets)&&p.sheets.length===1&&token(v?.view_id)&&token(v?.declared_role)&&token(v?.palette_role));
 const sheet=p.sheets[0],rs=r.sheet,id=sheet.sheet_metadata?.sheet_id;
 need(typeof id==='string'&&/^[A-Za-z0-9_.-]{1,48}$/.test(id)&&sheet.sheet_metadata.purpose===r.partial_scope&&sheet.sheet_metadata.discipline===v.palette_role&&sheet.view_id===v.view_id&&sheet.palette_role===v.palette_role&&same(sheet.primary_view,v)&&rs?.view_id===v.view_id&&rs.sheet_id===id&&hex(sheet.source_tagged_endpoint_sha256)&&rs.source_tagged_endpoint_sha256===sheet.source_tagged_endpoint_sha256);
 const chosen=v.selected_occurrences,rows=g.selected,unselected=g.unselected;
 need(Array.isArray(chosen)&&Array.isArray(rows)&&Array.isArray(unselected)&&rows.length>0&&rows.length<=3500&&chosen.length===rows.length&&g.counts?.selected===rows.length&&g.counts.unselected===unselected.length);
 const member=x=>x&&integer(x.step_id)&&x.step_id>0&&typeof x.guid==='string'&&/^[0-3][0-9A-Za-z_$]{21}$/.test(x.guid)&&typeof x.type==='string'&&/^Ifc[A-Za-z0-9]{1,100}$/.test(x.type)&&['unique_direct_storey','unique_explicit_space_descendant'].includes(x.membership);
 const choiceMap=new Map(),guids=new Set();for(const x of chosen){need(member(x)&&!choiceMap.has(x.step_id)&&!guids.has(x.guid));choiceMap.set(x.step_id,x);guids.add(x.guid);}
 const allowedOmissions=['no_representation','unsupported_geometry','outside_declared_cut_or_band','coplanar_or_no_section','no_extracted_segments','kernel_no_output'];
 const header=['source_sha256','source_step_id','source_guid','ifc_class','membership','view_id','declared_role','palette_role','sheet_id','result','omission_reason','emitted_line_count','endpoint_multiset_sha256','plan_raw_sha256','receipt_raw_sha256','archive_sha256','partial_scope','professional_approval'];
 const cell=x=>{const s=String(x);need(s.trim()===s&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(s)&&!/^[-+=@]/.test(s.normalize('NFKC')),'Registro: identificador con prefijo de fórmula o control; conserva el JSON exacto, no se exportó CSV.');return '"'+s.replace(/"/g,'""')+'"';};
 const lines=[header.map(cell).join(',')];let emitted=0,omitted=0,segments=0,last=0;
 for(const row of rows){
  const x=choiceMap.get(row.step_id);need(member(row)&&x&&row.step_id>last&&['step_id','guid','type','membership'].every(k=>row[k]===x[k]));last=row.step_id;choiceMap.delete(last);
  let reason='',endpoint='';
  if(row.result==='emitted'){need(row.reason===null&&integer(row.segment_count,50000)&&row.segment_count>0&&hex(row.endpoint_multiset_sha256));emitted++;segments+=row.segment_count;endpoint=row.endpoint_multiset_sha256;}
  else{need(row.result==='omitted'&&row.segment_count===0&&allowedOmissions.includes(row.reason)&&!Object.hasOwn(row,'endpoint_multiset_sha256'));omitted++;reason=row.reason;}
  lines.push([p.source.sha256,row.step_id,row.guid,row.type,row.membership,v.view_id,v.declared_role,v.palette_role,id,row.result,reason,row.segment_count,endpoint,planSha,receiptSha,archiveSha,r.partial_scope,false].map(cell).join(','));
 }
 need(choiceMap.size===0&&emitted>0&&emitted+omitted===rows.length&&segments<=50000&&g.counts.emitted===emitted&&g.counts.selected_omitted===omitted&&g.counts.segments===segments&&sheet.segments===segments&&sheet.element_occurrences===emitted&&rs.segments===segments&&r.counts?.verified_sheets===1&&r.counts.verified_artifacts===2&&r.counts.source_tagged_segments===segments&&rs.native_pdf_emission?.line_occurrences===segments);
 const included=new Set(rows.map(x=>x.step_id)),outside=new Set();for(const x of unselected){need(integer(x.step_id)&&x.step_id>0&&!included.has(x.step_id)&&!outside.has(x.step_id));outside.add(x.step_id);}
 const bytes=encode.encode(lines.join('\r\n')+'\r\n');need(bytes.byteLength<=4*1024**2&&current(),'Registro fuera de límite o selección revocada.');return bytes;
}
// PURE_SELECTED_OCCURRENCE_CSV_END
function saveDownload(raw,name,type){const url=URL.createObjectURL(new Blob([raw],{type})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
function download(raw,name,type){if(!result||!plan||!permission||busy||!raw)return;saveDownload(raw,name,type);}
$('download-occurrence-register').addEventListener('click',()=>{
 if(!result||!plan||!permission||busy)return;const p=plan,r=result;
 run('Verificando bytes exactos para el registro documental de selección…',async(current)=>{
  const stillCurrent=()=>current()&&plan===p&&result===r;
  const csv=await selectedOccurrenceCsv(p.raw,r.receipt,r.zip,r.exportPins,stillCurrent);check(stillCurrent());
  saveDownload(csv,'selected-occurrences-documentary-register.csv','text/csv;charset=utf-8');
 });
});
for(const [id,get,name,type] of [
 ['inventory',()=>plan?.s.inventoryRaw,'inventory.json','application/json'],['declaration',()=>plan?.s.declarationRaw,'declaration.json','application/json'],['recipe',()=>plan?.s.recipeRaw,'recipe.json','application/json'],['plan',()=>plan?.raw,'plan.json','application/json'],['zip',()=>result?.zip,'partial-selected-draft.zip','application/zip'],['receipt',()=>result?.receipt,'receipt.json','application/json']
])$('download-'+id).addEventListener('click',()=>download(get(),name,type));
// Also clear the rendered state, not only JS references, if the browser
// freezes this page into its back/forward cache.
window.addEventListener('pagehide',withdraw);
controls();
})();
