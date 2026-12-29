// Portable contract-milestone register; no mutation of dossier, no file bytes,
// no payment/earned/physical progress inference or authentication.
import {validateDossier,sha256Bytes} from './dossierModel';
import {civilDay,deadline,itemState} from './dossierReportModel';

export const MILESTONE_SCHEMA='contract-milestones/v1';
export const MAX_MILESTONES=24, MAX_SELECTED=100, MAX_EVENTS=40, MAX_REGISTER_BYTES=4*1024*1024, MAX_RECEIPT_BYTES=20*1024*1024;
const HASH=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const ID=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(v);
const text=(v,max,empty=false)=>typeof v==='string'&&v.length<=max&&(empty||v.trim().length>0)&&v===v.trim()&&!/[\u0000-\u001f\u007f]/.test(v);
const keys=(obj,list)=>obj!==null&&typeof obj==='object'&&!Array.isArray(obj)&&Object.keys(obj).length===list.length&&list.every(k=>Object.hasOwn(obj,k));
const requireValue=(condition,message)=>{if(!condition)throw new Error(message);};
const validStamp=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;
const clone=v=>JSON.parse(JSON.stringify(v));
const sort=(a,b)=>String(a)<String(b)?-1:String(a)>String(b)?1:0;
function canonical(v,depth=0){
  requireValue(depth<32,'Profundidad de registro excedida.');
  if(Array.isArray(v))return '['+v.map(x=>canonical(x,depth+1)).join(',')+']';
  if(v!==null&&typeof v==='object')return '{'+Object.keys(v).sort(sort).map(k=>JSON.stringify(k)+':'+canonical(v[k],depth+1)).join(',')+'}';
  requireValue(v===null||['string','boolean','number'].includes(typeof v)&&!(typeof v==='number'&&!Number.isFinite(v)),'Dato de registro incompatible.');
  return JSON.stringify(v);
}
async function hash(v){return sha256Bytes(new TextEncoder().encode(canonical(v)));}
const without=(o,k)=>Object.fromEntries(Object.entries(o).filter(([x])=>x!==k));
const projectRef=d=>({id:d.project.id,createdAt:d.project.createdAt});
const same=(a,b)=>canonical(a)===canonical(b);
function bounds(v){requireValue(new TextEncoder().encode(canonical(v)).length<=MAX_REGISTER_BYTES,'Registro de hitos supera 4 MB; conserva otro registro separado.');}
function sameProject(register,dossier){requireValue(same(register.project,projectRef(dossier)),'El registro no corresponde a este expediente (ID y creación).');}

function itemVersion(row){
  // Submission itself is a distinct stage and does not invalidate readiness.
  // Scope, revision, evidence, reviewer declaration and applicability do.
  return without(without(row,'status'),'submission');
}
function itemSubmission(row){return {id:row.id,status:row.status||'missing',submission:row.submission||null};}
function snapshotCounts(items){
  const rows=items.map(i=>{
    if(i.missing)return {id:i.id,title:'Ítem no encontrado',eligible:false,present:false,ready:false,submitted:false,reason:'Ítem ausente del expediente'};
    const r=itemState(i,'2000-01-01');
    const eligible=r.counted;
    return {id:i.id,title:i.title,eligible,present:eligible&&r.currentEvidence>0,ready:eligible&&r.reviewed&&!r.pendingApplicability,
      submitted:eligible&&r.status==='submitted'&&r.reviewCurrent&&r.submissionCurrent&&!r.pendingApplicability,
      reason:!eligible?'Ya no es requerido activo / aplica N/A':r.pendingApplicability?'Confirmar aplicabilidad':r.reason||(!r.currentEvidence?'Sin evidencia vigente':!r.reviewed?'Revisión documental pendiente':'')};
  });
  return {rows,total:rows.length,present:rows.filter(r=>r.present).length,reviewReady:rows.filter(r=>r.ready).length,submitted:rows.filter(r=>r.submitted).length,
    unavailable:rows.filter(r=>!r.eligible).length};
}
async function snapshot(project,items){
  const ordered=[...items].sort((a,b)=>sort(a.id,b.id)),counts=snapshotCounts(ordered);
  const versionSha256=await hash({project,items:ordered.map(itemVersion)});
  const submissionSha256=await hash({versionSha256,items:ordered.map(itemSubmission)});
  const data={project,items:ordered,versionSha256,submissionSha256};
  return {...data,snapshotSha256:await hash(data),counts};
}
export async function captureMilestone(dossier,itemIds){
  const byId=new Map(dossier.items.map(i=>[i.id,i]));
  requireValue(Array.isArray(itemIds)&&itemIds.length>0&&itemIds.length<=MAX_SELECTED&&itemIds.every(ID)&&new Set(itemIds).size===itemIds.length,'Selecciona entre 1 y 100 ítems únicos.');
  return snapshot(projectRef(dossier),itemIds.map(id=>byId.has(id)?clone(byId.get(id)):{id,missing:true}));
}
export function createMilestoneRegister(dossier){
  validateDossier(dossier);
  return {schema:MILESTONE_SCHEMA,project:projectRef(dossier),milestones:[]};
}
function receiptValid(r){
  if(!keys(r,['sha256','name','bytes','source'])||!HASH(r.sha256))return false;
  if(r.source==='declared_sha256')return r.name===''&&r.bytes===null;
  return r.source==='file_hashed_in_browser'&&text(r.name,255)&&Number.isSafeInteger(r.bytes)&&r.bytes>0&&r.bytes<=MAX_RECEIPT_BYTES;
}
export function declaredReceipt(sha256){
  requireValue(HASH(sha256),'SHA-256 de recibo inválido.');
  return {sha256,name:'',bytes:null,source:'declared_sha256'};
}
export async function receiptFromFile(file){
  requireValue(file&&text(file.name,255)&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=MAX_RECEIPT_BYTES,'Recibo vacío o supera 20 MB.');
  const data=await file.arrayBuffer();
  requireValue(data.byteLength===file.size,'Lectura de recibo incompleta.');
  return {sha256:await sha256Bytes(data),name:file.name,bytes:file.size,source:'file_hashed_in_browser'};
}

const ITEM_KEYS=['id','title','description','phase','discipline','required','applicability','applicabilityDecision','sourceRef','custom','owner','role','revision','dueDate','status','evidence','review','submission','na','archived'];
const EVIDENCE_KEYS=['name','sha256','bytes','mime','revision','at'];
function itemShape(i){
  if(!keys(i,ITEM_KEYS)||!ID(i.id)||!text(i.title,180)||typeof i.required!=='boolean'||typeof i.custom!=='boolean'||
    !text(i.description,1000,true)||!text(i.phase,80)||!text(i.discipline,80)||!text(i.owner,120,true)||!text(i.role,120,true)||!text(i.sourceRef,250,true)||
    !text(i.revision,80,true)||(i.dueDate!==''&&civilDay(i.dueDate)===null)||
    !['base','conditional','custom'].includes(i.applicability)||!['missing','received','review_required','reviewed','submitted','not_applicable'].includes(i.status)||
    !Array.isArray(i.evidence)||i.evidence.length>20)return false;
  const record=(o,field,withHash)=>o===null||(keys(o,withHash?['actor','at',field,'revision','hashes']:['actor','at',field])&&text(o.actor,120)&&validStamp(o.at)&&text(o[field],1000)&&
    (!withHash||(text(o.revision,80)&&Array.isArray(o.hashes)&&o.hashes.length<=20&&o.hashes.every(HASH))));
  if(!(i.evidence.every(e=>keys(e,EVIDENCE_KEYS)&&text(e.name,255)&&HASH(e.sha256)&&Number.isSafeInteger(e.bytes)&&e.bytes>=0&&e.bytes<=50*1024*1024&&text(e.mime,150,true)&&text(e.revision,80)&&validStamp(e.at))&&
    new Set(i.evidence.map(e=>e.revision+'|'+e.sha256)).size===i.evidence.length&&record(i.review,'note',true)&&record(i.submission,'reference',true)&&record(i.applicabilityDecision,'reason',false)&&record(i.na,'reason',false)&&record(i.archived,'reason',false)))return false;
  const status=itemState(i,'2000-01-01');
  if(['received','reviewed','submitted'].includes(i.status)&&!status.currentEvidence)return false;
  if(['reviewed','submitted'].includes(i.status)?(!status.reviewCurrent||status.pendingApplicability):i.review!==null)return false;
  if(i.status==='submitted'?!status.submissionCurrent:i.submission!==null)return false;
  if(i.status==='not_applicable'?(!status.validNA||i.applicabilityDecision!==null):i.na!==null)return false;
  if(i.applicabilityDecision!==null&&i.applicability!=='conditional')return false;
  return i.archived===null||i.custom;
}
async function checkedSnapshot(s,project,ids){
  requireValue(keys(s,['project','items','versionSha256','submissionSha256','snapshotSha256','counts'])&&same(s.project,project)&&Array.isArray(s.items)&&s.items.length===ids.length&&
    s.items.every(itemShape)&&same(s.items.map(i=>i.id),ids)&&HASH(s.versionSha256)&&HASH(s.submissionSha256)&&HASH(s.snapshotSha256),'Instantánea de hito inválida.');
  const rebuilt=await snapshot(project,s.items);
  requireValue(same(s,rebuilt),'Instantánea o hashes del hito no coinciden.');
  return rebuilt;
}
const allReady=s=>s.counts.total>0&&s.counts.reviewReady===s.counts.total&&s.counts.unavailable===0;
const allSubmitted=s=>allReady(s)&&s.counts.submitted===s.counts.total;
const last=(events,kind)=>[...events].reverse().find(e=>e.kind===kind)||null;
const eventFields=['seq','kind','recordedAt','actor','note','declaredDate','externalParty','reference','receipt','decision','readinessEventSha256','submissionEventSha256','snapshot','previousEventSha256','eventSha256'];
async function validateEvents(m,project){
  requireValue(Array.isArray(m.events)&&m.events.length<=MAX_EVENTS,'Historial de hito excedido.');
  let prior=null,readiness=null,submission=null;
  for(const [index,e] of m.events.entries()){
    requireValue(keys(e,eventFields)&&e.seq===index+1&&['readiness','submission','decision'].includes(e.kind)&&validStamp(e.recordedAt)&&text(e.actor,120)&&text(e.note,1000)&&
      e.previousEventSha256===(prior?.eventSha256||null)&&(!prior||e.recordedAt>=prior.recordedAt)&&HASH(e.eventSha256)&&await hash(without(e,'eventSha256'))===e.eventSha256,'Historial de hito no coincide.');
    const s=await checkedSnapshot(e.snapshot,project,m.itemIds);
    if(e.kind==='readiness'){
      requireValue(allReady(s)&&e.declaredDate===null&&e.externalParty===null&&e.reference===null&&e.receipt===null&&e.decision===null&&e.readinessEventSha256===null&&e.submissionEventSha256===null,'Preparación documental inválida.');
      readiness=e;
    }else if(e.kind==='submission'){
      requireValue(allSubmitted(s)&&readiness&&s.versionSha256===readiness.snapshot.versionSha256&&e.readinessEventSha256===readiness.eventSha256&&
        civilDay(e.declaredDate)!==null&&text(e.externalParty,160)&&text(e.reference,250)&&(e.receipt===null||receiptValid(e.receipt))&&e.decision===null&&e.submissionEventSha256===null,'Presentación de hito sin preparación o entrega vigente.');
      submission=e;
    }else{
      requireValue(allSubmitted(s)&&submission&&s.submissionSha256===submission.snapshot.submissionSha256&&e.submissionEventSha256===submission.eventSha256&&
        e.readinessEventSha256===submission.readinessEventSha256&&civilDay(e.declaredDate)!==null&&civilDay(e.declaredDate)>=civilDay(submission.declaredDate)&&
        text(e.externalParty,160)&&text(e.reference,250)&&receiptValid(e.receipt)&&['accepted','conditional','not_accepted'].includes(e.decision),'Decisión externa sin presentación vigente o recibo declarado.');
    }
    prior=e;
  }
}
export async function validateMilestoneRegister(register,dossier=null){
  requireValue(keys(register,['schema','project','milestones'])&&register.schema===MILESTONE_SCHEMA&&keys(register.project,['id','createdAt'])&&ID(register.project.id)&&validStamp(register.project.createdAt)&&Array.isArray(register.milestones)&&register.milestones.length<=MAX_MILESTONES,'Registro de hitos incompatible.');
  bounds(register);
  if(dossier){validateDossier(dossier);sameProject(register,dossier);}
  const ids=new Set();
  for(const m of register.milestones){
    requireValue(keys(m,['id','name','dueDate','contractRef','itemIds','created','initialSnapshot','events'])&&ID(m.id)&&!ids.has(m.id)&&text(m.name,180)&&civilDay(m.dueDate)!==null&&text(m.contractRef,250)&&
      Array.isArray(m.itemIds)&&m.itemIds.length>0&&m.itemIds.length<=MAX_SELECTED&&m.itemIds.every(ID)&&same(m.itemIds,[...new Set(m.itemIds)].sort(sort))&&
      keys(m.created,['actor','recordedAt','note'])&&text(m.created.actor,120)&&validStamp(m.created.recordedAt)&&text(m.created.note,1000),'Definición de hito inválida.');
    ids.add(m.id);
    const s=await checkedSnapshot(m.initialSnapshot,register.project,m.itemIds);
    requireValue(s.counts.unavailable===0,'Hito creado con ítems no requeridos o ausentes.');
    await validateEvents(m,register.project);
    requireValue(!m.events.length||m.events[0].recordedAt>=m.created.recordedAt,'Cronología de hito inválida.');
  }
  return register;
}
export async function addMilestone(register,dossier,definition){
  await validateMilestoneRegister(register,dossier);
  requireValue(!dossier.project.archivedAt&&register.milestones.length<MAX_MILESTONES&&keys(definition,['id','name','dueDate','contractRef','itemIds','actor','recordedAt','note'])&&ID(definition.id)&&!register.milestones.some(m=>m.id===definition.id)&&
    text(definition.name,180)&&civilDay(definition.dueDate)!==null&&text(definition.contractRef,250)&&text(definition.actor,120)&&validStamp(definition.recordedAt)&&text(definition.note,1000),'Completa referencia contractual, fecha, alcance y responsable declarado.');
  const initial=await captureMilestone(dossier,definition.itemIds);
  requireValue(initial.counts.unavailable===0,'Selecciona sólo ítems requeridos activos; N/A no se selecciona.');
  const m={id:definition.id,name:definition.name,dueDate:definition.dueDate,contractRef:definition.contractRef,itemIds:initial.items.map(i=>i.id),
    created:{actor:definition.actor,recordedAt:definition.recordedAt,note:definition.note},initialSnapshot:initial,events:[]};
  return validateMilestoneRegister({...register,milestones:[...register.milestones,m]});
}
async function deriveMilestoneCurrent(m,dossier,asOf){
  requireValue(same(m.initialSnapshot.project,projectRef(dossier))&&civilDay(asOf)!==null,'Expediente o fecha de corte inválida.');
  const current=await captureMilestone(dossier,m.itemIds);
  const readiness=last(m.events,'readiness'),submission=last(m.events,'submission'),decision=last(m.events,'decision');
  const readyNow=allReady(current),itemsSubmittedNow=allSubmitted(current);
  const readinessCurrent=Boolean(readiness&&readyNow&&readiness.snapshot.versionSha256===current.versionSha256);
  const submissionCurrent=Boolean(submission&&itemsSubmittedNow&&submission.snapshot.submissionSha256===current.submissionSha256);
  const decisionCurrent=Boolean(decision&&submissionCurrent&&decision.submissionEventSha256===submission.eventSha256&&decision.snapshot.submissionSha256===current.submissionSha256);
  return {id:m.id,name:m.name,dueDate:m.dueDate,contractRef:m.contractRef,counts:current.counts,deadline:deadline(m.dueDate,asOf),
    currentSnapshotSha256:current.snapshotSha256,initialSnapshotChanged:m.initialSnapshot.versionSha256!==current.versionSha256,
    readyNow,itemsSubmittedNow,readinessRecordedCurrent:readinessCurrent,submissionDeclaredCurrent:submissionCurrent,
    decisionCurrent,externallyAcceptedDeclaredCurrent:Boolean(decisionCurrent&&decision.decision==='accepted'),
    latestDecision:decision?.decision||null,staleReadiness:Boolean(readiness&&!readinessCurrent),staleSubmission:Boolean(submission&&!submissionCurrent),
    staleExternalDecision:Boolean(decision&&!decisionCurrent),status:decisionCurrent?(decision.decision==='accepted'?'accepted_declared':'external_decision_not_accepted'):submissionCurrent?'submission_declared':readyNow?'review_ready':'not_ready',
    history:m.events.map(e=>({seq:e.seq,kind:e.kind,recordedAt:e.recordedAt,actor:e.actor,note:e.note,declaredDate:e.declaredDate,externalParty:e.externalParty,reference:e.reference,
      receipt:e.receipt,decision:e.decision,eventSha256:e.eventSha256,snapshotSha256:e.snapshot.snapshotSha256,
      versionMatches:e.snapshot.versionSha256===current.versionSha256,latestForStage:e.eventSha256===(e.kind==='readiness'?readiness:e.kind==='submission'?submission:decision)?.eventSha256,stageMatches:e.kind==='readiness'?readyNow&&e.snapshot.versionSha256===current.versionSha256:itemsSubmittedNow&&e.snapshot.submissionSha256===current.submissionSha256&&(e.kind!=='decision'||e.submissionEventSha256===submission?.eventSha256)}))};
}
export async function deriveMilestone(m,dossier,asOf){
  validateDossier(dossier);
  return deriveMilestoneCurrent(m,dossier,asOf);
}
export async function deriveMilestones(register,dossier,asOf){
  validateDossier(dossier);sameProject(register,dossier);
  requireValue(civilDay(asOf)!==null,'Fecha de corte inválida.');
  return Promise.all(register.milestones.map(m=>deriveMilestoneCurrent(m,dossier,asOf)));
}

export async function appendMilestoneEvent(register,dossier,id,input){
  await validateMilestoneRegister(register,dossier);
  const m=register.milestones.find(x=>x.id===id);
  requireValue(m&&!dossier.project.archivedAt&&m.events.length<MAX_EVENTS&&keys(input,['kind','recordedAt','actor','note','declaredDate','externalParty','reference','receipt','decision'])&&['readiness','submission','decision'].includes(input.kind)&&validStamp(input.recordedAt)&&text(input.actor,120)&&text(input.note,1000),'Completa una decisión de hito válida.');
  const current=await captureMilestone(dossier,m.itemIds),prior=m.events.at(-1)||null,readiness=last(m.events,'readiness'),submission=last(m.events,'submission');
  const e={...clone(input),seq:m.events.length+1,readinessEventSha256:input.kind==='readiness'?null:input.kind==='submission'?readiness?.eventSha256||null:submission?.readinessEventSha256||null,
    submissionEventSha256:input.kind==='decision'?submission?.eventSha256||null:null,snapshot:current,previousEventSha256:prior?.eventSha256||null};
  e.eventSha256=await hash(e);
  const next={...register,milestones:register.milestones.map(x=>x.id===id?{...x,events:[...x.events,e]}:x)};
  return validateMilestoneRegister(next);
}
export async function exportMilestoneRegister(register){
  await validateMilestoneRegister(register);
  const envelope={register,sha256:await hash(register)};bounds(envelope);return envelope;
}
export async function importMilestoneRegister(raw,dossier,existing=null){
  requireValue(typeof raw==='string'&&new TextEncoder().encode(raw).length<=MAX_REGISTER_BYTES,'Registro de hitos supera 4 MB.');
  let parsed;try{parsed=JSON.parse(raw);}catch(e){throw new Error('JSON de hitos inválido.');}
  requireValue(keys(parsed,['register','sha256'])&&HASH(parsed.sha256)&&await hash(parsed.register)===parsed.sha256,'Hash de registro de hitos no coincide.');
  const imported=await validateMilestoneRegister(parsed.register,dossier);
  if(existing){
    await validateMilestoneRegister(existing,dossier);
    for(const m of existing.milestones){
      const newer=imported.milestones.find(x=>x.id===m.id);
      requireValue(newer&&same(without(newer,'events'),without(m,'events'))&&newer.events.length>=m.events.length&&same(newer.events.slice(0,m.events.length),m.events),'Importación antigua o conflictiva; no sobrescribe historia local.');
    }
  }
  return imported;
}

const escapeHTML=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const tableHTML=(headers,rows)=>'<table><thead><tr>'+headers.map(v=>'<th>'+escapeHTML(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+escapeHTML(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
export function milestoneReportHTML(register,derived,asOf,projectName=''){
  requireValue(civilDay(asOf)!==null&&Array.isArray(derived)&&derived.length===register.milestones.length&&derived.every(r=>register.milestones.some(m=>m.id===r.id)),'Informe de hitos incompleto.');
  const flag=v=>v?'Sí':'No';
  return '<!doctype html><html lang="es"><meta charset="utf-8"><title>Informe de hitos contractuales</title><style>body{font:14px system-ui,sans-serif;margin:32px;color:#132b39}table{border-collapse:collapse;width:100%;font-size:12px;margin:12px 0}td,th{border:1px solid #bbb;padding:8px;vertical-align:top;overflow-wrap:anywhere}th{background:#eef2f6}h2{break-after:avoid}@media print{body{margin:10mm}thead{display:table-header-group}tr{break-inside:avoid}}</style><body><h1>Hitos contractuales · '+escapeHTML(projectName||register.project.id)+'</h1>'+
    '<p>Fecha de corte declarada: '+escapeHTML(asOf)+' · Registro por proyecto '+escapeHTML(register.project.id)+'</p><p>Seguimiento documental. No acredita aceptación externa, autenticación, avance físico, valor ganado, pago o factura. La fecha de corte compara plazos con el estado actual del expediente, no reconstruye estados históricos.</p>'+
    tableHTML(['Hito / referencia','Fecha declarada','Seleccionados','Evidencia vigente','Revisión vigente','Presentación ítems','Preparación declarada vigente','Presentación hito vigente','Aceptación externa declarada vigente'],
      derived.map(r=>[r.name+' · '+r.contractRef,r.dueDate,r.counts.total,r.counts.present,r.counts.reviewReady,r.counts.submitted,flag(r.readinessRecordedCurrent),flag(r.submissionDeclaredCurrent),flag(r.externallyAcceptedDeclaredCurrent)]))+
    derived.map(r=>'<h2>'+escapeHTML(r.name)+'</h2><p>SHA de instantánea vigente: '+escapeHTML(r.currentSnapshotSha256)+' · Referencia inicial modificada: '+flag(r.initialSnapshotChanged)+' · Preparación desactualizada: '+flag(r.staleReadiness)+' · Presentación desactualizada: '+flag(r.staleSubmission)+' · Decisión externa desactualizada: '+flag(r.staleExternalDecision)+'</p>'+
      tableHTML(['Documento','Evidencia vigente','Revisión vigente','Presentado','Pendiente'],r.counts.rows.map(i=>[i.id+' · '+i.title,flag(i.present),flag(i.ready),flag(i.submitted),i.reason]))+
      '<h3>Historial declarativo</h3>'+tableHTML(['Secuencia / etapa','Actor declarado / registro','Fecha declarada','Mandante / referencia','Decisión declarada','SHA recibo / origen','SHA de evento','Coincide versión/etapa'],
      r.history.map(e=>[e.seq+' / '+e.kind,e.actor+' / '+e.recordedAt+' · '+e.note,e.declaredDate||'—',(e.externalParty||'—')+' / '+(e.reference||'—'),e.decision||'—',e.receipt?e.receipt.sha256+' / '+e.receipt.source:'—',e.eventSha256,flag(e.stageMatches)+(e.latestForStage?' · última':' · anterior')]))).join('')+
    '</body></html>';
}

// Session v1 declarations need a separate exact v1 history witness. The
// existing portable register format remains readable, but importing it alone
// cannot establish an event's history cursor. V2 performs its own durable
// authoritative cursor replay; this helper is only for the session UI.
const sessionKey=(id,eventHash)=>id+'|'+eventHash;
export async function milestoneSessionAnchor(dossier,milestoneId,event){
 validateDossier(dossier);
 requireValue(ID(milestoneId)&&event&&HASH(event.eventSha256)&&Array.isArray(event.snapshot?.items),'Declaración sin instantánea válida.');
 requireValue(same(await captureMilestone(dossier,event.snapshot.items.map(i=>i.id)),event.snapshot),'La declaración ya no corresponde al expediente vigente.');
 return {key:sessionKey(milestoneId,event.eventSha256),seq:dossier.history.length,historySha256:await hash(dossier.history)};
}
export async function deriveMilestonesWithSessionAnchors(register,dossier,asOf,anchors={}){
 const rows=await deriveMilestones(register,dossier,asOf),cache=new Map();let visits=0,bytes=0;
 async function current(m,e){
  if(!e)return false;
  const a=anchors[sessionKey(m.id,e.eventSha256)];
  if(!a||!Number.isSafeInteger(a.seq)||a.seq<1||a.seq>dossier.history.length||!HASH(a.historySha256))return false;
  if(!cache.has(a.seq)){
   const encoded=new TextEncoder().encode(canonical(dossier.history.slice(0,a.seq)));visits+=a.seq;bytes+=encoded.byteLength;
   cache.set(a.seq,visits<=100000&&bytes<=16*1024*1024?sha256Bytes(encoded):Promise.resolve(null));
  }
  if(await cache.get(a.seq)!==a.historySha256)return false;
  const ids=new Set(m.itemIds);
  return !dossier.history.slice(a.seq).some(h=>ids.has(h.itemId)&&!(e.kind==='readiness'&&h.type==='status_changed'&&h.details.data.action==='submitted'));
 }
 return Promise.all(rows.map(async row=>{
  const m=register.milestones.find(x=>x.id===row.id),readiness=last(m.events,'readiness'),submission=last(m.events,'submission'),decision=last(m.events,'decision');
  const readinessRecordedCurrent=row.readinessRecordedCurrent&&await current(m,readiness),submissionDeclaredCurrent=row.submissionDeclaredCurrent&&await current(m,submission),decisionCurrent=row.decisionCurrent&&submissionDeclaredCurrent&&await current(m,decision);
  const history=await Promise.all(row.history.map(async item=>({...item,stageMatches:item.stageMatches&&await current(m,m.events.find(e=>e.eventSha256===item.eventSha256))})));
  return {...row,readinessRecordedCurrent,submissionDeclaredCurrent,decisionCurrent,externallyAcceptedDeclaredCurrent:decisionCurrent&&row.latestDecision==='accepted',
   staleReadiness:row.staleReadiness||Boolean(readiness&&!readinessRecordedCurrent),staleSubmission:row.staleSubmission||Boolean(submission&&!submissionDeclaredCurrent),staleExternalDecision:row.staleExternalDecision||Boolean(decision&&!decisionCurrent),
   status:decisionCurrent?(row.latestDecision==='accepted'?'accepted_declared':'external_decision_not_accepted'):submissionDeclaredCurrent?'submission_declared':row.readyNow?'review_ready':'not_ready',history};
 }));
}


// V2 currentness is an AND between documentary snapshot matching and the
// validated extension journal's history cursor. Shared by detail and master
// reports; missing cursors fail closed, never revive historical acceptance.
export function applyMilestoneCursorFreshness(row,f){
 const readinessRecordedCurrent=row.readinessRecordedCurrent&&f?.readiness?.historyCurrent===true,
  submissionDeclaredCurrent=row.submissionDeclaredCurrent&&f?.submission?.historyCurrent===true,
  decisionCurrent=row.decisionCurrent&&submissionDeclaredCurrent&&f?.decision?.historyCurrent===true;
 const has=kind=>row.history.some(e=>e.kind===kind);
 return {...row,readinessRecordedCurrent,submissionDeclaredCurrent,decisionCurrent,
  externallyAcceptedDeclaredCurrent:decisionCurrent&&row.latestDecision==='accepted',
  staleReadiness:row.staleReadiness||Boolean(has('readiness')&&!readinessRecordedCurrent),
  staleSubmission:row.staleSubmission||Boolean(has('submission')&&!submissionDeclaredCurrent),
  staleExternalDecision:row.staleExternalDecision||Boolean(has('decision')&&!decisionCurrent),
  status:decisionCurrent?(row.latestDecision==='accepted'?'accepted_declared':'external_decision_not_accepted'):submissionDeclaredCurrent?'submission_declared':row.readyNow?'review_ready':'not_ready',
  history:row.history.map(e=>({...e,stageMatches:e.latestForStage&&e.stageMatches&&f?.[e.kind]?.historyCurrent===true}))};
}
