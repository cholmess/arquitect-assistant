import {LOCAL_KEY,readLocalWorkspace,exportWorkspace,validateWorkspace,dossierAtHistory,sha256Bytes} from './dossierModel';
import {exportGraph} from './dependencyGraphModel';
import {exportMilestoneRegister,captureMilestone} from './contractMilestoneModel';
import {V2_LOCAL_KEY,optInWorkspaceV2,appendWorkspaceExtension,validateWorkspaceV2,importWorkspaceVersioned,writeWorkspaceV2,exportWorkspaceV2,updateWorkspaceV2Base,MAX_V2_LOCAL_BYTES,MAX_HISTORY_PREFIXES,MAX_HISTORY_EVENT_VISITS,MAX_HISTORY_CACHE_BYTES} from './workspaceExtensionsModel';
import {awaitCommittedV2,recordCommitV2} from './workspaceV2Head';
export const V2_LOCK='arquitect-assistant:workspace-v2:exclusive';
const req=(ok,msg)=>{if(!ok)throw new Error(msg);};
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const equal=(a,b)=>canonical(a)===canonical(b);
const key=d=>d.project.id+'|'+d.project.createdAt;
const now=()=>new Date().toISOString();
export function hasWorkspaceLock(locks=globalThis.navigator?.locks){return typeof locks?.request==='function';}
async function locked(locks,fn,signal){req(hasWorkspaceLock(locks),'Este navegador no ofrece Web Locks. La cartera v2 permanece de sólo lectura.');return locks.request(V2_LOCK,signal?{mode:'exclusive',signal}:{mode:'exclusive'},fn);}
export async function readLocalV2(storage=globalThis.localStorage){
 const raw=storage.getItem(V2_LOCAL_KEY);req(raw!==null,'No existe una cartera v2 guardada.');
 const v=await importWorkspaceVersioned(raw,{enableV2:true});req(v.version===2,'La clave v2 no contiene una cartera v2.');
 return {raw,body:v.body,derived:v.derived};
}
export async function saveLocalV2(body,expectedRaw,{storage=globalThis.localStorage,locks=globalThis.navigator?.locks,beforeWrite,deletedProject,beforeLockedWrite,signal}={}){
 const {derived}=await validateWorkspaceV2(body);
 const raw=await locked(locks,async()=>{
  await awaitCommittedV2(storage);
  if(beforeLockedWrite){
   req(storage.getItem(V2_LOCAL_KEY)===expectedRaw,'La cartera v2 cambió; no se sobrescribe.');
   if(beforeWrite)beforeWrite();
   await beforeLockedWrite();
  }
  return writeWorkspaceV2(body,storage,expectedRaw,{deletedProject,beforeWrite,beforeCommit:recordCommitV2});
 },signal);
 return {raw,body,derived};
}
export async function activateLocalV2(body,expectedV1Raw,{storage=globalThis.localStorage,locks=globalThis.navigator?.locks,beforeWrite}={}){
 const check=()=>{
  if(beforeWrite)beforeWrite();
  req(storage.getItem(LOCAL_KEY)===expectedV1Raw,'La cartera v1 cambió durante la migración. No se activó v2.');
  req(storage.getItem(V2_LOCAL_KEY)===null,'Ya existe una cartera v2; no se sobrescribe.');
  const persisted=readLocalWorkspace(storage);
  req(expectedV1Raw===null?(body.workspace.projects.length===0&&body.workspace.selectedId===null):equal(persisted,body.workspace),'La cartera v1 guardada no coincide con la base exacta de migración.');
 };
 const {derived}=await validateWorkspaceV2(body);
 const raw=await locked(locks,async()=>{await awaitCommittedV2(storage);check();return writeWorkspaceV2(body,storage,null,{beforeWrite:check,beforeCommit:recordCommitV2});});
 return {raw,body,derived};
}
export async function resolveMilestoneWitnesses(register,d,anchors={}){
 const n=d.history.length;req(n<=MAX_HISTORY_PREFIXES&&n*n<=MAX_HISTORY_EVENT_VISITS,'Historial demasiado amplio para resolver testigos automáticamente.');
 req(n*register.milestones.length<=1000,'Demasiadas instantáneas para resolver testigos automáticamente.');
 const targets=register.milestones.map(m=>({m,snapshots:[m.initialSnapshot,...m.events.map(e=>e.snapshot)],witnesses:[anchors[m.id+'|initial'],...m.events.map(e=>anchors[m.id+'|'+e.eventSha256])],matches:[m.initialSnapshot,...m.events.map(e=>e.snapshot)].map(()=>[])}));
 let work=0;
 for(let seq=1;seq<=n;seq++){
  const h=dossierAtHistory(d,seq);if(h.project.archivedAt)continue;
  work+=new TextEncoder().encode(canonical(h)).byteLength;req(work<=MAX_HISTORY_CACHE_BYTES,'Presupuesto de testigos históricos excedido.');
  for(const t of targets){
   const snap=await captureMilestone(h,t.m.itemIds);
   for(let i=0;i<t.snapshots.length;i++){const s=t.snapshots[i],a=t.witnesses[i];
    if(a&&a.seq!==seq)continue;
    if(a){const prefixSha=await sha256Bytes(new TextEncoder().encode(canonical(h.history)));req(prefixSha===a.historySha256,'El testigo de sesión no corresponde al historial actual.');}
    if(s.snapshotSha256===snap.snapshotSha256&&equal(s,snap))t.matches[i].push(seq);
   }
  }
 }
 return targets.map(t=>{
  req(t.matches.every(m=>m.length===1),'Hay instantáneas de hito sin testigo único. Conserva el registro histórico por separado y vuelve a declarar sobre versiones vigentes.');
  return {id:t.m.id,initialSeq:t.matches[0][0],eventSeqs:t.matches.slice(1).map(m=>m[0])};
 });
}
export async function prepareLocalV2Migration(workspace,graphs,milestones,actor,milestoneAnchors=new Map()){
 validateWorkspace(workspace);req(typeof actor==='string'&&actor.trim()&&actor===actor.trim(),'Indica un nombre declarado para la migración.');
 let body=optInWorkspaceV2(workspace,{acknowledged:true});
 const backup={schema:'workspace-v2-recovery/v1',base:await exportWorkspace(workspace),graphs:[],milestones:[]},unmigrated=[],legacyConfirmations=[];
 for(const d of workspace.projects){
  const g=graphs.get(key(d)),r=milestones.get(key(d));
  if(g){
   backup.graphs.push({projectId:d.project.id,projectCreatedAt:d.project.createdAt,portableJson:await exportGraph(g,d)});
   if(g.confirmations.length)legacyConfirmations.push({project:d.project.name,count:g.confirmations.length});
   try{body=await appendWorkspaceExtension(body,d.project.id,{kind:'graph_migrate',actor,at:now(),note:'Migración explícita de grafo de sesión; confirmaciones históricas requieren nueva declaración.',payload:{legacyGraph:g}});}
   catch(e){unmigrated.push({project:d.project.name,kind:'Grafo',reason:e.message});}
  }
  if(r){
   const anchors=milestoneAnchors.get(key(d))||{};
   backup.milestones.push({projectId:d.project.id,projectCreatedAt:d.project.createdAt,envelope:await exportMilestoneRegister(r),sessionAnchors:anchors});
   try{
    const witnesses=await resolveMilestoneWitnesses(r,d,anchors);
    body=await appendWorkspaceExtension(body,d.project.id,{kind:'milestones_migrate',actor,at:now(),note:'Migración explícita con testigos exactos de historial documental.',payload:{legacyRegister:r,witnesses}});
   }catch(e){unmigrated.push({project:d.project.name,kind:'Hitos',reason:e.message});}
  }
 }
 const sha256=await sha256Bytes(new TextEncoder().encode(canonical(backup)));
 return {body,backup:{...backup,sha256},unmigrated,legacyConfirmations};
}

// Restore an exact user-selected canonical v2 backup, never a v1 file or
// a guessed merge. Corrupt-key replacement is explicitly separate from
// forward import and regular v2 writes.
export const CORRUPT_RESTORE_TEXT='REEMPLAZAR V2 DAÑADA';
export async function inspectV2Backup(raw){
 const value=await importWorkspaceVersioned(raw,{enableV2:true});
 req(value.version===2,'Selecciona un respaldo completo de cartera v2, no una base v1.');
 const canonicalRaw=await exportWorkspaceV2(value.body);
 req(new TextEncoder().encode(canonicalRaw).byteLength<=MAX_V2_LOCAL_BYTES,'El respaldo supera el límite local v2 de 4 MB.');
 req(canonicalRaw===raw.trim(),'El archivo seleccionado no conserva la versión canónica verificada.');
 return {raw:canonicalRaw,body:value.body,derived:value.derived,sha256:JSON.parse(canonicalRaw).sha256};
}
export function rawRecoveryBackup(v1Raw,v2Raw){
 req((v1Raw===null||typeof v1Raw==='string')&&(v2Raw===null||typeof v2Raw==='string'),'Copia local incompatible.');
 // JSON escaping preserves exact localStorage strings, including malformed
 // JSON or unmatched UTF-16 surrogate code units that Blob(raw) could alter.
 return {schema:'workspace-local-raw-recovery/v1',keys:[{key:LOCAL_KEY,raw:v1Raw},{key:V2_LOCAL_KEY,raw:v2Raw}]};
}
export async function restoreLocalV2Backup(raw,{expectedV1Raw,expectedV2Raw,confirmed=false,backupAcknowledged=false,typed='',storage=globalThis.localStorage,locks=globalThis.navigator?.locks,beforeWrite}={}){
 req(confirmed===true,'Confirma la versión exacta del respaldo seleccionado.');
 req((expectedV1Raw===null||typeof expectedV1Raw==='string')&&(expectedV2Raw===null||typeof expectedV2Raw==='string'),'Se requieren ambas bases locales observadas.');
 const corrupt=expectedV2Raw!==null;
 req((expectedV1Raw===null&&expectedV2Raw===null)||backupAcknowledged===true,'Conserva primero una copia exacta de las claves locales.');
 if(corrupt)req(typed===CORRUPT_RESTORE_TEXT,'Escribe la confirmación exacta de recuperación.');
 const selected=await inspectV2Backup(raw);
 const check=()=>{
  if(beforeWrite)beforeWrite();
  req(storage.getItem(LOCAL_KEY)===expectedV1Raw&&storage.getItem(V2_LOCAL_KEY)===expectedV2Raw,'Una clave local cambió durante la restauración; no se sobrescribió.');
 };
 return locked(locks,async()=>{
  await awaitCommittedV2(storage);check();
  if(corrupt){
   let validV2=false;
   try{validV2=(await importWorkspaceVersioned(expectedV2Raw,{enableV2:true})).version===2;}catch{/* invalid or unverifiable by current validator */}
   req(!validV2,'La copia v2 actual es válida: usa importación hacia adelante, no recuperación destructiva.');
  }else if(expectedV1Raw!==null){
   const legacy=readLocalWorkspace(storage);
   // The legacy v1 copy is retained exactly. A fresh restore that would
   // hide divergent v1 histories is rejected; use another browser profile.
   await updateWorkspaceV2Base(optInWorkspaceV2(legacy,{acknowledged:true}),selected.body.workspace);
  }
  check();await recordCommitV2(selected.raw);check();
  storage.setItem(V2_LOCAL_KEY,selected.raw);
  return {raw:selected.raw,body:selected.body,derived:selected.derived};
 });
}
