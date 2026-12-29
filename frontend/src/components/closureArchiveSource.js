// Independent byte binding; the server remains responsible for native Office/CAD
// reread. A matching echoed upload SHA alone cannot establish receipt contents.
import {readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
const M=1024*1024,H=/^[0-9a-f]{64}$/;
const RAW_NUMBER=Symbol('exact closure coordinate');
const bad=()=>new Error('El ZIP de cierre o su recibo no coincide con las copias y declaración exactas.');
function need(x){if(!x)throw bad();}
export function canonicalClosure(v){
 if(Array.isArray(v))return '['+v.map(canonicalClosure).join(',')+']';
 if(v!==null&&typeof v==='object'&&Object.hasOwn(v,RAW_NUMBER))return v[RAW_NUMBER];
 if(v!==null&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonicalClosure(v[k])).join(',')+'}';
 need(v===null||typeof v==='string'||typeof v==='boolean'||Number.isSafeInteger(v));return JSON.stringify(v);
}
const shaObj=v=>sha256Bytes(new TextEncoder().encode(canonicalClosure(v)));
// The Python receipt digest includes numeric lexemes (10.0 != 10,
// -0.0 != 0, 1e-05 != 0.00001). JSON.parse discards that distinction.
// Retain exact raw tokens *only* at the existing DXF position locations.
// The normal parsed value is still used for schema/byte binding below.
export function parseClosureReceiptJSON(text){
 const value=parseReleaseJSON(text,8*M);let i=0;
 const ws=()=>{while(i<text.length&&/[ \t\r\n]/.test(text[i]))i++;};
 function string(){
  need(text[i]==='"');const start=i++;
  while(i<text.length){const c=text[i++];if(c==='\\'){i++;continue;}if(c==='"')return JSON.parse(text.slice(start,i));}
  throw bad();
 }
 function position(path){
  if(path.length!==5||!['preview','verification'].includes(path[0])||!['coverage','proposals'].includes(path[1])||
     path[3]!=='position'||!Number.isInteger(path[2])||!Number.isInteger(path[4])||path[4]<0||path[4]>2)return false;
  const row=value[path[0]]?.[path[1]]?.[path[2]];
  return row?.role==='native_dxf'&&row?.format==='dxf'&&Array.isArray(row.position)&&row.position.length===3&&row.position.every(n=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n)<=1e9);
 }
 function pythonFloat(token,n){
  // Python json.dumps emits lowercase scientific notation with an explicit
  // sign and >=2 exponent digits, or a decimal with no redundant zeroes
  // except the mandatory .0 for integral floats. Retain the exact token,
  // not a JS regenerated number (binary64 shortest spellings may differ).
  if(Object.is(n,-0))return token==='-0.0';
  if(n===0)return token==='0.0';
  const abs=Math.abs(n);
  if(abs<1e-4||abs>=1e16)return /^-?[1-9](?:\.\d*[1-9])?e[+-](?:0[1-9]|[1-9]\d{1,2})$/.test(token);
  return /^-?(?:0|[1-9]\d*)\.(?:0|\d*[1-9])$/.test(token);
 }
 function node(v,path){
  ws();const c=text[i];
  if(c==='{'){
   i++;ws();const o=Object.create(null);
   if(text[i]==='}'){i++;return o;}
   while(true){ws();const k=string();ws();need(text[i++]===':');o[k]=node(v[k],[...path,k]);ws();const close=text[i++];if(close==='}')return o;need(close===',');}
  }
  if(c==='['){
   i++;ws();const a=[];if(text[i]===']'){i++;return a;}
   while(true){a.push(node(v[a.length],[...path,a.length]));ws();const close=text[i++];if(close===']')return a;need(close===',');}
  }
  if(c==='"'){const s=string();need(s===v);return s;}
  if(c==='t'||c==='f'||c==='n'){const literal=c==='t'?'true':c==='f'?'false':'null';need(text.slice(i,i+literal.length)===literal);i+=literal.length;return v;}
  const match=/-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;match.lastIndex=i;
  const n=match.exec(text);need(n&&typeof v==='number'&&Object.is(Number(n[0]),v));i=match.lastIndex;
  if(path.length===5&&['preview','verification'].includes(path[0])&&['coverage','proposals'].includes(path[1])&&path[3]==='position')need(position(path));
  if(/[.eE]/.test(n[0])){need(position(path)&&pythonFloat(n[0],v));return Object.freeze({[RAW_NUMBER]:n[0]});}
  need(Number.isSafeInteger(v)&&String(v)===n[0]);return v;
 }
 const exact=node(value,[]);ws();need(i===text.length);
 return {value,exact};
}
// Strict semantic equality for the already JSON-decoded preview. Its digest
// field and every value must equal the receipt preview; Object.is preserves
// negative zero and never uses a numeric tolerance or string coercion.
export function sameClosurePreview(a,b){
 if(Object.is(a,b))return true;
 if(a===null||b===null||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
 const keys=Object.keys(a);return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&sameClosurePreview(a[k],b[k]));
}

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
  need(c===end&&seen.has('closure-evidence.json'));let cursor=0,receipt,exact;const outputs={},sources={};
  for(const r of records.sort((a,b)=>a.pos-b.pos)){
   const {name,method,size,compressed,pos,checksum,n}=r,start=pos+30+n;
   need(pos===cursor&&pos+30<=dir&&start+compressed<=dir&&u32(pos)===0x04034b50&&u16(pos+6)===0&&u16(pos+8)===method&&u32(pos+14)===checksum&&u32(pos+18)===compressed&&u32(pos+22)===size&&u16(pos+26)===n&&u16(pos+28)===0&&ascii(b.subarray(pos+30,start))===name);
   const value=await inflate(b.subarray(start,start+compressed),size,method);need(crc(value)===checksum);cursor=start+compressed;
   if(name==='closure-evidence.json')({value:receipt,exact}=parseClosureReceiptJSON(new TextDecoder('utf-8',{fatal:true}).decode(value)));
   else{const meta={sha256:await sha256Bytes(value),bytes:size};if(name.startsWith('copies/'))outputs[name.slice(7)]=meta;else sources[name.slice(8)]={...meta,path:name};}
  }
  need(cursor===dir&&receipt&&H.test(receipt.receipt_sha256||''));
  const {receipt_sha256:own,...body}=exact;need(await shaObj(body)===own&&canonicalClosure(receipt.outputs)===canonicalClosure(outputs));
  const dxf=Object.keys(outputs).filter(n=>/\.dxf$/i.test(n));
  need(dxf.length===0?receipt.status==='verified_declared_tabular_closure'&&!Object.keys(sources).length&&!Object.hasOwn(receipt,'native_dxf_sources'):dxf.length===1&&receipt.status==='verified_declared_mixed_closure'&&Object.keys(sources).length===1&&Object.hasOwn(sources,dxf[0])&&canonicalClosure(receipt.native_dxf_sources)===canonicalClosure(sources));
  need(receipt.contract?.approved===true&&Array.isArray(receipt.contract.changes)&&receipt.contract.changes.length>=1&&receipt.contract.changes.length<=100);
  for(const name of ['preview','verification']){const report=receipt[name];
   need(report?.status==='review_required'&&Array.isArray(report.blockers)&&report.blockers.length===0&&Array.isArray(report.proposals)&&H.test(report.preview_sha256||''));
   const {preview_sha256,...rest}=exact[name];need(await shaObj(rest)===preview_sha256&&report.contract_sha256===await shaObj(receipt.contract));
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
 need(sameClosurePreview(receipt.preview,preview)&&['contract','mappings','confirmation'].every(k=>canonicalClosure(receipt[k])===canonicalClosure(JSON.parse(form.get(k)))));
 const files=form.getAll('files');need(files.length===Object.keys(receipt.preview.sources||{}).length&&files.length===Object.keys(receipt.outputs).length&&new Set(files.map(f=>f.name)).size===files.length);
 for(const f of files){
  const source=receipt.preview.sources[f.name];
  if(/\.dxf$/i.test(f.name))need(source&&receipt.native_dxf_sources?.[f.name]?.sha256===source.sha256&&receipt.native_dxf_sources[f.name].bytes===f.size);
  need(source&&Object.hasOwn(receipt.outputs,f.name)&&source.sha256===await sha256Bytes(await readFile(f))&&source.mapping_sha256===await shaObj(receipt.mappings[f.name])&&source.role===receipt.mappings[f.name].role);
 }
 return receipt;
}
