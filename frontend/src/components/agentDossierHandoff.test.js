import {createHash} from 'crypto';
import {TextEncoder,TextDecoder} from 'util';
import {validateAgentRunReceipt,verifyAgentEmbeddedLedger,verifyAgentDossierPair} from './agentDossierHandoff';
import {REVIEW_MEMBER_NAMES} from './reviewPackageArchive';
import {verifyArchiveReplay} from './reviewArchiveReplaySource';
import fs from 'fs';
const sha=s=>createHash('sha256').update(s).digest('hex');
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
beforeAll(()=>{global.TextEncoder=TextEncoder;global.TextDecoder=TextDecoder;Object.defineProperty(global,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});});
const h='a'.repeat(64),id=(bytes)=>({bytes,sha256:h});
const valid=()=>({schema:'documentary-work-order-run/v1',status:'human_drawing_review_required',work_order_id:'DEMO-LUMEN',work_order_raw:id(100),plan_file:id(250),confirmation_sha256:h,package:id(2000),ledger_manifest_sha256:h,archive_replay_sha256:h,counts:{changes:1,role_checks:3,sheet_links:2,metadata_matched_links:2,drawing_content_reviewed:0,blockers:0},original_modified:false,professional_approval:false,drawing_content_reviewed:false,submission_performed:false,limitations:[
 'Only explicitly declared contract, source roles, mappings, title pairs and affected sheets are used. No mapping, impact completeness or technical design inferred.',
 'The plan re-reads the supplied exact originals using existing bounded documentary workers. Metadata agreement is not drawing-content review.',
 'A separate exact plan confirmation permits verified derivative copies for human documentary review only. No original mutation, professional approval, issue or submission.']});
const seal=r=>new TextEncoder().encode(canonical({...r,run_sha256:sha(canonical(r))}));
test('exact selected run receipt structure and digest observed; no authenticity inference',async()=>{const r=valid();await expect(validateAgentRunReceipt(seal(r),2000,h)).resolves.toMatchObject(r);});
test.each([
 ['false approval',r=>r.professional_approval=true],['review claim',r=>r.drawing_content_reviewed=true],['submission claim',r=>r.submission_performed=true],['changed archive',r=>r.package.sha256='f'.repeat(64)],['wrong size',r=>r.package.bytes=2001],['impossible roles',r=>r.counts.role_checks=5],['missing metadata',r=>r.counts.metadata_matched_links=1],['blockers',r=>r.counts.blockers=1],['oversize plan',r=>r.plan_file.bytes=16*1024*1024+1],['oversize order',r=>r.work_order_raw.bytes=512*1024+1],['extra fields',r=>r.authenticated=true],['changed limitations',r=>r.limitations=[]]
])('resealed %s refuses',async(_,edit)=>{const r=valid();edit(r);await expect(validateAgentRunReceipt(seal(r),2000,h)).rejects.toThrow();});
test('duplicate JSON and false digest refuse',async()=>{const raw=seal(valid()),text=new TextDecoder().decode(raw);await expect(validateAgentRunReceipt(new TextEncoder().encode(text.slice(0,-1)+',"status":"human_drawing_review_required"}'),2000,h)).rejects.toThrow();await expect(validateAgentRunReceipt(new TextEncoder().encode(text.replace(/"run_sha256":"[a-f0-9]{64}"/,`"run_sha256":"${'f'.repeat(64)}"`)),2000,h)).rejects.toThrow();});

test('only exact canonical integer receipt or CLI single LF accepted; no lexical rounding to claimed exact counts/bytes',async()=>{
 const raw=new TextDecoder().decode(seal(valid()));
 await expect(validateAgentRunReceipt(new TextEncoder().encode(raw+'\n'),2000,h)).resolves.toMatchObject(valid());
 for(const wrong of [raw.replace('"bytes":2000','"bytes":2000.00000000000000000001'),raw.replace('"changes":1','"changes":1e0'),raw+'\n\n',' '+raw]){
  await expect(validateAgentRunReceipt(new TextEncoder().encode(wrong),2000,h)).rejects.toThrow();
 }
});
function crc32(bytes){let n=0xffffffff;for(const b of bytes){n^=b;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;}return (n^0xffffffff)>>>0;}
function zipStored(parts){
 const locals=[],central=[];let offset=0;
 for(const [name,data] of parts){const n=Buffer.from(name),b=Buffer.from(data),crc=crc32(b),l=Buffer.alloc(30),c=Buffer.alloc(46);
  l.writeUInt32LE(0x04034b50,0);l.writeUInt16LE(20,4);l.writeUInt32LE(crc,14);l.writeUInt32LE(b.length,18);l.writeUInt32LE(b.length,22);l.writeUInt16LE(n.length,26);
  c.writeUInt32LE(0x02014b50,0);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt32LE(crc,16);c.writeUInt32LE(b.length,20);c.writeUInt32LE(b.length,24);c.writeUInt16LE(n.length,28);c.writeUInt32LE(0x81a40000,38);c.writeUInt32LE(offset,42);
  locals.push(l,n,b);central.push(c,n);offset+=l.length+n.length+b.length;}
 const d=Buffer.concat(central),end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50,0);end.writeUInt16LE(parts.length,8);end.writeUInt16LE(parts.length,10);end.writeUInt32LE(d.length,12);end.writeUInt32LE(offset,16);
 return Uint8Array.from(Buffer.concat([...locals,d,end]));
}
test('embedded ledger digest preserves Python float lexemes; wrong self-digest rejected',async()=>{
 const run=valid(),counts=canonical(run.counts);
 const body='{"counts":'+counts+',"schema":"release-case-ledger/v1","status":"human_drawing_review_required","value":123.0}';
 run.ledger_manifest_sha256=sha(body);
 const raw=body.replace(',"schema"',',"manifest_sha256":"'+run.ledger_manifest_sha256+'","schema"');
 const archive=text=>zipStored(REVIEW_MEMBER_NAMES.map((n,i)=>[n,i===4?text:'placeholder']));
 await expect(verifyAgentEmbeddedLedger(archive(raw),run,()=>true)).resolves.toBeUndefined();
 for(const wrong of [raw.replace('123.0','123.1'),raw.replace('123.0','123'),raw.replace('human_drawing_review_required','approved'),raw.replace('"status":','"status":"approved","status":')]){
  await expect(verifyAgentEmbeddedLedger(archive(wrong),run,()=>true)).rejects.toThrow();
 }
});
const fixtureDir=process.env.AGENT_LUMEN_QA_DIR;
(fixtureDir?test:test.skip)('actual temporary LUMEN archive and coherently resealed outer replay with stale inner ledger digest',async()=>{
 const read=n=>fs.readFileSync(fixtureDir+'/'+n);
 const original=Uint8Array.from(read('exact.zip')),run=JSON.parse(read('run.json'));
 const altered=Uint8Array.from(read('altered.zip')),fakeRun=JSON.parse(read('altered-run.json')),fakeReplay=JSON.parse(read('altered-replay.json'));
 await expect(verifyAgentEmbeddedLedger(original,run,()=>true)).resolves.toBeUndefined();
 // Existing independent outer oracle accepts a coherent rehashed wrapper:
 // it delegates native replay to the server. The new agent-specific inner
 // ledger hash guard rejects before any network request.
 await expect(verifyArchiveReplay(altered,fakeRun.package.sha256,fakeReplay,()=>true)).resolves.toBeUndefined();
 await expect(verifyAgentEmbeddedLedger(altered,fakeRun,()=>true)).rejects.toThrow();
 global.fetch=jest.fn();
 const archive=new File([altered],'a.zip'),receipt=new File([read('altered-run.json')],'r.json');
 await expect(verifyAgentDossierPair(archive,receipt,()=>true)).rejects.toThrow();
 expect(global.fetch).not.toHaveBeenCalled();
});
