// Independent byte binding; the server remains responsible for native Office/CAD
// reread. A matching echoed upload SHA alone cannot establish receipt contents.
import {readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
const M=1024*1024,H=/^[0-9a-f]{64}$/;
const bad=()=>new Error('El ZIP de cierre o su recibo no coincide con las copias y declaración exactas.');
function need(x){if(!x)throw bad();}
export function canonicalClosure(v){
 if(Array.isArray(v))return '['+v.map(canonicalClosure).join(',')+']';
 if(v!==null&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonicalClosure(v[k])).join(',')+'}';
 need(v===null||typeof v==='string'||typeof v==='boolean'||Number.isSafeInteger(v));return JSON.stringify(v);
}
const shaObj=v=>sha256Bytes(new TextEncoder().encode(canonicalClosure(v)));
const table=Uint32Array.from({length:256},(_,i)=>{let n=i;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n;});
function crc(bytes){let n=0xffffffff;for(const b of bytes)n=table[(n^b)&255]^(n>>>8);return (n^0xffffffff)>>>0;}
const ascii=b=>Array.from(b,c=>String.fromCharCode(c)).join('');
async function inflate(data,size,method){
 if(method===0){need(data.length===size);return data;}
 need(method===8&&typeof DecompressionStream==='function');
 const reader=new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(),out=new Uint8Array(size);let offset=0;
 try{while(true){const {value,done}=await reader.read();if(done)break;need(offset+value.length<=size);out.set(value,offset);offset+=value.length;}need(offset===size);return out;}
 finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
export async function closureArchiveReceipt(file){
 try{
  need(file instanceof File&&file.size>=22&&file.size<=16*M);
  const b=new Uint8Array(await readFile(file));need(b.length===file.size);
  const d=new DataView(b.buffer,b.byteOffset,b.byteLength),u16=i=>d.getUint16(i,true),u32=i=>d.getUint32(i,true),end=b.length-22;
  need(u32(end)===0x06054b50&&u16(end+4)===0&&u16(end+6)===0&&u16(end+8)===u16(end+10)&&u16(end+20)===0);
  const count=u16(end+10),dir=u32(end+16);need(count>=2&&count<=14&&u32(end+12)<=128*1024&&dir+u32(end+12)===end);
  const seen=new Set(),records=[];let c=dir,total=0;
  for(let i=0;i<count;i++){
   need(c+46<=end&&u32(c)===0x02014b50&&u16(c+8)===0&&u16(c+30)===0&&u16(c+32)===0&&u16(c+34)===0);
   const n=u16(c+28),method=u16(c+10),size=u32(c+24),compressed=u32(c+20),pos=u32(c+42),checksum=u32(c+16);
   need(n>0&&n<=140&&c+46+n<=end&&(method===0||method===8)&&[0,0x8000].includes((u32(c+38)>>>16)&0xf000));
   const name=ascii(b.subarray(c+46,c+46+n));need(!seen.has(name.toLowerCase()));seen.add(name.toLowerCase());
   need(name==='closure-evidence.json'||/^copies\/[A-Za-z0-9][A-Za-z0-9_.-]{0,123}\.(csv|xlsx|docx|dxf)$/i.test(name)&&name.startsWith('copies/')||/^sources\/[A-Za-z0-9][A-Za-z0-9_.-]{0,123}\.dxf$/i.test(name)&&name.startsWith('sources/'));
   need(size>0&&size<=(name==='closure-evidence.json'?8*M:M));total+=size;need(total<=21*M);
   records.push({name,method,size,compressed,pos,checksum,n});c+=46+n;
  }
  need(c===end&&seen.has('closure-evidence.json'));let cursor=0,receipt;const outputs={},sources={};
  for(const r of records.sort((a,b)=>a.pos-b.pos)){
   const {name,method,size,compressed,pos,checksum,n}=r,start=pos+30+n;
   need(pos===cursor&&pos+30<=dir&&start+compressed<=dir&&u32(pos)===0x04034b50&&u16(pos+6)===0&&u16(pos+8)===method&&u32(pos+14)===checksum&&u32(pos+18)===compressed&&u32(pos+22)===size&&u16(pos+26)===n&&u16(pos+28)===0&&ascii(b.subarray(pos+30,start))===name);
   const value=await inflate(b.subarray(start,start+compressed),size,method);need(crc(value)===checksum);cursor=start+compressed;
   if(name==='closure-evidence.json')receipt=parseReleaseJSON(new TextDecoder('utf-8',{fatal:true}).decode(value),8*M);
   else{const meta={sha256:await sha256Bytes(value),bytes:size};if(name.startsWith('copies/'))outputs[name.slice(7)]=meta;else sources[name.slice(8)]={...meta,path:name};}
  }
  need(cursor===dir&&receipt&&H.test(receipt.receipt_sha256||''));
  const {receipt_sha256:own,...body}=receipt;need(await shaObj(body)===own&&canonicalClosure(receipt.outputs)===canonicalClosure(outputs));
  const dxf=Object.keys(outputs).filter(n=>/\.dxf$/i.test(n));
  need(dxf.length===0?receipt.status==='verified_declared_tabular_closure'&&!Object.keys(sources).length&&!Object.hasOwn(receipt,'native_dxf_sources'):dxf.length===1&&receipt.status==='verified_declared_mixed_closure'&&Object.keys(sources).length===1&&Object.hasOwn(sources,dxf[0])&&canonicalClosure(receipt.native_dxf_sources)===canonicalClosure(sources));
  need(receipt.contract?.approved===true&&Array.isArray(receipt.contract.changes)&&receipt.contract.changes.length>=1&&receipt.contract.changes.length<=100);
  for(const report of [receipt.preview,receipt.verification]){
   need(report?.status==='review_required'&&Array.isArray(report.blockers)&&report.blockers.length===0&&Array.isArray(report.proposals)&&H.test(report.preview_sha256||''));
   const {preview_sha256,...rest}=report;need(await shaObj(rest)===preview_sha256&&report.contract_sha256===await shaObj(receipt.contract));
  }
  need(receipt.verification.proposals.length===0&&receipt.confirmation?.preview_sha256===receipt.preview.preview_sha256&&canonicalClosure(receipt.confirmation.approved_proposal_ids.slice().sort())===canonicalClosure(receipt.preview.proposals.map(p=>p.proposal_id).sort()));
  return receipt;
 }catch{throw bad();}
}
export async function verifyClosureGuide(file,guide){
 const receipt=await closureArchiveReceipt(file);
 const rows=receipt.contract.changes.map(c=>({canonical_id:c.id,field:c.field,old:c.old,new:c.new,unit:c.unit}));
 need(guide.receiptSha===receipt.receipt_sha256&&canonicalClosure(rows)===canonicalClosure(guide.changes));
 return receipt;
}
export async function verifyGeneratedClosure(file,preview,form){
 const receipt=await closureArchiveReceipt(file);
 need(canonicalClosure(receipt.preview)===canonicalClosure(preview)&&['contract','mappings','confirmation'].every(k=>canonicalClosure(receipt[k])===canonicalClosure(JSON.parse(form.get(k)))));
 const files=form.getAll('files');need(files.length===Object.keys(receipt.preview.sources||{}).length&&files.length===Object.keys(receipt.outputs).length&&new Set(files.map(f=>f.name)).size===files.length);
 for(const f of files){
  const source=receipt.preview.sources[f.name];
  need(source&&Object.hasOwn(receipt.outputs,f.name)&&source.sha256===await sha256Bytes(await readFile(f))&&source.mapping_sha256===await shaObj(receipt.mappings[f.name])&&source.role===receipt.mappings[f.name].role);
 }
 return receipt;
}
