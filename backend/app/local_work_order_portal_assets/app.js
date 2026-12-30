'use strict';
(()=>{
 const $=id=>document.getElementById(id),MiB=1024*1024,MAX_ORDER=512*1024,MAX_SOURCES=32*MiB,MAX_PLAN=16*MiB,MAX_PACKAGE=42*MiB,MAX_RECEIPT=64*1024;
 const token=location.hash.slice(1),access=/^[A-Za-z0-9_-]{43}$/.test(token)&&location.hostname==='127.0.0.1'&&location.protocol==='http:'&&!!crypto.subtle&&!navigator.serviceWorker?.controller;
 history.replaceState(null,'','/'); // remove token from current address-bar/history entry; not a telemetry erasure promise
 $('access').textContent=access?'Enlace de sesión cargado en esta pestaña. El operador verifica el acceso al preparar el plan.':'Sesión local no habilitada. Usa un perfil limpio sin service worker en este origen y abre el enlace impreso por el operador.';
 const enc=new TextEncoder(),decode=x=>new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(x);
 const hash=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('');
 const stable=x=>Array.isArray(x)?'['+x.map(stable).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}':JSON.stringify(x);
 const eq=(a,b)=>stable(a)===stable(b),check=(ok,m)=>{if(!ok)throw Error(m);};
 const hex=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s),name=s=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,135}$/.test(s)&&!s.endsWith('\n');
 let orderFile=null,sourceFiles=[],selection=null,plan=null,result=null,epoch=0,abort=null,busy=false,runnerFromComposer=false;
 let composeBusy=false,drawingBusy=false,drawingComposeBusy=false,dcUI=null,mixedBusy=false,mixedComposeBusy=false,mcUI=null,revisionBusy=false,revisionUI=null;let mButtons=()=>{},readinessButtons=()=>{},readinessBusy=false;
 const stepNames={literal_closure:'Cierre literal',drawing_metadata:'Metadatos de láminas (no contenido)',declared_sheet_links:'Vínculos declarados',manual_native_obligations:'Obligaciones nativas manuales',human_drawing_content_review:'Revisión humana de contenido'};
 const states={ready_for_exact_derivative_confirmation:'Listo para revisar/confirmar derivados exactos',blocked:'Bloqueado',metadata_ready_only:'Sólo metadatos coinciden',ready_for_human_drawing_review:'Vínculos preparados para revisión humana',none_declared:'Ninguna obligación declarada',manual_required:'Revisión humana obligatoria'};
 function buttons(){const ready=access&&!!selection&&!busy&&!composeBusy&&!drawingBusy&&!drawingComposeBusy&&!mixedBusy&&!readinessBusy&&!mixedComposeBusy&&!revisionBusy;$('prepare').disabled=!ready;$('execute').disabled=!ready||!plan||plan.report.status!=='ready_for_exact_derivative_confirmation'||!$('confirm').checked;dButtons();dcUI?.refresh();mButtons();readinessButtons();mcUI?.refresh();revisionUI?.refresh();}
 function invalidate(){epoch++;abort?.abort();abort=null;busy=false;selection=null;plan=null;result=null;$('plan-section').hidden=true;$('result-section').hidden=true;$('confirm').checked=false;$('error').textContent='';$('operation').textContent='';$('source-status').textContent='';$('inventory').textContent='';buttons();}
 function entries(order){
  check(order&&order.schema==='documentary-work-order/v1'&&order.sources&&Array.isArray(order.sources.closure)&&Array.isArray(order.sources.sheets)&&Array.isArray(order.manual_obligations),'La orden no tiene el esquema explícito admitido.');
  const s=order.sources,e=[...s.closure,...s.sheets,s.register,s.bindings,s.change_sheet_mapping,...order.manual_obligations.map(x=>x.source)];
  check(e.length>0&&e.length<=31&&e.every(r=>r&&name(r.name)&&Number.isSafeInteger(r.bytes)&&r.bytes>0&&hex(r.sha256))&&new Set(e.map(r=>r.name.toLowerCase())).size===e.length&&new Set(e.map(r=>r.sha256)).size===e.length,'Inventario de orden inválido, duplicado o ambiguo.');
  check(e.reduce((n,r)=>n+r.bytes,0)<=MAX_SOURCES,'Fuentes superan 32 MiB del portal; usa el operador CLI con sus límites.');return e;
 }
 async function readSelection(){
  const now=epoch;if(!access||!orderFile)return;try{
   check(orderFile.size>0&&orderFile.size<=MAX_ORDER,'Orden JSON fuera de 512 KiB.');const raw=await orderFile.arrayBuffer();check(raw.byteLength===orderFile.size,'Orden cambió durante lectura.');const order=JSON.parse(decode(raw)),es=entries(order),ordSha=await hash(raw);if(now!==epoch)return;
   $('inventory').textContent=es.map(e=>`${e.name} · ${e.bytes} bytes\nSHA ${e.sha256}`).join('\n');
   if(!sourceFiles.length){$('source-status').textContent='Selecciona todos los originales enumerados.';return;}
   check(sourceFiles.length===es.length&&new Set(sourceFiles.map(f=>f.name)).size===sourceFiles.length,'Selecciona exactamente los archivos declarados, sin extras ni duplicados.');
   const map=new Map(sourceFiles.map(f=>[f.name,f]));
   for(const e of es){const f=map.get(e.name);check(f&&f.size===e.bytes,'Nombre/tamaño distinto: '+e.name);const bytes=await f.arrayBuffer();const sha=await hash(bytes);if(now!==epoch)return;check(bytes.byteLength===e.bytes&&sha===e.sha256,'Bytes SHA distintos: '+e.name);}
   if(now!==epoch)return;selection={order,raw,ordSha,entries:es,files:es.map(e=>map.get(e.name))};$('source-status').textContent=(runnerFromComposer?'Orden compuesta seleccionada. ':'')+'Originales seleccionados: '+es.length+' archivos con SHA y tamaño exactos. Aún no analizados por el operador.';buttons();
  }catch(e){if(now===epoch){$('error').textContent=e.message;selection=null;buttons();}}
 }
 $('order').addEventListener('change',e=>{runnerFromComposer=false;orderFile=e.target.files[0]||null;e.target.value='';sourceFiles=[];$('sources').value='';invalidate();readSelection();});
 $('sources').addEventListener('change',e=>{runnerFromComposer=false;sourceFiles=Array.from(e.target.files);e.target.value='';invalidate();readSelection();});
 async function readBounded(response,cap,signal){const reader=response.body.getReader();let size=0,parts=[];try{for(;;){if(signal.aborted)throw Error('Selección cambió.');const {done,value}=await reader.read();if(done)break;size+=value.byteLength;check(size<=cap,'Respuesta excede límite del operador.');parts.push(value);}}finally{await reader.cancel().catch(()=>{});reader.releaseLock();}const out=new Uint8Array(size);let i=0;for(const p of parts){out.set(p,i);i+=p.byteLength;}return out;}
 async function post(mode,selected,prior,signal){
  const hdr={'Authorization':'Bearer '+token,'Content-Type':'application/octet-stream','X-Order-Length':String(selected.raw.byteLength)};
  const parts=[selected.raw,...selected.files];
  if(prior){hdr['X-Plan-Length']=String(prior.raw.byteLength);hdr['X-Confirmation-SHA256']=prior.report.confirmation_sha256;parts.push(prior.raw);}
  const resp=await fetch('/'+mode,{method:'POST',headers:hdr,body:new Blob(parts,{type:'application/octet-stream'}),signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
  const out=await readBounded(resp,resp.ok?(mode==='plan'?MAX_PLAN:MAX_PACKAGE+MAX_RECEIPT+4):65536,signal);
  if(!resp.ok){let detail='No se pudo comprobar la orden local.';try{detail=JSON.parse(decode(out)).detail||detail;}catch{}throw Error(detail);}return out;
 }
 async function validatePlan(raw,s){
  const text=decode(raw),r=JSON.parse(text),prefix=/^\{"confirmation_sha256":"([a-f0-9]{64})",/.exec(text);
  check(prefix&&prefix[1]===r.confirmation_sha256&&await hash(enc.encode('{'+text.slice(prefix[0].length)))===prefix[1],'Digest del plan exacto no coincide.');
  check(r.schema==='documentary-work-order-plan/v1'&&r.work_order_id===s.order.work_order_id&&eq(r.work_order_raw,{bytes:s.raw.byteLength,sha256:s.ordSha})&&eq(r.sources,s.order.sources)&&eq(r.manual_obligations,s.order.manual_obligations)&&['ready_for_exact_derivative_confirmation','blocked_manual_review_required'].includes(r.status)&&['derivative_written','original_modified','professional_approval','drawing_content_reviewed','submission_performed'].every(k=>r[k]===false),'Plan no coincide con la orden o afirma un alcance no permitido.');
  check(r.steps&&Object.keys(r.steps).length===Object.keys(stepNames).length&&Object.keys(stepNames).every(k=>r.steps[k]&&Object.hasOwn(states,r.steps[k].state))&&r.steps.human_drawing_content_review.state==='manual_required','Pasos de plan incompletos.');
  const ready=r.steps.literal_closure.state==='ready_for_exact_derivative_confirmation'&&r.steps.drawing_metadata.state==='metadata_ready_only'&&r.steps.declared_sheet_links.state==='ready_for_human_drawing_review'&&r.steps.manual_native_obligations.state==='none_declared'&&s.order.manual_obligations.length===0;
  check((r.status==='ready_for_exact_derivative_confirmation')===ready,'Estado de plan contradice sus bloqueos.');
  return {raw,report:r,sha:await hash(raw),text};
 }
 function showPlan(p){
  $('plan-section').hidden=false;$('confirm').checked=false;$('plan-status').textContent=p.report.status==='ready_for_exact_derivative_confirmation'?'Plan listo para revisión explícita. No se ha escrito ninguna copia.':'Plan bloqueado: no se permite generar paquete combinado.';
  $('plan-status').className=p.report.status==='blocked_manual_review_required'?'warning':'';$('plan-json').textContent=p.text;
  $('steps').replaceChildren();for(const [key,label] of Object.entries(stepNames)){const st=p.report.steps[key],d=document.createElement('div');d.className='step'+(['blocked','manual_required'].includes(st.state)?' warning':'');const title=document.createElement('strong');title.textContent=label+': '+states[st.state];d.append(title);
    for(const b of (st.report?.blockers||st.blockers||[]).slice(0,10)){const row=document.createElement('p');row.textContent=b.reason||'Bloqueo declarado';d.append(row);}if(st.reason){const row=document.createElement('p');row.textContent=st.reason;d.append(row);}
    for(const o of (st.obligations||[])){const row=document.createElement('p');row.textContent=o.role+' · '+o.source.name+' · '+o.reason;d.append(row);}
    const proposals=st.report?.proposals||[];for(const q of proposals.slice(0,12)){const row=document.createElement('p');row.textContent=q.file+' · '+q.canonical_id+' / '+q.field+': '+q.observed+' → '+q.new;d.append(row);}if(proposals.length>12){const row=document.createElement('p');row.textContent='Más propuestas en el JSON exacto.';d.append(row);}$('steps').append(d);}
  $('confirm-hash').textContent='Confirmación del plan SHA-256: '+p.report.confirmation_sha256;$('confirm-label').hidden=p.report.status!=='ready_for_exact_derivative_confirmation';buttons();
 }
 async function validateResult(raw,s,p){
  check(raw.length>4,'Paquete de respuesta incompleto.');const n=new DataView(raw.buffer,raw.byteOffset,4).getUint32(0);check(n>0&&n<=MAX_RECEIPT&&raw.length>4+n&&raw.length-4-n<=MAX_PACKAGE,'Longitudes de paquete contradictorias.');
  const receipt=raw.slice(4,4+n),zip=raw.slice(4+n),r=JSON.parse(decode(receipt)),{run_sha256,...body}=r;
  check(hex(run_sha256)&&await hash(enc.encode(stable(body)))===run_sha256&&r.schema==='documentary-work-order-run/v1'&&r.status==='human_drawing_review_required'&&r.work_order_id===s.order.work_order_id&&eq(r.work_order_raw,{bytes:s.raw.byteLength,sha256:s.ordSha})&&eq(r.plan_file,{bytes:p.raw.byteLength,sha256:p.sha})&&r.confirmation_sha256===p.report.confirmation_sha256&&eq(r.package,{bytes:zip.byteLength,sha256:await hash(zip)})&&['original_modified','professional_approval','drawing_content_reviewed','submission_performed'].every(k=>r[k]===false)&&r.counts?.drawing_content_reviewed===0&&r.counts?.blockers===0,'Recibo o paquete no coincide con la confirmación exacta.');
  return {receipt,zip,r};
 }
 async function run(mode){
  if(!selection||busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||mixedComposeBusy||revisionBusy||!access)return;if(mode==='execute'&&(!plan||plan.report.status!=='ready_for_exact_derivative_confirmation'||!$('confirm').checked))return;
  const s=selection,p=mode==='execute'?plan:null,v=++epoch,c=new AbortController();abort=c;busy=true;result=null;$('result-section').hidden=true;$('error').textContent='';$('operation').textContent=mode==='plan'?'Preparando plan exacto de sólo lectura…':'Reproduciendo el plan y preparando el paquete para revisión humana…';if(mode==='plan'){plan=null;$('plan-section').hidden=true;}$('confirm').checked=false;buttons();cButtons();
  try{const raw=await post(mode,s,p,c.signal);if(v!==epoch)return;if(mode==='plan'){const checked=await validatePlan(raw,s);if(v!==epoch)return;plan=checked;showPlan(plan);}else{const checked=await validateResult(raw,s,p);if(v!==epoch)return;result=checked;$('result-section').hidden=false;$('result-summary').textContent='ZIP SHA-256: '+result.r.package.sha256+'\nExpediente: '+result.r.ledger_manifest_sha256+'\nCambios: '+result.r.counts.changes+' · vínculos: '+result.r.counts.sheet_links+' · contenido revisado: 0\nRecibo SHA-256: '+result.r.run_sha256;}}
  catch(e){if(v===epoch&&!c.signal.aborted)$('error').textContent=e.message;}finally{if(v===epoch){busy=false;abort=null;$('operation').textContent='';buttons();cButtons();}}
 }
 function download(raw,filename,type){if(!raw)return;const url=URL.createObjectURL(new Blob([raw],{type})),a=document.createElement('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}

 // Optional composition inputs: no inference beyond exact mapping names
 // already declared in the selected config. Every other role/source is chosen.
 const CCAP=512*1024,GCAP=64*1024,SCAP=64*1024,PCAP=32*1024,CPREVIEW=MiB;
 let cClosure=null,cGate=null,cFiles=[],cDecl=null,cEpoch=0,cAbort=null,cPreview=null,cOrder=null,cClosureTicket=0,cGateTicket=0;
 const roles=['schedule','boq','spec_register','native_dxf'];
 function cButtons(){
  $('compose-preview-button').disabled=!access||busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||mixedComposeBusy||revisionBusy||!cClosure||!cGate||!cFiles.length||!cDecl||!$('compose-current-declared').checked||!$('compose-manual-declared').checked;
  $('compose-button').disabled=!access||busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||mixedComposeBusy||revisionBusy||!cPreview||!$('compose-confirm').checked;
  $('compose-use-order').disabled=!cOrder||busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||mixedComposeBusy||revisionBusy;buttons();dButtons();mButtons();mcUI?.refresh();readinessButtons();
 }
 function cInvalidate(resetDeclarations=true){
  cEpoch++;cAbort?.abort();cAbort=null;composeBusy=false;cPreview=null;cOrder=null;$('compose-preview-section').hidden=true;$('compose-result').hidden=true;$('compose-confirm').checked=false;$('compose-error').textContent='';$('compose-operation').textContent='';
  if(resetDeclarations){$('compose-current-declared').checked=false;$('compose-manual-declared').checked=false;}
  if(runnerFromComposer){runnerFromComposer=false;orderFile=null;sourceFiles=[];$('order').value='';$('sources').value='';invalidate();}
  cButtons();
 }
 const cRoleNames=()=>cDecl?Object.keys(cDecl.mappings):[];
 function choice(select,values,blank='Elige explícitamente'){
  select.replaceChildren();const none=document.createElement('option');none.value='';none.textContent=blank;select.append(none);for(const value of values){const o=document.createElement('option');o.value=value;o.textContent=value;select.append(o);}
 }
 function cRefreshChoices(){
  const excluded=new Set(cRoleNames()),names=cFiles.map(f=>f.name);$('compose-files').textContent=names.length+' archivos seleccionados: '+names.join(' · ');
  $('compose-sheets').replaceChildren();for(const n of names.filter(n=>/\.(pdf|dxf)$/i.test(n)&&!excluded.has(n))){const label=document.createElement('label'),x=document.createElement('input');x.type='checkbox';x.value=n;x.dataset.sheet='yes';x.addEventListener('change',()=>cInvalidate());label.append(x,document.createTextNode(' '+n));$('compose-sheets').append(label);}
  const csvs=names.filter(n=>/\.csv$/i.test(n)&&!excluded.has(n));for(const id of ['compose-register','compose-bindings','compose-mapping'])choice($(id),csvs,'Elige CSV explícito');
  $('compose-manual').replaceChildren();
 }
 async function cReadClosure(f){
  const v=++cClosureTicket;try{
   check(f&&f.size>0&&f.size<=CCAP,'Configuración de cierre fuera de 512 KiB.');const b=await f.arrayBuffer(),d=JSON.parse(decode(b));
   check(b.byteLength===f.size&&d&&Object.keys(d).length===2&&d.contract&&typeof d.mappings==='object'&&!Array.isArray(d.mappings)&&d.mappings&&Object.keys(d.mappings).length>0,'Usa el JSON exacto contract,mappings. No se acepta un recibo anterior.');
   if(v!==cClosureTicket)return;cClosure={file:f,raw:b};cDecl=d;$('compose-declared').textContent='Nombres y roles ya DECLARADOS en configuración (no inferidos):\n'+Object.entries(d.mappings).map(([n,m])=>n+' · '+m.role).join('\n')+'\nResponsable declarado en el archivo: '+d.contract.approved_by+'\nReferencia declarada en el archivo: '+d.contract.approval_ref+'\nEscribe de nuevo los datos actuales; no se heredan.';cRefreshChoices();cButtons();
  }catch(e){if(v===cClosureTicket){$('compose-error').textContent=e.message;cClosure=null;cDecl=null;cRefreshChoices();cButtons();}}
 }
 async function cReadGate(f){const v=++cGateTicket;try{check(f&&f.size>0&&f.size<=GCAP,'Configuración de viñeta fuera de 64 KiB.');const b=await f.arrayBuffer();check(b.byteLength===f.size,'Configuración cambió durante lectura.');JSON.parse(decode(b));if(v!==cGateTicket)return;cGate={file:f,raw:b};cButtons();}catch(e){if(v===cGateTicket){$('compose-error').textContent=e.message;cGate=null;cButtons();}}}
 $('compose-closure').addEventListener('change',e=>{const f=e.target.files[0];e.target.value='';cInvalidate();cClosure=null;cDecl=null;$('compose-declared').textContent='';$('compose-actor').value='';$('compose-reference').value='';cRefreshChoices();cReadClosure(f);});
 $('compose-gate').addEventListener('change',e=>{const f=e.target.files[0];e.target.value='';cInvalidate();cGate=null;cReadGate(f);});
 $('compose-sources').addEventListener('change',e=>{cFiles=Array.from(e.target.files);e.target.value='';cInvalidate();cRefreshChoices();cButtons();});
 for(const id of ['compose-id','compose-purpose','compose-actor','compose-reference','compose-register','compose-bindings','compose-mapping'])$(id).addEventListener('input',()=>cInvalidate());
 for(const id of ['compose-current-declared','compose-manual-declared'])$(id).addEventListener('change',()=>cInvalidate(false));
 $('compose-confirm').addEventListener('change',cButtons);
 function addObligation(){
  if($('compose-manual').children.length>=4)return;cInvalidate();const box=document.createElement('fieldset');box.dataset.obligation='yes';const legend=document.createElement('legend');legend.textContent='Obligación manual '+($('compose-manual').children.length+1);box.append(legend);
  const controls=[['role','Rol declarado pendiente','select'],['source','Fuente nativa pendiente','select'],['declaration_reference','Referencia explícita de obligación','input'],['reason','Razón de obligación pendiente','input']];
  for(const [key,label,tag] of controls){const l=document.createElement('label');l.textContent=label+' ';const input=document.createElement(tag);input.dataset.key=key;if(key==='role')choice(input,roles);else if(key==='source')choice(input,cFiles.map(f=>f.name).filter(n=>/\.(xlsx|docx|dxf)$/i.test(n)&&!cRoleNames().includes(n)));else input.maxLength=256;input.addEventListener('input',()=>cInvalidate());l.append(input);box.append(l);}
  const remove=document.createElement('button');remove.type='button';remove.textContent='Quitar obligación explícita';remove.addEventListener('click',()=>{box.remove();cInvalidate();});box.append(remove);$('compose-manual').append(box);
 }
 $('compose-add-obligation').addEventListener('click',addObligation);
 async function cSelection(v){
  check(cClosure&&cGate&&cDecl&&cFiles.length&&$('compose-current-declared').checked&&$('compose-manual-declared').checked,'Completa fuentes y declaraciones actuales explícitas.');
  const closure=cClosure.raw,gate=cGate.raw,selection={schema:'documentary-work-order-selection/v1',work_order_id:$('compose-id').value,purpose:$('compose-purpose').value,current_authorization:{confirmed:true,approved_by:$('compose-actor').value,approval_ref:$('compose-reference').value},sources:{closure:cRoleNames(),sheets:[...$('compose-sheets').querySelectorAll('input:checked')].map(x=>x.value),register:$('compose-register').value,bindings:$('compose-bindings').value,change_sheet_mapping:$('compose-mapping').value},manual_obligations:[...$('compose-manual').querySelectorAll('[data-obligation]')].map(row=>Object.fromEntries([...row.querySelectorAll('[data-key]')].map(x=>[x.dataset.key,x.value])))};
  const sr=selection.sources,items=[...sr.closure,...sr.sheets,sr.register,sr.bindings,sr.change_sheet_mapping,...selection.manual_obligations.map(m=>m.source)];
  check(selection.work_order_id&&selection.purpose&&selection.current_authorization.approved_by&&selection.current_authorization.approval_ref&&selection.manual_obligations.every(m=>Object.values(m).every(Boolean)),'Completa ID, propósito, responsable/referencia y obligaciones.');
  check(selection.current_authorization.approved_by===cDecl.contract.approved_by&&selection.current_authorization.approval_ref===cDecl.contract.approval_ref,'Responsable y referencia actuales deben coincidir exactamente con el contrato.');
  check(items.length<=31&&sr.closure.length&&sr.sheets.length&&items.every(name)&&new Set(items.map(n=>n.toLowerCase())).size===items.length,'Selecciona todos los nombres explícitos, sin duplicados.');
  const map=new Map(cFiles.map(f=>[f.name,f]));check(items.length===cFiles.length&&map.size===cFiles.length&&items.every(n=>map.has(n)),'Selecciona exactamente los archivos declarados, sin extras ni faltantes.');const files=items.map(n=>map.get(n));check(files.every(f=>f.size>0)&&files.reduce((n,f)=>n+f.size,0)<=MAX_SOURCES,'Fuentes vacías o superan 32 MiB del portal.');
  let mappingRows=null;
  const trans=[];for(const f of files){const b=await f.arrayBuffer();check(v===cEpoch&&b.byteLength===f.size,'Selección cambió; vuelve a revisar.');if(f.name===sr.change_sheet_mapping){
    // An admissible mapping row contains four exact token fields, never
    // embedded newlines; blank physical lines are ignored by Python CSV.
    // A missing/pending link is blocked by the composer, so each nonempty
    // data row must represent one declared link. No inference of scope.
    check(b.byteLength<=256*1024,'CSV de vínculos fuera de límites.');
    mappingRows=decode(b).split(/\r\n|\n|\r/).filter(x=>x.length>0).length-1;
  }trans.push({name:f.name,bytes:f.size,sha256:await hash(b)});}
  check(new Set(trans.map(x=>x.sha256)).size===trans.length,'Fuentes duplicadas por bytes.');
  const selectionRaw=enc.encode(stable(selection)),pinsRaw=enc.encode(stable(trans));check(selectionRaw.byteLength<=SCAP&&pinsRaw.byteLength<=PCAP,'Declaración de selección excede límites.');
  return {closure,gate,selection,selectionRaw,pinsRaw,trans,files,mappingRows,decl:cDecl,closureID:{bytes:closure.byteLength,sha256:await hash(closure)},gateID:{bytes:gate.byteLength,sha256:await hash(gate)},selectionID:{bytes:selectionRaw.byteLength,sha256:await hash(selectionRaw)}};
 }
 async function cPost(mode,s,confirmation,signal){
  const h={'Authorization':'Bearer '+token,'Content-Type':'application/octet-stream','X-Closure-Config-Length':String(s.closure.byteLength),'X-Gate-Config-Length':String(s.gate.byteLength),'X-Selection-Length':String(s.selectionRaw.byteLength),'X-Pins-Length':String(s.pinsRaw.byteLength)};if(confirmation)h['X-Confirmation-SHA256']=confirmation;
  const resp=await fetch('/'+mode,{method:'POST',headers:h,body:new Blob([s.closure,s.gate,s.selectionRaw,s.pinsRaw,...s.files],{type:'application/octet-stream'}),signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
  const out=await readBounded(resp,resp.ok?(mode==='compose-preview'?CPREVIEW:MAX_ORDER):65536,signal);if(!resp.ok){let d='No se pudo comprobar la composición.';try{d=JSON.parse(decode(out)).detail||d;}catch{}throw Error(d);}return out;
 }
 // The response is a canonical object from Python. Parse JSON strictly
 // enough to reject duplicate (including escaped) keys at any depth and
 // capture the exact raw root value ranges, without reserializing floats.
 function cStrictRoot(text){
  let i=0;const spans=new Map(),ws=()=>{while(/[ \n\r\t]/.test(text[i]||''))i++;};
  function string(){
   const start=i;check(text[i++]==='"','Cadena JSON inválida.');
   while(i<text.length){const c=text[i++];if(c==='"')return JSON.parse(text.slice(start,i));if(c==='\\'){check(i<text.length,'Escape JSON inválido.');i++;}else check(c.charCodeAt(0)>=32,'Cadena JSON inválida.');}
   throw Error('Cadena JSON incompleta.');
  }
  function value(depth){
   check(depth<=32,'JSON de candidata demasiado profundo.');ws();const c=text[i];
   if(c==='{'){
    i++;ws();const keys=new Set();if(text[i]==='}'){i++;return;}
    while(true){
     ws();const k=string();check(!keys.has(k),'Clave JSON duplicada en candidata.');keys.add(k);ws();check(text[i++]===':','Objeto JSON inválido.');ws();const start=i;value(depth+1);if(depth===0)spans.set(k,text.slice(start,i));ws();
     if(text[i]==='}'){i++;return;}check(text[i++]===',','Objeto JSON inválido.');
    }
   }
   if(c==='['){i++;ws();if(text[i]===']'){i++;return;}while(true){value(depth+1);ws();if(text[i]===']'){i++;return;}check(text[i++]===',','Lista JSON inválida.');}}
   if(c==='"'){string();return;}
   const start=i;while(i<text.length&&!/[\s,}\]]/.test(text[i]))i++;check(i>start,'Valor JSON inválido.');JSON.parse(text.slice(start,i));
  }
  ws();check(text[i]==='{','Candidata JSON debe ser objeto.');value(0);ws();check(i===text.length,'Datos adicionales en candidata.');
  return {report:JSON.parse(text),spans};
 }
 const cLimitations=["Human-declared authorization and current scope; identity, currentness of external approval and technical completeness are not authenticated.","Selected bytes pinned only; no native content verification, drawing review, planned literal execution, issue or submission.","A separate exact runner plan and confirmation are still required. Manual obligations remain blocking."];
 async function cValidatePreview(raw,s){
  const text=decode(raw),{report:r,spans}=cStrictRoot(text),prefix=/^\{"confirmation_sha256":"([a-f0-9]{64})",/.exec(text);
  check(prefix&&prefix[1]===r.confirmation_sha256&&await hash(enc.encode('{'+text.slice(prefix[0].length)))===prefix[1],'Digest de candidata no coincide.');
  const keys=['schema','status','purpose','declarations','order','order_raw','mapped_sheet_links','native_sources_parsed','worker_executed','professional_approval_verified','derivative_written','limitations','confirmation_sha256'];
  check(spans.size===keys.length&&keys.every(k=>spans.has(k))&&eq(r.limitations,cLimitations),'Campos o alcance de candidata no admitidos.');
  check(r.schema==='documentary-work-order-composition-preview/v1'&&r.status==='requires_explicit_current_order_confirmation'&&r.purpose===s.selection.purpose&&eq(r.declarations,{closure_config:s.closureID,gate_config:s.gateID,selection:s.selectionID})&&['native_sources_parsed','worker_executed','professional_approval_verified','derivative_written'].every(k=>r[k]===false)&&r.order&&r.order.schema==='documentary-work-order/v1','Candidata no coincide con declaraciones o afirma alcance no permitido.');
  const pin=Object.fromEntries(s.trans.map(x=>[x.name,x])),src=s.selection.sources,expected={schema:'documentary-work-order/v1',work_order_id:s.selection.work_order_id,contract:s.decl.contract,mappings:s.decl.mappings,gate_config:JSON.parse(decode(s.gate)),sources:{closure:src.closure.map(n=>pin[n]),sheets:src.sheets.map(n=>pin[n]),register:pin[src.register],bindings:pin[src.bindings],change_sheet_mapping:pin[src.change_sheet_mapping]},manual_obligations:s.selection.manual_obligations.map(m=>({...m,source:pin[m.source]}))};
  const orderBytes=enc.encode(spans.get('order'));
  check(eq(r.order,expected)&&orderBytes.byteLength<=MAX_ORDER&&eq(r.order_raw,{bytes:orderBytes.byteLength,sha256:await hash(orderBytes)})&&Number.isSafeInteger(r.mapped_sheet_links)&&r.mapped_sheet_links===s.mappingRows&&r.mapped_sheet_links>=expected.contract.changes.length&&r.mapped_sheet_links<=1000,'Candidata no conserva fuentes, mapeos, vínculos u obligaciones exactos.');
  return {report:r,raw,text,s};
 }
 function cShow(p){$('compose-preview-section').hidden=false;$('compose-preview-summary').textContent='Candidata de orden: '+p.report.mapped_sheet_links+' vínculo(s) declarado(s), '+p.report.order.manual_obligations.length+' obligación(es) manual(es). No se han analizado originales ni aprobado nada. Revisa antes de confirmar.';$('compose-preview-json').textContent=p.text;$('compose-selection-json').textContent=decode(p.s.selectionRaw);$('compose-confirm-hash').textContent='Confirmación exacta de composición SHA-256: '+p.report.confirmation_sha256;$('compose-confirm').checked=false;cButtons();}
 async function cRun(mode){
  if(!access||busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||mixedComposeBusy||revisionBusy||mode==='compose'&&(!cPreview||!$('compose-confirm').checked))return;const past=cPreview,v=++cEpoch,c=new AbortController();cAbort=c;composeBusy=true;cOrder=null;$('compose-result').hidden=true;$('compose-error').textContent='';$('compose-operation').textContent=mode==='compose'?'Componiendo sólo la orden exacta confirmada…':'Comprobando declaraciones y huellas para candidata…';$('compose-confirm').checked=false;if(mode==='compose-preview'){cPreview=null;$('compose-preview-section').hidden=true;}cButtons();
  try{const s=await cSelection(v);if(v!==cEpoch)return;
   if(mode==='compose')check(eq(s.trans,past.s.trans)&&eq(s.closureID,past.s.closureID)&&eq(s.gateID,past.s.gateID)&&eq(s.selectionID,past.s.selectionID),'Declaraciones o fuentes cambiaron; revisa otra candidata.');
   const raw=await cPost(mode,s,mode==='compose'?past.report.confirmation_sha256:null,c.signal);if(v!==cEpoch)return;
   if(mode==='compose-preview'){const p=await cValidatePreview(raw,s);if(v!==cEpoch)return;cPreview=p;cShow(p);}else{check(eq({bytes:raw.byteLength,sha256:await hash(raw)},past.report.order_raw)&&eq(JSON.parse(decode(raw)),past.report.order),'Orden compuesta no coincide con candidata exacta.');if(v!==cEpoch)return;cOrder={raw,files:s.files};$('compose-result').hidden=false;$('compose-order-sha').textContent='Orden compuesta SHA-256: '+past.report.order_raw.sha256;}
  }catch(e){if(v===cEpoch&&!c.signal.aborted)$('compose-error').textContent=e.message;}finally{if(v===cEpoch){composeBusy=false;cAbort=null;$('compose-operation').textContent='';cButtons();}}
 }
 $('compose-preview-button').addEventListener('click',()=>cRun('compose-preview'));$('compose-button').addEventListener('click',()=>cRun('compose'));
 $('compose-download-selection').addEventListener('click',()=>download(cPreview?.s.selectionRaw,'seleccion-documental.json','application/json'));$('compose-download-order').addEventListener('click',()=>download(cOrder?.raw,'orden-compuesta.json','application/json'));
 $('compose-use-order').addEventListener('click',()=>{if(!cOrder||busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||mixedComposeBusy||revisionBusy)return;orderFile=new File([cOrder.raw],'orden-compuesta.json',{type:'application/json'});sourceFiles=[...cOrder.files];runnerFromComposer=true;invalidate();$('compose-panel').open=false;readSelection();});
 // Drawing first issue is a distinct explicit workflow, not a documentary
 // closure/composer or project mutation. One server admission is shared.
 const DPLAN=2*MiB,DRECEIPT=128*1024,DZIP=32*MiB;
 const D_LIMITS=["Only declared exact IFC/storey identities, cut planes, source disciplines and native stationery; no alignment or design inferred.","Source storeys are identity evidence only. Ordinary compiler sections/projections use explicit plane/band, not containment or whole-level coverage.","Omissions and warnings remain reviewable; native PDF/DXF endpoint proof is documentary, not pixel/print or engineering equivalence.","Confirmation permits derivative draft only; not professional approval, authenticated authorship, project status, issue or submission."];
 const dKeys=(v,k)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.hasOwn(v,x));
 const dCount=v=>Number.isSafeInteger(v)&&v>=0;
 const dString=v=>typeof v==='string'&&v.length>0&&v.length<=1024;
 const dTuple=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(x=>typeof x==='number'&&Number.isFinite(x));
 function dEq(a,b){if(Object.is(a,b))return true;if(a===null||b===null||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;const k=Object.keys(a);return k.length===Object.keys(b).length&&k.every(x=>Object.hasOwn(b,x)&&dEq(a[x],b[x]));}
 // Canonical Python response bytes: do not round-trip float tokens through
 // JavaScript JSON.stringify (10.0, -0.0 and 1e-05 are distinct digests).
 // Strict duplicate detection at every object; reconstruct sorted compact
 // JSON from exact validated numeric lexemes, not a lossy JS number encoder.
 const dIntegerKeys=new Set(['bytes','storey_step_id','source_step_entities','assignment_step_id','unit_step_id','dimensions_step_id','conversion_factor_step_id','component_unit_step_id','segments','element_count','room_labels','input_elements','included_elements','triangles','input_rooms','line_occurrences','verified_sheets','verified_artifacts','model_line_occurrences','original_entities_verified','editable_attributes','selected_geometry','selected_labels','selected_fields','selected_paper_geometry_count','selected_paper_label_count','paper_font_substitutions','paper_discarded_entity_xdata','omitted_unselected_text','omitted_unbound_fields','font_substitutions','discarded_entity_xdata','unselected_layout_entities','step_id','selected_occurrences','emitted_occurrences','omitted_occurrences','excluded_nonopening_occurrences','selected_segments','worker_whole_source_segments','whole_source_nonopening_elements','whole_source_triangles','aggregate_whole_source_segments','opening_elements_excluded','segment_count','coplanar_faces_skipped','element_occurrences','source_tagged_segments','nonopening_elements','direct_members','scale','verified_literal_tag_labels','global_exact_occurrences','paired_views','comparable_selected_scope_pairs','scope_abstained_pairs','unpaired_prior_views','unpaired_current_views','prior_label_count','current_label_count','local_placement_step_id','relative_placement_step_id','location_step_id','ref_direction_step_id','axis_step_id']);
 function dParse(text,requireCanonical=false){
  let i=0;const fields=new Map(),sourceReports=new Map(),viewReports=new Map(),sheetReports=new Map(),labelReports=new Map();
  const ws=()=>{while(i<text.length&&/[ \t\r\n]/.test(text[i]))i++;};
  const compare=(a,b)=>{const x=Array.from(a,c=>c.codePointAt(0)),y=Array.from(b,c=>c.codePointAt(0));for(let j=0;j<Math.min(x.length,y.length);j++)if(x[j]!==y[j])return x[j]-y[j];return x.length-y.length;};
  function quoted(){const begin=i;check(text[i++]==='"','Cadena JSON inválida.');while(i<text.length){const c=text[i++];if(c==='"')return JSON.parse(text.slice(begin,i));if(c==='\\'){check(i<text.length,'Escape JSON inválido.');i++;}else check(c.charCodeAt(0)>=32,'Cadena JSON inválida.');}throw Error('Cadena JSON incompleta.');}
  function val(depth,key=null,path=[]){check(depth<=32,'JSON de dibujo demasiado profundo.');ws();const c=text[i];
   if(c==='{'){i++;ws();const parts=new Map();if(text[i]==='}'){i++;return '{}';}while(true){ws();const k=quoted();check(!parts.has(k),'Clave JSON duplicada.');ws();check(text[i++]===':','Objeto JSON inválido.');const v=val(depth+1,k,[...path,k]);parts.set(k,v);if(depth===0)fields.set(k,v);ws();if(text[i]==='}'){i++;const body='{'+[...parts.keys()].sort(compare).map(k=>JSON.stringify(k)+':'+parts.get(k)).join(',')+'}';if(path.length===4&&path[0]==='levels'&&path[2]==='source_models')sourceReports.set(path[1]+'|'+path[3],body);if(path.length===2&&path[0]==='views')viewReports.set(path[1],body);if(path.length===2&&path[0]==='sheets')sheetReports.set(path[1],body);if(path.length===2&&['labels','literal_tag_labels'].includes(path[0]))labelReports.set(path[1],body);return body;}check(text[i++]===',','Objeto JSON inválido.');}}
   if(c==='['){i++;ws();const a=[];if(text[i]===']'){i++;return '[]';}while(true){a.push(val(depth+1,null,[...path,a.length]));ws();if(text[i]===']'){i++;return '['+a.join(',')+']';}check(text[i++]===',','Lista JSON inválida.');}}
   if(c==='"')return JSON.stringify(quoted());
   for(const literal of ['true','false','null'])if(text.startsWith(literal,i)){i+=literal.length;return literal;}
   const re=/-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;re.lastIndex=i;const match=re.exec(text);check(match,'Número JSON inválido.');i=re.lastIndex;
   const t=match[0],n=Number(t);check(Number.isFinite(n),'Número JSON no finito.');
   if(/[.eE]/.test(t)){check(!dIntegerKeys.has(key)&&!['omissions','room_omissions','excluded_by_reason','excluded_by_class','membership','selected_status_counts'].includes(path[path.length-2]),'Conteo o identidad debe ser entero JSON.');const a=Math.abs(n);let shortest;
    if(Object.is(n,-0))shortest='-0.0';else if(n===0)shortest='0.0';
    else if(a<1e-4||a>=1e16)shortest=n.toExponential().replace(/e([+-])(\d)$/,(m,sign,exp)=>'e'+sign+'0'+exp);
    else {shortest=String(n);if(!shortest.includes('.'))shortest+='.0';}
    check(t===shortest,'Número de dibujo no conserva forma Python; usa una orden canónica del CLI.');}
   else check(Number.isSafeInteger(n)&&String(n)===t,'Entero JSON no admitido.');
   return t;
  }
  ws();check(text[i]==='{','JSON de dibujo debe ser objeto.');const canonical=val(0);ws();check(i===text.length&&(!requireCanonical||canonical===text),'JSON de dibujo no canónico o datos adicionales.');
  return {value:JSON.parse(text),fields,sourceReports,viewReports,sheetReports,labelReports,canonical,without:key=>'{'+[...fields.keys()].filter(k=>k!==key).sort(compare).map(k=>JSON.stringify(k)+':'+fields.get(k)).join(',')+'}'};
 }
 const dIdentity=(s,ext)=>dKeys(s,['name','bytes','sha256'])&&typeof s.name==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$/.test(s.name)&&!s.name.endsWith('\n')&&s.name.toLowerCase().endsWith(ext)&&Number.isSafeInteger(s.bytes)&&s.bytes>0&&hex(s.sha256);
 const dOrderKeys=['schema','work_order_id','frame_declaration','sources','native_template','compiler_manifest'];
 const D_COMBINED='office-native-titleblock-combined/v1',D_COMBINED_PLACEMENT='office-sheet-placement-combined/v1';
 const dCombined=cfg=>cfg.native_titleblock?.request?.schema===D_COMBINED;
 const dHandle=v=>typeof v==='string'&&/^[0-9A-Fa-f]{1,16}$/.test(v);
 function dCombinedDeclaration(cfg){
  const t=cfg.native_titleblock,r=t.request,p=t.placement,wh={A3:[420,297],A2:[594,420],A1:[841,594]}[cfg.paper];
  const rect=x=>dTuple(x,4)&&0<=x[0]&&x[0]<x[2]&&x[2]<=wh[0]&&0<=x[1]&&x[1]<x[3]&&x[3]<=wh[1];
  const separated=(a,b)=>Math.hypot(Math.max(0,a[0]-b[2],b[0]-a[2]),Math.max(0,a[1]-b[3],b[1]-a[3]))>=1;
  check(dKeys(t,['schema','request','confirmation_sha256','placement'])&&t.schema==='ifc-office-template/v1'&&hex(t.confirmation_sha256)&&
   dKeys(r,['schema','source_sha256','layout','insert_handle','static_text_handles','fields','confirm_blank_stationery','confirm_paper_mm','paper_geometry_handles','paper_static_text_handles','excluded_paper_handles','confirm_standard_font_substitution','confirm_discard_xdata','declared_paper'])&&wh&&r.declared_paper===cfg.paper&&dString(r.layout)&&dHandle(r.insert_handle)&&
   r.confirm_blank_stationery===true&&r.confirm_paper_mm===true&&typeof r.confirm_standard_font_substitution==='boolean'&&typeof r.confirm_discard_xdata==='boolean'&&Array.isArray(r.fields)&&r.fields.length>=3&&r.fields.every(x=>dKeys(x,['tag','role','value'])&&/^[A-Za-z0-9_.-]{1,64}$/.test(x.tag)&&dString(x.role)&&dString(x.value))&&
   ['sheet_id','revision','scale'].every(k=>r.fields.some(f=>f.role===k))&&new Set(r.fields.map(f=>f.role)).size===r.fields.length&&new Set(r.fields.map(f=>f.tag.toLowerCase())).size===r.fields.length&&r.fields.every(f=>f.role!=='paper'||f.value===cfg.paper),
   'Declaración de papelería combinada no coincide con formato y campos explícitos.');
  const handles=[r.static_text_handles,r.paper_geometry_handles,r.paper_static_text_handles,r.excluded_paper_handles];
  check(handles.every(a=>Array.isArray(a)&&a.length<=1500&&a.every(dHandle))&&r.paper_geometry_handles.length>0&&new Set([r.insert_handle,...handles.flat()].map(h=>h.toUpperCase())).size===1+handles.flat().length,'Selección/exclusión de papelería combinada duplicada o inválida.');
  check(dKeys(p,['schema','reserved_rect_mm','viewport_rect_mm','paper_reserved_rects_mm','draft_warning_insert_mm','confirm_reserved_area'])&&p.schema===D_COMBINED_PLACEMENT&&p.confirm_reserved_area===true&&rect(p.reserved_rect_mm)&&rect(p.viewport_rect_mm)&&Array.isArray(p.paper_reserved_rects_mm)&&p.paper_reserved_rects_mm.length>=1&&p.paper_reserved_rects_mm.length<=12&&p.paper_reserved_rects_mm.every(rect)&&new Set(p.paper_reserved_rects_mm.map(a=>JSON.stringify(a))).size===p.paper_reserved_rects_mm.length&&[p.reserved_rect_mm,...p.paper_reserved_rects_mm].every(x=>separated(x,p.viewport_rect_mm))&&dTuple(p.draft_warning_insert_mm,2)&&p.draft_warning_insert_mm.every((x,i)=>x>=0&&x<=wh[i]),'Regiones o posición de aviso de papelería combinada no admitidas.');
 }

 function dEntries(o){
  check(dKeys(o,dOrderKeys)&&o.schema==='drawing-production-work-order/v1'&&dString(o.work_order_id)&&dKeys(o.frame_declaration,['reference','confirm_common_project_coordinates'])&&dString(o.frame_declaration.reference)&&o.frame_declaration.confirm_common_project_coordinates===true,'Usa una orden de dibujo existente con coordenadas comunes explícitas.');
  check(Array.isArray(o.sources)&&o.sources.length>=1&&o.sources.length<=6&&o.sources.every(s=>dKeys(s,['identity','discipline','level_bindings'])&&dIdentity(s.identity,'.ifc')&&dString(s.discipline)&&Array.isArray(s.level_bindings)&&s.level_bindings.length>0&&s.level_bindings.every(b=>dKeys(b,['level','storey_guid','storey_step_id'])&&dString(b.level)&&typeof b.storey_guid==='string'&&/^[0-9A-Za-z_$]{22}$/.test(b.storey_guid)&&Number.isSafeInteger(b.storey_step_id)&&b.storey_step_id>0))&&dIdentity(o.native_template,'.dxf'),'Identidades/vínculos IFC o plantilla no admitidos.');
  const e=[...o.sources.map(s=>s.identity),o.native_template],cfg=o.compiler_manifest;
  check(new Set(e.map(x=>x.name.toLowerCase())).size===e.length&&new Set(e.map(x=>x.sha256)).size===e.length&&e.reduce((n,x)=>n+x.bytes,0)<=MAX_SOURCES,'Fuentes duplicadas o superan 32 MiB del portal; usa CLI con sus límites.');
  check(cfg&&Array.isArray(cfg.levels)&&cfg.levels.length>0&&cfg.sheet_profile&&Array.isArray(cfg.sheet_profile.sheets)&&cfg.sheet_profile.sheets.length>0&&cfg.sheet_profile.sheets.length<=72&&cfg.native_titleblock?.request?.source_sha256===o.native_template.sha256,'Manifiesto de dibujo/perfil o plantilla no coincide.');
  if(dCombined(cfg))dCombinedDeclaration(cfg);
  return e;
 }
 let dOrderFile=null,dFiles=[],dSelected=null,dPlan=null,dResult=null,dEpoch=0,dAbort=null,dRunnerFromComposer=false;
 function dButtons(){const ready=access&&!!dSelected&&!busy&&!composeBusy&&!drawingBusy&&!drawingComposeBusy&&!mixedBusy&&!readinessBusy&&!mixedComposeBusy&&!revisionBusy;$('drawing-prepare').disabled=!ready;$('drawing-execute').disabled=!ready||!dPlan||dPlan.report.status!=='ready_for_exact_drawing_confirmation'||!$('drawing-confirm').checked;}
 function dInvalidate(){dEpoch++;dAbort?.abort();dAbort=null;drawingBusy=false;dSelected=null;dPlan=null;dResult=null;$('drawing-plan-section').hidden=true;$('drawing-result-section').hidden=true;$('drawing-confirm').checked=false;$('drawing-error').textContent='';$('drawing-operation').textContent='';$('drawing-source-status').textContent='';$('drawing-inventory').textContent='';for(const id of ['drawing-order-json','drawing-plan-json','drawing-confirm-hash','drawing-plan-status'])$(id).textContent='';$('drawing-steps').replaceChildren();cButtons();}
 async function dRead(){const v=dEpoch,f=dOrderFile;if(!access||!f)return;try{
  check(f.size>0&&f.size<=MAX_ORDER,'Orden de dibujo fuera de 512 KiB.');const raw=await f.arrayBuffer(),text=decode(raw),parsed=dParse(text),order=parsed.value,entries=dEntries(order),ordSha=await hash(raw);
  if(v!==dEpoch)return;check(raw.byteLength===f.size,'Orden cambió durante lectura.');
  $('drawing-inventory').textContent=entries.map(e=>e.name+' · '+e.bytes+' bytes\nSHA '+e.sha256).join('\n');
  if(!dFiles.length){$('drawing-source-status').textContent='Selecciona exactamente los IFC y la plantilla enumerados.';return;}
  const selected=new Map(dFiles.map(x=>[x.name,x]));check(dFiles.length===entries.length&&selected.size===entries.length,'Selecciona sólo originales declarados, sin extras.');
  for(const e of entries){const x=selected.get(e.name);check(x&&x.size===e.bytes,'Nombre/tamaño distinto: '+e.name);const bytes=await x.arrayBuffer();check(bytes.byteLength===e.bytes&&await hash(bytes)===e.sha256,'Bytes SHA distintos: '+e.name);if(v!==dEpoch)return;}
  const manifestText=parsed.fields.get('compiler_manifest'),manifestSha=await hash(enc.encode(manifestText));
  const templateRequestSha=dCombined(order.compiler_manifest)?await hash(enc.encode(dParse(dParse(manifestText).fields.get('native_titleblock')).fields.get('request'))):null;if(v!==dEpoch)return;
  dSelected={order,raw,ordSha,manifestSha,templateRequestSha,entries,files:entries.map(e=>selected.get(e.name)),text};$('drawing-source-status').textContent='Originales de dibujo seleccionados: '+entries.length+' archivos exactos. Sin análisis todavía.';dButtons();
 }catch(e){if(v===dEpoch){dSelected=null;$('drawing-error').textContent=e.message;dButtons();}}}
 $('drawing-order').addEventListener('change',e=>{dRunnerFromComposer=false;dOrderFile=e.target.files[0]||null;e.target.value='';dFiles=[];$('drawing-sources').value='';dInvalidate();dRead();});
 $('drawing-sources').addEventListener('change',e=>{dFiles=Array.from(e.target.files);e.target.value='';dInvalidate();dRead();});
 $('drawing-confirm').addEventListener('change',dButtons);
 async function dPost(mode,s,p,signal){const h={'Authorization':'Bearer '+token,'Content-Type':'application/octet-stream','X-Order-Length':String(s.raw.byteLength)},parts=[s.raw,...s.files];if(p){h['X-Plan-Length']=String(p.raw.byteLength);h['X-Confirmation-SHA256']=p.report.confirmation_sha256;parts.push(p.raw);}
  const response=await fetch('/'+mode,{method:'POST',headers:h,body:new Blob(parts,{type:'application/octet-stream'}),signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
  const raw=await readBounded(response,response.ok?(mode==='drawing-plan'?DPLAN:DRECEIPT+DZIP+4):65536,signal);if(!response.ok){let detail='Orden de dibujo no verificable.';try{detail=JSON.parse(decode(raw)).detail||detail;}catch{}throw Error(detail);}return raw;
 }
 const dSheetId=s=>JSON.stringify([s.level,s.discipline]);
 const dPlanKeys=['schema','status','work_order_id','order_raw','source_identities','native_template','compiler_manifest_sha256','frame_declaration','declared_sheet_format','source_level_evidence','projection','blockers','professional_approval','design_inferred','alignment_verified','submission_performed','limitations','confirmation_sha256'];
 const dFlags=['professional_approval','design_inferred','alignment_verified','submission_performed'];
 const dUnit=u=>{
  const plain=['status','assignment_step_id','unit_step_id','ifc_class','name','prefix','metres_per_unit'];
  if(!u||u.status!=='explicit'||!Number.isFinite(u.metres_per_unit)||u.metres_per_unit<=0)return false;
  if(dKeys(u,plain))return u.ifc_class==='IfcSIUnit';
  if(!dKeys(u,[...plain,'conversion_chain','metres_per_unit_decimal'])||u.ifc_class!=='IfcConversionBasedUnit'||!Array.isArray(u.conversion_chain)||u.conversion_chain.length<1||u.conversion_chain.length>12)return false;
  return u.conversion_chain.every(x=>x?.ifc_class==='IfcSIUnit'?dKeys(x,['unit_step_id','ifc_class','unit_type','name','prefix','metres_per_unit_decimal']):x?.ifc_class==='IfcConversionBasedUnit'&&dKeys(x,['unit_step_id','ifc_class','unit_type','name','dimensions_step_id','dimension_exponents','conversion_factor_step_id','factor_ifc_type','factor_raw_numeric_repr','component_unit_step_id','metres_per_unit_decimal']));
 };
 const dOmission=x=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.entries(x).every(([k,v])=>dString(k)&&dCount(v));
 function dCheckProjection(p,s,ready){
  const cfg=s.order.compiler_manifest,profile=cfg.sheet_profile,expected=new Map(profile.sheets.map(x=>[dSheetId(x),{...x,project_code:profile.project_code,project_title:profile.project_title,office:profile.office,purpose:profile.purpose}]));
  check(expected.size===profile.sheets.length,'Registro de láminas duplicado.');
  if(p===null){check(!ready,'Plan listo sin proyección.');return;}
  check(dKeys(p,['sheets','levels','unused_sheet_register'])&&Array.isArray(p.sheets)&&p.sheets.length<=expected.size&&Array.isArray(p.levels)&&p.levels.length<=cfg.levels.length&&Array.isArray(p.unused_sheet_register),'Proyección fuera de alcance.');
  const seen=new Set();
  for(const sh of p.sheets){
   const k=dSheetId(sh),meta=expected.get(k),layout=sh.native_layout,tpl=cfg.native_titleblock;
   check(dKeys(sh,['level','discipline','content_sha256','native_model_sha256','file_prefix','segments','element_count','room_labels','sheet_metadata','native_layout'])&&meta&&!seen.has(k)&&dEq(sh.sheet_metadata,meta)&&hex(sh.content_sha256)&&hex(sh.native_model_sha256)&&/^planos(?:\/nivel-[0-9]{2})?$/.test(sh.file_prefix)&&[sh.segments,sh.element_count,sh.room_labels].every(dCount),'Lámina propuesta no coincide con registro declarado.');
   const combined=dCombined(cfg),vals=Object.fromEntries(tpl.request.fields.map(x=>[x.role,x.role==='scale'?'1:'+cfg.scale:combined&&x.role==='paper'?cfg.paper:meta[x.role]]));
   const layoutKeys=['reserved_rect_mm','scale','schema','source_sha256','template_confirmation_sha256','template_geometry_sha256','template_request_sha256','values','view_center_m','viewport_rect_mm'];if(combined)layoutKeys.push('paper_reserved_rects_mm','draft_warning_insert_mm');
   check(dKeys(layout,layoutKeys)&&layout.schema===(combined?D_COMBINED_PLACEMENT:'office-sheet-placement/v1')&&layout.source_sha256===s.order.native_template.sha256&&layout.template_confirmation_sha256===tpl.confirmation_sha256&&layout.scale===cfg.scale&&hex(layout.template_geometry_sha256)&&hex(layout.template_request_sha256)&&dEq(layout.values,vals)&&dTuple(layout.view_center_m,2)&&dTuple(layout.reserved_rect_mm,4)&&dTuple(layout.viewport_rect_mm,4)&&dEq(layout.reserved_rect_mm,tpl.placement.reserved_rect_mm)&&dEq(layout.viewport_rect_mm,tpl.placement.viewport_rect_mm),'Viñeta o viewport no coinciden con plantilla declarada.');
   if(combined)check(layout.template_request_sha256===s.templateRequestSha&&dEq(layout.paper_reserved_rects_mm,tpl.placement.paper_reserved_rects_mm)&&dEq(layout.draft_warning_insert_mm,tpl.placement.draft_warning_insert_mm),'Regiones, aviso o SHA de selección combinada no coinciden con orden exacta.');
   seen.add(k);
  }
  const levels=new Set();
  for(const l of p.levels){
   const declared=cfg.levels.find(x=>x.level===l.level?.level);
   check(dKeys(l,['level','extent_m','warnings','source_models'])&&declared&&dEq(l.level,declared)&&!levels.has(declared.level)&&(l.extent_m===null||dTuple(l.extent_m,4))&&Array.isArray(l.warnings)&&l.warnings.every(w=>w&&dString(w.reason)&&Object.keys(w).every(k=>['reason','discipline','guid'].includes(k)))&&Array.isArray(l.source_models)&&l.source_models.length===s.order.sources.length,'Nivel o avisos no concuerdan.');
   const models=new Set();for(const m of l.source_models){const src=s.order.sources.find(x=>x.identity.name===m.file);
    check(dKeys(m,['file','sha256','discipline','mode','schema','input_elements','included_elements','triangles','segments','input_rooms','extent_m','source_report_sha256','omissions','room_omissions'])&&src&&!models.has(m.file)&&m.sha256===src.identity.sha256&&m.discipline===src.discipline&&m.mode===(m.discipline==='arquitectura'?'section':'projection')&&dString(m.schema)&&[m.input_elements,m.included_elements,m.triangles,m.segments,m.input_rooms].every(dCount)&&m.included_elements<=m.input_elements&&(m.extent_m===null||dTuple(m.extent_m,4))&&hex(m.source_report_sha256)&&dOmission(m.omissions)&&dOmission(m.room_omissions),'Inventario de omisiones o fuente no coincide.');models.add(m.file);
   }levels.add(declared.level);
  }
  check(!ready||seen.size===expected.size&&levels.size===cfg.levels.length&&p.unused_sheet_register.length===0,'Plan listo con láminas o niveles faltantes.');
 }
 async function dValidatePlan(raw,s){const text=decode(raw),parsed=dParse(text,true),r=parsed.value,o=s.order,cfg=o.compiler_manifest,ready=r.status==='ready_for_exact_drawing_confirmation';
  check(dKeys(r,dPlanKeys)&&hex(r.confirmation_sha256)&&await hash(enc.encode(parsed.without('confirmation_sha256')))===r.confirmation_sha256&&r.schema==='drawing-production-work-order-plan/v1'&&r.work_order_id===o.work_order_id&&dEq(r.order_raw,{bytes:s.raw.byteLength,sha256:s.ordSha})&&dEq(r.source_identities,o.sources.map(x=>x.identity))&&dEq(r.native_template,o.native_template)&&r.compiler_manifest_sha256===s.manifestSha&&dEq(r.frame_declaration,o.frame_declaration)&&dEq(r.declared_sheet_format,{paper:cfg.paper,scale:cfg.scale,room_tags:cfg.room_tags??true})&&dFlags.every(k=>r[k]===false)&&dEq(r.limitations,D_LIMITS)&&['ready_for_exact_drawing_confirmation','blocked'].includes(r.status)&&Array.isArray(r.blockers)&&ready===(r.blockers.length===0)&&r.blockers.every(b=>b&&dString(b.reason)&&Object.keys(b).every(k=>['reason','source','missing_sheets'].includes(k))),'Plan de dibujo no coincide con la orden exacta o afirma alcance no permitido.');
  const expected=o.sources.flatMap(x=>x.level_bindings.map(b=>({source:x.identity,discipline:x.discipline,level_binding:b})));
  check(Array.isArray(r.source_level_evidence)&&r.source_level_evidence.length<=expected.length,'Inventario IFC de niveles no coincide.');
  const seen=new Set();for(const x of r.source_level_evidence){const key=expected.findIndex(e=>dEq(e.source,x.source)&&e.discipline===x.discipline&&dEq(e.level_binding,x.level_binding)),u=x.unit_evidence;
   check(dKeys(x,['source','discipline','level_binding','source_storey_name','source_storey_origin_m','unit_evidence','ifc_schema','source_step_entities','terminal_ancestry_sha256'])&&key>=0&&!seen.has(key)&&(x.source_storey_name===null||typeof x.source_storey_name==='string')&&dTuple(x.source_storey_origin_m,3)&&dUnit(u)&&dString(x.ifc_schema)&&dCount(x.source_step_entities)&&hex(x.terminal_ancestry_sha256),'Evidencia de nivel/identidad IFC no coincide.');seen.add(key);
  }
  check(!ready||seen.size===expected.length,'Plan listo sin evidencia de todos los niveles declarados.');dCheckProjection(r.projection,s,ready);
  return {raw,report:r,text,sha:await hash(raw)};
 }
 const dReceiptKeys=['schema','status','work_order_id','order_raw','plan_raw','confirmation_sha256','source_identities','native_template','archive','manifest_sha256','sheets','counts','source_plan_reproduced','native_artifacts_semantically_rechecked','exact_emitted_source_tags_rechecked','archive_bytes_reproduced','pre_titleblock_source_dxf_hash_reproduced','professional_approval','authorship_authenticated','design_inferred','alignment_verified','submission_performed','limitations','receipt_sha256'];
 // Independent bounded envelope/member verification, not a browser CAD/PDF
 // parser or substitute for the server's native artifact recheck.
 const dCrcTable=Uint32Array.from({length:256},(_,i)=>{let n=i;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n;});
 const dCrc=data=>{let n=0xffffffff;for(const v of data)n=dCrcTable[(n^v)&255]^(n>>>8);return (n^0xffffffff)>>>0;};
 const dAscii=data=>Array.from(data,v=>String.fromCharCode(v)).join('');
 const dZipCheck=v=>check(v,'ZIP de dibujo no conserva inventario, huellas y manifiesto exactos.');
 async function dInflate(bytes,size,method,current){
  if(method===0){dZipCheck(bytes.byteLength===size);return bytes;}
  dZipCheck(method===8&&typeof DecompressionStream==='function');
  const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(),out=new Uint8Array(size);let offset=0;
  try{for(;;){dZipCheck(current());const {value,done}=await reader.read();if(done)break;dZipCheck(current()&&offset+value.byteLength<=size);out.set(value,offset);offset+=value.byteLength;}dZipCheck(offset===size);return out;}
  finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
 }
 // Generated native outputs have these simple file envelopes. This is
 // only a negative transport/format sanity check, not a CAD/PDF parser.
 function dNativeEnvelope(name,bytes){
  if(name.endsWith('.pdf')){
   dZipCheck(bytes.byteLength>=64&&/^%PDF-1\.[0-7]\r?\n/.test(dAscii(bytes.subarray(0,12))));
   const end=/startxref\s+([0-9]{1,10})\s+%%EOF[ \r\n]*$/.exec(dAscii(bytes.subarray(Math.max(0,bytes.length-512))));
   const offset=end?Number(end[1]):-1;dZipCheck(offset>0&&offset+4<bytes.length&&dAscii(bytes.subarray(offset,offset+4))==='xref');
  }else if(name.endsWith('.dxf')){
   dZipCheck(bytes.byteLength>=64&&/^[ \t]*0\r?\nSECTION\r?\n[ \t]*2\r?\nHEADER\r?\n/.test(dAscii(bytes.subarray(0,64)))&&/\r?\n[ \t]*0\r?\nEOF[ \t\r\n]*$/.test(dAscii(bytes.subarray(Math.max(0,bytes.length-64)))));
  }
 }
 async function dReadZipMembers(zip,paths,current,{nativeEnvelope=false,inspectMember=null}={}){
  const view=new DataView(zip.buffer,zip.byteOffset,zip.byteLength),u16=i=>view.getUint16(i,true),u32=i=>view.getUint32(i,true),end=zip.byteLength-22;
  dZipCheck(end>0&&u32(end)===0x06054b50&&u16(end+4)===0&&u16(end+6)===0&&u16(end+8)===paths.size&&u16(end+10)===paths.size&&u16(end+20)===0);
  const dir=u32(end+16),dirSize=u32(end+12);dZipCheck(dir>0&&dirSize>0&&dirSize<=256*1024&&dir+dirSize===end);
  let at=dir,total=0,cursor=0;const records=[],seen=new Set();
  for(let i=0;i<paths.size;i++){
   dZipCheck(current()&&at+46<=end&&u32(at)===0x02014b50&&u16(at+8)===0&&u16(at+30)===0&&u16(at+32)===0&&u16(at+34)===0);
   const n=u16(at+28),method=u16(at+10),size=u32(at+24),compressed=u32(at+20),pos=u32(at+42),checksum=u32(at+16);
   dZipCheck(n>0&&n<=140&&at+46+n<=end&&[0,8].includes(method)&&compressed>0&&size>0&&size<=48*MiB&&[0,0x8000].includes((u32(at+38)>>>16)&0xf000));
   const name=dAscii(zip.subarray(at+46,at+46+n));dZipCheck(paths.has(name)&&!seen.has(name)&&((name!=='manifest.json'&&name!=='sheet-register.csv')||size<=8*MiB));seen.add(name);
   total+=size;dZipCheck(total<=120*MiB);records.push({name,n,method,size,compressed,pos,checksum});at+=46+n;
  }
  dZipCheck(at===end&&seen.size===paths.size);let manifest,register;
  for(const rec of records){
   const {name,n,method,size,compressed,pos,checksum}=rec,start=pos+30+n;
   dZipCheck(current()&&pos===cursor&&pos+30<=dir&&start+compressed<=dir&&u32(pos)===0x04034b50&&u16(pos+6)===0&&u16(pos+8)===method&&u32(pos+14)===checksum&&u32(pos+18)===compressed&&u32(pos+22)===size&&u16(pos+26)===n&&u16(pos+28)===0&&dAscii(zip.subarray(pos+30,start))===name);
   const bytes=await dInflate(zip.subarray(start,start+compressed),size,method,current);
   dZipCheck(current()&&dCrc(bytes)===checksum);cursor=start+compressed;
   const expected=paths.get(name);if(expected)dZipCheck(await hash(bytes)===expected&&current());if(nativeEnvelope)dNativeEnvelope(name,bytes);if(inspectMember)inspectMember(name,bytes);
   if(name==='manifest.json')manifest=dParse(decode(bytes),!paths.has('sheet-register.csv'));else if(name==='sheet-register.csv')register=bytes;
  }
  dZipCheck(cursor===dir&&manifest&&(!paths.has('sheet-register.csv')||register)&&current());
  return {manifest,register};
 }

 async function dVerifyZip(zip,r,s,p,current){
  const paths=new Map();for(const sh of r.sheets)for(const [name,digest] of Object.entries(sh.files))paths.set(name,digest);
  paths.set('manifest.json',r.manifest_sha256);paths.set('sheet-register.csv',null);
  const {manifest,register}=await dReadZipMembers(zip,paths,current);
  const m=manifest.value,keys=['status','config','levels','sheets','limitations','native_pdf_emission_policy','sheet_profile_sha256','unused_sheet_register'],cfg=s.order.compiler_manifest;
  if(cfg.levels.length===1)keys.push('source_models','extent_m','warnings');
  dZipCheck(dKeys(m,keys)&&m.status==='documentary_draft_review_required'&&await hash(enc.encode(manifest.fields.get('config')))===s.manifestSha&&m.native_pdf_emission_policy==='native-ifc-pdf-vector-emission/v2'&&m.sheet_profile_sha256===await hash(enc.encode(dParse(manifest.fields.get('config')).fields.get('sheet_profile')))&&Array.isArray(m.unused_sheet_register)&&m.unused_sheet_register.length===0&&Array.isArray(m.sheets)&&m.sheets.length===r.sheets.length&&Array.isArray(m.levels)&&m.levels.length===p.report.projection.levels.length);
  const limits=[
   'Solo intersección geométrica con un plano horizontal y siluetas proyectadas dentro de una banda vertical. No simbología técnica, detalles ocultos, centros de tubería, cotas ni diseño de instalaciones.',
   'Coordenadas de proyecto IFC en metros, no georreferenciación ni prueba de alineación. Confirmación de coordenadas por usuario; solapamiento de extensiones no garantiza registro.',
   'Etiquetas IfcSpace con Name/LongName explícitos y polígono de corte cerrado; se omiten si no caben o se solapan. No evalúa áreas oficiales ni verifica interferencias de etiquetas con otras entidades.',
   'Mallas y curvas aproximadas, elementos omitidos enumerados. No se afirma cobertura completa ni conformidad normativa.',
   'PDF A3/A2/A1 a escala nominal al imprimir 100%; DXF editable en modelspace y layout de papel nominal; no DWG nativo ni impresión CAD verificada. Revisión profesional obligatoria antes de usar o emitir.',
   'Viñeta nativa: reconstrucción de subset autorizado, PDF vector con sustitución Helvetica y arcos aproximados; no equivalencia visual/CTB CAD ni reemisión sin fuente confirmada. La plantilla original no se guarda en el paquete.',
   'PDF IFC nativo directo v2: extremos y multiplicidad de trazos de modelo DXF re-leídos a tolerancia de papel; no equivalencia de píxeles, CTB ni aprobación. Las copias históricas pueden conservar PDF legado expresamente no verificado.'
  ];dZipCheck(dEq(m.limitations,limits));
  // The manifest must carry the exact confirmed sheet scope and file hashes.
  // The worker remains responsible for source tags and native semantic proof.
  const confirmed=new Map(p.report.projection.sheets.map(x=>[dSheetId(x),x])),receipts=new Map(r.sheets.map(x=>[dSheetId(x),x])),seenSheets=new Set();
  for(const sh of m.sheets){const k=dSheetId(sh),e=confirmed.get(k),q=receipts.get(k);
   dZipCheck(e&&q&&!seenSheets.has(k)&&dKeys(sh,['level','discipline','content_sha256','file_prefix','files','segments','element_count','room_labels','overlay_operation_ids','sheet_metadata','native_titleblock','native_model_sha256','native_pdf_emission'])&&['level','discipline','content_sha256','native_model_sha256','file_prefix','segments','element_count','room_labels','sheet_metadata'].every(x=>dEq(sh[x],e[x]))&&dEq(sh.files,q.files)&&dEq(sh.native_pdf_emission,q.pdf_emission)&&dEq(sh.native_titleblock?.content_signature_component,e.native_layout)&&Array.isArray(sh.overlay_operation_ids)&&sh.overlay_operation_ids.length===0&&sh.native_titleblock?.output_sha256===q.files[e.file_prefix+'/'+e.discipline+'.dxf']);
   const a=sh.native_titleblock;dZipCheck(dKeys(a,['source_dxf_sha256','output_sha256','original_entities_verified','viewport_handle','native_insert_handle','editable_attributes','content_signature_component','template_confirmation_sha256','limitations'])&&hex(a.source_dxf_sha256)&&a.original_entities_verified===sh.segments+2*sh.room_labels+3&&a.template_confirmation_sha256===e.native_layout.template_confirmation_sha256&&dEq(a.limitations,['Validación de coordenadas y relectura, no ajuste preciso de texto, apariencia/CTB, impresión, equivalencia visual con PDF, normativa o aprobación.']));
   if(dCombined(cfg))dZipCheck(a.editable_attributes===cfg.native_titleblock.request.fields.length&&dHandle(a.viewport_handle)&&dHandle(a.native_insert_handle)&&a.viewport_handle.toUpperCase()!==a.native_insert_handle.toUpperCase()&&a.content_signature_component.schema===D_COMBINED_PLACEMENT&&a.content_signature_component.template_request_sha256===s.templateRequestSha);
   seenSheets.add(k);
  }
  const seenLevels=new Set();for(const [levelIndex,l] of m.levels.entries()){const e=p.report.projection.levels.find(x=>x.level.level===l.level?.level);
   dZipCheck(e&&!seenLevels.has(l.level.level)&&dKeys(l,['level','source_models','sheets','extent_m','warnings'])&&dEq(l.level,e.level)&&dEq(l.extent_m,e.extent_m)&&dEq(l.warnings,e.warnings)&&Array.isArray(l.source_models)&&l.source_models.length===e.source_models.length&&Array.isArray(l.sheets)&&dEq(l.sheets,m.sheets.filter(x=>x.level===l.level.level)));
   for(let i=0;i<l.source_models.length;i++){const src=l.source_models[i],row=e.source_models[i],rawReport=manifest.sourceReports.get(levelIndex+'|'+i);dZipCheck(rawReport&&await hash(enc.encode(rawReport))===row.source_report_sha256&&current()&&Object.keys(row).filter(k=>!['source_report_sha256','omissions','room_omissions'].includes(k)).every(k=>dEq(src[k],row[k]))&&Array.isArray(src.omitted)&&Array.isArray(src.room_omissions));
    const tally=list=>{const counts=Object.create(null);for(const x of list){dZipCheck(typeof x?.reason==='string');counts[x.reason]=(counts[x.reason]||0)+1;}return counts;};
    dZipCheck(dEq(tally(src.omitted),row.omissions)&&dEq(tally(src.room_omissions),row.room_omissions));}
   seenLevels.add(l.level.level);
  }
  if(cfg.levels.length===1)dZipCheck(['source_models','extent_m','warnings'].every(k=>dEq(m[k],m.levels[0][k])));
  // Independently regenerate the first-production sheet register (UTF-8 BOM,
  // no prior artifact origin) from the exact manifest and expected paths.
  const safe=v=>{const x=String(v||'');return /^[=+@\-\t\r\n]/.test(x)?"'"+x:x;},csv=v=>/[,"\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;
  const header=['sheet_id','level','discipline','title','sheet_revision','date','prepared_by','project_code','artifact_revision','source_sha256','dxf','pdf','content_sha256'];
  let text='\ufeff'+header.join(',')+'\n';for(const sh of m.sheets){const a=sh.sheet_metadata;const row=[a.sheet_id,sh.level,sh.discipline,a.title,a.revision,a.date,a.prepared_by,a.project_code,'','',sh.file_prefix+'/'+sh.discipline+'.dxf',sh.file_prefix+'/'+sh.discipline+'.pdf',sh.content_sha256];text+=row.map(v=>csv(safe(v))).join(',')+'\n';}
  const expectedRegister=enc.encode(text);dZipCheck(register.byteLength===expectedRegister.byteLength&&register.every((v,i)=>v===expectedRegister[i])&&current());
 }
 async function dValidateResult(raw,s,p,current){check(raw.byteLength>4,'Respuesta de dibujo incompleta.');const n=new DataView(raw.buffer,raw.byteOffset,4).getUint32(0);check(n>0&&n<=DRECEIPT&&raw.byteLength>4+n&&raw.byteLength-4-n<=DZIP,'Longitudes de dibujo fuera de límite.');
  const receipt=raw.slice(4,4+n),zip=raw.slice(4+n),parsed=dParse(decode(receipt),true),r=parsed.value,expected=new Map(p.report.projection.sheets.map(x=>[dSheetId(x),x]));
  check(dKeys(r,dReceiptKeys)&&hex(r.receipt_sha256)&&await hash(enc.encode(parsed.without('receipt_sha256')))===r.receipt_sha256&&r.schema==='drawing-production-work-order-receipt/v1'&&r.status==='received_documentary_review_required'&&r.work_order_id===s.order.work_order_id&&dEq(r.order_raw,{bytes:s.raw.byteLength,sha256:s.ordSha})&&dEq(r.plan_raw,{bytes:p.raw.byteLength,sha256:p.sha})&&r.confirmation_sha256===p.report.confirmation_sha256&&dEq(r.source_identities,p.report.source_identities)&&dEq(r.native_template,p.report.native_template)&&dEq(r.archive,{bytes:zip.byteLength,sha256:await hash(zip)})&&zip[0]===80&&zip[1]===75&&zip[2]===3&&zip[3]===4&&hex(r.manifest_sha256)&&dEq(r.limitations,D_LIMITS)&&['source_plan_reproduced','native_artifacts_semantically_rechecked','exact_emitted_source_tags_rechecked'].every(k=>r[k]===true)&&[...dFlags,'archive_bytes_reproduced','pre_titleblock_source_dxf_hash_reproduced','authorship_authenticated'].every(k=>r[k]===false)&&Array.isArray(r.sheets)&&r.sheets.length===expected.size,'Recibo/ZIP de dibujo no coincide con orden confirmada o atribuye aprobación.');
  const seen=new Set(),paths=new Set();for(const sh of r.sheets){const k=dSheetId(sh),e=expected.get(k),proof=sh.pdf_emission;
   check(dKeys(sh,['level','discipline','sheet_id','sheet_revision','content_sha256','native_model_sha256','pdf_emission','files'])&&e&&!seen.has(k)&&sh.sheet_id===e.sheet_metadata.sheet_id&&sh.sheet_revision===e.sheet_metadata.revision&&sh.content_sha256===e.content_sha256&&sh.native_model_sha256===e.native_model_sha256&&dKeys(proof,['endpoint_multiset_rechecked','endpoint_tolerance_pt','line_occurrences','pixel_visibility_verified','schema'])&&proof.schema==='native-ifc-pdf-vector-emission/v2'&&proof.endpoint_multiset_rechecked===true&&proof.pixel_visibility_verified===false&&proof.endpoint_tolerance_pt===0.002&&proof.line_occurrences===e.segments,'Lámina o alcance de PDF del recibo no coincide con plan.');
   const names=[e.file_prefix+'/'+e.discipline+'.dxf',e.file_prefix+'/'+e.discipline+'.pdf'];check(dKeys(sh.files,names)&&names.every(name=>hex(sh.files[name])&&!paths.has(name)),'Inventario de archivos de dibujo no coincide.');names.forEach(name=>paths.add(name));seen.add(k);
  }
  check(dEq(r.counts,{verified_sheets:expected.size,verified_artifacts:2*expected.size,model_line_occurrences:[...expected.values()].reduce((n,x)=>n+x.segments,0)}),'Conteos de dibujo contradictorios.');
  await dVerifyZip(zip,r,s,p,current);
  return {receipt,zip,r};
 }
 function dShow(p){const r=p.report,ready=r.status==='ready_for_exact_drawing_confirmation';$('drawing-plan-section').hidden=false;$('drawing-confirm').checked=false;$('drawing-confirm-label').hidden=!ready;$('drawing-plan-status').textContent=ready?'Plan de dibujo listo para revisión explícita; no se ha generado el ZIP.':'Plan de dibujo bloqueado; no se genera un paquete parcial.';$('drawing-plan-status').className=ready?'':'warning';
  $('drawing-order-json').textContent=dSelected.text;$('drawing-plan-json').textContent=p.text;$('drawing-confirm-hash').textContent='Confirmación exacta SHA-256: '+r.confirmation_sha256;
  const steps=$('drawing-steps');steps.replaceChildren();const line=(text,warning=false)=>{const e=document.createElement('p');e.textContent=text;if(warning)e.className='warning';steps.append(e);};
  line('Niveles IFC con identidad explícita: '+r.source_level_evidence.length+' · el nivel es identidad, no prueba cobertura o alineación.');
  for(const b of r.blockers)line('Bloqueo: '+b.reason,true);
  for(const l of r.projection?.levels||[]){line('Nivel: '+l.level.level+' · corte '+l.level.section_z+' m · banda '+l.level.band_bottom+'–'+l.level.band_top+' m.');for(const m of l.source_models){const omissions=Object.entries(m.omissions),rooms=Object.entries(m.room_omissions);line(m.file+' / '+m.discipline+' · '+m.included_elements+' de '+m.input_elements+' elementos · '+m.segments+' segmentos · omisiones: '+(omissions.length?omissions.map(([k,n])=>k+': '+n).join('; '):'ninguna reportada')+' · omisiones de recintos: '+(rooms.length?rooms.map(([k,n])=>k+': '+n).join('; '):'ninguna reportada'),!!(omissions.length||rooms.length));}for(const w of l.warnings){
   line('Advertencia: '+w.reason,true);
   if(!ready&&w.reason==='empty_or_disjoint_extent_no_overlay'&&typeof w.discipline==='string'&&l.source_models.some(m=>m.discipline===w.discipline)){
    line('En '+l.level.level+', el plan declara que la extensión observada de '+w.discipline+' está vacía o no intersecta la extensión de arquitectura. No se incluyó en la superposición. Esto no demuestra por sí solo desalineación ni ausencia del elemento: comprueba originales, nivel, corte/banda, marco de coordenadas y alcance con el responsable profesional. No fuerces una superposición.',true);
    line('Sólo si el encargo es realmente una vista independiente de un único IFC sin contexto arquitectónico, puedes iniciar un flujo nuevo de «Vistas IFC declaradas de una sola fuente», con fuentes y decisiones explícitas nuevas. No resuelve este bloqueo ni habilita este plan.');
   }
  }}
  if(dCombined(dSelected.order.compiler_manifest)){const c=dSelected.order.compiler_manifest,t=c.native_titleblock,q=t.request;line('Papelería combinada declarada '+c.paper+' · '+q.paper_geometry_handles.length+' geometrías de papel, '+q.paper_static_text_handles.length+' textos y '+q.excluded_paper_handles.length+' exclusiones explícitas; '+t.placement.paper_reserved_rects_mm.length+' regiones reservadas. No prueba impresión ni fidelidad visual.',true);}
  for(const sh of r.projection?.sheets||[])line('Borrador propuesto: '+sh.sheet_metadata.sheet_id+' rev '+sh.sheet_metadata.revision+' · '+sh.discipline+' · '+sh.segments+' trazos.');
  line('Revisión profesional pendiente: no prueba diseño, alineación, normativa, impresión ni totalidad de planta.',true);dButtons();
 }
 async function dRun(mode){if(!access||busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||mixedComposeBusy||revisionBusy||!dSelected||mode==='drawing-execute'&&(!dPlan||dPlan.report.status!=='ready_for_exact_drawing_confirmation'||!$('drawing-confirm').checked))return;
  const s=dSelected,p=mode==='drawing-execute'?dPlan:null,v=++dEpoch,c=new AbortController();dAbort=c;drawingBusy=true;dResult=null;$('drawing-result-section').hidden=true;$('drawing-error').textContent='';$('drawing-operation').textContent=p?'Reproduciendo el plan y verificando borradores…':'Preparando plan exacto de sólo lectura…';$('drawing-confirm').checked=false;if(!p){dPlan=null;$('drawing-plan-section').hidden=true;}cButtons();
  try{const raw=await dPost(mode,s,p,c.signal);if(v!==dEpoch)return;if(!p){const result=await dValidatePlan(raw,s);if(v!==dEpoch)return;dPlan=result;dShow(result);}else{const result=await dValidateResult(raw,s,p,()=>v===dEpoch&&!c.signal.aborted);if(v!==dEpoch)return;dResult=result;$('drawing-result-section').hidden=false;$('drawing-result-summary').textContent='Borradores para revisión humana: '+result.r.counts.verified_sheets+' láminas · '+result.r.counts.verified_artifacts+' artefactos.\nZIP SHA-256: '+result.r.archive.sha256+'\nRecibo SHA-256: '+result.r.receipt_sha256+'\nSin aprobación ni revisión profesional del contenido.';}}
  catch(e){if(v===dEpoch&&!c.signal.aborted)$('drawing-error').textContent=e.message;}finally{if(v===dEpoch){drawingBusy=false;dAbort=null;$('drawing-operation').textContent='';cButtons();}}
 }
 $('drawing-prepare').addEventListener('click',()=>dRun('drawing-plan'));$('drawing-execute').addEventListener('click',()=>dRun('drawing-execute'));
 $('drawing-download-plan').addEventListener('click',()=>download(dPlan?.raw,'plan-dibujo.json','application/json'));$('drawing-download-package').addEventListener('click',()=>download(dResult?.zip,'borradores-dibujo.zip','application/zip'));$('drawing-download-receipt').addEventListener('click',()=>download(dResult?.receipt,'recibo-dibujo.json','application/json'));

dcUI=window.setupDrawingComposer({access,token,hash,decode,enc,check,hex,readBounded,dParse,dEntries,dEq,dUnit,download,
   externalBusy:()=>busy||composeBusy||drawingBusy||mixedBusy||readinessBusy||mixedComposeBusy||revisionBusy,
   setBusy:v=>{drawingComposeBusy=v;cButtons();},
   invalidateHandoff:()=>{if(dRunnerFromComposer){dRunnerFromComposer=false;dOrderFile=null;dFiles=[];$('drawing-order').value='';$('drawing-sources').value='';dInvalidate();}},
   useOrder:(raw,files)=>{dRunnerFromComposer=true;dOrderFile=new File([raw],'orden-dibujo-compuesta.json',{type:'application/json'});dFiles=[...files];dInvalidate();$('drawing-compose-panel').open=false;dRead();}});
$('prepare').addEventListener('click',()=>run('plan'));$('execute').addEventListener('click',()=>run('execute'));$('confirm').addEventListener('change',buttons);
 $('download-plan').addEventListener('click',()=>download(plan?.raw,'plan-documental.json','application/json'));$('download-package').addEventListener('click',()=>download(result?.zip,'paquete-revision-documental.zip','application/zip'));$('download-receipt').addEventListener('click',()=>download(result?.receipt,'recibo-orden-documental.json','application/json'));mButtons=window.installMixedDrawingPortal({$,access,token,enc,decode,hash,hex,check,readBounded,download,dParse,dKeys,dEq,dCount,dString,dTuple,dHandle,dCombined,dCombinedDeclaration,dReadZipMembers,dUnit,canPrepareCurrentRevision:()=>revisionUI?.canPrepareCurrent()===true,prepareCurrentRevision:x=>revisionUI?.prepareCurrent(x)===true,otherBusy:()=>busy||composeBusy||drawingBusy||drawingComposeBusy||readinessBusy||mixedComposeBusy||revisionBusy,setBusy:v=>{mixedBusy=v;cButtons();}});readinessButtons=window.installSourceReadiness({$,access,token,enc,decode,hash,hex,check,readBounded,download,stable,otherBusy:()=>busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||mixedComposeBusy||revisionBusy,setBusy:v=>{readinessBusy=v;cButtons();},transfer:(mode,files,ids)=>{const receiver=mode==='ordinary'?dcUI:mcUI;return receiver?.receiveReadiness(files,ids)===true;},invalidateTransfer:()=>{dcUI?.clearReadiness();mcUI?.clearReadiness();}});
mcUI=window.setupMixedComposer({access,token,enc,decode,hash,hex,check,readBounded,dParse,dKeys,dEq,dCount,dTuple,download,validateSource:mButtons.validateInventory,validateTemplateInventory:dcUI.validateTemplateInventory,validateNativeTemplate:dcUI.validateNativeTemplate,otherBusy:()=>busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||revisionBusy,setBusy:v=>{mixedComposeBusy=v;cButtons();},useCandidate:mButtons.useCandidate,invalidateHandoff:mButtons.invalidateHandoff});
 revisionUI=window.installMixedRevisionPortal({$,access,token,enc,decode,hash,hex,check,readBounded,download,dParse,dKeys,dEq,stable,refreshHandoff:()=>mButtons(),otherBusy:()=>busy||composeBusy||drawingBusy||drawingComposeBusy||mixedBusy||readinessBusy||mixedComposeBusy,setBusy:v=>{revisionBusy=v;cButtons();}});buttons();dButtons();mButtons();mcUI.refresh();readinessButtons();revisionUI.refresh();
})();
