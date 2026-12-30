import {readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
export const ORDER_CAP=256*1024,BASE_CAP=2*1024*1024,REVIEW_CAP=8*1024*1024;
const HASH=/^[0-9a-f]{64}$/;
const actions=new Set(['translate','replace_path','set_rotation','set_thickness','set_text','remove']);
const keys=(x,k)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===k.length&&k.every(p=>Object.hasOwn(x,p));
const stable=x=>Array.isArray(x)?'['+x.map(stable).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}':JSON.stringify(x);
const check=(v,msg='Respuesta de revisión no corresponde a la orden exacta.')=>{if(!v)throw new Error(msg);};
const same=(a,b)=>stable(a)===stable(b);
export async function pinnedFile(file,cap,current,expected=''){
 check(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=cap&&/\.json$/i.test(file.name),'Selecciona JSON dentro del límite indicado.');
 check(!expected||HASH.test(expected),'La huella opcional debe ser SHA-256 hexadecimal en minúsculas.');
 const raw=await readFile(file);current();check(raw.byteLength===file.size,'Tamaño de archivo incoherente.');
 const sha256=await sha256Bytes(raw);current();check(!expected||expected===sha256,'El archivo no corresponde a la huella de entrega declarada.');
 const value=parseReleaseJSON(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw),cap);
 return {pin:{bytes:raw.byteLength,sha256},value};
}
export function validateImportedOrder(order){
 check(keys(order,['schema','baseline_sha256','revision','actions'])&&order.schema==='draft-change-order/v1'&&HASH.test(order.baseline_sha256)&&typeof order.revision==='string'&&Array.isArray(order.actions)&&order.actions.length>=1&&order.actions.length<=100&&order.actions.every(a=>a&&actions.has(a.action)), 'Selecciona una orden de cambio controlada, no un envoltorio ni una aprobación.');
}
export async function verifyImportedReview(res,b,o,current){
 check(res.headers?.get('content-type')?.split(';')[0].trim()==='application/json'&&HASH.test(res.headers?.get('X-Order-Review-SHA256')||''));
 const declared=res.headers.get('content-length');check(declared===null||(/^[1-9][0-9]*$/.test(declared)&&Number(declared)<=REVIEW_CAP));
 check(res.body?.getReader,'Respuesta de revisión sin flujo limitado.');const reader=res.body.getReader();let total=0;const chunks=[];
 try{while(true){const {done,value}=await reader.read();current();if(done)break;check(value instanceof Uint8Array&&value.byteLength>0);total+=value.byteLength;check(total<=REVIEW_CAP,'Revisión supera el límite.');chunks.push(value);}}
 catch(e){try{await reader.cancel();}catch{}throw e;}finally{reader.releaseLock();}
 check(total>0&&(declared===null||total===Number(declared)));const raw=new Uint8Array(total);let pos=0;for(const chunk of chunks){raw.set(chunk,pos);pos+=chunk.byteLength;}
 check(await sha256Bytes(raw)===res.headers.get('X-Order-Review-SHA256'));current();
 const r=parseReleaseJSON(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw),REVIEW_CAP),p=r.review;
 check(keys(r,['schema','baseline_raw','order_raw','review','preview_only','professional_approval','execution_performed','derivatives_written'])&&r.schema==='imported-draft-order-review/v1'&&same(r.baseline_raw,b.pin)&&same(r.order_raw,o.pin)&&r.preview_only===true&&r.professional_approval===false&&r.execution_performed===false&&r.derivatives_written===false);
 check(keys(p,['status','baseline_sha256','order','evidence','proposed_contract','delta','limitations','confirmation_sha256'])&&p.status==='proposed_change_order_review_required'&&p.baseline_sha256===o.value.baseline_sha256&&same(p.order,o.value)&&HASH.test(p.confirmation_sha256)&&Array.isArray(p.evidence)&&p.evidence.length===o.value.actions.length&&Array.isArray(p.delta?.sheets)&&Array.isArray(p.limitations)&&p.limitations.every(x=>typeof x==='string')&&p.proposed_contract?.revision===o.value.revision);
 check(p.delta.baseline_revision===b.value.revision&&p.delta.current_revision===o.value.revision&&Array.isArray(b.value.operations)&&Array.isArray(p.proposed_contract.operations)&&same(p.limitations,['Interpretación literal de valores o acciones explícitas, no modelo de lenguaje ni inferencia técnica.','Las operaciones se aplican a copia documental; no se modifica archivo fuente ni se valida diseño.']));
 const before=new Map(b.value.operations.map(x=>[x.id,x])),after=new Map(p.proposed_contract.operations.map(x=>[x.id,x])),touched=new Set();
 check(before.size===b.value.operations.length&&after.size===p.proposed_contract.operations.length);
 for(let i=0;i<o.value.actions.length;i++){const a=o.value.actions[i],e=p.evidence[i];check(keys(e,['id','action','source_ref','before','after'])&&!touched.has(a.id)&&e.id===a.id&&e.action===a.action&&e.source_ref===a.source_ref&&before.has(a.id)&&same(e.before,before.get(a.id))&&same(e.after,a.action==='remove'?null:after.get(a.id))&&(a.action==='remove'?!after.has(a.id):after.get(a.id)?.source_ref===a.source_ref));touched.add(a.id);}
 check([...before].every(([id,v])=>touched.has(id)||same(after.get(id),v))&&[...after.keys()].every(id=>before.has(id)));
 return {review:p,preview:{bytes:total,sha256:res.headers.get('X-Order-Review-SHA256')}};
}
const ARCHIVE_CAP=48*1024*1024,RECEIPT_CAP=128*1024,FRAME_CAP=ARCHIVE_CAP+RECEIPT_CAP+4;
const LIMITATIONS=['Only changed/new documentary sheets are included; retained and removed sheets are review declarations, not included prior bytes or deletion.','Exact native compiler replay excludes narrowly declared volatile DXF/PDF writer metadata; no professional approval, design verification, authorship authentication, whole issue or submission.'];
const crcTable=Uint32Array.from({length:256},(_,i)=>{let n=i;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n;});
const crc32=b=>{let n=0xffffffff;for(const x of b)n=crcTable[(n^x)&255]^(n>>>8);return(n^0xffffffff)>>>0;};
const ascii=b=>Array.from(b,x=>String.fromCharCode(x)).join('');
const exactJson=(raw,cap)=>parseReleaseJSON(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw),cap);
function storedMembers(b,names){
 check(b.length>=22&&b.length<=ARCHIVE_CAP&&names.length>=5&&names.length<=147);
 const d=new DataView(b.buffer,b.byteOffset,b.byteLength),u16=i=>d.getUint16(i,true),u32=i=>d.getUint32(i,true),end=b.length-22;
 check(u32(end)===0x06054b50&&u16(end+4)===0&&u16(end+6)===0&&u16(end+8)===names.length&&u16(end+10)===names.length&&u16(end+20)===0);
 const dir=u32(end+16);check(dir+u32(end+12)===end&&u32(end+12)<=65536);let c=dir,pos=0;const members={};
 for(const name of [...names].sort()){
  check(c+46<=end&&u32(c)===0x02014b50&&u16(c+8)===0&&u16(c+10)===0&&u16(c+30)===0&&u16(c+32)===0&&u16(c+34)===0&&((u32(c+38)>>>16)&0xf000)===0x8000);
  const n=u16(c+28),size=u32(c+24),crc=u32(c+16),start=pos+30+n;
  check(n===name.length&&c+46+n<=end&&ascii(b.subarray(c+46,c+46+n))===name&&size>0&&u32(c+20)===size&&u32(c+42)===pos&&pos+30<=dir&&start+size<=dir);
  check(u32(pos)===0x04034b50&&u16(pos+6)===0&&u16(pos+8)===0&&u32(pos+14)===crc&&u32(pos+18)===size&&u32(pos+22)===size&&u16(pos+26)===n&&u16(pos+28)===0&&ascii(b.subarray(pos+30,start))===name);
  const value=b.subarray(start,start+size);check(crc32(value)===crc);members[name]=value;c+=46+n;pos=start+size;
 }
 check(pos===dir&&c===end);return members;
}
export async function verifyImportedExport(res,pins,review,current){
 check(res.headers?.get('content-type')?.split(';')[0].trim()==='application/octet-stream'&&HASH.test(res.headers?.get('X-Order-Export-SHA256')||''));
 const declared=res.headers.get('content-length');check(declared===null||(/^[1-9][0-9]*$/.test(declared)&&Number(declared)<=FRAME_CAP));
 check(res.body?.getReader);const reader=res.body.getReader(),chunks=[];let total=0;
 try{while(true){const {done,value}=await reader.read();current();if(done)break;check(value instanceof Uint8Array&&value.length>0);total+=value.length;check(total<=FRAME_CAP&&(declared===null||total<=Number(declared)));chunks.push(value);}}
 finally{try{await reader.cancel();}catch{}reader.releaseLock();}
 check(total>=26&&(declared===null||total===Number(declared)));const frame=new Uint8Array(total);let at=0;for(const c of chunks){frame.set(c,at);at+=c.length;}
 check(await sha256Bytes(frame)===res.headers.get('X-Order-Export-SHA256'));current();const n=new DataView(frame.buffer).getUint32(0);check(n>0&&n<=RECEIPT_CAP&&n+4+22<=total);
 const receipt=frame.subarray(4,4+n),zip=frame.subarray(4+n),r=exactJson(receipt,RECEIPT_CAP),actions=review.delta.sheets.map(({level,discipline,status})=>({level,discipline,status}));
 check(keys(r,['schema','status','baseline_raw','order_raw','preview_raw','confirmation_sha256','delta_sha256','archive','members','sheet_actions','native_delta_replayed','complete_issue','prior_sheet_bytes_verified','professional_approval','originals_modified','submission_performed','limitations','receipt_sha256'])&&r.schema==='imported-draft-order-delta-receipt/v1'&&r.status==='changed_native_documentary_review_required'&&same(r.baseline_raw,pins.baseline)&&same(r.order_raw,pins.order)&&same(r.preview_raw,pins.preview)&&r.confirmation_sha256===review.confirmation_sha256&&r.delta_sha256===review.delta.diff_sha256&&same(r.sheet_actions,actions)&&r.native_delta_replayed===true&&['complete_issue','prior_sheet_bytes_verified','professional_approval','originals_modified','submission_performed'].every(k=>r[k]===false)&&same(r.limitations,LIMITATIONS));
 const {receipt_sha256,...body}=r;check(HASH.test(receipt_sha256)&&await sha256Bytes(new TextEncoder().encode(stable(body)))===receipt_sha256);current();
 check(same(r.archive,{bytes:zip.length,sha256:await sha256Bytes(zip)}));current();
 const files=['change-order-review.json','current-contract.json','revision-review.json'];
 for(const a of actions){check(/^[A-Za-z0-9_-]{1,60}$/.test(a.level)&&/^[a-z_]+$/.test(a.discipline)&&['new_sheet','regenerate','removed_sheet_review','retain_previous_sheet'].includes(a.status));if(['new_sheet','regenerate'].includes(a.status))files.push(`planos/${a.level}/${a.discipline}.dxf`,`planos/${a.level}/${a.discipline}.pdf`);}
 check(new Set(files).size===files.length&&keys(r.members,files));const members=storedMembers(zip,files);
 for(const name of files){const b=members[name];check(same(r.members[name],{bytes:b.length,sha256:await sha256Bytes(b)}));current();if(name.endsWith('.pdf'))check(ascii(b.subarray(0,5))==='%PDF-');if(name.endsWith('.dxf'))check(ascii(b.subarray(0,100)).includes('SECTION')&&ascii(b.subarray(-32)).includes('EOF'));}
 check(same(exactJson(members['change-order-review.json'],REVIEW_CAP),review)&&same(exactJson(members['current-contract.json'],BASE_CAP),review.proposed_contract));
 const delta=exactJson(members['revision-review.json'],REVIEW_CAP);for(const row of delta.sheets){const expected=actions.find(a=>a.level===row.level&&a.discipline===row.discipline);check(expected&&expected.status===row.status);if(['new_sheet','regenerate'].includes(row.status)){const paths=[`planos/${row.level}/${row.discipline}.dxf`,`planos/${row.level}/${row.discipline}.pdf`];check(keys(row.files,paths)&&paths.every(k=>row.files[k]===r.members[k].sha256));delete row.files;}else check(!Object.hasOwn(row,'files'));}
 check(same(delta,review.delta));current();return {zip,receipt,report:r};
}
