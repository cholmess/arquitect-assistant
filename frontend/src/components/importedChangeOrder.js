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
 return p;
}
