import {V2_LOCAL_KEY,assertWorkspaceV2Forward} from './workspaceExtensionsModel';
import {V2_LOCK,hasWorkspaceLock} from './workspaceV2Storage';
import {awaitCommittedV2} from './workspaceV2Head';
import {v2Envelope} from './serverWorkspaceV2Client';
import {RemoteWorkspaceError} from './serverWorkspaceClient';

const changed=()=>new RemoteWorkspaceError('local_changed','La copia local v2 cambió o dejó de estar disponible. No se inició otra escritura.');
const remoteChanged=()=>new RemoteWorkspaceError('conflict','La versión remota cambió. Consulta nuevamente; no se aplicó la copia anterior.');
const check=(ok,e)=>{if(!ok)throw e;};
export function assertLocalRemoteBasis(expected,{current,storage=globalThis.localStorage,allowed=()=>true}={}){
 check(expected&&typeof expected.raw==='string'&&current()===expected&&allowed()===true&&storage.getItem(V2_LOCAL_KEY)===expected.raw,changed());
 return expected;
}
export function sameRemoteBasis(a,b){
 return !!a&&!!b&&a.kind===b.kind&&a.workspaceId===b.workspaceId&&a.version===b.version&&
   (a.kind==='unavailable'||a.kind==='snapshot'&&a.digest===b.digest&&a.raw===b.raw);
}
export function assertRemoteBasis(expected,actual){
 check(sameRemoteBasis(expected,actual),remoteChanged());return actual;
}
// Before presenting a mutation option, validate the exact portable local copy
// and compare both directions using the same replay/prefix validator that local
// CAS uses. Never combine, prune or silently force divergent histories.
export async function classifyRemoteV2(local,remote){
 const l=await v2Envelope(local.body);
 check(l.raw===local.raw,changed());
 if(remote.kind==='unavailable')return {kind:'unavailable',canSave:true,canLoad:false,localDigest:l.digest,reason:'La copia no es accesible; sólo se puede solicitar creación con versión esperada 0.'};
 const r=await v2Envelope(remote.snapshot);
 check(r.raw===remote.raw&&r.digest===remote.digest,new RemoteWorkspaceError('invalid','La copia remota no conserva su huella exacta.'));
 if(r.raw===l.raw)return {kind:'same',canSave:false,canLoad:false,localDigest:l.digest,reason:'Ambas copias son idénticas. No necesitas reemplazar nada.'};
 const forward=async(a,b)=>{try{await assertWorkspaceV2Forward(a,b);return true;}catch{return false;}};
 const canSave=await forward(remote.snapshot,local.body),canLoad=await forward(local.body,remote.snapshot);
 return {kind:canSave&&canLoad?'compatible':canSave?'local_forward':canLoad?'remote_forward':'divergent',canSave,canLoad,localDigest:l.digest,
  reason:canSave||canLoad?'Se permite únicamente la dirección que conserva todos los historiales de la copia destino.':'Historias divergentes o eliminaciones: no se sobrescribe ni se combina. Conserva ambos respaldos y usa otro perfil si necesitas examinarlos.'};
}
// The write request starts only while the existing V2 lock protects the
// selected exact local snapshot. It performs no local storage write. A
// server CAS is still necessary; never retry an uncertain PUT automatically.
export async function saveRemoteFromLocal(expected,remote,{current,allowed,storage=globalThis.localStorage,locks=globalThis.navigator?.locks,put,signal}){
 check(hasWorkspaceLock(locks),changed());
 return locks.request(V2_LOCK,signal?{mode:'exclusive',signal}:{mode:'exclusive'},async()=>{
  await awaitCommittedV2(storage);
  assertLocalRemoteBasis(expected,{current,allowed,storage});
  const relation=await classifyRemoteV2(expected,remote);
  check(relation.canSave,new RemoteWorkspaceError('divergent',relation.reason));
  assertLocalRemoteBasis(expected,{current,allowed,storage});
  return put(expected.body,remote.version,()=>assertLocalRemoteBasis(expected,{current,allowed,storage}));
 });
}
