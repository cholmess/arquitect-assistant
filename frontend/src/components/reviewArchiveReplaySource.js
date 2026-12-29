import {sha256Bytes} from './dossierModel';
import {storedReviewMembers,verifyReviewArchive,REVIEW_MEMBER_NAMES as NAMES} from './reviewPackageArchive';
const roles=['closure','gate','register','mapping','ledger'];
const LIMIT=32*1024;
const bad=()=>new Error('Respuesta no coincide con el paquete exacto y alcance esperado.');
const require=(ok)=>{if(!ok)throw bad();};
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const limitations=[
 'Sólo se reprodujo el paquete aportado; no se autentica al emisor ni se verifica vigencia del proyecto.',
 'No se aportan ni releen los PDF/DXF originales vinculados por el control. No se revisó contenido de planos.',
 'El estado bloqueado o pendiente se conserva; no se adjunta, aprueba ni presenta automáticamente.'
];
export async function boundedReplayResponse(res,current){
 const reader=res.body?.getReader();if(!reader)throw bad();
 let length=0;const chunks=[];
 try{
  for(;;){
   require(current());const {done,value}=await reader.read();if(done)break;
   require(current()&&value instanceof Uint8Array);length+=value.byteLength;require(length<=LIMIT);chunks.push(value);
  }
 }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
 require(current());
 const bytes=new Uint8Array(length);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
 return new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
}
export async function verifyArchiveReplay(raw,sha,report,current){
 require(current());
 const members=storedReviewMembers(raw),decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
 const manifest=JSON.parse(decoder.decode(members[NAMES[6]])),ledger=JSON.parse(decoder.decode(members[NAMES[4]]));
 const records=[];
 for(const name of NAMES){
  require(current());const bytes=members[name];const hash=await sha256Bytes(bytes);require(current());
  records.push({name,bytes:bytes.byteLength,sha256:hash});
 }
 const entries=Object.fromEntries(roles.map((role,i)=>[role,records[i]]));
 entries.ledger={...entries.ledger,declaredStatus:ledger.status,manifestSha256:ledger.manifest_sha256};
 await verifyReviewArchive(raw,entries,current);
 require(current());
 // The server alone regenerates the ledger; the browser binds its compact
 // response to every member of the exact selected bytes, including status.
 const expected={schema:'release-review-archive-replay/v1',status:manifest.status==='documentary_review_blocked'?'review_archive_reproduced_blocked':'review_archive_reproduced_pending',
  archive_sha256:sha,archive_bytes:raw.byteLength,package_manifest_sha256:manifest.package_manifest_sha256,ledger_manifest_sha256:manifest.ledger_manifest_sha256,
  exact_archive_bytes_reproduced:true,counts:manifest.counts,members:records,gate_originals_reread:false,current_project_revision_verified:false,
  authorship_authenticated:false,professional_approval:false,submission_performed:false,limitations};
 expected.replay_sha256=await sha256Bytes(new TextEncoder().encode(canonical(expected)));
 require(current()&&canonical(report)===canonical(expected));
}
