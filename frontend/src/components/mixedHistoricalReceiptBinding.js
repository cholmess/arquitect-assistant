import {parseReleaseJSON} from './releaseConfigJSON';
import {sha256Bytes} from './dossierModel';
export const MIXED_HISTORICAL_KIND='mixed_historical_current_review';
export const MIXED_HISTORICAL_STATUS='historical_current_documentary_review_reproduced';
export const MIXED_HISTORICAL_SCHEMA='mixed-native-historical-current-review-receipt/v1';
const LABEL='Recibo de revisión histórica/actual · artefactos seleccionados';
const SCOPE='Paquete seleccionado de revisión histórica/actual, no emisión actual ni reemisión nativa. Los miembros HISTORICAL no son bytes de fuente actual. Sólo se inspeccionó el JSON y su estructura; no se recibieron ni releyeron las fuentes, los dos ZIP nativos, la comparación, el plan, los recibos de origen ni el ZIP de revisión. Las reproducciones y elecciones de origen son declaraciones previas; no se verifica elegibilidad histórica, geometría, cobertura, vigencia, revisión del proyecto, autoría, diseño o aprobación. Adjuntar conserva únicamente evidencia recibida.';
const LIMITATIONS=[
 'Distinct selected-artifact review package, not current typed native archive, direct IFC reissue, current issue, delivery or submission.',
 'Both original typed source bundles and archives independently verified; supplied receipts must match exactly. Explicit complete view pairing and origin choice for each pair; no automatic reuse, change scope, retirement or omission.',
 'Historical reference only for strict comparable selected emitted endpoint, literal label, presentation and complete ordered context evidence. This is not full sheet/model, excluded geometry, pixel/plot or engineering equivalence.',
 'Each archived DXF/PDF pair is copied byte-for-byte from its separately verified archive and labeled CURRENT or HISTORICAL with its actual source, plan, archive and receipt pins. Historical bytes are not current-source bytes and are never relabeled.',
 'No source bytes are included in this review package. Exact supplied originals are required for independent replay. Self-digests do not authenticate a signer, project, source truth or current legal status.',
 'No approval, inferred geometry, alignment, source substitution, professional issue or technical safety determination. Human documentary review required.'];
const TRUE=['both_original_bundles_reverified','selected_package_member_bytes_reverified','exact_review_archive_bytes_reproduced'];
const FALSE=['historical_bytes_are_current_source','current_issue','native_reissue_supported','professional_approval','authorship_authenticated','alignment_verified','geometry_outside_selection_compared','source_replaced','retirement_performed','submission_performed'];
const ORIGINS=['CURRENT','HISTORICAL'];
const ORIGIN_FIELDS=['source','plan_raw','archive_raw','receipt_raw','receipt_sha256','inventory_raw','declaration_raw','recipe_raw','native_template','manifest_sha256','source_plan_and_native_artifacts_reverified'];
const MEMBER_FIELDS=['name','origin','original_member_path','bytes','sha256','source','plan_raw','receipt_raw','receipt_sha256','archive_raw'];
const M=1024*1024,H=/^[a-f0-9]{64}$/;
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const same=(a,b)=>canonical(a)===canonical(b),keys=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.hasOwn(v,x));
const hash=v=>typeof v==='string'&&v.length===64&&H.test(v),pin=(v,cap,min=1)=>keys(v,['bytes','sha256'])&&Number.isSafeInteger(v.bytes)&&v.bytes>=min&&v.bytes<=cap&&hash(v.sha256);
const named=(v,ext,cap)=>keys(v,['name','bytes','sha256'])&&typeof v.name==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$/.test(v.name)&&v.name.toLowerCase().endsWith(ext)&&pin({bytes:v.bytes,sha256:v.sha256},cap);
export async function bindMixedHistoricalReceipt(report,raw,parsed){
 if(parsed?.schema!==MIXED_HISTORICAL_SCHEMA&&report.kind!==MIXED_HISTORICAL_KIND)return;
 const fail=()=>new Error('La respuesta no coincide con el recibo exacto de revisión histórica/actual seleccionado.');const need=v=>{if(!v)throw fail();};
 const p=parseReleaseJSON(raw,512*1024),fields=['schema','status','archive_raw','plan_raw','manifest_raw','comparison_raw','origin_bundles','counts',...TRUE,'members',...FALSE,'limitations','receipt_sha256'];
 need(keys(p,fields)&&p.schema===MIXED_HISTORICAL_SCHEMA&&p.status===MIXED_HISTORICAL_STATUS&&same(p.limitations,LIMITATIONS)&&canonical(p)===raw&&hash(p.receipt_sha256)&&report.kind===MIXED_HISTORICAL_KIND&&report.label===LABEL&&report.declared_status===p.status&&report.embedded_digest?.field==='receipt_sha256'&&report.embedded_digest.sha256===p.receipt_sha256&&TRUE.every(k=>p[k]===true)&&FALSE.every(k=>p[k]===false));
 const {receipt_sha256,...body}=p;need(await sha256Bytes(new TextEncoder().encode(canonical(body)))===receipt_sha256);
 need(pin(p.archive_raw,48*M,23)&&pin(p.plan_raw,512*1024)&&pin(p.manifest_raw,768*1024)&&pin(p.comparison_raw,8*M)&&keys(p.origin_bundles,ORIGINS));
 let total=0;for(const origin of ORIGINS){const b=p.origin_bundles[origin];need(keys(b,ORIGIN_FIELDS)&&b.source_plan_and_native_artifacts_reverified===true&&hash(b.receipt_sha256)&&hash(b.manifest_sha256)&&named(b.source,'.ifc',16*M)&&named(b.native_template,'.dxf',15*M));
  for(const [k,cap,min] of [['plan_raw',2*M,1],['archive_raw',48*M,23],['receipt_raw',128*1024,1],['inventory_raw',2*M,1],['declaration_raw',512*1024,1],['recipe_raw',512*1024,1]])need(pin(b[k],cap,min));total+=['source','native_template','plan_raw','inventory_raw','declaration_raw','recipe_raw'].reduce((n,k)=>n+b[k].bytes,0);
 }need(total<64*M);
 const c=p.counts;need(keys(c,['view_pairs','requested_current','requested_historical','blocked_historical_choices','planned_members'])&&Object.values(c).every(v=>Number.isSafeInteger(v)&&v>=0)&&c.view_pairs>=1&&c.view_pairs<=8&&c.requested_current+c.requested_historical===c.view_pairs&&c.blocked_historical_choices===0&&c.planned_members===2*c.view_pairs&&Array.isArray(p.members)&&p.members.length===c.planned_members);
 const seenNames=new Set(),seenViews=new Set(),seenSheets=new Set(),actual={CURRENT:0,HISTORICAL:0};let size=22+76+2*'review-manifest.json'.length+p.manifest_raw.bytes;
 for(let i=0;i<p.members.length;i+=2){const a=p.members[i],pdf=p.members[i+1];need(keys(a,MEMBER_FIELDS)&&keys(pdf,MEMBER_FIELDS)&&ORIGINS.includes(a.origin)&&pdf.origin===a.origin);const origin=a.origin,b=p.origin_bundles[origin],match=typeof a.original_member_path==='string'&&/^views\/([A-Za-z0-9][A-Za-z0-9_.-]{0,79})\/([A-Za-z0-9_.-]{1,48})\.dxf$/.exec(a.original_member_path);need(match&&match[0]===a.original_member_path&&match[2]!=='.'&&match[2]!=='..'&&pdf.original_member_path===`views/${match[1]}/${match[2]}.pdf`);
  const v=origin+'\0'+match[1].toLowerCase(),s=origin+'\0'+match[2].toLowerCase();need(!seenViews.has(v)&&!seenSheets.has(s));seenViews.add(v);seenSheets.add(s);actual[origin]++;
  for(const member of [a,pdf]){need(member.name===origin.toLowerCase()+'/'+member.original_member_path&&!seenNames.has(member.name.toLowerCase())&&['source','plan_raw','receipt_raw','receipt_sha256','archive_raw'].every(k=>same(member[k],b[k]))&&pin({bytes:member.bytes,sha256:member.sha256},48*M,member===pdf?5:1));seenNames.add(member.name.toLowerCase());size+=76+2*member.name.length+member.bytes;}
 }need(actual.CURRENT===c.requested_current&&actual.HISTORICAL===c.requested_historical&&size===p.archive_raw.bytes);
 const metrics=[['Pares de vistas declarados',c.view_pairs],['Pares CURRENT declarados',c.requested_current],['Pares HISTORICAL declarados',c.requested_historical],['Miembros DXF/PDF declarados',c.planned_members]].map(([label,value])=>({label,value}));
 const refs=[['ZIP de revisión declarado',p.archive_raw.sha256],['Plan de revisión declarado',p.plan_raw.sha256],['Manifiesto de revisión declarado',p.manifest_raw.sha256],['Comparación declarada',p.comparison_raw.sha256]];
 for(const origin of ORIGINS){const b=p.origin_bundles[origin];for(const [label,k] of [['IFC fuente','source'],['Plantilla nativa','native_template'],['Inventario','inventory_raw'],['Declaración','declaration_raw'],['Receta','recipe_raw'],['Plan nativo','plan_raw'],['ZIP nativo','archive_raw'],['Recibo nativo crudo','receipt_raw']])refs.push([origin+' · '+label,b[k].sha256]);refs.push([origin+' · Recibo nativo interno',b.receipt_sha256],[origin+' · Manifiesto nativo',b.manifest_sha256]);}
 for(const m of p.members)refs.push([m.name,m.sha256]);need(same(report.metrics,metrics)&&same(report.references,refs.map(([label,sha256])=>({label,sha256})))&&report.scope===SCOPE);
}
