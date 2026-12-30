/** Bind an exact local agent run receipt to an actual replayed archive.
 * No claim about missing original work order/plan, source drawings, authority,
 * current project or professional approval. Reuses existing archive replay. */
import {readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {boundedReplayResponse,verifyArchiveReplay} from './reviewArchiveReplaySource';
import {storedReviewMembers,REVIEW_MEMBER_NAMES} from './reviewPackageArchive';
export const AGENT_ARCHIVE_MAX=42*1024*1024,AGENT_RECEIPT_MAX=64*1024;
const M=1024*1024,HASH=/^[a-f0-9]{64}$/;
const fields=['schema','status','work_order_id','work_order_raw','plan_file','confirmation_sha256','package','ledger_manifest_sha256','archive_replay_sha256','counts','original_modified','professional_approval','drawing_content_reviewed','submission_performed','limitations','run_sha256'];
const counts=['changes','role_checks','sheet_links','metadata_matched_links','drawing_content_reviewed','blockers'];
const limitations=[
 'Only explicitly declared contract, source roles, mappings, title pairs and affected sheets are used. No mapping, impact completeness or technical design inferred.',
 'The plan re-reads the supplied exact originals using existing bounded documentary workers. Metadata agreement is not drawing-content review.',
 'A separate exact plan confirmation permits verified derivative copies for human documentary review only. No original mutation, professional approval, issue or submission.'
];
const bad=()=>new Error('El recibo del agente y el paquete exacto no coinciden o declaran un alcance contradictorio.');
const need=v=>{if(!v)throw bad();};
const keys=(o,k)=>!!o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x));
const hex=x=>typeof x==='string'&&HASH.test(x)&&!x.endsWith('\n');
const num=(n,min,max)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
const identity=(r,cap,min=1)=>keys(r,['bytes','sha256'])&&num(r.bytes,min,cap)&&hex(r.sha256);
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const equal=(a,b)=>canonical(a)===canonical(b);
export async function validateAgentRunReceipt(bytes,archiveSize,archiveSha){
 need(bytes?.byteLength>0&&bytes.byteLength<=AGENT_RECEIPT_MAX&&num(archiveSize,23,AGENT_ARCHIVE_MAX)&&hex(archiveSha));
 const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes),r=parseReleaseJSON(text,AGENT_RECEIPT_MAX),c=r?.counts;
 need(keys(r,fields)&&r.schema==='documentary-work-order-run/v1'&&r.status==='human_drawing_review_required'&&typeof r.work_order_id==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/.test(r.work_order_id)&&!r.work_order_id.endsWith('\n')&&identity(r.work_order_raw,512*1024)&&identity(r.plan_file,16*M)&&identity(r.package,AGENT_ARCHIVE_MAX,23)&&r.package.bytes===archiveSize&&r.package.sha256===archiveSha&&[r.confirmation_sha256,r.ledger_manifest_sha256,r.archive_replay_sha256,r.run_sha256].every(hex)&&['original_modified','professional_approval','drawing_content_reviewed','submission_performed'].every(k=>r[k]===false)&&equal(r.limitations,limitations));
 need(keys(c,counts)&&num(c.changes,1,100)&&num(c.role_checks,c.changes,c.changes*4)&&num(c.sheet_links,c.changes,1000)&&c.metadata_matched_links===c.sheet_links&&c.drawing_content_reviewed===0&&c.blockers===0);
 // Local runner emits canonical integer-only JSON, plus one terminal LF
 // when the CLI's stdout is redirected. Never round fractional/exponent
 // JSON numbers into claimed exact byte identities or counts.
 const canonicalReceipt=canonical(r);need(text===canonicalReceipt||text===canonicalReceipt+'\n');
 const {run_sha256,...body}=r;need(await sha256Bytes(new TextEncoder().encode(canonical(body)))===run_sha256);
 return r;
}
/** The local agent always packages the canonical ledger from the worker.
 * Check its embedded SHA over exact lexical bytes (Python bbox floats cannot
 * safely be reserialized in JavaScript), not merely the declared digest in
 * the outer manifest. This remains integrity, not independent native replay. */
export async function verifyAgentEmbeddedLedger(archiveBytes,run,current){
 need(current());
 const members=storedReviewMembers(archiveBytes),raw=members[REVIEW_MEMBER_NAMES[4]];
 need(raw.byteLength>0&&raw.byteLength<=8*M);
 const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw),ledger=parseReleaseJSON(text,8*M);
 need(ledger?.schema==='release-case-ledger/v1'&&ledger.status==='human_drawing_review_required'&&ledger.manifest_sha256===run.ledger_manifest_sha256&&equal(ledger.counts,run.counts));
 const needle=',"manifest_sha256":"'+run.ledger_manifest_sha256+'"',at=text.indexOf(needle);
 need(at>0&&at===text.lastIndexOf(needle)&&text.startsWith('{')&&text.endsWith('}'));
 need(await sha256Bytes(new TextEncoder().encode(text.slice(0,at)+text.slice(at+needle.length)))===run.ledger_manifest_sha256&&current());
}
export async function verifyAgentDossierPair(archive,receipt,current,signal){
 need(archive&&receipt&&archive.size>0&&archive.size<=AGENT_ARCHIVE_MAX&&receipt.size>0&&receipt.size<=AGENT_RECEIPT_MAX&&/\.zip$/i.test(archive.name)&&/\.json$/i.test(receipt.name)&&current());
 const [archiveBytes,receiptBytes]=await Promise.all([readFile(archive),readFile(receipt)]);need(current()&&archiveBytes.byteLength===archive.size&&receiptBytes.byteLength===receipt.size);
 const [archiveSha,receiptSha]=await Promise.all([sha256Bytes(archiveBytes),sha256Bytes(receiptBytes)]);need(current());
 const run=await validateAgentRunReceipt(receiptBytes,archive.size,archiveSha);need(current());
 await verifyAgentEmbeddedLedger(archiveBytes,run,current);need(current());
 const form=new FormData();form.append('archive',archive);
 const response=await fetch('/api/v1/release-ledger/review-archive-replay',{method:'POST',body:form,signal,cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
 const replayRaw=await boundedReplayResponse(response,current);need(current());const replay=parseReleaseJSON(replayRaw,32*1024);
 if(!response.ok)throw new Error(typeof replay?.detail==='string'?replay.detail:'Paquete no reproducible.');
 await verifyArchiveReplay(archiveBytes,archiveSha,replay,current);
 need(current()&&replay.status==='review_archive_reproduced_pending'&&run.ledger_manifest_sha256===replay.ledger_manifest_sha256&&run.archive_replay_sha256===replay.replay_sha256&&equal(run.counts,replay.counts));
 return {run,replay,replayRaw,receiptSha,archiveSha};
}
