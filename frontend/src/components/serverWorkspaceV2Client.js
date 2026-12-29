// Optional same-origin remote metadata client. No automatic sync, storage, or
// cross-domain endpoints. The actual dossier model validates/replays received history.
import {MAX_V2_LOCAL_BYTES,exportWorkspaceV2} from './workspaceExtensionsModel';
import {validWorkspaceId,validWorkspaceCredential,RemoteWorkspaceError} from './serverWorkspaceClient';

const PREFIX='/api/v2/server-workspaces/';
const MAX_RESPONSE=MAX_V2_LOCAL_BYTES+64*1024;
const HASH=/^[a-f0-9]{64}$/;
const RESERVED=new Set(['__proto__','constructor','prototype']);
const STAMP=/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;
const invalid=()=>new RemoteWorkspaceError('invalid','La copia remota no tiene un formato, historial o huella verificable. No se aplicó ningún cambio local.');
const keys=(value,expected)=>value!==null&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===expected.length&&expected.every(k=>Object.prototype.hasOwnProperty.call(value,k));
const validVersion=v=>Number.isSafeInteger(v)&&v>=0;
const validDate=v=>typeof v==='string'&&STAMP.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;

// The canonical V2 envelope hash covers the complete base and extension journals.
export async function v2Envelope(body){
 const raw=await exportWorkspaceV2(body);
 if(new TextEncoder().encode(raw).byteLength>MAX_V2_LOCAL_BYTES)throw new RemoteWorkspaceError('size','La cartera supera el límite local v2 de 4 MB.');
 return {raw,digest:JSON.parse(raw).sha256};
}
function strictResponseJSON(text){
 // JSON.parse accepts duplicate keys. Do not let a malformed response silently
 // replace a field before the digest and frontend replay checks.
 const stack=[];
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(c==='"'){
   const start=i;
   for(i++;i<text.length;i++){
    if(text[i]==='\\'){i++;continue;}
    if(text[i]==='"')break;
   }
   if(i>=text.length)throw invalid();
   const frame=stack[stack.length-1];
   if(frame?.kind==='object'&&frame.key){
    const k=JSON.parse(text.slice(start,i+1));
    if(frame.seen.has(k)||RESERVED.has(k.toLowerCase()))throw invalid();
    frame.seen.add(k);frame.key=false;
   }
  }else if(c==='{'||c==='['){
   if(stack.length>=64)throw invalid();
   stack.push(c==='{'?{kind:'object',key:true,seen:new Set()}:{kind:'array'});
  }else if(c==='}'||c===']'){
   if(!stack.length)throw invalid();stack.pop();
  }else if(c===','){
   const frame=stack[stack.length-1];if(frame?.kind==='object')frame.key=true;
  }
 }
 if(stack.length)throw invalid();
 return JSON.parse(text);
}
function discard(response){
 // Stop consuming a response that cannot be used, including error bodies.
 try{const done=response.body?.cancel?.();if(done?.catch)done.catch(()=>{});}catch(_){/* stream already closed */}
}
async function boundedResponse(response){
 const contentType=response.headers?.get('content-type');
 if(typeof contentType!=='string'||contentType.split(';',1)[0].trim().toLowerCase()!=='application/json'){discard(response);throw invalid();}
 const length=response.headers?.get('content-length');
 if(length!==null&&length!==undefined&&(!/^\d+$/.test(length)||Number(length)>MAX_RESPONSE)){discard(response);throw invalid();}
 // Streaming with an actual byte ceiling. No unbounded response.text() fallback.
 if(typeof response.body?.getReader!=='function'){discard(response);throw invalid();}
 const reader=response.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});let count=0,text='';
 try{
  while(true){const {done,value}=await reader.read();if(done)break;
   if(!(value instanceof Uint8Array))throw invalid();count+=value.byteLength;if(count>MAX_RESPONSE)throw invalid();
   text+=decoder.decode(value,{stream:true});
  }
  text+=decoder.decode();return strictResponseJSON(text);
 }catch(e){try{await reader.cancel();}catch(_){/* response already closed */}if(e?.name==='AbortError')throw e;throw invalid();}
 finally{reader.releaseLock();}
}
async function verifiedResponse(response,id){
 try{
  const v=await boundedResponse(response);
  if(!keys(v,['workspace_id','version','snapshot_sha256','updated_at','snapshot'])||v.workspace_id!==id||!validVersion(v.version)||v.version===0||typeof v.snapshot_sha256!=='string'||!HASH.test(v.snapshot_sha256)||!validDate(v.updated_at))throw invalid();
  const {raw,digest}=await v2Envelope(v.snapshot); // exact full V2 history replay
  if(digest!==v.snapshot_sha256)throw invalid();
  return {kind:'snapshot',workspaceId:id,version:v.version,digest,updatedAt:v.updated_at,snapshot:v.snapshot,raw};
 }catch(e){if(e?.name==='AbortError')throw e;throw invalid();}
}
function responseError(status){
 switch(status){
  case 403:return new RemoteWorkspaceError('readonly','La credencial no permite guardar esta cartera remota.');
  case 404:return new RemoteWorkspaceError('unavailable','Espacio remoto no disponible, deshabilitado o credencial no autorizada.');
  case 409:return new RemoteWorkspaceError('conflict','La versión remota cambió. Tu cartera local se conserva; vuelve a consultar antes de guardar.');
  case 413:return new RemoteWorkspaceError('size','La instantánea supera el límite remoto de metadatos.');
  case 422:return new RemoteWorkspaceError('invalid','El servidor rechazó los metadatos. No se sobrescribió la cartera local.');
  case 429:return new RemoteWorkspaceError('busy','El almacenamiento está ocupado. Reintenta manualmente más tarde.');
  default:return new RemoteWorkspaceError('unavailable','El almacenamiento remoto v2 no está disponible. Tu cartera local no cambió.');
 }
}
// Dependency injection is for deterministic tests. The production panel uses
// window.location and fetch; the request URL is always a fixed relative path.
export function createServerWorkspaceV2Client({fetchImpl,location,beforeRequest}={}){
 const page=typeof window==='undefined'?null:window;
 if(fetchImpl===undefined)fetchImpl=page?.fetch?.bind(page);
 if(location===undefined)location=page?.location;
 function available(){return location?.protocol==='https:'&&typeof fetchImpl==='function'&&!!page?.crypto?.subtle&&typeof TextDecoder==='function';}
 async function request(method,id,token,signal,body,beforeSend){
  if(!available())throw new RemoteWorkspaceError('disabled','La copia remota requiere HTTPS en este mismo sitio.');
  if(!validWorkspaceId(id)||!validWorkspaceCredential(token))throw new RemoteWorkspaceError('credential','Identificador o credencial remota no compatible.');
  const path=PREFIX+encodeURIComponent(id),headers={'Accept':'application/json','Authorization':'Bearer '+token};
  if(body!==undefined)headers['Content-Type']='application/json';
  if(beforeRequest&&beforeRequest()!==true)throw new RemoteWorkspaceError('local_changed','La cartera local v2 cambió; no se envió una copia.');
  if(signal?.aborted)throw new DOMException('Aborted','AbortError');
  if(beforeSend)beforeSend();
  let response;
  try{
   response=await fetchImpl(path,{method,headers,body,signal,mode:'same-origin',credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer'});
  }catch(e){if(e?.name==='AbortError')throw e;throw new RemoteWorkspaceError('unavailable','No se pudo contactar el almacenamiento remoto. Tu cartera local no cambió.');}
  // Reject redirects or a non-matching URL even in environments with an
  // unusual fetch adapter. Never follow a URL supplied by a response.
  if(response.redirected){discard(response);throw invalid();}
  if(response.url){
   let u;try{u=new URL(response.url,location.origin);}catch(_){discard(response);throw invalid();}
   if(u.origin!==location.origin||u.pathname!==path||u.search||u.hash){discard(response);throw invalid();}
  }
  return response;
 }
 return {available,
  async get(id,token,signal){
   const r=await request('GET',id,token,signal);
   // Deliberately indistinguishable backend 404: no claim of successful auth
   // or that the workspace is definitely empty. Explicit create CAS can still
   // be attempted against version 0 if the user is authorized.
   if(r.status===404){discard(r);return {kind:'unavailable',workspaceId:id,version:0};}
   if(r.status!==200){discard(r);throw responseError(r.status);}
   return verifiedResponse(r,id);
  },
  async put(id,token,expectedVersion,workspace,signal,beforeSend){
   if(!validVersion(expectedVersion)||expectedVersion===Number.MAX_SAFE_INTEGER)throw invalid();
   const {digest}=await v2Envelope(workspace);
   const body=JSON.stringify({expected_version:expectedVersion,snapshot:workspace});
   if(new TextEncoder().encode(body).byteLength>MAX_RESPONSE)throw responseError(413);
   const r=await request('PUT',id,token,signal,body,beforeSend);
   if(r.status!==200){discard(r);throw responseError(r.status);}
   const v=await verifiedResponse(r,id);
   if(v.version!==expectedVersion+1||v.digest!==digest)throw invalid();
   return v;
  }
 };
}
