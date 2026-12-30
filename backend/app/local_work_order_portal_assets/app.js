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
 let composeBusy=false;
 const stepNames={literal_closure:'Cierre literal',drawing_metadata:'Metadatos de láminas (no contenido)',declared_sheet_links:'Vínculos declarados',manual_native_obligations:'Obligaciones nativas manuales',human_drawing_content_review:'Revisión humana de contenido'};
 const states={ready_for_exact_derivative_confirmation:'Listo para revisar/confirmar derivados exactos',blocked:'Bloqueado',metadata_ready_only:'Sólo metadatos coinciden',ready_for_human_drawing_review:'Vínculos preparados para revisión humana',none_declared:'Ninguna obligación declarada',manual_required:'Revisión humana obligatoria'};
 function buttons(){const ready=access&&!!selection&&!busy&&!composeBusy;$('prepare').disabled=!ready;$('execute').disabled=!ready||!plan||plan.report.status!=='ready_for_exact_derivative_confirmation'||!$('confirm').checked;}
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
  if(!selection||busy||composeBusy||!access)return;if(mode==='execute'&&(!plan||plan.report.status!=='ready_for_exact_derivative_confirmation'||!$('confirm').checked))return;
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
  $('compose-preview-button').disabled=!access||busy||composeBusy||!cClosure||!cGate||!cFiles.length||!cDecl||!$('compose-current-declared').checked||!$('compose-manual-declared').checked;
  $('compose-button').disabled=!access||busy||composeBusy||!cPreview||!$('compose-confirm').checked;
  $('compose-use-order').disabled=!cOrder||busy||composeBusy;buttons();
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
  if(!access||busy||composeBusy||mode==='compose'&&(!cPreview||!$('compose-confirm').checked))return;const past=cPreview,v=++cEpoch,c=new AbortController();cAbort=c;composeBusy=true;cOrder=null;$('compose-result').hidden=true;$('compose-error').textContent='';$('compose-operation').textContent=mode==='compose'?'Componiendo sólo la orden exacta confirmada…':'Comprobando declaraciones y huellas para candidata…';$('compose-confirm').checked=false;if(mode==='compose-preview'){cPreview=null;$('compose-preview-section').hidden=true;}cButtons();
  try{const s=await cSelection(v);if(v!==cEpoch)return;
   if(mode==='compose')check(eq(s.trans,past.s.trans)&&eq(s.closureID,past.s.closureID)&&eq(s.gateID,past.s.gateID)&&eq(s.selectionID,past.s.selectionID),'Declaraciones o fuentes cambiaron; revisa otra candidata.');
   const raw=await cPost(mode,s,mode==='compose'?past.report.confirmation_sha256:null,c.signal);if(v!==cEpoch)return;
   if(mode==='compose-preview'){const p=await cValidatePreview(raw,s);if(v!==cEpoch)return;cPreview=p;cShow(p);}else{check(eq({bytes:raw.byteLength,sha256:await hash(raw)},past.report.order_raw)&&eq(JSON.parse(decode(raw)),past.report.order),'Orden compuesta no coincide con candidata exacta.');if(v!==cEpoch)return;cOrder={raw,files:s.files};$('compose-result').hidden=false;$('compose-order-sha').textContent='Orden compuesta SHA-256: '+past.report.order_raw.sha256;}
  }catch(e){if(v===cEpoch&&!c.signal.aborted)$('compose-error').textContent=e.message;}finally{if(v===cEpoch){composeBusy=false;cAbort=null;$('compose-operation').textContent='';cButtons();}}
 }
 $('compose-preview-button').addEventListener('click',()=>cRun('compose-preview'));$('compose-button').addEventListener('click',()=>cRun('compose'));
 $('compose-download-selection').addEventListener('click',()=>download(cPreview?.s.selectionRaw,'seleccion-documental.json','application/json'));$('compose-download-order').addEventListener('click',()=>download(cOrder?.raw,'orden-compuesta.json','application/json'));
 $('compose-use-order').addEventListener('click',()=>{if(!cOrder||busy||composeBusy)return;orderFile=new File([cOrder.raw],'orden-compuesta.json',{type:'application/json'});sourceFiles=[...cOrder.files];runnerFromComposer=true;invalidate();$('compose-panel').open=false;readSelection();});
$('prepare').addEventListener('click',()=>run('plan'));$('execute').addEventListener('click',()=>run('execute'));$('confirm').addEventListener('change',buttons);
 $('download-plan').addEventListener('click',()=>download(plan?.raw,'plan-documental.json','application/json'));$('download-package').addEventListener('click',()=>download(result?.zip,'paquete-revision-documental.zip','application/zip'));$('download-receipt').addEventListener('click',()=>download(result?.receipt,'recibo-orden-documental.json','application/json'));buttons();
})();
