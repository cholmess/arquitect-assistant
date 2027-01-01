import {sha256Bytes} from './dossierModel';
import {V2_LOCAL_KEY} from './workspaceExtensionsModel';
// Browsers copy localStorage between tabs asynchronously, so a tab that has just
// been granted the Web Lock can still read the value from before the previous
// holder's write. IndexedDB transactions are ordered across tabs: the hash of the
// last committed copy is kept there, and a writer waits until it can see that copy.
const DB='arquitect-assistant:workspace-v2-head',STORE='head',KEY='sha256';
const OPEN_MS=1500;export const HEAD_WAIT_MS=3000;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const digest=raw=>raw===null?Promise.resolve(null):sha256Bytes(new TextEncoder().encode(raw));
function open(idb){
 return new Promise((resolve,reject)=>{
  let late=false;const timer=setTimeout(()=>{late=true;reject(new Error('IndexedDB no responde.'));},OPEN_MS);
  const q=idb.open(DB,1);
  q.onupgradeneeded=()=>q.result.createObjectStore(STORE);
  q.onerror=()=>{clearTimeout(timer);reject(q.error);};
  q.onsuccess=()=>{clearTimeout(timer);if(late)q.result.close();else resolve(q.result);};
 });
}
async function transact(idb,mode,fn){
 const db=await open(idb);
 try{return await new Promise((resolve,reject)=>{const t=db.transaction(STORE,mode),q=fn(t.objectStore(STORE));t.oncomplete=()=>resolve(q.result);t.onerror=t.onabort=()=>reject(t.error);});}
 finally{db.close();}
}
// Call inside the Web Lock and before comparing the stored copy. When the copy never
// appears (storage cleared, or written by an older build) the caller's own comparison
// decides. Without IndexedDB the behaviour is that comparison alone.
export async function awaitCommittedV2(storage=globalThis.localStorage,{idb=globalThis.indexedDB,waitMs=HEAD_WAIT_MS}={}){
 if(!idb)return false;
 let head;try{head=await transact(idb,'readonly',s=>s.get(KEY));}catch{return false;}
 if(typeof head!=='string')return false;
 let seen;
 for(const end=Date.now()+waitMs;;await sleep(20)){
  const raw=storage.getItem(V2_LOCAL_KEY);
  if(raw!==seen){seen=raw;if(await digest(raw)===head)return true;}
  if(Date.now()>=end)return false;
 }
}
export async function recordCommitV2(raw,{idb=globalThis.indexedDB}={}){
 if(!idb)return;
 const sha=await digest(raw);try{await transact(idb,'readwrite',s=>s.put(sha,KEY));}catch{/* comparison alone still applies */}
}
