// EXPERIMENTAL standalone migration/replay contract. Do not activate storage
// before actual JS and Python historical replay adapters pass parity tests.
import {validateWorkspace,validateDossier,dossierAtHistory,importWorkspace,sha256Bytes,deleteProject} from './dossierModel';
import {createGraph,validateGraph,addDependency,removeDependency,discardConfirmation,confirmDependencies} from './dependencyGraphModel';
import {createMilestoneRegister,validateMilestoneRegister,captureMilestone,addMilestone,appendMilestoneEvent} from './contractMilestoneModel';
export const V2_SCHEMA='project-workspace/v2',V2_LOCAL_KEY='arquitect-assistant:project-workspace:v2';
export const MAX_V2_BYTES=8*1024*1024,MAX_V2_LOCAL_BYTES=4*1024*1024,MAX_EXTENSION_EVENTS=500,MAX_TOTAL_EXTENSION_EVENTS=1000;
export const MAX_HISTORY_PREFIXES=128,MAX_HISTORY_EVENT_VISITS=100000,MAX_HISTORY_CACHE_BYTES=16*1024*1024;
export const MAX_DERIVED_REPLAY_BYTES=128*1024*1024,MAX_DERIVED_STATE_BYTES=8*1024*1024,MAX_GRAPH_CONFIRMATION_HASH_WORK=50000;
const req=(ok,msg)=>{if(!ok)throw new Error(msg);};
const safeMetadata=v=>v===v.trim()&&!/[\p{Cc}\p{Cf}\p{Cs}\u2028\u2029]/u.test(v)&&!/data:[^\s,]{0,200},/i.test(v)&&!/[A-Za-z0-9+/_=-]{256,}/.test(v);
const text=(v,n)=>typeof v==='string'&&v.length>0&&v.length<=n&&safeMetadata(v);
const id=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(v)&&!['__proto__','constructor','prototype'].includes(v.toLowerCase());
function inspectMetadata(v){if(typeof v==='string')req(safeMetadata(v),'Metadato de extensión no admitido.');else if(v&&typeof v==='object')Object.values(v).forEach(inspectMetadata);}
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const stamp=v=>typeof v==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;
const fields=(v,a)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===a.length&&a.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const bytes=s=>new TextEncoder().encode(s).byteLength;
function canonical(v,depth=0){
 req(depth<64,'Estructura v2 excede profundidad.');
 if(v===null||typeof v==='string'||typeof v==='boolean'||typeof v==='number'&&Number.isFinite(v))return JSON.stringify(v);
 if(Array.isArray(v))return '['+v.map(x=>canonical(x,depth+1)).join(',')+']';
 req(v&&typeof v==='object','Valor v2 no admitido.');
 const ks=Object.keys(v).sort();req(ks.every(k=>!['__proto__','constructor','prototype'].includes(k.toLowerCase())),'Clave v2 no admitida.');
 return '{'+ks.map(k=>JSON.stringify(k)+':'+canonical(v[k],depth+1)).join(',')+'}';
}
const equal=(a,b)=>canonical(a)===canonical(b);
const digest=async v=>sha256Bytes(new TextEncoder().encode(canonical(v)));
const copy=v=>JSON.parse(canonical(v));
const ref=d=>({id:d.project.id,createdAt:d.project.createdAt});
const key=p=>p.id+'|'+p.createdAt;
const prefix=(next,prior)=>Array.isArray(next)&&Array.isArray(prior)&&next.length>=prior.length&&equal(next.slice(0,prior.length),prior);
const KINDS=['graph_migrate','graph_add','graph_remove','graph_confirm','graph_discard','milestones_migrate','milestone_add','milestone_append'];
const EVENT_KEYS=['seq','dossierSeq','dossierHistorySha256','kind','actor','at','note','payload','previousEventSha256','eventSha256'];
const withoutHash=e=>Object.fromEntries(Object.entries(e).filter(([k])=>k!=='eventSha256'));

// Return independently validated historical state for exactly this prefix.
// Never accept supplied snapshot as the sole authority; adapter must rebuild
// from actual v1 events. Validate state and compare exact history before use.
function historyContext(d,replayAt,budget){
 const cache=new Map();
 return async seq=>{
  req(Number.isSafeInteger(seq)&&seq>=1&&seq<=d.history.length,'Referencia de historial documental fuera de rango.');
  if(cache.has(seq))return cache.get(seq);
  budget.prefixes++;budget.visits+=d.history.length;
  req(budget.prefixes<=MAX_HISTORY_PREFIXES&&budget.visits<=MAX_HISTORY_EVENT_VISITS,'Presupuesto de replay histórico excedido; conserva registros separados.');
  const h=seq===d.history.length?d:await (typeof replayAt==='function'?replayAt(d,seq):dossierAtHistory(d,seq));
  validateDossier(h);req(equal(ref(h),ref(d))&&equal(h.history,d.history.slice(0,seq)),'Replay no corresponde al prefijo documental declarado.');
  const capturedBytes=bytes(canonical(h));budget.bytes+=capturedBytes;req(budget.bytes<=MAX_HISTORY_CACHE_BYTES,'Presupuesto de instantáneas históricas excedido; conserva registros separados.');
  const value={dossier:h,sha256:await digest(h.history),bytes:capturedBytes};cache.set(seq,value);return value;
 };
}
function knownGraph(g,d){
 validateGraph(g,d);const ids=new Set(d.items.map(i=>i.id));
 req(g.edges.every(e=>ids.has(e.downstream)&&ids.has(e.prerequisite))&&g.scopeMarks.every(m=>ids.has(m.itemId))&&g.confirmations.every(c=>ids.has(c.itemId)),'Grafo contiene referencia huérfana.');
 return g;
}
function knownMilestones(r,d){const ids=new Set(d.items.map(i=>i.id));req(r.milestones.every(m=>id(m.id)&&m.itemIds.every(i=>ids.has(i))),'Hito contiene identificador inválido o referencia huérfana.');}
const retimeGraph=(g,kind,at)=>{
 if(kind==='graph_add')return {...g,edges:g.edges.map(e=>e.sequence===g.sequence?{...e,at}:e),scopeMarks:g.scopeMarks.map(m=>m.sequence===g.sequence?{...m,at}:m)};
 if(kind==='graph_remove')return {...g,scopeMarks:g.scopeMarks.map(m=>m.sequence===g.sequence?{...m,at}:m)};
 return g;
};
const latest=(events,kind)=>[...events].reverse().find(e=>e.kind===kind)||null;
function stageHistoryCurrent(d,itemIds,anchorSeq,targetSeq,kind){
 if(!Number.isSafeInteger(anchorSeq)||anchorSeq>targetSeq)return false;
 const selected=new Set(itemIds);
 return !d.history.slice(anchorSeq,targetSeq).some(e=>selected.has(e.itemId)&&!(kind==='readiness'&&e.type==='status_changed'&&e.details.data.action==='submitted'));
}
function verifyStageCursor(m,e,anchorSeq,d,anchors){
 if(e.kind==='submission'||e.kind==='decision'){
  const stage=e.kind==='submission'?'readiness':'submission';
  const reference=e.kind==='submission'?e.readinessEventSha256:e.submissionEventSha256;
  req(stageHistoryCurrent(d,m.itemIds,anchors.get(m.id+'|'+reference),anchorSeq,stage),'La historia documental seleccionada cambió desde la declaración de hito referenciada.');
 }
 anchors.set(m.id+'|'+e.eventSha256,anchorSeq);
}
function milestoneFreshness(register,d,anchors){
 return (register?.milestones||[]).map(m=>{
  const stages={};
  for(const kind of ['readiness','submission','decision']){
   const e=latest(m.events,kind),anchorSeq=e?anchors.get(m.id+'|'+e.eventSha256):null;
   stages[kind]=e?{anchorSeq,historyCurrent:stageHistoryCurrent(d,m.itemIds,anchorSeq,d.history.length,kind)}:null;
  }
  // An external declaration cannot be current when its own referenced
  // submission has become stale, even if no metadata bytes changed.
  return {id:m.id,...stages};
 });
}
async function verifyLegacyMilestones(r,witnesses,d,context,maxSeq,anchors){
 await validateMilestoneRegister(r,d);knownMilestones(r,d);
 req(Array.isArray(witnesses)&&witnesses.length===r.milestones.length,'Migración de hitos requiere testigos exactos para cada instantánea.');
 const used=new Set();
 for(const w of witnesses){
  req(fields(w,['id','initialSeq','eventSeqs'])&&!used.has(w.id),'Testigo de hito repetido o inválido.');used.add(w.id);
  const m=r.milestones.find(x=>x.id===w.id);req(m&&Array.isArray(w.eventSeqs)&&w.eventSeqs.length===m.events.length,'Testigo de hito incompleto.');
  const seqs=[w.initialSeq,...w.eventSeqs],snaps=[m.initialSnapshot,...m.events.map(e=>e.snapshot)];
  let previous=0;
  for(let i=0;i<seqs.length;i++){
   req(Number.isSafeInteger(seqs[i])&&seqs[i]>=previous&&seqs[i]<=maxSeq,'Testigo histórico no monotónico o futuro.');previous=seqs[i];
   const h=(await context(seqs[i])).dossier;
   req(!h.project.archivedAt&&equal(await captureMilestone(h,m.itemIds),snaps[i]),'Instantánea de hito no corresponde a evidencia histórica del expediente.');
   if(i>0)verifyStageCursor(m,m.events[i-1],seqs[i],d,anchors);
  }
 }
 return r;
}
async function replayExtension(entry,d,replayAt,budget){
 req(fields(entry,['project','events','headSha256'])&&equal(entry.project,ref(d))&&Array.isArray(entry.events)&&entry.events.length>0&&entry.events.length<=MAX_EXTENSION_EVENTS&&hash(entry.headSha256),'Extensión de proyecto inválida.');
 inspectMetadata(entry);
 const context=historyContext(d,replayAt,budget);let prior=null,lastSeq=0,graph=null,milestones=null;const anchors=new Map();
 for(let i=0;i<entry.events.length;i++){
  const e=entry.events[i];req(fields(e,EVENT_KEYS)&&e.seq===i+1&&KINDS.includes(e.kind)&&text(e.actor,120)&&text(e.note,1000)&&stamp(e.at)&&(!prior||e.at>=prior.at)&&Number.isSafeInteger(e.dossierSeq)&&e.dossierSeq>=lastSeq&&hash(e.dossierHistorySha256)&&e.previousEventSha256===(prior?.eventSha256||null)&&hash(e.eventSha256)&&await digest(withoutHash(e))===e.eventSha256,'Historial de extensión inválido o alterado.');
  const historical=await context(e.dossierSeq),h=historical.dossier,p=e.payload;req(historical.sha256===e.dossierHistorySha256,'Hash de historial documental no coincide.');
  req(!h.project.archivedAt,'No se registran decisiones de extensión mientras el proyecto está archivado.');
  if(e.kind==='graph_migrate'){
   req(graph===null&&fields(p,['legacyGraph']),'Sólo se admite una migración inicial explícita del grafo.');
   const legacy=knownGraph(p.legacyGraph,h);
   // Legacy confirmations are retained in this immutable migration event,
   // never silently promoted into the replayed current graph.
   graph={...copy(legacy),confirmations:[]};
  }else if(e.kind.startsWith('graph_')){
   graph=graph||createGraph(h);
   if(e.kind==='graph_add'||e.kind==='graph_remove'){
    req(fields(p,['downstream','prerequisite']),'Relación de grafo inválida.');
    graph=retimeGraph((e.kind==='graph_add'?addDependency:removeDependency)(graph,h,p.downstream,p.prerequisite,e.actor,e.note),e.kind,e.at);
   }else {
    req(fields(p,['itemId']),'Declaración de grafo inválida.');
    if(e.kind==='graph_confirm'){
     budget.derivedBytes+=historical.bytes;budget.graphHashes+=2*h.items.length;
     req(budget.derivedBytes<=MAX_DERIVED_REPLAY_BYTES&&budget.graphHashes<=MAX_GRAPH_CONFIRMATION_HASH_WORK,'Presupuesto de replay de extensiones excedido.');
     graph=await confirmDependencies(graph,h,p.itemId,e.actor,e.note);
     graph={...graph,confirmations:graph.confirmations.map(c=>c.itemId===p.itemId?{...c,at:e.at}:c)};
    }else{
     req(h.items.some(i=>i.id===p.itemId&&i.archived)&&(graph.scopeMarks.some(m=>m.itemId===p.itemId)||graph.confirmations.some(c=>c.itemId===p.itemId)),'Sólo se retira una declaración existente de documento archivado.');
     graph=discardConfirmation(graph,h,p.itemId,e.actor,e.note);
    }
   }
   knownGraph(graph,h);
  }else if(e.kind==='milestones_migrate'){
   req(milestones===null&&fields(p,['legacyRegister','witnesses']),'Sólo se admite una migración inicial explícita de hitos.');
   milestones=await verifyLegacyMilestones(p.legacyRegister,p.witnesses,h,context,e.dossierSeq,anchors);
  }else {
   milestones=milestones||createMilestoneRegister(h);
   if(e.kind==='milestone_add'){
    req(fields(p,['id','name','dueDate','contractRef','itemIds'])&&id(p.id),'Definición de hito inválida.');
    milestones=await addMilestone(milestones,h,{...p,actor:e.actor,recordedAt:e.at,note:e.note});
   }else{
    req(fields(p,['id','kind','declaredDate','externalParty','reference','receipt','decision'])&&id(p.id),'Evento de hito inválido.');
    const {id:milestoneId,...input}=p;milestones=await appendMilestoneEvent(milestones,h,milestoneId,{...input,actor:e.actor,recordedAt:e.at,note:e.note});
    const m=milestones.milestones.find(x=>x.id===milestoneId);verifyStageCursor(m,m.events.at(-1),e.dossierSeq,d,anchors);
   }
   knownMilestones(milestones,h);
  }
  budget.derivedBytes+=bytes(canonical(e.kind.startsWith('graph_')?graph:milestones));
  req(budget.derivedBytes<=MAX_DERIVED_REPLAY_BYTES,'Presupuesto de replay de extensiones excedido.');
  prior=e;lastSeq=e.dossierSeq;
 }
 req(prior.eventSha256===entry.headSha256,'Cabeza de extensión no coincide.');
 if(graph)knownGraph(graph,d);
 if(milestones){await validateMilestoneRegister(milestones,d);knownMilestones(milestones,d);}
 return {project:entry.project,graph,milestones,milestoneFreshness:milestoneFreshness(milestones,d,anchors)};
}
export function optInWorkspaceV2(workspace,{acknowledged=false}={}){
 req(acknowledged===true,'Activa explícitamente la cartera v2; no se migra en silencio.');
 validateWorkspace(workspace);return {schema:V2_SCHEMA,workspace:copy(workspace),extensions:[]};
}
export async function validateWorkspaceV2(body,{replayAt}={}){
 req(fields(body,['schema','workspace','extensions'])&&body.schema===V2_SCHEMA&&Array.isArray(body.extensions),'Formato de cartera v2 inválido.');
 req(bytes(canonical(body))<=MAX_V2_BYTES-100,'Cartera v2 excede el límite portable de 8 MB.');
 validateWorkspace(body.workspace);
 req(body.extensions.length<=body.workspace.projects.length,'Extensiones de proyecto excedidas.');
 const projects=new Map(body.workspace.projects.map(d=>[key(ref(d)),d])),seen=new Set(),derived=[],budget={prefixes:0,visits:0,bytes:0,derivedBytes:0,graphHashes:0};
 req(body.extensions.reduce((n,e)=>n+(Array.isArray(e?.events)?e.events.length:0),0)<=MAX_TOTAL_EXTENSION_EVENTS,'Cantidad total de eventos de extensión excedida.');
 for(const entry of body.extensions){
  const k=entry?.project&&key(entry.project),d=projects.get(k);
  req(d&&!seen.has(k),'Extensión duplicada, huérfana o de otra creación de proyecto.');seen.add(k);
  derived.push(await replayExtension(entry,d,replayAt,budget));
 }
 req(bytes(canonical(derived))<=MAX_DERIVED_STATE_BYTES,'Estado derivado de extensiones supera 8 MB.');
 return {body,derived};
}
export async function appendWorkspaceExtension(body,projectId,input,{replayAt}={}){
 await validateWorkspaceV2(body,{replayAt});
 req(fields(input,['kind','actor','at','note','payload'])&&KINDS.includes(input.kind)&&text(input.actor,120)&&text(input.note,1000)&&stamp(input.at),'Declaración de extensión inválida.');
 const d=body.workspace.projects.find(x=>x.project.id===projectId);req(d&&!d.project.archivedAt,'Proyecto no encontrado o archivado.');
 const prior=body.extensions.find(x=>equal(x.project,ref(d))),events=prior?.events||[];
 req(events.length<MAX_EXTENSION_EVENTS,'Historial de extensión lleno. Exporta; no se sobreescribe.');
 const event={seq:events.length+1,dossierSeq:d.history.length,dossierHistorySha256:await digest(d.history),...copy(input),previousEventSha256:prior?.headSha256||null};
 event.eventSha256=await digest(event);
 const entry={project:ref(d),events:[...events,event],headSha256:event.eventSha256};
 const next={...body,extensions:[...body.extensions.filter(x=>x!==prior),entry]};await validateWorkspaceV2(next,{replayAt});return next;
}
export async function exportWorkspaceV2(body,options={}){
 await validateWorkspaceV2(body,options);const envelope={...body,sha256:await digest(body)},raw=canonical(envelope);
 req(bytes(raw)<=MAX_V2_BYTES,'Cartera v2 supera 8 MB.');return raw;
}
export async function importWorkspaceVersioned(raw,{enableV2=false,replayAt}={}){
 req(typeof raw==='string'&&raw.length<=MAX_V2_BYTES&&bytes(raw)<=MAX_V2_BYTES,'Cartera supera 8 MB.');
 const e=JSON.parse(raw);
 if(e.schema!=='project-workspace/v2')return {version:1,workspace:await importWorkspace(raw)};
 req(enableV2===true,'La cartera v2 requiere activación explícita; no se descartan extensiones.');
 req(fields(e,['schema','workspace','extensions','sha256'])&&hash(e.sha256)&&canonical(e)===raw.trim(),'JSON v2 no canónico o incompatible.');
 const {sha256,...body}=e;req(await digest(body)===sha256,'Hash de cartera v2 no coincide.');
 return {version:2,...await validateWorkspaceV2(body,{replayAt})};
}
export async function updateWorkspaceV2Base(body,nextWorkspace,{replayAt}={}){
 await validateWorkspaceV2(body,{replayAt});validateWorkspace(nextWorkspace);
 const next=new Map(nextWorkspace.projects.map(d=>[d.project.id,d]));
 for(const d of body.workspace.projects){
  const target=next.get(d.project.id);req(target&&equal(ref(target),ref(d))&&prefix(target.history,d.history),'No se sobrescribe ni elimina una historia de proyecto divergente.');
 }
 const updated={...body,workspace:copy(nextWorkspace)};await validateWorkspaceV2(updated,{replayAt});return updated;
}
export async function deleteWorkspaceV2Project(body,projectId,typedName,{replayAt}={}){
 await validateWorkspaceV2(body,{replayAt});
 const workspace=deleteProject(body.workspace,projectId,typedName),next={...body,workspace,extensions:body.extensions.filter(e=>e.project.id!==projectId)};
 await validateWorkspaceV2(next,{replayAt});return next;
}
export async function assertWorkspaceV2Forward(current,next,{replayAt}={}){
 await validateWorkspaceV2(current,{replayAt});await validateWorkspaceV2(next,{replayAt});
 await updateWorkspaceV2Base(current,next.workspace,{replayAt});
 for(const entry of current.extensions){
  const e=next.extensions.find(x=>equal(x.project,entry.project));
  req(e&&prefix(e.events,entry.events),'Historia de extensión más antigua o divergente; no se sobrescribe.');
 }
 return next;
}
// A single new opt-in key is the only v2 write target; never dual-write v1.
// Caller must provide exact previously observed raw bytes; read after all
// asynchronous validation, compare, then write synchronously. Multi-tab true
// CAS still needs a navigator.locks integration; server must enforce CAS.
export async function writeWorkspaceV2(body,storage,expectedRaw,options={}){
 req(expectedRaw===null||typeof expectedRaw==='string','Se requiere base CAS observada.');
 const raw=await exportWorkspaceV2(body,options);req(bytes(raw)<=MAX_V2_LOCAL_BYTES,'Cartera v2 supera el límite local de 4 MB.');
 if(expectedRaw!==null){
  const previous=(await importWorkspaceVersioned(expectedRaw,{enableV2:true,replayAt:options.replayAt})).body;
  if(options.deletedProject){
   req(fields(options.deletedProject,['id','typedName']),'Eliminación v2 explícita inválida.');
   const expected=await deleteWorkspaceV2Project(previous,options.deletedProject.id,options.deletedProject.typedName,options);
   // updatedAt is a local timestamp; all other resulting content must agree.
   req(equal({...expected,workspace:{...expected.workspace,updatedAt:body.workspace.updatedAt}},body),'Eliminación v2 cambió más de lo aprobado.');
  }else await assertWorkspaceV2Forward(previous,body,options);
 }
 const check=()=>{if(options.beforeWrite)options.beforeWrite();req(storage.getItem(V2_LOCAL_KEY)===expectedRaw,'La cartera v2 cambió; no se sobrescribe.');};
 check();
 if(options.beforeCommit){await options.beforeCommit(raw);check();}
 storage.setItem(V2_LOCAL_KEY,raw);return raw;
}
