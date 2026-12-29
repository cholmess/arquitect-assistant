import {sha256Bytes,validateDossier} from './dossierModel';
import {civilDay,itemState,localCivilDate} from './dossierReportModel';

export const SCHEMA='dossier-dependencies/v1',MAX_EDGES=800,MAX_GRAPH_BYTES=1024*1024;
const req=(ok,msg)=>{if(!ok)throw new Error(msg);};
const id=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(v)&&!['__proto__','constructor','prototype'].includes(v.toLowerCase());
const clean=(v,n)=>typeof v==='string'&&v===v.trim()&&v.length>0&&v.length<=n&&!/[\p{Cc}\p{Cf}\p{Cs}\u2028\u2029]/u.test(v);
const stamp=v=>typeof v==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const keys=(v,a)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===a.length&&a.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const sort=(a,b)=>a<b?-1:a>b?1:0;
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const digest=async v=>sha256Bytes(new TextEncoder().encode(canonical(v)));
const pair=e=>e.downstream+'|'+e.prerequisite;
const edgeSort=(a,b)=>sort(pair(a),pair(b));
const bound=(g,d)=>g.projectId===d.project.id&&g.projectCreatedAt===d.project.createdAt;
export function createGraph(d){
 validateDossier(d);return {schema:SCHEMA,projectId:d.project.id,projectCreatedAt:d.project.createdAt,sequence:0,edges:[],scopeMarks:[],confirmations:[]};
}
function topology(g,nodes){
 const parents=new Map([...nodes].map(n=>[n,[]]));
 for(const e of g.edges)parents.get(e.downstream).push(e);
 const visiting=new Set(),finished=new Set(),order=[];
 function visit(n){
  req(!visiting.has(n),'La dependencia formaría un ciclo.');
  if(finished.has(n))return;
  visiting.add(n);for(const e of parents.get(n))visit(e.prerequisite);visiting.delete(n);finished.add(n);order.push(n);
 }
 nodes.forEach(visit);return {parents,order};
}
export function validateGraph(g,d,{strictItems=false}={}){
 req(keys(g,['schema','projectId','projectCreatedAt','sequence','edges','scopeMarks','confirmations'])&&g.schema===SCHEMA&&id(g.projectId)&&stamp(g.projectCreatedAt)&&bound(g,d),'Grafo no corresponde a este proyecto.');
 req(Number.isSafeInteger(g.sequence)&&g.sequence>=0&&Array.isArray(g.edges)&&g.edges.length<=MAX_EDGES&&Array.isArray(g.scopeMarks)&&g.scopeMarks.length<=200&&Array.isArray(g.confirmations)&&g.confirmations.length<=200,'Límite o estructura del grafo inválida.');
 const active=new Set(d.items.filter(i=>!i.archived).map(i=>i.id)),nodes=new Set(d.items.map(i=>i.id)),pairs=new Set(),numbers=new Set(),acks=new Set();
 for(const e of g.edges){
  req(keys(e,['downstream','prerequisite','sequence','actor','reason','at'])&&id(e.downstream)&&id(e.prerequisite)&&e.downstream!==e.prerequisite&&Number.isSafeInteger(e.sequence)&&e.sequence>0&&e.sequence<=g.sequence&&clean(e.actor,120)&&clean(e.reason,1000)&&stamp(e.at),'Dependencia inválida.');
  req(!pairs.has(pair(e))&&!numbers.has(e.sequence),'Dependencia duplicada.');pairs.add(pair(e));numbers.add(e.sequence);
  if(strictItems)req(active.has(e.downstream)&&active.has(e.prerequisite),'Dependencia a documento desconocido o archivado: corrige el grafo.');
  nodes.add(e.downstream);nodes.add(e.prerequisite);
 }
 const marks=new Map();
 for(const m of g.scopeMarks){
  req(keys(m,['itemId','sequence','actor','reason','at'])&&id(m.itemId)&&Number.isSafeInteger(m.sequence)&&m.sequence>0&&m.sequence<=g.sequence&&clean(m.actor,120)&&clean(m.reason,1000)&&stamp(m.at)&&!marks.has(m.itemId),'Versión de alcance de dependencias inválida.');
  if(strictItems)req(active.has(m.itemId),'Versión de alcance de documento archivado o desconocido.');marks.set(m.itemId,m);nodes.add(m.itemId);
 }
 for(const e of g.edges)req(marks.has(e.downstream)&&marks.get(e.downstream).sequence>=e.sequence,'Relación sin versión de alcance vigente.');
 for(const c of g.confirmations){
  req(keys(c,['itemId','fingerprint','actor','reason','at'])&&id(c.itemId)&&hash(c.fingerprint)&&clean(c.actor,120)&&clean(c.reason,1000)&&stamp(c.at)&&!acks.has(c.itemId),'Declaración de dependencias inválida o duplicada.');
  if(strictItems)req(active.has(c.itemId),'Declaración de documento desconocido o archivado.');acks.add(c.itemId);nodes.add(c.itemId);
 }
 req(nodes.size<=200,'Demasiados documentos en el grafo.');
 req(new TextEncoder().encode(canonical(g)).byteLength<=MAX_GRAPH_BYTES-100,'Grafo excede límite de 1 MB.');
 topology(g,nodes);return g;
}
function editable(d,actor,reason){req(!d.project.archivedAt,'Proyecto archivado: restaura antes de editar.');req(clean(actor,120)&&clean(reason,1000),'Indica nombre y justificación de la decisión.');}
const mark=(g,itemId,sequence,actor,reason,at)=>[...g.scopeMarks.filter(m=>m.itemId!==itemId),{itemId,sequence,actor,reason,at}];
export function addDependency(g,d,downstream,prerequisite,actor,reason){
 editable(d,actor,reason);validateGraph(g,d);
 const active=d.items.filter(i=>!i.archived).map(i=>i.id);
 req(active.includes(downstream)&&active.includes(prerequisite),'Selecciona documentos activos de este proyecto.');
 const sequence=g.sequence+1,at=new Date().toISOString();
 return validateGraph({...g,sequence,scopeMarks:mark(g,downstream,sequence,actor,reason,at),edges:[...g.edges,{downstream,prerequisite,sequence,actor,reason,at}]},d);
}
export function removeDependency(g,d,downstream,prerequisite,actor,reason){
 editable(d,actor,reason);validateGraph(g,d);
 req(g.edges.some(e=>e.downstream===downstream&&e.prerequisite===prerequisite),'Dependencia no encontrada.');
 // The remaining graph is an explicit current declaration; a prior confirmation
 // remains historical and cannot match this changed input signature.
 return validateGraph({...g,sequence:g.sequence+1,scopeMarks:mark(g,downstream,g.sequence+1,actor,reason,new Date().toISOString()),edges:g.edges.filter(e=>e.downstream!==downstream||e.prerequisite!==prerequisite)},d);
}
export function discardConfirmation(g,d,itemId,actor,reason){
 editable(d,actor,reason);validateGraph(g,d);
 req(!d.items.some(i=>i.id===itemId&&!i.archived),'Sólo se retiran declaraciones de documentos archivados o desconocidos.');
 req(!g.edges.some(e=>e.downstream===itemId),'Retira las relaciones del documento antes de su declaración.');
 return validateGraph({...g,sequence:g.sequence+1,scopeMarks:g.scopeMarks.filter(m=>m.itemId!==itemId),confirmations:g.confirmations.filter(c=>c.itemId!==itemId)},d);
}
export async function deriveDependencies(g,d,asOf=localCivilDate()){
 validateDossier(d);validateGraph(g,d);req(civilDay(asOf)!==null,'Fecha de corte inválida.');
 const items=new Map(d.items.map(i=>[i.id,i])),nodes=new Set([...items.keys(),...g.edges.flatMap(e=>[e.downstream,e.prerequisite]),...g.confirmations.map(c=>c.itemId),...g.scopeMarks.map(m=>m.itemId)]);
 const {parents,order}=topology(g,nodes),latest=new Map(),rows=new Map(),confirmed=new Map(g.confirmations.map(c=>[c.itemId,c])),marks=new Map(g.scopeMarks.map(m=>[m.itemId,m]));
 // Including item's last immutable event position and payload prevents a
 // revoke/re-review or A→B→A revision from resurrecting old confirmations.
 d.history.forEach((event,index)=>{if(event.itemId)latest.set(event.itemId,{index,event});});
 const inputs=new Map(await Promise.all([...nodes].map(async n=>[n,await digest({item:items.get(n)||null,lastEvent:latest.get(n)||null})])));
 for(const n of order){
  const item=items.get(n),state=item?itemState(item,asOf):null,edges=parents.get(n).slice().sort(edgeSort);
  const upstream=edges.map(e=>rows.get(e.prerequisite));
  const fingerprint=await digest({item:inputs.get(n),scopeMark:marks.get(n)||null,dependencies:edges.map((e,index)=>({edge:e,fingerprint:upstream[index].fingerprint}))});
  const c=confirmed.get(n),needsConfirmation=marks.has(n)||Boolean(c),fresh=Boolean(c&&c.fingerprint===fingerprint);
  const ownBlock=!item?'Documento desconocido':state.archived?'Documento archivado':state.pendingApplicability?'Aplicabilidad pendiente':state.validNA?'':!state.reviewed?(state.reason||state.nextAction||'Revisión pendiente'):'';
  const upstreamBlockers=[...new Set(upstream.flatMap(r=>r.ready?[]:[...r.rootBlockers]))].sort(sort);
  const canConfirm=!ownBlock&&!upstreamBlockers.length&&needsConfirmation&&!fresh;
  const selfBlock=ownBlock||(!upstreamBlockers.length&&needsConfirmation&&!fresh?'Confirmación de dependencias pendiente o desactualizada':'');
  const rootBlockers=[...new Set([...upstreamBlockers,...(selfBlock?[n]:[])])].sort(sort);
  rows.set(n,{id:n,title:item?.title||n,owner:item?.owner||'',dueDate:item?.dueDate||'',state,edges,fingerprint,scopeMark:marks.get(n)||null,confirmation:c||null,confirmationCurrent:fresh,needsConfirmation,canConfirm,ownBlock,upstreamBlockers,selfBlock,rootBlockers,ready:rootBlockers.length===0});
 }
 const dependents=new Map([...nodes].map(n=>[n,new Set()]));
 for(const e of g.edges)dependents.get(e.prerequisite).add(e.downstream);
 const affected=new Map([...nodes].map(n=>[n,new Set()]));
 for(const n of order.slice().reverse())for(const child of dependents.get(n)){affected.get(n).add(child);for(const dest of affected.get(child))affected.get(n).add(dest);}
 const relevant=[...rows.values()].filter(r=>r.edges.length||affected.get(r.id).size||r.needsConfirmation);
 const priorities=relevant.filter(r=>r.selfBlock).map(r=>{
  const blocked=[...affected.get(r.id)].filter(n=>rows.get(n).rootBlockers.includes(r.id));
  const dated=[r.id,...blocked].map(n=>rows.get(n).dueDate).filter(v=>civilDay(v)!==null).sort(sort);
  return {id:r.id,title:r.title,owner:r.owner,reason:r.selfBlock,blocked,earliestDeclaredDue:dated[0]||null};
 }).sort((a,b)=>sort(a.earliestDeclaredDue||'9999-99-99',b.earliestDeclaredDue||'9999-99-99')||b.blocked.length-a.blocked.length||sort(a.title,b.title));
 const dateConflicts=g.edges.filter(e=>{const a=civilDay(rows.get(e.prerequisite).dueDate),b=civilDay(rows.get(e.downstream).dueDate);return a!==null&&b!==null&&a>b;});
 return {rows:relevant,priorities,dateConflicts,ready:relevant.filter(r=>r.ready).length,asOf};
}
export async function confirmDependencies(g,d,itemId,actor,reason){
 editable(d,actor,reason);
 const report=await deriveDependencies(g,d),row=report.rows.find(r=>r.id===itemId);
 req(row?.canConfirm,'No se puede confirmar: resuelve bloqueos y revisa el documento primero.');
 const c={itemId,fingerprint:row.fingerprint,actor,reason,at:new Date().toISOString()};
 return validateGraph({...g,sequence:g.sequence+1,confirmations:[...g.confirmations.filter(x=>x.itemId!==itemId),c]},d);
}
export async function exportGraph(g,d){
 validateGraph(g,d);const envelope={graph:g,sha256:await digest(g)};
 const text=canonical(envelope);req(new TextEncoder().encode(text).byteLength<=MAX_GRAPH_BYTES,'Grafo excede límite de 1 MB.');return text;
}
export async function importGraph(text,d){
 req(typeof text==='string'&&text.length<=MAX_GRAPH_BYTES&&new TextEncoder().encode(text).byteLength<=MAX_GRAPH_BYTES,'Grafo excede límite de 1 MB.');
 // Only canonical exports admitted: alternate encodings / duplicated JSON keys
 // cannot be silently accepted by JSON.parse. Hash is integrity, not identity.
 const envelope=JSON.parse(text);req(keys(envelope,['graph','sha256'])&&hash(envelope.sha256)&&canonical(envelope)===text.trim(),'Formato de grafo no reconocido. Importa el JSON exportado sin modificar.');
 req(await digest(envelope.graph)===envelope.sha256,'Hash de grafo no coincide.');
 return validateGraph(envelope.graph,d,{strictItems:true});
}
