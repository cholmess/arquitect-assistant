import {parseReleaseJSON} from './releaseConfigJSON';

export const NATIVE_KIND='native_drawing_draft';
export const NATIVE_STATUS='received_documentary_review_required';
const schemas=['drawing-production-work-order-receipt/v1','declared-ifc-native-receipt/v1','declared-ifc-native-literal-tags-receipt/v1'];
const scope='Sólo se inspeccionó el JSON y su estructura. No se recibieron ni releyeron IFC, DXF, PDF, ZIP, plantilla, orden o plan. Las comprobaciones nativas son declaraciones previas, no verificación actual de fuentes, alcance, visibilidad, diseño, vigencia, autoría o aprobación. Adjuntar conserva únicamente evidencia recibida.';
const label='Recibo de borrador nativo IFC declarado';
const hash=/^[a-f0-9]{64}$/;
const exact=(o,keys)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
const integer=v=>Number.isSafeInteger(v)&&v>0;
const validHash=v=>typeof v==='string'&&hash.test(v);
const canon=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canon).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}';

// Backend verifies Python canonical receipt digest (including number lexical
// forms). Bind every displayed declaration to the exact selected raw JSON;
// never convert coordinates through a JS rehash or assert original replay.
export function bindNativeDraftDeclaration(report,raw,parsed){
 if(!schemas.includes(parsed?.schema)&&report.kind!==NATIVE_KIND)return;
 const fail=()=>new Error('La respuesta no coincide con el recibo exacto de borrador nativo seleccionado.');
 const p=parseReleaseJSON(raw,128*1024),m=p.schema!==schemas[0],t=p.schema===schemas[2],c=p.counts;
 const countKey=m?'source_tagged_segments':'model_line_occurrences';
 const countKeys=['verified_sheets','verified_artifacts',countKey,...(t?['verified_literal_tag_labels']:[])];
 if(!schemas.includes(p.schema)||report.kind!==NATIVE_KIND||p.status!==NATIVE_STATUS||report.declared_status!==p.status||
    !exact(report,['schema','file_sha256','bytes','kind','label','declared_status','embedded_digest','metrics','references','scope','receipt_integrity','source_artifact_bytes_reread','current_project_revision_verified','authorship_authenticated','professional_approval'])||
    !exact(report.embedded_digest,['field','sha256'])||report.embedded_digest.field!=='receipt_sha256'||report.embedded_digest.sha256!==p.receipt_sha256||!validHash(p.receipt_sha256)||
    report.label!==label||report.scope!==scope||!exact(c,countKeys)||!Array.isArray(p.sheets)||p.sheets.length<1||p.sheets.length>(m?8:48)||
    !countKeys.every(k=>integer(c[k]))||c.verified_sheets!==p.sheets.length||c.verified_artifacts!==2*p.sheets.length||
    ['source_plan_reproduced','native_artifacts_semantically_rechecked',m?'source_tagged_endpoints_rechecked':'exact_emitted_source_tags_rechecked',...(t?['literal_tags_rechecked']:[])].some(k=>p[k]!==true)||
    ['archive_bytes_reproduced','pre_titleblock_source_dxf_hash_reproduced','professional_approval','authorship_authenticated','design_inferred','alignment_verified','submission_performed',...(m?['legacy_reissue_compatible']:[])].some(k=>p[k]!==false))throw fail();
 const perSheet=p.sheets.map(s=>m?s?.segments:s?.pdf_emission?.line_occurrences);
 if(perSheet.some(n=>!integer(n)||n>250000))throw fail();
 const n=perSheet.reduce((a,b)=>a+b,0);
 if(!integer(n)||n>250000||n!==c[countKey])throw fail();
 const metrics=[{label:'Láminas declaradas',value:c.verified_sheets},{label:'Artefactos declarados',value:c.verified_artifacts},{label:'Trazos declarados',value:n}];
 if(t){
  if(p.sheets.some((s,i)=>!Array.isArray(s.literal_tag_labels)||s.literal_tag_labels.length>perSheet[i]))throw fail();
  const n=p.sheets.reduce((n,s)=>n+s.literal_tag_labels.length,0);
  if(!integer(n)||n>100||n!==c.verified_literal_tag_labels||n!==p.literal_tag_label_evidence?.selected_labels)throw fail();
  metrics.push({label:'Tags literales declarados',value:n});
 }
 const sources=m?[p.source]:p.source_identities;
 if(!Array.isArray(sources)||sources.length<1||sources.length>(m?1:6))throw fail();
 const refs=sources.map(s=>({label:'IFC declarado',sha256:s?.sha256}));
 refs.push({label:'Plantilla declarada',sha256:p.native_template?.sha256},{label:'Plan declarado',sha256:p.plan_raw?.sha256},{label:'ZIP declarado',sha256:p.archive?.sha256},{label:'Manifiesto declarado',sha256:p.manifest_sha256},{label:'Confirmación declarada',sha256:p.confirmation_sha256});
 for(const [label,k] of m?[['Receta declarada','recipe_raw'],['Inventario declarado','inventory_raw'],['Vistas declaradas','declaration_raw']]:[['Orden declarada','order_raw']])refs.push({label,sha256:p[k]?.sha256});
 if(m)refs.push({label:'Prueba geométrica declarada',sha256:p.geometry_proof_sha256});
 if(refs.some(r=>!validHash(r.sha256))||canon(metrics)!==canon(report.metrics)||canon(refs)!==canon(report.references))throw fail();
}
