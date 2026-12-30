'use strict';
// Compare only independently replayed first-draft plans; no file or pair is
// selected automatically, no execution, publication or project attachment.
window.installMixedRevisionPortal=({$,access,token,enc,decode,hash,hex,check,readBounded,download,dParse,dKeys,dEq,stable,otherBusy,setBusy,refreshHandoff})=>{
 const M=1024*1024,CAP=32*M,REPORT=8*M,KEYS=['source','inventory','declaration','template','recipe','plan'],SIDES=['prior','current'];
 const limits={source:16*M,inventory:2*M,declaration:512*1024,template:15*M,recipe:512*1024,plan:2*M};
 const LIMITS=[
 "Two exact typed native first-draft plans independently replayed against original source, inventory, declaration, template and recipe. No archive or emitted artifact inspected, generated, reused, retired or assembled.",
 "Pairing and common project frame are explicit human declarations, not authenticated identity, independent orientation/georegistration, alignment or intent. No coordinate transformations, matching by names/locations or engineering inference.",
 "Independently re-read the selected original storeys' bounded local placement chains: observed SI origin, upright XY and rotation only. Changed or unverified/nonupright placements abstain; equality of this limited witness is not source frame or georegistration verification.",
 "Only exact globally unique authored occurrence GUID and identical IFC class within comparable explicitly paired direct-storey scopes may match; STEP IDs are source-local evidence, not cross-revision identity.",
 "Endpoint hashes compare only emitted 2D selected native projection/section segments; omission never means geometry unchanged. Excluded identities/counts do not prove omitted geometry, visual fidelity, model equality or full-level coverage.",
 "Labels, context, presentation, titleblock and revision declarations are reported separately from endpoint comparison. Equal selected endpoints do not imply unchanged DXF/PDF bytes, appearance, sheet contents or technical design.",
 "A new current typed draft must be separately produced and professionally reviewed; no authorization, professional approval, native reissue compatibility, issuance or submission."
 ];
 const schema='mixed-native-plan-revision-register/v1',flags=['geometry_outside_selection_compared','model_unchanged_verified','sheet_bytes_unchanged_verified','rendered_equivalence_verified','alignment_verified','source_replaced','drawing_written','archive_reissue_supported','professional_approval','authorship_authenticated','submission_performed'];
 const title={source:'IFC original',inventory:'Inventario JSON exacto',declaration:'Declaración de vistas JSON',template:'Plantilla DXF original',recipe:'Receta JSON exacta',plan:'Plan JSON exacto'};
 const id=p=>({bytes:p.bytes,sha256:p.sha256}),eq=dEq,keys=(v,k)=>dKeys(v,k.split(' ')),tokenId=v=>typeof v==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/.test(v);
 const need=(x,m='El informe no coincide con los planes, pares y originales exactos.')=>check(x,m);
 const step=x=>Number.isSafeInteger(x)&&x>0&&x<=2147483647,guid=x=>typeof x==='string'&&/^[0-3][A-Za-z0-9_$]{21}(?![\s\S])/.test(x),uniq=a=>new Set(a).size===a.length;
 const canonicalFields=m=>'{'+[...m.keys()].sort().map(k=>JSON.stringify(k)+':'+m.get(k)).join(',')+'}';
 function splitArray(text){
  need(typeof text==='string'&&text.startsWith('[')&&text.endsWith(']'));if(text==='[]')return [];
  const out=[];let depth=0,quoted=false,escaped=false,start=1;
  for(let i=1;i<text.length-1;i++){const c=text[i];if(quoted){if(escaped)escaped=false;else if(c==='\\')escaped=true;else if(c==='"')quoted=false;}else if(c==='"')quoted=true;else if(c==='{'||c==='[')depth++;else if(c==='}'||c===']')depth--;else if(c===','&&depth===0){out.push(text.slice(start,i));start=i+1;}}
  out.push(text.slice(start,-1));return out;
 }
 async function unitSemantics(parsed){
  const local=['assignment_step_id','unit_step_id','dimensions_step_id','conversion_factor_step_id','component_unit_step_id'];
  const remove=raw=>{const f=new Map(dParse(raw,true).fields);for(const k of local)f.delete(k);return f;};
  const f=remove(parsed.fields.get('unit_evidence'));
  if(f.has('conversion_chain')){const chain=splitArray(f.get('conversion_chain'));need(chain.length>=1&&chain.length<=12);f.set('conversion_chain','['+chain.map(x=>canonicalFields(remove(x))).join(',')+']');}
  return hash(enc.encode(canonicalFields(f)));
 }
 let files={prior:{},current:{}},state=null,result=null,resultPairing=null,revision=0,busy=false,abort=null,pendingBatch=null,batchBusy=false;
 function input(s,k){return $('mr-'+s+'-'+k);}
 const batchEl=(s,k)=>$('mr-'+s+'-batch-'+k);
 const extFor=k=>k==='source'?'.ifc':k==='template'?'.dxf':'.json';
 const fileOk=(f,k)=>f&&Number.isSafeInteger(f.size)&&f.size>0&&f.size<=limits[k]&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$/.test(f.name)&&f.name.toLowerCase().endsWith(extFor(k));
 function assigned(){
  for(const s of SIDES){const root=$('mr-'+s+'-assigned');if(!root)continue;root.replaceChildren();const n=KEYS.filter(k=>files[s][k]).length;$('mr-'+s+'-assigned-title').textContent=n+'/6 archivos asignados a este lado';root.hidden=!n;
   for(const k of KEYS){const f=files[s][k];add(root,'li',title[k]+': '+(f?f.name+' · '+f.size+' bytes':'sin seleccionar'));}
  }
 }
 function clearBatch(keepPicker=null){
  pendingBatch=null;batchBusy=false;
  for(const s of SIDES){const picker=batchEl(s,'files');if(!picker)continue;if(s!==keepPicker)picker.value='';const n=KEYS.filter(k=>files[s][k]).length;batchEl(s,'status').textContent=n?n+'/6 archivos asignados conservados a este lado. El selector de lote es temporal y se vacía; no elimina los originales asignados. Los pares, marco e informe deben volver a declararse o verificarse.':'';batchEl(s,'proposal').replaceChildren();batchEl(s,'proposal').hidden=true;}
 }
 function revokeBatchForBusy(reason=null){
  if(!pendingBatch||pendingBatch.invalidated)return;
  revision++;batchBusy=false;pendingBatch.invalidated=true;pendingBatch.proposal=null;
  // Drop pending handoff bytes/references even if a revoked operation held
  // its own short-lived local snapshot. Already applied sides are untouched.
  if(pendingBatch.originCurrent){pendingBatch.chosen=[];pendingBatch.originCurrent=null;pendingBatch.expectedPins=null;}
  const side=pendingBatch.side;batchEl(side,'files').value='';batchEl(side,'proposal').replaceChildren();batchEl(side,'proposal').hidden=true;
  batchEl(side,'status').textContent=reason||'Otro modo se inició. La propuesta se invalidó; descarta el lote o selecciona nuevamente los seis archivos.';
 }
 function preflightBatch(side,chosen){
  if(chosen.length!==KEYS.length)return 'Seleccionaste '+chosen.length+' archivos; '+(chosen.length<KEYS.length?(KEYS.length-chosen.length===1?'falta 1 archivo':'faltan '+(KEYS.length-chosen.length)+' archivos'):(chosen.length-KEYS.length===1?'hay 1 archivo de más':'hay '+(chosen.length-KEYS.length)+' archivos de más'))+'. Deben ser exactamente seis antes de leer.';
  const other=side==='prior'?'current':'prior',previous=KEYS.map(k=>files[other][k]),zero='0'.repeat(64);
  let total=previous.reduce((n,f)=>n+(f?.size||0),0);
  for(const f of chosen){const k=f.name.toLowerCase().endsWith('.ifc')?'source':f.name.toLowerCase().endsWith('.dxf')?'template':'plan';if(!fileOk(f,k))return 'Archivo o tamaño fuera de límites: '+f.name+'.';total+=f.size;}
  // If both sides have six selected files, even the shortest possible
  // explicit pairing must fit. Role ordering does not affect metadata
  // length; fixed-length SHA placeholders are used only for this lower
  // bound, never assignment. Actual pairing length is checked in run().
  let minimum=0;
  if(previous.every(Boolean)){
   const pin=f=>({name:f.name,bytes:f.size,sha256:zero}),pins=fs=>Object.fromEntries(KEYS.map((k,i)=>[k,pin(fs[i])]));
   const pairBytes=enc.encode(stable({schema:'mixed-native-plan-pairing/v1',prior_plan:{bytes:1,sha256:zero},current_plan:{bytes:1,sha256:zero},confirm_same_project_frame_no_transform:true,view_pairs:[{prior_view_id:'A',current_view_id:'B'}]})).byteLength;
   const meta={schema:'local-mixed-revision-inputs/v1',pairing_raw:{bytes:pairBytes,sha256:zero}};meta[side]=pins(chosen);meta[other]=pins(previous);
   minimum=pairBytes+enc.encode(stable(meta)).byteLength;
  }
  return total>=CAP||total+minimum>CAP?'Los doce archivos y sus declaraciones deben caber en 32 MiB, antes de leer. Usa CLI si corresponde.':null;
 }
 const batchCurrent=(p,v)=>pendingBatch===p&&!p.invalidated&&revision===v&&!otherBusy()&&!busy&&(!p.originCurrent||p.originCurrent());
 const batchApplying=()=>!!(batchBusy&&pendingBatch?.applying&&!pendingBatch.invalidated);
 async function proposeBatch(p,v){
  const pre=preflightBatch(p.side,p.chosen);need(!pre,pre);
  const records=[],plans=[];
  for(const f of p.chosen){need(batchCurrent(p,v),'Selección de lote cambió.');const raw=await f.arrayBuffer();need(batchCurrent(p,v)&&raw.byteLength===f.size,'Archivo o selección de lote cambió.');
   const pin={name:f.name,bytes:f.size,sha256:await hash(raw)};need(batchCurrent(p,v),'Selección de lote cambió.');
   const record={file:f,pin};records.push(record);
   if(!f.name.toLowerCase().endsWith('.json'))continue;
   // Only a unique ready native plan with exact self digest is a role
   // anchor. Other JSON roles are assigned by the plan's raw byte pins,
   // never filenames or parsed content classification.
   try{const parsed=dParse(decode(raw),true),q=parsed.value;
    if(['declared-ifc-native-plan/v1','declared-ifc-native-literal-tags-plan/v1'].includes(q?.schema)&&q.status==='ready_for_exact_native_draft_confirmation'&&Array.isArray(q.blockers)&&!q.blockers.length&&hex(q.confirmation_sha256)&&['professional_approval','design_inferred','alignment_verified','drawing_written'].every(k=>q[k]===false)&&await hash(enc.encode(parsed.without('confirmation_sha256')))===q.confirmation_sha256)plans.push({record,q});
   }catch{}
   need(batchCurrent(p,v),'Selección de lote cambió.');
  }
  if(plans.length!==1)return {errors:[plans.length?'Planes JSON exactos ambiguos: hay '+plans.length+' candidatos.':'Falta un plan JSON nativo listo, canónico y con huella interna coherente.'],records};
  const {record,q}=plans[0],map={plan:record},errors=[],used=new Set([record]);
  for(const k of KEYS.filter(k=>k!=='plan')){
   const named=k==='source'||k==='template',pin=named?q[k==='source'?'source':'native_template']:q[k+'_raw'];
   if(!keys(pin,named?'name bytes sha256':'bytes sha256')||!Number.isSafeInteger(pin.bytes)||pin.bytes<1||pin.bytes>limits[k]||!hex(pin.sha256)||named&&(typeof pin.name!=='string'||!pin.name.toLowerCase().endsWith(extFor(k)))){
    errors.push(title[k]+': huella ausente o fuera de límites en el plan.');continue;
   }
   const hits=records.filter(x=>fileOk(x.file,k)&&eq(named?x.pin:id(x.pin),pin));
   if(hits.length!==1){errors.push(title[k]+': '+(hits.length?'ambiguo ('+hits.length+' archivos coinciden).':'falta coincidencia exacta.'));continue;}
   if(used.has(hits[0])){errors.push(title[k]+': el mismo archivo coincide con más de un rol.');continue;}
   map[k]=hits[0];used.add(hits[0]);
  }
  const excess=records.filter(x=>!used.has(x));if(excess.length)errors.push('Sin asignar: '+excess.map(x=>x.pin.name).join(', ')+'.');
  if(p.expectedPins&&KEYS.some(k=>!map[k]||!eq(map[k].pin,p.expectedPins[k])))errors.push('Las huellas del lote no coinciden con el plan vigente que lo preparó.');
  return {errors,map,records};
 }
 function renderBatch(p,proposal){
  const root=batchEl(p.side,'proposal');root.replaceChildren();root.hidden=false;
  if(proposal.errors.length){for(const m of proposal.errors)add(root,'p',m,'warning');add(root,'p','Archivos elegidos: '+proposal.records.map(x=>x.pin.name).join(', ')+'.');add(root,'p','Ningún archivo se aplicó. Selecciona otra vez los seis exactos o usa la selección manual.');return;}
  add(root,'p','Propuesta por huellas exactas; conserva tu revisión explícita. No verifica contenido ni reejecuta el plan.');
  const list=document.createElement('ul');root.append(list);
  for(const k of KEYS){const pin=proposal.map[k].pin;add(list,'li',title[k]+': '+pin.name+' · '+pin.bytes+' bytes · SHA-256 '+pin.sha256);}
 }
 function pickBatch(side,chosen){
  if(batchApplying()){batchEl(side,'files').value='';return;}
  invalidate(true,side);if(!chosen.length){void readSelection();return;}
  const error=preflightBatch(side,chosen);
  pendingBatch={side,chosen,invalidated:false,proposal:null,error};
  batchEl(side,'status').textContent=error||'Seis archivos seleccionados. Revisa sus huellas antes de aplicar; la selección actual del lado aún no cambió.';
  refresh();
 }
 const canPrepareCurrent=()=>access&&!pendingBatch&&!batchBusy&&!busy&&!otherBusy();
 function prepareCurrent({files:chosen,pins,current}){
  if(!canPrepareCurrent()||typeof current!=='function'||!current()||!keys(chosen,KEYS.join(' '))||!keys(pins,KEYS.join(' ')))return false;
  // Validate role-specific names, sizes and pinned hashes before accepting
  // the pending handoff. Existing review/apply still rehash and bind bytes.
  if(!KEYS.every(k=>fileOk(chosen[k],k)&&keys(pins[k],'name bytes sha256')&&pins[k].name===chosen[k].name&&pins[k].bytes===chosen[k].size&&hex(pins[k].sha256)))return false;
  const lot=KEYS.map(k=>chosen[k]),error=preflightBatch('current',lot);
  invalidate();
  if(!current())return false;
  pendingBatch={side:'current',chosen:lot,invalidated:false,proposal:null,error,originCurrent:current,expectedPins:pins};
  $('mixed-revision-panel').open=true;
  batchEl('current','files').closest('details').open=true;
  batchEl('current','status').textContent=error||'Seis archivos del plan vigente preparados en memoria. Revisa sus huellas y aplica explícitamente; los archivos ya asignados de ambos lados aún no cambiaron.';
  refresh();batchEl('current','review').focus();return true;
 }
 async function reviewBatch(side){
  const p=pendingBatch;if(!p||p.side!==side||p.invalidated||p.error||batchBusy||busy||otherBusy()||!access)return;
  const v=revision;batchBusy=true;p.proposal=null;batchEl(side,'proposal').replaceChildren();batchEl(side,'proposal').hidden=true;
  batchEl(side,'status').textContent='Calculando huellas de los seis archivos seleccionados, sin enviarlos…';refresh();
  try{const proposal=await proposeBatch(p,v);if(!batchCurrent(p,v))return;
   renderBatch(p,proposal);p.proposal=proposal.errors.length?null:proposal;
   batchEl(side,'status').textContent=proposal.errors.length?'No hay una asignación exacta completa.':'Coinciden los seis archivos por huellas. Revisa la propuesta; aún no se aplicó.';
  }catch(e){if(batchCurrent(p,v))batchEl(side,'status').textContent=e.message;}
  finally{if(batchCurrent(p,v)){batchBusy=false;refresh();}}
 }
 async function applyBatch(side){
  const p=pendingBatch;if(!p||p.side!==side||!p.proposal||p.invalidated||batchBusy||busy||otherBusy()||!access)return;
  const v=revision,old=p.proposal;batchBusy=true;p.applying=true;batchEl(side,'status').textContent='Recomprobando la propuesta exacta antes de aplicarla… Espera a que aparezcan seis archivos asignados o descarta explícitamente este lote. Mientras tanto no puedes reemplazar originales de ningún lado.';refresh();
  try{const fresh=await proposeBatch(p,v);if(!batchCurrent(p,v))return;
   need(!fresh.errors.length&&KEYS.every(k=>old.map[k].file===fresh.map[k].file&&eq(old.map[k].pin,fresh.map[k].pin)),'La propuesta cambió; vuelve a seleccionar.');
   files[side]=Object.fromEntries(KEYS.map(k=>[k,fresh.map[k].file]));
   // File inputs cannot safely be populated programmatically. Clear their
   // old labels; the authoritative in-memory role list shows selected files.
   for(const k of KEYS)input(side,k).value='';
   $('mr-'+side+'-manual').open=false;invalidate();assigned();batchEl(side,'status').textContent='Seis archivos aplicados a este lado. Puedes reemplazar cada rol manualmente. Aún debes declarar pares y marco, y comparar.';
   void readSelection();
  }catch(e){if(batchCurrent(p,v)){p.proposal=null;batchEl(side,'proposal').replaceChildren();batchEl(side,'proposal').hidden=true;batchEl(side,'status').textContent=e.message;}}
  finally{if(batchCurrent(p,v)){p.applying=false;batchBusy=false;refresh();}}
 }
 function discardBatch(side){if(pendingBatch?.side!==side)return;invalidate();batchEl(side,'status').textContent='Lote descartado. Se conserva la selección anterior de este lado, si la había; vuelve a declarar pares y marco.';void readSelection();}

 function refresh(){
  if(pendingBatch?.originCurrent&&!pendingBatch.originCurrent())revokeBatchForBusy('El plan que preparó este lote cambió. La propuesta se invalidó; descártala o prepara nuevamente el lote desde un plan vigente.');
  else if(otherBusy())revokeBatchForBusy();
  const selects=[...$('mr-pairs').querySelectorAll('select')],values=selects.map(x=>x.value).filter(Boolean),unique=new Set(values);
  $('mr-compare').disabled=!access||!state||busy||!!pendingBatch||batchBusy||otherBusy()||!$('mr-frame').checked||!values.length||unique.size!==values.length;
  $('mr-pair-status').textContent=values.length!==unique.size?'Una vista vigente no puede emparejarse dos veces.':values.length+' pares explícitos seleccionados; los demás quedan sin par.';
  $('mr-cancel').disabled=!busy;$('mr-download').disabled=!result||busy||otherBusy();$('mr-download-pairing').disabled=!result||!resultPairing||busy||otherBusy();$('mr-frame').disabled=!!pendingBatch||batchBusy;
  const applying=batchApplying();
  for(const s of SIDES){const p=pendingBatch?.side===s?pendingBatch:null;if(!batchEl(s,'files'))continue;const lock=!access||busy||otherBusy()||batchBusy;
   batchEl(s,'files').disabled=!access||busy||otherBusy()||applying;for(const k of KEYS)input(s,k).disabled=applying;batchEl(s,'review').disabled=lock||!p||p.invalidated||!!p.error;batchEl(s,'apply').disabled=lock||!p||p.invalidated||!p.proposal;batchEl(s,'discard').disabled=!p;
  }
  refreshHandoff();
 }
 function clearReport(){
  result=null;resultPairing=null;$('mr-review-handoff-status').textContent='';$('mr-result').hidden=true;$('mr-summary').textContent='';$('mr-report-sha').textContent='';
  $('mr-pair-results').replaceChildren();$('mr-unpaired').textContent='';$('mr-raw').textContent='';$('mr-raw-details').open=false;
 }
 function invalidate(clearPairs=true,keepPicker=null){
  revision++;abort?.abort();abort=null;busy=false;clearBatch(keepPicker);setBusy(false);clearReport();$('mr-error').textContent='';$('mr-operation').textContent='';
  if(clearPairs){state=null;$('mr-pairs').replaceChildren();$('mr-frame').checked=false;$('mr-pins').textContent='';}
  refresh();
 }
 function addInputs(){
  for(const s of SIDES){
   const parent=$('mr-'+s),panel=document.createElement('details');
   // Keep the authoritative assigned count above the ephemeral picker so
   // selecting the opposite side cannot look like a lost assignment.
   const heading=add(parent,'h4','Archivos asignados a este lado');heading.id='mr-'+s+'-assigned-title';heading.setAttribute('aria-live','polite');
   parent.append(panel);add(panel,'summary','Seleccionar los seis archivos juntos (opcional)');
   add(panel,'p','Elige sólo los seis originales autorizados de este lado, incluido el plan JSON exacto. Se proponen roles por huellas, no nombres de archivos JSON. No se lee una carpeta, no se envía nada, no se aplica automáticamente. El selector de lote es temporal: se vacía después de aplicar o cambiar de lado. El contador superior y la lista de asignados de abajo conservan tus originales ya elegidos. Cambiar el lote revoca el informe, pares y marco; puedes descartarlo sin sustituir los archivos asignados.');
   const label=document.createElement('label'),picker=document.createElement('input');label.textContent='Lote de seis archivos ';picker.type='file';picker.multiple=true;picker.accept='.ifc,.dxf,.json,application/json';picker.id='mr-'+s+'-batch-files';label.append(picker);panel.append(label);
   picker.addEventListener('change',()=>{const chosen=[...picker.files];pickBatch(s,chosen);});
   for(const [key,caption,action] of [['review','Revisar lote exacto',()=>reviewBatch(s)],['discard','Descartar lote',()=>discardBatch(s)]]){const b=add(panel,'button',caption);b.type='button';b.id='mr-'+s+'-batch-'+key;b.disabled=true;b.addEventListener('click',action);}
   const status=add(panel,'p','');status.id='mr-'+s+'-batch-status';status.setAttribute('role','status');
   const proposed=document.createElement('div');proposed.id='mr-'+s+'-batch-proposal';proposed.hidden=true;panel.append(proposed);
   const apply=add(panel,'button','Aplicar seis archivos propuestos');apply.type='button';apply.id='mr-'+s+'-batch-apply';apply.disabled=true;apply.addEventListener('click',()=>applyBatch(s));
   const active=document.createElement('ul');active.id='mr-'+s+'-assigned';parent.append(active);
   const manual=document.createElement('details');manual.id='mr-'+s+'-manual';manual.open=true;parent.append(manual);add(manual,'summary','Seleccionar o reemplazar archivos individualmente');
   add(manual,'p','Elige o reemplaza cualquier rol. La lista de arriba muestra los archivos realmente asignados, también si los aplicaste en lote.');
   for(const k of KEYS){
    const l=document.createElement('label'),i=document.createElement('input');l.textContent=title[k]+' ';i.type='file';i.id='mr-'+s+'-'+k;i.accept=k==='source'?'.ifc':k==='template'?'.dxf':'.json,application/json';l.append(i);manual.append(l);
    i.addEventListener('change',()=>{if(batchApplying()){i.value='';return;}files[s][k]=i.files[0]||null;invalidate();assigned();void readSelection();});
   }
  }assigned();
 }
 async function readSelection(){
  const now=revision,chosen={prior:{...files.prior},current:{...files.current}};
  if(!access||pendingBatch||!SIDES.every(s=>KEYS.every(k=>chosen[s][k])))return;
  try{
   const pins={},plans={},invs={};let total=0;
   for(const s of SIDES){pins[s]={};
    for(const k of KEYS){const f=chosen[s][k],ext=k==='source'?'.ifc':k==='template'?'.dxf':'.json';
     need(f&&Number.isSafeInteger(f.size)&&f.size>0&&f.size<=limits[k]&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$/.test(f.name)&&f.name.toLowerCase().endsWith(ext),'Original o nombre fuera de límites.');
     total+=f.size;}
   }
   need(total<CAP,'Los doce archivos y sus declaraciones deben caber en 32 MiB; usa CLI si corresponde.');
   for(const s of SIDES)for(const k of KEYS){
    const f=chosen[s][k],raw=await f.arrayBuffer();if(now!==revision)return;
    need(raw.byteLength===f.size,'Original cambió durante lectura.');pins[s][k]={name:f.name,bytes:f.size,sha256:await hash(raw)};if(now!==revision)return;
    if(k==='plan')plans[s]=dParse(decode(raw),true);
    if(k==='inventory')invs[s]=dParse(decode(raw),true);
   }
   for(const s of SIDES){
    const p=plans[s].value,inv=invs[s].value,ps=p.sheets,proof=p.geometry_proof;
    need(['declared-ifc-native-plan/v1','declared-ifc-native-literal-tags-plan/v1'].includes(p.schema)&&p.status==='ready_for_exact_native_draft_confirmation'&&Array.isArray(p.blockers)&&!p.blockers.length&&hex(p.confirmation_sha256)&&await hash(enc.encode(plans[s].without('confirmation_sha256')))===p.confirmation_sha256
     &&eq(p.source,pins[s].source)&&eq(p.native_template,pins[s].template)&&['inventory','declaration','recipe'].every(k=>eq(p[k+'_raw'],id(pins[s][k])))&&eq(inv.source,p.source),'Plan no corresponde a sus cinco originales exactos.');
    need(inv.schema==='declared-ifc-source-view-inventory/v1'&&hex(inv.inventory_sha256)&&await hash(enc.encode(invs[s].without('inventory_sha256')))===inv.inventory_sha256
      &&['geometry_evaluated','selection_inferred','professional_approval'].every(k=>inv[k]===false)&&Array.isArray(inv.storeys)&&inv.storeys.length<=100&&Array.isArray(inv.nonopening_elements)&&inv.nonopening_elements.length<=3500
      &&uniq(inv.storeys.map(x=>x.step_id))&&uniq(inv.nonopening_elements.map(x=>x.step_id))
      &&['professional_approval','design_inferred','alignment_verified','drawing_written'].every(k=>p[k]===false),'Inventario o plan declara identidad/autoridad contradictoria.');
    const gp=dParse(plans[s].fields.get('geometry_proof'),true);
    need(eq(proof.source,p.source)&&eq(proof.source_inventory_raw,p.inventory_raw)&&eq(proof.declaration_raw,p.declaration_raw)
      &&['selection_inferred','drawing_written','professional_approval','alignment_verified'].every(k=>proof[k]===false)&&proof.source_identities_rechecked===true
      &&hex(proof.proof_sha256)&&await hash(enc.encode(gp.without('proof_sha256')))===proof.proof_sha256
     &&Array.isArray(ps)&&ps.length>=1&&ps.length<=8&&ps.every(x=>tokenId(x.view_id))&&new Set(ps.map(x=>x.view_id.toLowerCase())).size===ps.length
     &&Array.isArray(proof.views)&&proof.views.length===ps.length&&new Set(proof.views.map(v=>v.view.view_id)).size===ps.length&&ps.every(x=>proof.views.some(v=>v.view.view_id===x.view_id)),'Inventario de vistas del plan no verificable.');
    const members=new Map(inv.nonopening_elements.map(x=>[x.step_id,x])),guidCounts=new Map();
    for(const m of inv.nonopening_elements)guidCounts.set(m.guid,(guidCounts.get(m.guid)||0)+1);
    for(const v of proof.views){
      need(Array.isArray(v.selected)&&v.selected.length<=3500&&uniq(v.selected.map(x=>x.guid))&&uniq(v.selected.map(x=>x.step_id))&&v.selected.every(x=>{
        const m=members.get(x.step_id);return step(x.step_id)&&guid(x.guid)&&guidCounts.get(x.guid)===1&&m?.identity_unique===true&&m.guid===x.guid&&m.type===x.type;
      }),'Ocurrencias seleccionadas duplicadas o contradicen inventario exacto.');
      const ls=ps.find(x=>x.view_id===v.view.view_id).literal_tag_labels||[];
      need(Array.isArray(ls)&&ls.length<=100&&uniq(ls.map(x=>x.occurrence.guid))&&ls.every(l=>v.selected.some(x=>x.result==='emitted'&&x.guid===l.occurrence.guid&&x.type===l.occurrence.type&&x.step_id===l.occurrence.step_id)),'Etiquetas no reproducen ocurrencias seleccionadas.');
    }
   }
   if(now!==revision)return;
   state={chosen,pins,plans,invs,total};
   $('mr-pins').textContent=SIDES.map(s=>(s==='prior'?'Anterior':'Vigente')+'\n'+KEYS.map(k=>title[k]+': '+pins[s][k].name+' · '+pins[s][k].bytes+' bytes · SHA-256 '+pins[s][k].sha256).join('\n')).join('\n\n');
   for(const a of plans.prior.value.sheets){
    const l=document.createElement('label'),select=document.createElement('select');l.textContent='Vista anterior '+a.view_id+' → ';
    const empty=document.createElement('option');empty.value='';empty.textContent='Sin par declarado';select.append(empty);
    for(const b of plans.current.value.sheets){const op=document.createElement('option');op.value=b.view_id;op.textContent='Vista vigente '+b.view_id;select.append(op);}
    select.dataset.prior=a.view_id;select.addEventListener('change',()=>invalidate(false));l.append(select);$('mr-pairs').append(l);
   }
   refresh();
  }catch(e){if(now===revision){state=null;$('mr-error').textContent=e.message;refresh();}}
 }
 const sideData=(s,k)=>s.plans[k].value;
 function view(p,id){return p.geometry_proof.views.find(v=>v.view.view_id===id);}
 function sheet(p,id){return p.sheets.find(v=>v.view_id===id);}
 function selected(row){return Object.fromEntries(['guid','type','step_id','result','segment_count','containment_relationship','endpoint_multiset_sha256','coplanar_faces_skipped','reason'].filter(k=>Object.hasOwn(row,k)).map(k=>[k,row[k]]));}
 const rowKey=r=>r.guid+'|'+r.type;
 function otherInventory(inv,guid,kind){
  const rows=inv.nonopening_elements.filter(r=>r.guid===guid);
  if(!rows.length)return {status:'guid_not_observed_in_nonopening_inventory'};
  if(rows.length!==1||rows[0].identity_unique!==true)return {status:'ambiguous_guid_no_match'};
  const r=rows[0];return {status:r.type===kind?'unique_same_class_not_selected':'guid_observed_different_class_no_match',...Object.fromEntries(['guid','type','step_id','membership','storey'].map(k=>[k,r[k]]))};
 }
 function expectedStatus(a,b){
  if(!a)return ['current_selection_only',false];if(!b)return ['prior_selection_only',false];
  if(a.result==='emitted'&&b.result==='emitted')return [a.endpoint_multiset_sha256===b.endpoint_multiset_sha256&&a.segment_count===b.segment_count?'same_observed_selected_endpoints':'changed_observed_selected_endpoints',true];
  return [a.result==='omitted'&&b.result==='emitted'?'omission_to_emitted':a.result==='emitted'&&b.result==='omitted'?'emitted_to_omission':a.reason!==b.reason?'both_omitted_reason_changed':'both_omitted_same_reason',false];
 }
 function scopeKnown(r,p,v,inv){
  const hits=inv.storeys.filter(x=>x.guid===v.storey.guid),storey=hits.length===1&&hits[0].step_id===v.storey.step_id&&hits[0].eligible_explicit_direct_storey===true?hits[0]:null;
  const origin=storey&&Array.isArray(storey.placement_origin_m)&&storey.placement_origin_m.length===3&&storey.placement_origin_m.every(Number.isFinite)?storey.placement_origin_m:null;
  need(keys(r,'frame_declaration storey storey_origin_m storey_placement_witness ifc_schema unit_evidence_sha256 unit_semantics_sha256 declared_role mode plane_z band_bottom band_top')
   &&eq(r.frame_declaration,p.geometry_proof.frame_declaration)&&eq(r.storey,v.storey)&&eq(r.storey_origin_m,origin)&&r.ifc_schema===inv.ifc_schema
   &&hex(r.unit_evidence_sha256)&&hex(r.unit_semantics_sha256)&&['declared_role','mode','plane_z','band_bottom','band_top'].every(k=>eq(r[k],v[k])));
  const w=r.storey_placement_witness;
  need(w===null||keys(w,'status origin_m upright_xy rotation_deg chain')&&w.status==='explicit_local_chain'&&eq(w.origin_m,r.storey_origin_m)&&typeof w.upright_xy==='boolean'&&(w.upright_xy?Number.isFinite(w.rotation_deg)&&Math.abs(w.rotation_deg)<=180:w.rotation_deg===null)&&Array.isArray(w.chain)&&w.chain.length>=1&&w.chain.length<=64
    &&w.chain.every(c=>keys(c,'local_placement_step_id relative_placement_step_id location_step_id ref_direction_step_id axis_step_id ifc_default_axes')
      &&['local_placement_step_id','relative_placement_step_id','location_step_id'].every(k=>step(c[k]))
      &&['ref_direction_step_id','axis_step_id'].every(k=>c[k]===null||step(c[k]))&&typeof c.ifc_default_axes==='boolean')
    &&uniq(w.chain.map(c=>c.local_placement_step_id))&&origin!==null,'Cadena de ubicación de nivel contradictoria.');
 }
 function scopeReasons(a,b){
  const out=[];if(!eq(a.frame_declaration,b.frame_declaration))out.push('different_explicit_frame_declaration');
  if(a.storey.guid!==b.storey.guid)out.push('different_authored_storey_guid');
  if(a.storey_origin_m===null||b.storey_origin_m===null)out.push('storey_origin_unverified');else if(!a.storey_origin_m.every((x,i)=>x===b.storey_origin_m[i]))out.push('different_observed_storey_origin');
  const pa=a.storey_placement_witness,pb=b.storey_placement_witness;
  if(!pa||!pb||pa.upright_xy!==true||pb.upright_xy!==true)out.push('storey_orientation_unverified');
  else if(pa.rotation_deg!==pb.rotation_deg&&Math.abs(pa.rotation_deg-pb.rotation_deg)!==360)out.push('different_observed_storey_orientation');
  for(const k of ['ifc_schema','unit_semantics_sha256','declared_role','mode','plane_z','band_bottom','band_top'])if(a[k]!==b[k])out.push('different_'+k);
  return out;
 }
 async function presentationState(parsed,s){
  const p=parsed.value,i=p.sheets.findIndex(x=>x.view_id===s.view_id),sr=dParse(parsed.sheetReports.get(i),true);
  const titleHash=await hash(enc.encode(parsed.fields.get('native_titleblock')));
  const v={paper:p.paper,scale:p.scale,palette_role:s.palette_role,sheet_metadata:s.sheet_metadata,template:p.native_template,titleblock_spec_sha256:titleHash,extent_m:s.extent_m,native_component:s.native_component,planned_paths:s.paths};
  const lex={paper:parsed.fields.get('paper'),scale:parsed.fields.get('scale'),palette_role:sr.fields.get('palette_role'),sheet_metadata:sr.fields.get('sheet_metadata'),template:parsed.fields.get('native_template'),titleblock_spec_sha256:JSON.stringify(titleHash),extent_m:sr.fields.get('extent_m'),native_component:sr.fields.get('native_component'),planned_paths:sr.fields.get('paths')};
  return {v,lex,sr};
 }
 function changedFields(a,b){const x=dParse(a,true).fields,y=dParse(b,true).fields;return [...new Set([...x.keys(),...y.keys()])].sort().filter(k=>x.get(k)!==y.get(k));}
 function labels(s,sr){
  return new Map((s.literal_tag_labels||[]).map((l,i)=>{
   const p=dParse(sr.labelReports.get(i),true);
   return [rowKey(l.occurrence),{value:{occurrence:l.occurrence,...Object.fromEntries(['tag','tag_utf8_sha256','placement','emitted_bbox_m','anchor_m','height_m'].map(k=>[k,l[k]]))},lex:p.fields}];
  }));
 }
 function expectedLabel(a,b){
  if(!a&&!b)return null;if(!a)return {status:'current_label_declaration_only',prior:null,current:b.value};if(!b)return {status:'prior_label_declaration_only',prior:a.value,current:null};
  const changed=['tag','tag_utf8_sha256','placement','emitted_bbox_m','anchor_m','height_m'].filter(k=>a.lex.get(k)!==b.lex.get(k));
  return {status:changed.length?'label_evidence_differs':'same_observed_label_evidence',changed_fields:changed,prior:a.value,current:b.value};
 }
 async function validateReport(raw,s,pairing,pairID){
  const parsed=dParse(decode(raw),true),r=parsed.value;
  need(dKeys(r,['schema','status','pairing_raw','pairing_declared_same_project_frame_no_transform','prior','current','view_pairs','unpaired_prior_view_ids','unpaired_current_view_ids','counts','current_draft_separate_generation_and_review_required',...flags,'limitations','report_sha256'])
   &&r.schema===schema&&r.status==='explicit_selected_revision_evidence_review_required'&&eq(r.pairing_raw,pairID)&&r.pairing_declared_same_project_frame_no_transform===true&&r.current_draft_separate_generation_and_review_required===true&&flags.every(k=>r[k]===false)
   &&hex(r.report_sha256)&&await hash(enc.encode(parsed.without('report_sha256')))===r.report_sha256);
  // Scope disclaimer cannot be replaced with authority, geometry or approval claims.
  need(eq(r.limitations,LIMITS));
  for(const k of SIDES){
   const p=sideData(s,k),pin=s.pins[k];
   const expected=Object.fromEntries(KEYS.map(f=>[f,['source','template'].includes(f)?pin[f]:id(pin[f])]));
   Object.assign(expected,{plan_schema:p.schema,plan_confirmation_sha256:p.confirmation_sha256,geometry_proof_sha256:p.geometry_proof.proof_sha256,exact_plan_reproduced:true});
   const {storey_placement_witness_sha256:w,...rest}=r[k];need(eq(rest,expected)&&(w===null||hex(w)));
  }
  const map=new Map(pairing.view_pairs.map(p=>[p.prior_view_id,p.current_view_id])),reverse=new Map(pairing.view_pairs.map(p=>[p.current_view_id,p.prior_view_id]));
  need(Array.isArray(r.view_pairs)&&r.view_pairs.length===pairing.view_pairs.length);
  const prior=sideData(s,'prior'),current=sideData(s,'current'),pi=s.invs.prior.value,ci=s.invs.current.value;
  const derivedUnit={},unitHash={},witnessRecords={prior:new Map(),current:new Map()},rowRaw=splitArray(parsed.fields.get('view_pairs'));
  for(const k of SIDES){unitHash[k]=await hash(enc.encode(s.invs[k].fields.get('unit_evidence')));derivedUnit[k]=await unitSemantics(s.invs[k]);}
  for(const [i,row] of r.view_pairs.entries()){
   const p=pairing.view_pairs[i],va=view(prior,p.prior_view_id),vb=view(current,p.current_view_id),sa=sheet(prior,p.prior_view_id),sb=sheet(current,p.current_view_id);
   need(keys(row,'prior_view_id current_view_id scope_status scope_abstention_reasons prior_scope current_scope prior_counts current_counts prior_excluded_identity_sha256 current_excluded_identity_sha256 excluded_geometry_compared presentation prior_label_count current_label_count prior_context_view_ids current_context_view_ids selected_comparison_performed selected_rows selected_status_counts context_comparison')&&row.prior_view_id===p.prior_view_id&&row.current_view_id===p.current_view_id
    &&row.excluded_geometry_compared===false&&eq(row.prior_counts,va.counts)&&eq(row.current_counts,vb.counts)&&row.prior_excluded_identity_sha256===va.excluded_identity_sha256&&row.current_excluded_identity_sha256===vb.excluded_identity_sha256
    &&eq(row.prior_context_view_ids,sa.context_view_ids)&&eq(row.current_context_view_ids,sb.context_view_ids)&&row.prior_label_count===(sa.literal_tag_labels||[]).length&&row.current_label_count===(sb.literal_tag_labels||[]).length);
   scopeKnown(row.prior_scope,prior,va.view,pi);scopeKnown(row.current_scope,current,vb.view,ci);
   const rp=dParse(rowRaw[i],true);
   for(const [k,sc] of [['prior',row.prior_scope],['current',row.current_scope]]){
    need(sc.unit_evidence_sha256===unitHash[k]&&sc.unit_semantics_sha256===derivedUnit[k],'Unidad semántica no reproduce inventario exacto.');
    const w=dParse(rp.fields.get(k+'_scope'),true).fields.get('storey_placement_witness'),records=witnessRecords[k],priorRecord=records.get(sc.storey.step_id);
    need(!priorRecord||priorRecord.raw===w&&eq(priorRecord.storey,sc.storey),'Distintas ubicaciones declaradas para un mismo nivel original.');
    records.set(sc.storey.step_id,{storey:sc.storey,raw:w});
   }
   const reasons=scopeReasons(row.prior_scope,row.current_scope),comparable=!reasons.length;
   need(eq(row.scope_abstention_reasons,reasons)&&row.selected_comparison_performed===comparable&&row.scope_status===(comparable?'explicit_scope_comparable_for_selected_endpoints':'comparison_abstained_scope'));
   const a=await presentationState(s.plans.prior,sa),b=await presentationState(s.plans.current,sb),changed=Object.keys(a.lex).filter(k=>a.lex[k]!==b.lex[k]);
   need(eq(row.presentation,{prior:a.v,current:b.v,changed_components:changed,sheet_metadata_changed_fields:changedFields(a.lex.sheet_metadata,b.lex.sheet_metadata),native_component_changed_fields:changedFields(a.lex.native_component,b.lex.native_component)}));
   if(!comparable){need(eq(row.selected_rows,[])&&eq(row.selected_status_counts,{}));continue;}
   const old=new Map(va.selected.map(x=>[rowKey(x),selected(x)])),next=new Map(vb.selected.map(x=>[rowKey(x),selected(x)])),expected=[...new Set([...old.keys(),...next.keys()])].sort();
   const la=labels(sa,a.sr),lb=labels(sb,b.sr),counts={};
   need(Array.isArray(row.selected_rows)&&row.selected_rows.length===expected.length);
   for(const [j,x] of row.selected_rows.entries()){
    const k=expected[j],pa=old.get(k)||null,pb=next.get(k)||null,who=pa||pb,[status,performed]=expectedStatus(pa,pb),label=expectedLabel(la.get(k),lb.get(k));
    const fields={guid:who.guid,type:who.type,prior:pa,current:pb,status,endpoint_comparison_performed:performed};
    if(!pa||!pb)fields.other_inventory=otherInventory(pa?ci:pi,who.guid,who.type);
    if(label)fields.label_observation=label;
    need(eq(x,fields));counts[status]=(counts[status]||0)+1;
   }
   need(eq(row.selected_status_counts,counts));
  }
  for(const k of SIDES){
   const records=[...witnessRecords[k].values()].sort((a,b)=>a.storey.step_id-b.storey.step_id),digest=r[k].storey_placement_witness_sha256;
   need(digest!==null||records.every(x=>x.raw==='null'),'Ubicación explícita sin huella de comprobación.');
   if(records.every(x=>x.raw!=='null')){
    const storeys='['+records.map(x=>canonicalFields(new Map([['guid',JSON.stringify(x.storey.guid)],['step_id',String(x.storey.step_id)],['placement',x.raw]]))).join(',')+']';
    const body=canonicalFields(new Map([['schema',JSON.stringify('mixed-native-storey-placement-witness/v1')],['source',s.invs[k].fields.get('source')],['ifc_schema',s.invs[k].fields.get('ifc_schema')],['unit_evidence_sha256',JSON.stringify(unitHash[k])],['storeys',storeys],['geometry_evaluated','false'],['alignment_verified','false']]));
    need(await hash(enc.encode(body))===digest,'Huella de ubicación explícita completa no coincide.');
   }
   // Null rows retain abstention. The report omits their worker status,
   // so mixed explicit/null witnesses do not claim a full digest replay.
  }
  const unpairedA=prior.sheets.map(s=>s.view_id).filter(v=>!map.has(v)).sort(),unpairedB=current.sheets.map(s=>s.view_id).filter(v=>!reverse.has(v)).sort();
  need(eq(r.unpaired_prior_view_ids,unpairedA)&&eq(r.unpaired_current_view_ids,unpairedB));
  const by=new Map(r.view_pairs.map(x=>[x.prior_view_id,x]));
  for(const row of r.view_pairs){
   const a=row.prior_context_view_ids,b=row.current_context_view_ids,oa=a.filter(v=>!map.has(v)),ob=b.filter(v=>!reverse.has(v)),mapped=a.filter(v=>map.has(v)).map(v=>map.get(v)),observed=a.filter(v=>map.has(v)&&b.includes(map.get(v))).map(v=>({prior_view_id:v,current_view_id:map.get(v),scope_status:by.get(v).scope_status,selected_status_counts:by.get(v).selected_status_counts}));
   need(eq(row.context_comparison,{status:oa.length||ob.length?'context_pairing_incomplete':eq(mapped,b)?'same_declared_context_pairing_order':'declared_context_pairing_order_or_selection_changed',prior_unpaired_context_view_ids:oa,current_unpaired_context_view_ids:ob,paired_context_observations:observed,any_paired_context_scope_abstained:observed.some(v=>v.scope_status==='comparison_abstained_scope'),context_sheet_content_equivalence_verified:false}));
  }
  const count=r.view_pairs.filter(x=>x.selected_comparison_performed).length;
  need(eq(r.counts,{paired_views:r.view_pairs.length,comparable_selected_scope_pairs:count,scope_abstained_pairs:r.view_pairs.length-count,unpaired_prior_views:unpairedA.length,unpaired_current_views:unpairedB.length}));
  return r;
 }
 // Presentation only, after validateReport and exact current selection
 // checks. No source matching, new interpretation, or review state.
 const reasonText={
  different_explicit_frame_declaration:'Distinta declaración explícita del marco de proyecto',
  different_authored_storey_guid:'Distinto GUID de nivel original',
  storey_origin_unverified:'Origen del nivel no verificable',
  different_observed_storey_origin:'Distinto origen observado del nivel',
  storey_orientation_unverified:'Orientación del nivel no verificable',
  different_observed_storey_orientation:'Distinta orientación observada del nivel',
  different_ifc_schema:'Distinto esquema IFC',
  different_unit_semantics_sha256:'Distinta semántica de unidades IFC',
  different_declared_role:'Distinto rol declarado',
  different_mode:'Distinto modo de vista',
  different_plane_z:'Distinto plano Z declarado',
  different_band_bottom:'Distinto límite inferior de banda',
  different_band_top:'Distinto límite superior de banda'
 };
 const componentText={paper:'Papel',scale:'Escala',palette_role:'Rol de presentación',sheet_metadata:'Metadatos de lámina',template:'Plantilla exacta',titleblock_spec_sha256:'Especificación de viñeta',extent_m:'Extensión prevista',native_component:'Componente nativo',planned_paths:'Rutas previstas'};
 const metadataText={project_code:'Código de proyecto',project_title:'Título del proyecto',office:'Oficina',purpose:'Propósito',sheet_id:'Código de lámina',title:'Título',revision:'Revisión',date:'Fecha',prepared_by:'Preparado por',discipline:'Especialidad',level:'Nivel'};
 const labelText={tag:'Tag literal',tag_utf8_sha256:'Huella del Tag',placement:'Modo/posición declarada',emitted_bbox_m:'Caja emitida',anchor_m:'Ancla (m)',height_m:'Altura (m)'};
 const contextText={context_pairing_incomplete:'Emparejamiento del contexto incompleto',same_declared_context_pairing_order:'Mismo orden de pares de contexto declarados',declared_context_pairing_order_or_selection_changed:'Cambió la selección u orden de pares de contexto declarados'};
 const statusText={same_observed_selected_endpoints:'Extremos observados iguales',changed_observed_selected_endpoints:'Extremos observados distintos',omission_to_emitted:'Omisión → emisión',emitted_to_omission:'Emisión → omisión',both_omitted_reason_changed:'Omitidas en ambos · motivo distinto',both_omitted_same_reason:'Omitidas en ambos · mismo motivo',prior_selection_only:'Sólo seleccionadas antes',current_selection_only:'Sólo seleccionadas ahora'};
 const tagStatusText={same_observed_label_evidence:'evidencia de Tag igual',label_evidence_differs:'evidencia de Tag distinta',prior_label_declaration_only:'Tag sólo declarado antes',current_label_declaration_only:'Tag sólo declarado ahora'};
 const displayCount=x=>Number.isSafeInteger(x)&&x>=0?String(x):'no informado';
 const list=x=>x.length?x.join(', '):'ninguno';
 const value=x=>x===undefined||x===null?'no declarado':typeof x==='string'||typeof x==='number'||typeof x==='boolean'?String(x):JSON.stringify(x);
 function add(parent,tag,text,cls){const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;parent.append(e);return e;}
 function countLine(c){return displayCount(c.selected_occurrences)+' seleccionadas · '+displayCount(c.emitted_occurrences)+' emitidas · '+displayCount(c.omitted_occurrences)+' omitidas · '+displayCount(c.excluded_nonopening_occurrences)+' excluidas · '+displayCount(c.selected_segments)+' segmentos seleccionados';}
 function renderReport(r,raw,digest){
  $('mr-summary').textContent=r.counts.paired_views+' pares declarados · '+r.counts.comparable_selected_scope_pairs+' comparables para extremos seleccionados · '+r.counts.scope_abstained_pairs+' abstenciones · '+r.counts.unpaired_prior_views+' anteriores y '+r.counts.unpaired_current_views+' vigentes sin par. Sin equivalencia visual, aprobación o reemisión.';
  $('mr-report-sha').textContent='SHA-256 informe exacto: '+digest;
  $('mr-review-handoff-status').textContent=r.counts.unpaired_prior_views||r.counts.unpaired_current_views?'Pares incompletos: este registro es sólo de comparación. El paquete histórico/actual exige todos los pares uno a uno; vuelve a declarar y comparar si corresponde.':'Pares completos: puedes conservar el JSON exacto de pares para preparar una solicitud de revisión histórica/actual en el CLI local. Todavía no hay elección de origen ni elegibilidad confirmada.';
  $('mr-unpaired').textContent='Vistas sin par declarado · anterior: '+list(r.unpaired_prior_view_ids)+' · vigente: '+list(r.unpaired_current_view_ids)+'. No se compararon; no implica adición ni retiro.';
  const root=$('mr-pair-results');root.replaceChildren();
  for(const row of r.view_pairs){
   const comparable=row.selected_comparison_performed,card=document.createElement('details');card.open=true;card.className='mr-view-card';root.append(card);
   add(card,'summary','Vista '+row.prior_view_id+' → '+row.current_view_id+' · '+(comparable?'Comparación acotada a extremos seleccionados':'Abstención por alcance'),!comparable?'mr-abstained':'');
   const body=document.createElement('div');card.append(body);
   if(!comparable){
    add(body,'p','No se compararon extremos ni Tags por ocurrencia en este par. Motivos: '+row.scope_abstention_reasons.map(k=>(reasonText[k]||k)+' ('+k+')').join('; ')+'.','warning');
   }else add(body,'p','Ámbito declarado comparable sólo para extremos 2D de ocurrencias seleccionadas. No prueba marco común, igualdad del modelo ni de la lámina.');
   add(body,'p','Anterior: '+countLine(row.prior_counts));
   add(body,'p','Vigente: '+countLine(row.current_counts));
   add(body,'p','Geometría de las ocurrencias excluidas no comparada. Igual cantidad o motivo de omisión no prueba geometría igual.');
   if(comparable){
    add(body,'h4','Ocurrencias seleccionadas · comparación');
    const c=row.selected_status_counts;
    add(body,'p',statusText.same_observed_selected_endpoints+': '+displayCount(c.same_observed_selected_endpoints??0)+' · '+statusText.changed_observed_selected_endpoints+': '+displayCount(c.changed_observed_selected_endpoints??0));
    add(body,'p',['omission_to_emitted','emitted_to_omission','both_omitted_reason_changed','both_omitted_same_reason'].map(k=>statusText[k]+': '+displayCount(c[k]??0)).join(' · ')+'. Sin comparación de extremos en estas omisiones.');
    add(body,'p',['prior_selection_only','current_selection_only'].map(k=>statusText[k]+': '+displayCount(c[k]??0)).join(' · ')+'. Diferencia de selección, no elemento agregado o eliminado del modelo.');
   }
   add(body,'h4','Tags literales');
   const observations=row.selected_rows.filter(x=>x.label_observation),counts={};
   for(const x of observations){const k=x.label_observation.status;counts[k]=(counts[k]||0)+1;}
   add(body,'p','Declarados en los planes: anterior '+displayCount(row.prior_label_count)+' · vigente '+displayCount(row.current_label_count)+'. '+(comparable?Object.keys(tagStatusText).map(k=>tagStatusText[k]+': '+displayCount(counts[k]??0)).join(' · ')+'. No prueba visibilidad ni impresión.':'No hubo comparación de Tags por ocurrencia debido a la abstención.'));
   const changedLabels=observations.filter(x=>x.label_observation.status!=='same_observed_label_evidence');
   if(changedLabels.length){const detail=document.createElement('details');body.append(detail);add(detail,'summary','Ver diferencias de evidencia de Tag ('+changedLabels.length+')');
    for(const x of changedLabels){const o=x.label_observation;add(detail,'p',x.guid+' · '+x.type+' · '+tagStatusText[o.status]+': '+value(o.prior?.tag)+' → '+value(o.current?.tag)+(o.changed_fields?.length?' · campos distintos: '+o.changed_fields.map(k=>labelText[k]||k).join(', '):''));}
   }
   add(body,'h4','Contexto declarado');const ctx=row.context_comparison;
   add(body,'p',(contextText[ctx.status]||ctx.status)+' · anterior: '+list(row.prior_context_view_ids)+' · vigente: '+list(row.current_context_view_ids)+'.');
   if(ctx.prior_unpaired_context_view_ids.length||ctx.current_unpaired_context_view_ids.length)add(body,'p','Contexto sin par · anterior: '+list(ctx.prior_unpaired_context_view_ids)+' · vigente: '+list(ctx.current_unpaired_context_view_ids)+'.','warning');
   if(ctx.any_paired_context_scope_abstained)add(body,'p','Al menos un par de vistas de contexto también se abstuvo.','warning');
   add(body,'p','El contexto no verifica equivalencia de contenido de la lámina.');
   add(body,'h4','Lámina y presentación declaradas');
   const p=row.presentation,a=p.prior,b=p.current;
   add(body,'p','Anterior: '+value(a.sheet_metadata.sheet_id)+' · REV '+value(a.sheet_metadata.revision)+' · '+value(a.paper)+' / 1:'+value(a.scale)+' · '+value(a.palette_role));
   add(body,'p','Vigente: '+value(b.sheet_metadata.sheet_id)+' · REV '+value(b.sheet_metadata.revision)+' · '+value(b.paper)+' / 1:'+value(b.scale)+' · '+value(b.palette_role));
   add(body,'p','Componentes distintos: '+(p.changed_components.length?p.changed_components.map(k=>componentText[k]||k).join(', '):'ninguno observado')+'. No compara los bytes del dibujo.');
   if(p.sheet_metadata_changed_fields.length){const detail=document.createElement('details');body.append(detail);add(detail,'summary','Ver campos de lámina distintos ('+p.sheet_metadata_changed_fields.length+')');for(const k of p.sheet_metadata_changed_fields)add(detail,'p',(metadataText[k]||k)+': '+value(a.sheet_metadata[k])+' → '+value(b.sheet_metadata[k]));}
   if(p.native_component_changed_fields.length)add(body,'p','Campos distintos del componente nativo: '+p.native_component_changed_fields.join(', ')+'.');
  }
  $('mr-raw').textContent=decode(raw);
 }
 async function run(){
  if(!state||pendingBatch||batchBusy||busy||otherBusy()||!access||!$('mr-frame').checked)return;
  const s=state,pairs=[...$('mr-pairs').querySelectorAll('select')].filter(x=>x.value).map(x=>({prior_view_id:x.dataset.prior,current_view_id:x.value}));
  if(!pairs.length||new Set(pairs.map(x=>x.current_view_id)).size!==pairs.length)return;
  const now=++revision,c=new AbortController();abort=c;busy=true;setBusy(true);clearReport();$('mr-error').textContent='';$('mr-operation').textContent='Reproduciendo los dos planes originales de forma secuencial…';refresh();
  try{
   const pairing={schema:'mixed-native-plan-pairing/v1',prior_plan:id(s.pins.prior.plan),current_plan:id(s.pins.current.plan),confirm_same_project_frame_no_transform:true,view_pairs:pairs};
   const pr=enc.encode(stable(pairing)),pairID={bytes:pr.byteLength,sha256:await hash(pr)};
   const meta=enc.encode(stable({schema:'local-mixed-revision-inputs/v1',prior:s.pins.prior,current:s.pins.current,pairing_raw:pairID}));
   need(meta.byteLength<=16*1024&&pr.byteLength<=32*1024&&s.total+meta.byteLength+pr.byteLength<=CAP,'Entradas superan 32 MiB; usa CLI.');
   if(now!==revision)return;
   const body=new Blob([meta,pr,...SIDES.flatMap(k=>KEYS.map(f=>s.chosen[k][f]))],{type:'application/octet-stream'});
   const response=await fetch('/mixed-plan-revision',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/octet-stream','X-Mixed-Revision-Meta-Length':String(meta.byteLength)},body,signal:c.signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
   const raw=await readBounded(response,response.ok?REPORT:65536,c.signal);
   if(!response.ok){let msg='Comparación local no disponible.';try{msg=JSON.parse(decode(raw)).detail||msg;}catch{}throw Error(msg);}
   const r=await validateReport(raw,s,pairing,pairID);
   const digest=await hash(raw);if(now!==revision||c.signal.aborted)return;
   renderReport(r,raw,digest);result=raw;resultPairing=Uint8Array.from(pr);$('mr-result').hidden=false;
  }catch(e){if(now===revision&&!c.signal.aborted){clearReport();$('mr-error').textContent=e.message;}}
  finally{if(now===revision){busy=false;abort=null;setBusy(false);$('mr-operation').textContent='';refresh();}}
 }
 $('mr-frame').addEventListener('change',()=>invalidate(false));$('mr-compare').addEventListener('click',run);$('mr-cancel').addEventListener('click',()=>invalidate(false));
 $('mr-download').addEventListener('click',()=>{if(result&&!busy&&!otherBusy())download(result,'registro-revision-vistas.json','application/json');});
 $('mr-download-pairing').addEventListener('click',()=>{if(result&&resultPairing&&!busy&&!otherBusy())download(resultPairing,'pares-revision-vistas.json','application/json');});
 addInputs();refresh();return {refresh,canPrepareCurrent,prepareCurrent};
};
