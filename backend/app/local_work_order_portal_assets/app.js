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
 let orderFile=null,sourceFiles=[],selection=null,plan=null,result=null,epoch=0,abort=null,busy=false;
 const stepNames={literal_closure:'Cierre literal',drawing_metadata:'Metadatos de láminas (no contenido)',declared_sheet_links:'Vínculos declarados',manual_native_obligations:'Obligaciones nativas manuales',human_drawing_content_review:'Revisión humana de contenido'};
 const states={ready_for_exact_derivative_confirmation:'Listo para revisar/confirmar derivados exactos',blocked:'Bloqueado',metadata_ready_only:'Sólo metadatos coinciden',ready_for_human_drawing_review:'Vínculos preparados para revisión humana',none_declared:'Ninguna obligación declarada',manual_required:'Revisión humana obligatoria'};
 function buttons(){const ready=access&&!!selection&&!busy;$('prepare').disabled=!ready;$('execute').disabled=!ready||!plan||plan.report.status!=='ready_for_exact_derivative_confirmation'||!$('confirm').checked;}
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
   if(now!==epoch)return;selection={order,raw,ordSha,entries:es,files:es.map(e=>map.get(e.name))};$('source-status').textContent='Originales seleccionados: '+es.length+' archivos con SHA y tamaño exactos. Aún no analizados por el operador.';buttons();
  }catch(e){if(now===epoch){$('error').textContent=e.message;selection=null;buttons();}}
 }
 $('order').addEventListener('change',e=>{orderFile=e.target.files[0]||null;e.target.value='';sourceFiles=[];$('sources').value='';invalidate();readSelection();});
 $('sources').addEventListener('change',e=>{sourceFiles=Array.from(e.target.files);e.target.value='';invalidate();readSelection();});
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
  if(!selection||busy||!access)return;if(mode==='execute'&&(!plan||plan.report.status!=='ready_for_exact_derivative_confirmation'||!$('confirm').checked))return;
  const s=selection,p=mode==='execute'?plan:null,v=++epoch,c=new AbortController();abort=c;busy=true;result=null;$('result-section').hidden=true;$('error').textContent='';$('operation').textContent=mode==='plan'?'Preparando plan exacto de sólo lectura…':'Reproduciendo el plan y preparando el paquete para revisión humana…';if(mode==='plan'){plan=null;$('plan-section').hidden=true;}$('confirm').checked=false;buttons();
  try{const raw=await post(mode,s,p,c.signal);if(v!==epoch)return;if(mode==='plan'){const checked=await validatePlan(raw,s);if(v!==epoch)return;plan=checked;showPlan(plan);}else{const checked=await validateResult(raw,s,p);if(v!==epoch)return;result=checked;$('result-section').hidden=false;$('result-summary').textContent='ZIP SHA-256: '+result.r.package.sha256+'\nExpediente: '+result.r.ledger_manifest_sha256+'\nCambios: '+result.r.counts.changes+' · vínculos: '+result.r.counts.sheet_links+' · contenido revisado: 0\nRecibo SHA-256: '+result.r.run_sha256;}}
  catch(e){if(v===epoch&&!c.signal.aborted)$('error').textContent=e.message;}finally{if(v===epoch){busy=false;abort=null;$('operation').textContent='';buttons();}}
 }
 function download(raw,filename,type){if(!raw)return;const url=URL.createObjectURL(new Blob([raw],{type})),a=document.createElement('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 $('prepare').addEventListener('click',()=>run('plan'));$('execute').addEventListener('click',()=>run('execute'));$('confirm').addEventListener('change',buttons);
 $('download-plan').addEventListener('click',()=>download(plan?.raw,'plan-documental.json','application/json'));$('download-package').addEventListener('click',()=>download(result?.zip,'paquete-revision-documental.zip','application/zip'));$('download-receipt').addEventListener('click',()=>download(result?.receipt,'recibo-orden-documental.json','application/json'));buttons();
})();
