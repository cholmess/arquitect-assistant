import {createHash} from 'crypto';
import {TextDecoder,TextEncoder} from 'util';
import {REVIEW_MEMBER_NAMES} from './reviewPackageArchive';
import {exactReviewEntries,requestReviewPackage} from './reviewPackageSource';

const HASH=text=>createHash('sha256').update(text).digest('hex');
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:TextEncoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:TextDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const counts={changes:1,role_checks:2,sheet_links:1,metadata_matched_links:1,drawing_content_reviewed:0,blockers:0};
function state(blocked=false){
 const entries={};
 const ledger={schema:'release-case-ledger/v1',status:blocked?'blocked':'human_drawing_review_required',manifest_sha256:'a'.repeat(64),professional_approval:false,gate_pdf_identity_policy:'strict-native-literal/v2',
 counts:{...counts,blockers:blocked?1:0},verification_boundaries:{drawing_artifact_bytes_rechecked:false,receipt_authorship_authenticated:false,impact_scope_completeness_verified:false},
 source_bindings:{closure_archive_sha256:HASH('closure'),gate_json_sha256:HASH('gate'),current_register_sha256:HASH('register'),mapping_csv_sha256:HASH('mapping')},
 cases:[{canonical_id:'SYNTH-FS-A',field:'model_token',sheet_links:[{sheet_id:'SYN-ISSUE-A',declared_revision:'R2',current_revision:'R2',metadata_status:'metadata_receipt_matches_current_register'}]}]};
 for(const [role,name] of Object.entries({closure:'closure.zip',gate:'gate.json',register:'register.csv',mapping:'mapping.csv',ledger:'ledger.json'})){
  const raw=role==='ledger'?JSON.stringify(ledger):role,file=new File([raw],name);entries[role]={role,file,name,bytes:file.size,sha256:HASH(raw),raw};
 }
 entries.gate.pdfIdentityPolicy='strict-native-literal/v2';
 entries.ledger.manifestSha256='a'.repeat(64);entries.ledger.declaredStatus=ledger.status;
 entries.ledger.upstream=Object.fromEntries(['closure','gate','register','mapping'].map(k=>[k,entries[k].sha256]));
 return {session:{id:1,kind:'project'},entries};
}
function crc32(bytes){let n=0xffffffff;for(const b of bytes){n^=b;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;}return (n^0xffffffff)>>>0;}
function zipStored(parts){
 const locals=[],central=[];let offset=0;
 for(const [name,bytes] of parts){
  const n=Buffer.from(name),b=Buffer.from(bytes),crc=crc32(b);
  const l=Buffer.alloc(30);l.writeUInt32LE(0x04034b50,0);l.writeUInt16LE(20,4);l.writeUInt32LE(crc,14);l.writeUInt32LE(b.length,18);l.writeUInt32LE(b.length,22);l.writeUInt16LE(n.length,26);
  const c=Buffer.alloc(46);c.writeUInt32LE(0x02014b50,0);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt32LE(crc,16);c.writeUInt32LE(b.length,20);c.writeUInt32LE(b.length,24);c.writeUInt16LE(n.length,28);c.writeUInt32LE(0x81a40000,38);c.writeUInt32LE(offset,42);
  locals.push(l,n,b);central.push(c,n);offset+=l.length+n.length+b.length;
 }
 const directory=Buffer.concat(central),end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50,0);end.writeUInt16LE(parts.length,8);end.writeUInt16LE(parts.length,10);end.writeUInt32LE(directory.length,12);end.writeUInt32LE(offset,16);
 return Buffer.concat([...locals,directory,end]);
}
function packageBytes(entries,options={}){
 const parts=['closure','gate','register','mapping','ledger'].map((k,i)=>[REVIEW_MEMBER_NAMES[i],Buffer.from(entries[k].raw)]);
 const header='manifest_sha256,canonical_id,field,old,new,unit,roles,role_cell_refs,sheet_id,declared_revision,current_revision,metadata_status,drawing_content_status,pdf_file,pdf_page,pdf_sha256,dxf_file,dxf_layout,dxf_sha256,human_reviewer,human_decision,human_evidence_ref\n';
 const row=['a'.repeat(64),'SYNTH-FS-A','model_token','A','B','text','schedule','B2','SYN-ISSUE-A','R2','R2','metadata_receipt_matches_current_register','not_reviewed','','','','','','','','',''];
 if(options.humanDecision)row[20]='approved';
 parts.push([REVIEW_MEMBER_NAMES[5],Buffer.from('\ufeff'+header+row.join(',')+'\n')]);
 if(options.changeMember)options.changeMember(parts);
 const manifest={schema:'release-review-package/v1',status:entries.ledger.declaredStatus==='blocked'?'documentary_review_blocked':'human_drawing_review_required',ledger_declared_status:entries.ledger.declaredStatus,ledger_manifest_sha256:entries.ledger.manifestSha256,ledger_file_sha256:entries.ledger.sha256,
  ledger_exactly_reproduced:true,closure_zip_preserved_untouched:true,gate_source_artifact_members_added:false,gate_source_artifact_bytes_rechecked:false,drawing_content_reviewed:false,receipt_authorship_authenticated:false,professional_approval:false,submission_performed:false,impact_scope_completeness_verified:false,counts:JSON.parse(entries.ledger.raw).counts,
  members:parts.map(([name,b])=>({name,bytes:b.length,sha256:HASH(b)})),limitations:['Synthetic review only.']};
 if(options.changeManifest)options.changeManifest(manifest);
 manifest.package_manifest_sha256=HASH(canonical(manifest));
 parts.push([REVIEW_MEMBER_NAMES[6],Buffer.from(canonical(manifest))]);
 if(options.changeArchive)options.changeArchive(parts);
 return zipStored(parts);
}
function response(entries,options={}){
 const payload=options.payload||packageBytes(entries,options),bytes=Uint8Array.from(payload),headers={
  'Content-Type':'application/zip','Content-Length':String(bytes.length),'X-Review-Package-SHA256':HASH(payload),'X-Review-Ledger-SHA256':entries.ledger.sha256,...options.headers
 };
 let n=0;const reader={read:jest.fn(async()=>n++===0?{done:false,value:options.bytes||bytes}:{done:true}),cancel:jest.fn(async()=>{}),releaseLock:jest.fn()};
 return {ok:true,headers:{get:k=>headers[k]??null},body:{getReader:()=>reader},reader};
}

test('accepts exact session five-file receipt only, blocked remains eligible for review',()=>{
 const original=state();expect(exactReviewEntries(original)).toEqual(original.entries);
 original.entries.ledger.declaredStatus='blocked';expect(exactReviewEntries(original)).toEqual(original.entries);
 original.entries.mapping={...original.entries.mapping,sha256:HASH('replacement')};
 expect(exactReviewEntries(original)).toBeNull();
});
test('unrecognized legacy policy, missing receipt, wrong file size or auth status not eligible',()=>{
 for(const mutate of [s=>s.entries.gate.pdfIdentityPolicy='legacy',s=>delete s.entries.ledger,s=>s.entries.register.bytes++,s=>s.entries.ledger.declaredStatus='approved']){
  const s=state();mutate(s);expect(exactReviewEntries(s)).toBeNull();
 }
});
test('exact five file identities and bounded matching binary response',async()=>{
 const entries=exactReviewEntries(state()),res=response(entries);global.fetch=jest.fn(async()=>res);
 const blob=await requestReviewPackage(entries,()=>true);
 expect(blob.size).toBe(packageBytes(entries).length);
 expect(global.fetch.mock.calls[0][1]).toMatchObject({mode:"same-origin",redirect:"error",cache:"no-store"});
 const form=global.fetch.mock.calls[0][1].body;
 for(const role of Object.keys(entries))expect(form.get(role==='ledger'?'ledger_json':role)).toBe(entries[role].file);
 expect(res.reader.cancel).toHaveBeenCalled();
 expect(res.reader.releaseLock).toHaveBeenCalled();
});
test.each([
 ['wrong ledger hash',e=>response(e,{headers:{'X-Review-Ledger-SHA256':'a'.repeat(64)}}),'no coincide'],
 ['wrong package hash',e=>response(e,{headers:{'X-Review-Package-SHA256':'a'.repeat(64)}}),'huella'],
 ['over limit',e=>response(e,{headers:{'Content-Length':String(43*1024*1024)}}),'no coincide'],
 ['chunk larger than declaration',e=>response(e,{headers:{'Content-Length':'1'}}),'excede'],
 ['truncated binary',e=>response(e,{bytes:new Uint8Array([1])}),'No se descargó'],
])('%s refuses downloaded blob',async(_,make,message)=>{
 const entries=exactReviewEntries(state());global.fetch=jest.fn(async()=>make(entries));
 await expect(requestReviewPackage(entries,()=>true)).rejects.toThrow(message);
});
test('same-name/session replacement while response pending refuses even valid package',async()=>{
 const entries=exactReviewEntries(state());let alive=true,resolve;
 global.fetch=jest.fn(()=>new Promise(r=>{resolve=r;}));
 const pending=requestReviewPackage(entries,()=>alive);
 alive=false;resolve(response(entries));
 await expect(pending).rejects.toThrow(/No se descargó/);
});
test('session invalidated during bounded binary read cancels reader and refuses blob',async()=>{
 const entries=exactReviewEntries(state()),res=response(entries);let alive=true;
 res.reader.read.mockImplementationOnce(async()=>{alive=false;return {done:false,value:new Uint8Array([1])};});
 global.fetch=jest.fn(async()=>res);
 await expect(requestReviewPackage(entries,()=>alive)).rejects.toThrow(/No se descargó/);
 expect(res.reader.cancel).toHaveBeenCalled();
});

test.each([
 ['arbitrary body with matching response hashes',{payload:Buffer.from('PK-test-package')}],
 ['rehashed substituted closure bytes',{changeMember:p=>{p[0][1]=Buffer.from('different closure');}}],
 ['rehashed purported approval',{changeManifest:m=>{m.professional_approval=true;}}],
 ['rehashed purported submission',{changeManifest:m=>{m.submission_performed=true;}}],
 ['rehashed wrong status',{changeManifest:m=>{m.status='documentary_review_blocked';}}],
 ['rehashed ledger counts contradiction',{changeManifest:m=>{m.counts={...m.counts,blockers:1};}}],
 ['rehashed checklist human decision',{humanDecision:true}],
 ['duplicate outer member',{changeArchive:p=>p.push(p[0])}],
 ['unexpected outer member',{changeArchive:p=>{p[0][0]='source.pdf';}}],
])('%s is refused even with exact wrapper SHA header',async(_,options)=>{
 const entries=exactReviewEntries(state());global.fetch=jest.fn(async()=>response(entries,options));
 await expect(requestReviewPackage(entries,()=>true)).rejects.toThrow(/no coinciden/);
});

test('stale session during member digest verification refuses otherwise exact package',async()=>{
 const entries=exactReviewEntries(state());global.fetch=jest.fn(async()=>response(entries));let alive=true,calls=0;
 const original=globalThis.crypto.subtle.digest;
 globalThis.crypto.subtle.digest=jest.fn(async(_,bytes)=>{calls++;if(calls===3)alive=false;return Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer;});
 try{await expect(requestReviewPackage(entries,()=>alive)).rejects.toThrow(/No se descargó/);}
 finally{globalThis.crypto.subtle.digest=original;}
});

test('hidden orphan local record is refused with matching wrapper hash',async()=>{
 const entries=exactReviewEntries(state()),valid=packageBytes(entries),end=valid.length-22,offset=valid.readUInt32LE(end+16);
 const hidden=zipStored([['hidden.pdf',Buffer.from('%PDF synthetic')]]),local=hidden.subarray(0,hidden.readUInt32LE(hidden.length-22+16));
 const mutated=Buffer.concat([valid.subarray(0,offset),local,valid.subarray(offset)]);mutated.writeUInt32LE(offset+local.length,end+local.length+16);
 global.fetch=jest.fn(async()=>response(entries,{payload:mutated}));
 await expect(requestReviewPackage(entries,()=>true)).rejects.toThrow(/no coinciden/);
});

test('oversized HTTP error body is bounded and canceled, no JSON materialization',async()=>{
 const entries=exactReviewEntries(state());
 const reader={read:jest.fn(async()=>({done:false,value:new Uint8Array(65*1024)})),cancel:jest.fn(async()=>{}),releaseLock:jest.fn()};
 const res={ok:false,body:{getReader:()=>reader},json:jest.fn()};
 global.fetch=jest.fn(async()=>res);
 await expect(requestReviewPackage(entries,()=>true)).rejects.toThrow(/No se pudo reproducir/);
 expect(reader.read).toHaveBeenCalledTimes(1);expect(reader.cancel).toHaveBeenCalled();expect(res.json).not.toHaveBeenCalled();
});

test('blocked exact review package is still downloadable only as blocked',async()=>{
 const entries=exactReviewEntries(state(true));global.fetch=jest.fn(async()=>response(entries));
 const blob=await requestReviewPackage(entries,()=>true);
 expect(blob.size).toBe(packageBytes(entries).length);
});
