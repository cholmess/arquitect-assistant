import {readFile,sha256Bytes} from './dossierModel';
import {sessionLedgerFilesMatch} from './ledgerReceiptSource';
import {verifyReviewArchive} from './reviewPackageArchive';

const SHA=/^[a-f0-9]{64}$/,MIB=1024*1024,MAX_PACKAGE=42*MIB;
const roles=['closure','gate','register','mapping','ledger'];
const bounds={closure:16*MIB,gate:8*MIB,register:256*1024,mapping:256*1024,ledger:8*MIB};
export function exactReviewEntries(state){
 if(!state?.session||!state.entries)return null;
 const entries=Object.fromEntries(roles.map(k=>[k,state.entries[k]]));
 if(roles.some(k=>{const e=entries[k];return !e||e.role!==k||!(e.file instanceof File)||e.file.size!==e.bytes||e.name!==e.file.name||!e.bytes||e.bytes>bounds[k]||!SHA.test(e.sha256||'');}))return null;
 const upstream=Object.fromEntries(roles.slice(0,4).map(k=>[k,entries[k].file]));
 if(!sessionLedgerFilesMatch(state,upstream)||!SHA.test(entries.ledger.manifestSha256||'')||
    !['blocked','human_drawing_review_required'].includes(entries.ledger.declaredStatus)||
    roles.slice(0,4).some(k=>entries.ledger.upstream?.[k]!==entries[k].sha256))return null;
 return entries;
}
const MAX_ERROR=64*1024;
async function cancelBody(res){try{await res.body?.cancel?.();}catch{}}
async function boundedError(res,isCurrent){
 const reader=res.body?.getReader();if(!reader)return null;
 const parts=[];let bytes=0;
 try{
  while(true){
   if(!isCurrent())throw stale();
   const {done,value}=await reader.read();if(done)break;
   if(!(value instanceof Uint8Array)||bytes+value.byteLength>MAX_ERROR)return null;
   bytes+=value.byteLength;parts.push(value);
  }
  const raw=await readFile(new Blob(parts),true);
  const detail=JSON.parse(raw)?.detail;return typeof detail==='string'&&detail.length<=2000?detail:null;
 }catch(e){if(!isCurrent())throw stale();return null;}
 finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
const stale=()=>new Error('La sesión o sus fuentes cambiaron. No se descargó el paquete de revisión.');
export async function requestReviewPackage(entries,isCurrent,signal){
 if(!isCurrent())throw stale();
 const form=new FormData();
 roles.forEach(k=>form.append(k==='ledger'?'ledger_json':k,entries[k].file));
 const res=await fetch('/api/v1/release-ledger/review-package',{method:'POST',body:form,signal,cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
 if(!isCurrent()){await cancelBody(res);throw stale();}
 if(!res.ok){
  const detail=await boundedError(res,isCurrent);if(!isCurrent())throw stale();
  throw new Error(detail||'No se pudo reproducir el paquete de revisión.');
 }
 const sha=res.headers.get('X-Review-Package-SHA256'),ledgerSha=res.headers.get('X-Review-Ledger-SHA256');
 const sizeText=res.headers.get('Content-Length'),size=sizeText===null?null:Number(sizeText);
 if(!SHA.test(sha||'')||ledgerSha!==entries.ledger.sha256||
    (sizeText!==null&&(!/^\d+$/.test(sizeText)||!Number.isSafeInteger(size)||size<1||size>MAX_PACKAGE))||
    res.headers.get('Content-Type')?.split(';')[0]!=='application/zip'){await cancelBody(res);throw new Error('Respuesta del paquete no coincide con el expediente exacto.');}
 const reader=res.body?.getReader();if(!reader)throw new Error('Lectura acotada del paquete no disponible.');
 const chunks=[];let bytes=0;
 try{
  while(true){
   if(!isCurrent())throw stale();
   const {done,value}=await reader.read();if(done)break;
   if(!isCurrent())throw stale();
   if(!(value instanceof Uint8Array))throw new Error('Respuesta binaria inválida.');
   bytes+=value.byteLength;if(bytes>MAX_PACKAGE||(size!==null&&bytes>size))throw new Error('Paquete de revisión excede el límite.');
   chunks.push(value);
  }
 }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
 if(bytes<1||(size!==null&&bytes!==size)||!isCurrent())throw stale();
 const blob=new Blob(chunks,{type:'application/zip'});
 const raw=await readFile(blob);
 if(blob.size!==bytes||raw.byteLength!==bytes||await sha256Bytes(raw)!==sha)throw new Error('Los bytes del paquete descargado no coinciden con su huella.');
 if(!isCurrent())throw stale();
 await verifyReviewArchive(raw,entries,isCurrent);
 if(!isCurrent())throw stale();
 return blob;
}
