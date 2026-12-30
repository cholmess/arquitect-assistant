import {parseReleaseJSON} from './releaseConfigJSON';
import {sha256Bytes} from './dossierModel';
export const IMPORTED_DELTA_KIND='imported_order_native_delta';
export const IMPORTED_DELTA_STATUS='changed_native_documentary_review_required';
const SCHEMA='imported-draft-order-delta-receipt/v1',LABEL='Recibo de delta nativo de orden importada';
const SCOPE='Sólo láminas modificadas declaradas, no emisión completa. Las láminas conservadas son declaraciones sin verificación de bytes previos y las retiradas requieren revisión, no eliminación. Sólo se inspeccionó el JSON y su estructura; no se recibieron ni releyeron contrato base, orden, vista previa, ZIP, DXF ni PDF. La reproducción nativa es una declaración previa, no verificación actual de fuente, vigencia, revisión del proyecto, autoría, diseño o aprobación. Adjuntar conserva únicamente evidencia recibida.';
const LIMITATIONS=['Only changed/new documentary sheets are included; retained and removed sheets are review declarations, not included prior bytes or deletion.','Exact native compiler replay excludes narrowly declared volatile DXF/PDF writer metadata; no professional approval, design verification, authorship authentication, whole issue or submission.'];
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const same=(a,b)=>canonical(a)===canonical(b),keys=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.hasOwn(v,x));
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v),M=1024*1024;
const DISCIPLINES=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'];
export async function bindImportedOrderDeltaReceipt(report,raw,parsed){
 if(parsed?.schema!==SCHEMA&&report.kind!==IMPORTED_DELTA_KIND)return;
 const fail=()=>new Error('La respuesta no coincide con el recibo exacto de delta nativo importado seleccionado.');
 const need=v=>{if(!v)throw fail();},p=parseReleaseJSON(raw,128*1024);
 const fields=['schema','status','baseline_raw','order_raw','preview_raw','confirmation_sha256','delta_sha256','archive','members','sheet_actions','native_delta_replayed','complete_issue','prior_sheet_bytes_verified','professional_approval','originals_modified','submission_performed','limitations','receipt_sha256'];
 need(keys(p,fields)&&p.schema===SCHEMA&&p.status===IMPORTED_DELTA_STATUS&&same(p.limitations,LIMITATIONS)&&canonical(p)===raw&&hash(p.receipt_sha256)&&report.kind===IMPORTED_DELTA_KIND&&report.declared_status===IMPORTED_DELTA_STATUS&&report.label===LABEL&&report.embedded_digest.field==='receipt_sha256'&&report.embedded_digest.sha256===p.receipt_sha256);
 const {receipt_sha256,...body}=p;need(await sha256Bytes(new TextEncoder().encode(canonical(body)))===receipt_sha256);
 need(p.native_delta_replayed===true&&['complete_issue','prior_sheet_bytes_verified','professional_approval','originals_modified','submission_performed'].every(k=>p[k]===false));
 const pin=(o,cap,min=1)=>keys(o,['bytes','sha256'])&&Number.isSafeInteger(o.bytes)&&o.bytes>=min&&o.bytes<=cap&&hash(o.sha256);
 need(pin(p.baseline_raw,2*M)&&pin(p.order_raw,256*1024)&&pin(p.preview_raw,8*M)&&pin(p.archive,48*M,23)&&hash(p.confirmation_sha256)&&hash(p.delta_sha256));
 need(Array.isArray(p.sheet_actions)&&p.sheet_actions.length>=1&&p.sheet_actions.length<=8*DISCIPLINES.length);
 const seen=new Set(),levels=new Set(),names=['change-order-review.json','current-contract.json','revision-review.json'],counts={regenerate:0,retain_previous_sheet:0,removed_sheet_review:0};let previous='';
 for(const a of p.sheet_actions){need(keys(a,['level','discipline','status'])&&typeof a.level==='string'&&/^[A-Za-z0-9_.-]{1,48}$/.test(a.level)&&a.level!=='.'&&a.level!=='..'&&DISCIPLINES.includes(a.discipline)&&Object.hasOwn(counts,a.status));const key=a.level+'\0'+a.discipline;need(!seen.has(key)&&(!previous||previous<key));seen.add(key);previous=key;levels.add(a.level);counts[a.status]++;if(a.status==='regenerate'){need(/^[A-Za-z0-9_-]{1,48}$/.test(a.level));names.push(`planos/${a.level}/${a.discipline}.dxf`,`planos/${a.level}/${a.discipline}.pdf`);}}
 need(levels.size<=8&&counts.regenerate>=1&&counts.regenerate+counts.retain_previous_sheet<=72&&new Set(names.map(n=>n.toLowerCase())).size===names.length&&keys(p.members,names));names.sort();
 let size=22;for(const n of names){const cap=n==='current-contract.json'?2*M:n.endsWith('.json')?8*M:48*M;need(pin(p.members[n],cap,n.endsWith('.pdf')?5:1));size+=76+2*n.length+p.members[n].bytes;}need(size===p.archive.bytes);
 const references=[['Contrato base crudo declarado',p.baseline_raw.sha256],['Orden cruda declarada',p.order_raw.sha256],['Vista previa cruda declarada',p.preview_raw.sha256],['ZIP delta declarado',p.archive.sha256],['Confirmación semántica declarada',p.confirmation_sha256],['Delta semántico declarado',p.delta_sha256],...names.map(n=>[n,p.members[n].sha256])].map(([label,sha256])=>({label,sha256}));
 const metrics=[['Láminas modificadas declaradas',counts.regenerate],['Láminas conservadas declaradas',counts.retain_previous_sheet],['Láminas retiradas por revisar',counts.removed_sheet_review],['Artefactos DXF/PDF declarados',2*counts.regenerate]].map(([label,value])=>({label,value}));
 need(same(report.metrics,metrics)&&same(report.references,references)&&report.scope===SCOPE);
}
