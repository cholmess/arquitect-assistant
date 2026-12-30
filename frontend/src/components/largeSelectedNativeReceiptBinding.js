import {parseReleaseJSON} from './releaseConfigJSON';
import {sha256Bytes} from './dossierModel';

export const SELECTED_NATIVE_KIND='large_selected_native_draft';
const SCHEMA='large-selected-ifc-native-receipt/v1',STATUS='received_documentary_review_required';
const LABEL='Recibo de borrador IFC parcial · ocurrencias seleccionadas';
const LIMITATIONS=[
 'Separate local experimental native first draft of one exact explicitly selected authored IFC view. Not whole-level, system, room coverage, or ordinary native reissue input.',
 'Original source, inventory, exact selection/frame declaration and plan are independently replayed for each execution and verification. Native kernel iterator is requested only for selected represented occurrences; internal dependencies may still be evaluated.',
 'Selected omissions and all nonselected identities are evidence, not geometry comparison or technical judgment. No automatic context, source transforms, installation design, quantities, safety, supervision or professional approval.',
 'Actual editable DXF source SHA/GUID/STEP/class and endpoint multiset, reviewed office template, paper and viewport, and actual PDF endpoint/stationery proof. Not CAD plot/pixel equivalence or writer byte reproduction.',
 'Partial scope visibly stated in the explicit purpose field. No source rewriting, authority, alignment, issue, submission, signature or historical reissue compatibility.'
];
const TRUE=['source_tagged_endpoints_rechecked','native_artifacts_semantically_rechecked','source_plan_reproduced'];
const FALSE=['pre_titleblock_source_dxf_hash_reproduced','archive_bytes_reproduced','professional_approval','authorship_authenticated','alignment_verified','design_inferred','legacy_reissue_compatible','submission_performed'];
const PIN_FIELDS={recipe_raw:512*1024,inventory_raw:2*1024**2,declaration_raw:512*1024,plan_raw:2*1024**2,archive:48*1024**2,geometry_proof_raw:2*1024**2};
const H=/^[a-f0-9]{64}$/;
const exact=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x));
const canon=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canon).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}';
const eq=(a,b)=>canon(a)===canon(b);
const digest=v=>typeof v==='string'&&H.test(v)&&v.length===64;
const integer=(v,max)=>Number.isSafeInteger(v)&&v>0&&v<=max;
const pin=(o,max,named=false)=>exact(o,['bytes','sha256',...(named?['name']:[])])&&integer(o.bytes,max)&&digest(o.sha256);
const fail=()=>new Error('La respuesta no coincide con el recibo exacto de selección parcial IFC.');
const need=ok=>{if(!ok)throw fail();};
export async function bindLargeSelectedNativeDeclaration(report,raw,parsed){
 if(parsed?.schema!==SCHEMA&&report.kind!==SELECTED_NATIVE_KIND)return;
 const p=parseReleaseJSON(raw,128*1024),s=p.sheet,c=p.counts;
 need(exact(p,['schema','status','source','native_template',...Object.keys(PIN_FIELDS),'confirmation_sha256','geometry_proof_sha256','partial_scope',...TRUE,...FALSE,'limitations','manifest_sha256','sheet','counts','receipt_sha256'])&&
   p.schema===SCHEMA&&p.status===STATUS&&p.partial_scope==='PARTIAL SELECTED OCCURRENCES'&&eq(p.limitations,LIMITATIONS)&&TRUE.every(k=>p[k]===true)&&FALSE.every(k=>p[k]===false)&&digest(p.receipt_sha256));
 // Only one float lexical token in the producer receipt (PDF tolerance .002).
 // Canonical byte equality refuses alternate integer/float spellings and
 // reformatting; the independent embedded digest is checked before binding.
 need(canon(p)===raw);
 const {receipt_sha256,...rest}=p;need(await sha256Bytes(new TextEncoder().encode(canon(rest)))===receipt_sha256);
 need(exact(report,['schema','file_sha256','bytes','kind','label','declared_status','embedded_digest','metrics','references','scope','receipt_integrity','source_artifact_bytes_reread','current_project_revision_verified','authorship_authenticated','professional_approval'])&&
   report.kind===SELECTED_NATIVE_KIND&&report.label===LABEL&&report.declared_status===STATUS&&exact(report.embedded_digest,['field','sha256'])&&report.embedded_digest.field==='receipt_sha256'&&report.embedded_digest.sha256===receipt_sha256);
 need(pin(p.source,96*1024**2,true)&&typeof p.source.name==='string'&&/^[\p{L}\p{N} .()_-]{1,120}\.ifc(?![\s\S])/iu.test(p.source.name)&&
   pin(p.native_template,15*1024**2,true)&&typeof p.native_template.name==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}(?![\s\S])/.test(p.native_template.name)&&p.native_template.name.toLowerCase().endsWith('.dxf')&&
   Object.entries(PIN_FIELDS).every(([k,max])=>pin(p[k],max))&&['confirmation_sha256','geometry_proof_sha256','manifest_sha256'].every(k=>digest(p[k])));
 need(exact(s,['view_id','sheet_id','segments','source_tagged_endpoint_sha256','files','native_pdf_emission'])&&typeof s.view_id==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}(?![\s\S])/.test(s.view_id)&&typeof s.sheet_id==='string'&&/^[A-Za-z0-9_.-]{1,48}(?![\s\S])/.test(s.sheet_id)&&!['.','..'].includes(s.sheet_id)&&integer(s.segments,50000)&&digest(s.source_tagged_endpoint_sha256));
 const names=['dxf','pdf'].map(ext=>'views/'+s.view_id+'/'+s.sheet_id+'.'+ext);
 need(exact(s.files,names)&&names.every(n=>digest(s.files[n]))&&
   eq(s.native_pdf_emission,{schema:'native-ifc-pdf-vector-emission/v2',line_occurrences:s.segments,endpoint_tolerance_pt:0.002,endpoint_multiset_rechecked:true,pixel_visibility_verified:false})&&
   exact(c,['verified_sheets','verified_artifacts','source_tagged_segments'])&&c.verified_sheets===1&&c.verified_artifacts===2&&c.source_tagged_segments===s.segments);
 const hashes=[p.source.sha256,p.native_template.sha256,...Object.keys(PIN_FIELDS).map(k=>p[k].sha256),p.confirmation_sha256,p.geometry_proof_sha256,p.manifest_sha256,s.source_tagged_endpoint_sha256,...names.map(n=>s.files[n])];
 need(new Set(hashes).size===hashes.length&&p.archive.bytes>=22+['manifest.json',...names].reduce((n,name)=>n+76+2*name.length+1,0));
 const metrics=[{label:'Láminas parciales declaradas',value:1},{label:'Artefactos declarados',value:2},{label:'Trazos seleccionados declarados',value:s.segments}];
 const refs=[
  ['IFC declarado',p.source.sha256],['Plantilla declarada',p.native_template.sha256],['Receta declarada',p.recipe_raw.sha256],
  ['Inventario declarado',p.inventory_raw.sha256],['Selección declarada',p.declaration_raw.sha256],['Plan declarado',p.plan_raw.sha256],
  ['Prueba geométrica cruda declarada',p.geometry_proof_raw.sha256],['Prueba geométrica declarada',p.geometry_proof_sha256],['ZIP declarado',p.archive.sha256],
  ['Manifiesto declarado',p.manifest_sha256],['Confirmación declarada',p.confirmation_sha256],['Contenido de trazos declarado',s.source_tagged_endpoint_sha256],
  ...names.map(n=>[n,s.files[n]])].map(([label,sha256])=>({label,sha256}));
 const scope='Selección parcial declarada, no planta completa: vista '+s.view_id+', lámina '+s.sheet_id+'. El recibo no contiene conteos de ocurrencias seleccionadas, incluidas, omitidas o no seleccionadas; consulta la selección, prueba geométrica y plan originales. Sólo se inspeccionó el JSON y su estructura; no se recibió ni releyó IFC, DXF, PDF, ZIP, plantilla, receta, inventario, declaración, prueba geométrica o plan. La reproducción de fuente y comprobaciones nativas son declaraciones previas, no verificación actual de fuentes, cobertura, vigencia, visibilidad, diseño, autoría o aprobación. Adjuntar conserva únicamente evidencia recibida.';
 need(eq(report.metrics,metrics)&&eq(report.references,refs)&&report.scope===scope);
}
