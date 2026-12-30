import {finishMutation} from './awaitMutation';
import AgentDossierHandoffDialog from './AgentDossierHandoffDialog';
import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,Chip,Dialog,DialogActions,DialogContent,DialogTitle,FormControlLabel,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {evidenceMetadata,readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {bindNativeDraftDeclaration,NATIVE_KIND,NATIVE_STATUS} from './nativeDraftReceiptBinding';
import {bindLargeSelectedNativeDeclaration,SELECTED_NATIVE_KIND} from './largeSelectedNativeReceiptBinding';
import {bindImportedOrderDeltaReceipt,IMPORTED_DELTA_KIND,IMPORTED_DELTA_STATUS} from './importedOrderReceiptBinding';
import {bindMixedHistoricalReceipt,MIXED_HISTORICAL_KIND,MIXED_HISTORICAL_STATUS,MIXED_HISTORICAL_SCHEMA} from './mixedHistoricalReceiptBinding';
const requiresDestination=kind=>kind===IMPORTED_DELTA_KIND||kind===MIXED_HISTORICAL_KIND;
const isNativeDraftKind=kind=>kind===NATIVE_KIND||kind===SELECTED_NATIVE_KIND||requiresDestination(kind);

const MAX_JSON=8*1024*1024;
const HASH=/^[a-f0-9]{64}$/;
const KINDS=['external_sheet_gate','tabular_closure','mixed_native_closure','release_ledger','ifc_product_delta','ifc_closure_draft','ifc_closure_reverification','internal_review_handoff','office_literal_register','office_literal_reverification','gate_source_reverification','review_archive_replay','document_review_declarations','large_specialty_portable','full_contract_operator',NATIVE_KIND,SELECTED_NATIVE_KIND,IMPORTED_DELTA_KIND,MIXED_HISTORICAL_KIND];
const STATUS_LABELS={
 document_metadata_verified:'El recibo declara coincidencia de metadatos',
 document_metadata_review_required:'Control con pendientes declarados',
 historical_pdf_identity_policy_review_required:'Recibo histórico: repetir control PDF con política estricta',
 verified_declared_tabular_closure:'Cierre tabular declarado en el recibo',
 verified_declared_mixed_closure:'Cierre mixto / atributos DXF declarado en el recibo',
 human_drawing_review_required:'Revisión humana de planos pendiente',
 blocked:'Expediente con bloqueos',
 ifc_product_revision_review_required:'Diferencias IFC requieren revisión',
 ifc_draft_not_approved:'Borrador IFC sin aprobación',
 all_exact_mappings_match:'Correspondencias exactas declaradas en paquete IFC',
 matched_with_unlinked_changes:'Correspondencias declaradas, con cambios sin vínculo IFC',
 mapping_mismatch:'Mapeos IFC cambiados o ausentes en contrato',
 pending_documentary_actions:'Acciones documentales internas pendientes',
 documentary_notes_recorded:'Notas documentales registradas (no aprobación)',
 literal_derivative_not_approved:'Procedencia literal declarada; CSV no adoptado ni aprobado',
 literal_derivative_reverified:'Reproducción de CSV y procedencia declarada en el recibo',
 literal_derivative_reverification_blocked:'Reverificación literal bloqueada en el recibo',
 strict_gate_replay_metadata_match_declared:'Replay de metadatos coincidentes declarado en el recibo',
 strict_gate_replay_with_pending_declared:'Replay de control con pendientes declarados (no conforme)',
 review_archive_reproduced_pending:'Replay de paquete declarado; revisión humana pendiente',
 review_archive_reproduced_blocked:'Replay de paquete declarado; sigue bloqueado',
 received_only_human_declarations:'Declaraciones humanas recibidas; no revisión verificada',
 documentary_draft_review_required:'Borrador de especialidad declarado; revisión humana pendiente',
 documentary_review_required:'Reemisión completa declarada; revisión documental pendiente',
 [NATIVE_STATUS]:'Borrador nativo declarado; revisión documental pendiente',
 [IMPORTED_DELTA_STATUS]:'Delta nativo de orden importada declarado; revisión documental pendiente',
 [MIXED_HISTORICAL_STATUS]:'Revisión histórica/actual declarada; revisión documental pendiente'
};
const NEW_KIND_STATUSES={
 office_literal_register:['literal_derivative_not_approved'],
 office_literal_reverification:['literal_derivative_reverified','literal_derivative_reverification_blocked'],
 gate_source_reverification:['strict_gate_replay_metadata_match_declared','strict_gate_replay_with_pending_declared'],
 review_archive_replay:['review_archive_reproduced_pending','review_archive_reproduced_blocked'],
 document_review_declarations:['received_only_human_declarations'],
 large_specialty_portable:['documentary_draft_review_required'],
 full_contract_operator:['documentary_review_required'],
 [NATIVE_KIND]:[NATIVE_STATUS],
 [SELECTED_NATIVE_KIND]:[NATIVE_STATUS],
 [IMPORTED_DELTA_KIND]:[IMPORTED_DELTA_STATUS],
 [MIXED_HISTORICAL_KIND]:[MIXED_HISTORICAL_STATUS]
};
function validateResponse(r,e){
 if(!r||r.schema!=='dossier-receipt-inspection/v1'||!KINDS.includes(r.kind)||r.receipt_integrity!=='self_digest_and_declared_structure_consistent'||
   r.file_sha256!==e.sha256||r.bytes!==e.bytes||!r.embedded_digest||!HASH.test(r.embedded_digest.sha256)||
   !Object.hasOwn(STATUS_LABELS,r.declared_status)||(NEW_KIND_STATUSES[r.kind]&&!NEW_KIND_STATUSES[r.kind].includes(r.declared_status))||
   (Object.values(NEW_KIND_STATUSES).some(statuses=>statuses.includes(r.declared_status))&&!NEW_KIND_STATUSES[r.kind])||r.source_artifact_bytes_reread!==false||r.current_project_revision_verified!==false||
   r.authorship_authenticated!==false||r.professional_approval!==false||!Array.isArray(r.metrics)||!Array.isArray(r.references))
  throw new Error('La respuesta no coincide con los bytes seleccionados o el alcance de inspección esperado. No se adjuntó.');
}
// This compact receipt declares a previous replay. Bind its displayed
// status/metrics/references to the selected JSON, not only an echoed file SHA.
const archiveSchema='release-review-archive-replay/v1',archiveKind='review_archive_replay';
const archiveScope='El recibo declara reproducción previa del paquete archivado. Aquí sólo se inspeccionó el JSON y su estructura; no se recibió ni reabrió el ZIP, sus miembros ni los originales del control, no se autenticó origen, vigencia, firma o aprobación. Adjuntar conserva únicamente evidencia recibida.';
const canonicalArchive=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonicalArchive).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonicalArchive(x[k])).join(',')+'}';
async function bindArchiveDeclaration(report,raw,parsed){
 if(parsed?.schema!==archiveSchema&&report.kind!==archiveKind)return;
 const fail=()=>new Error('La respuesta no coincide con la constancia exacta de replay seleccionada.');
 const p=parseReleaseJSON(raw,MAX_JSON);
 if(p?.schema!==archiveSchema||report.kind!==archiveKind||report.declared_status!==p.status||report.embedded_digest.field!=='replay_sha256'||
    report.embedded_digest.sha256!==p.replay_sha256||report.label!=='Constancia de replay de paquete archivado'||report.scope!==archiveScope||
    !Array.isArray(p.members)||p.members.length!==7||!p.counts||p.exact_archive_bytes_reproduced!==true||
    ['gate_originals_reread','current_project_revision_verified','authorship_authenticated','professional_approval','submission_performed'].some(k=>p[k]!==false))throw fail();
 const {replay_sha256,...declared}=p;
 if(await sha256Bytes(new TextEncoder().encode(canonicalArchive(declared)))!==replay_sha256)throw fail();
 const metrics=[{label:'Cambios declarados',value:p.counts.changes},{label:'Vínculos declarados',value:p.counts.sheet_links},{label:'Bloqueos declarados',value:p.counts.blockers},{label:'Contenido de planos revisado',value:0}];
 const references=[{label:'ZIP declarado',sha256:p.archive_sha256},{label:'Manifiesto de paquete declarado',sha256:p.package_manifest_sha256},{label:'Expediente declarado',sha256:p.ledger_manifest_sha256},...p.members.map(m=>({label:m.name,sha256:m.sha256}))];
 if(canonicalArchive(report.metrics)!==canonicalArchive(metrics)||canonicalArchive(report.references)!==canonicalArchive(references))throw fail();
}
const humanSchema='document-review-declaration-receipt/v1',humanKind='document_review_declarations';
const humanScope='Sólo se inspeccionó el JSON autocontenido y su estructura. No se recibió ni reprodujo el ZIP, expediente, declaraciones originales o PDF/DXF; no se comprueba que la persona revisó el contenido ni se autentica su identidad, vigencia o aprobación. Adjuntar conserva evidencia recibida, no revisión o presentación.';
async function bindHumanDeclaration(report,raw,parsed){
 if(parsed?.schema!==humanSchema&&report.kind!==humanKind)return;
 const fail=()=>new Error('La respuesta no coincide con las declaraciones humanas exactas del recibo seleccionado.');
 const p=parseReleaseJSON(raw,2*1024*1024);
 if(p?.schema!==humanSchema||report.kind!==humanKind||p.status!=='received_only_human_declarations'||report.declared_status!==p.status||
    report.embedded_digest.field!=='receipt_sha256'||report.embedded_digest.sha256!==p.receipt_sha256||
    report.label!=='Declaraciones humanas por lámina'||report.scope!==humanScope||
    !Array.isArray(p.rows)||!p.rows.length||!p.counts||!p.baseline?.ledger_source_bindings||
    p.ledger_exactly_reproduced!==true||['gate_original_source_bytes_reread','drawing_content_independently_verified','reviewer_identity_authenticated','professional_approval','submission_performed','project_review_status_changed','impact_scope_complete_verified'].some(k=>p[k]!==false))throw fail();
 const {receipt_sha256,...declared}=p;
 if(await sha256Bytes(new TextEncoder().encode(canonicalArchive(declared)))!==receipt_sha256)throw fail();
 const counts={};
 for(const row of p.rows){
  if(!['reviewed_content_declared','correction_required','pending'].includes(row?.decision))throw fail();
  counts[row.decision]=(counts[row.decision]||0)+1;
 }
 if(canonicalArchive(counts)!==canonicalArchive(p.counts))throw fail();
 const metrics=[{label:'Láminas con declaración',value:p.rows.length},{label:'Contenido revisado según declaración',value:counts.reviewed_content_declared||0},
  {label:'Corrección requerida declarada',value:counts.correction_required||0},{label:'Pendientes declarados',value:counts.pending||0}];
 const references=[{label:'Expediente original declarado',sha256:p.baseline.ledger_file_sha256},{label:'Manifiesto de expediente declarado',sha256:p.baseline.ledger_manifest_sha256},
  {label:'Declaraciones originales declaradas',sha256:p.declaration_file_sha256}];
 if(p.baseline.review_archive)references.push({label:'ZIP de revisión declarado',sha256:p.baseline.review_archive.archive_sha256});
 references.push(...Object.entries(p.baseline.ledger_source_bindings).map(([label,sha256])=>({label,sha256})));
 if(canonicalArchive(report.metrics)!==canonicalArchive(metrics)||canonicalArchive(report.references)!==canonicalArchive(references))throw fail();
}
const specialtySchema='large-specialty-portable-receipt/v1',specialtyKind='large_specialty_portable';
async function bindSpecialtyDeclaration(report,raw,parsed){
 if(parsed?.schema!==specialtySchema&&report.kind!==specialtyKind)return;
 const fail=()=>new Error('La respuesta no coincide con el recibo exacto de especialidad seleccionado.');
 const p=parseReleaseJSON(raw,16*1024),c=p?.counts,b=p?.boundaries,cfg=p?.declared_config,a=p?.archive;
 if(p?.schema!==specialtySchema||report.kind!==specialtyKind||p.status!=='documentary_draft_review_required'||report.declared_status!==p.status||
    report.embedded_digest.field!=='receipt_sha256'||report.embedded_digest.sha256!==p.receipt_sha256||report.label!=='Borrador de especialidad IFC declarado'||!c||!b||!cfg||!a?.members||!p.source_reference)throw fail();
 const trueFields=['zip_member_bytes_hash_checked','declared_manifest_consistency_checked','dxf_line_identity_segments_and_nominal_viewport_reread','pdf_member_hash_and_header_checked'];
 const falseFields=['pdf_vectors_reread','original_ifc_bytes_reread','source_geometry_verified','current_project_revision_verified','authorship_authenticated','professional_approval','whole_level_coverage_verified','design_inferred'];
 if(Object.keys(b).length!==12||trueFields.some(k=>b[k]!==true)||falseFields.some(k=>b[k]!==false))throw fail();
 const countFields=['selected_elements','included_elements','selected_omitted','unselected_elements','excluded_opening_elements','model_ifc_elements_total','direct_selected','direct_included','direct_omitted','space_descendant_selected','space_descendant_included','space_descendant_omitted','declared_mesh_triangles','projected_dxf_segments'];
 const expanded=p.draft_schema==='large-specialty-space-documentary-draft/v1';
 const paper={A3:[420,297],A2:[594,420],A1:[841,594]}[cfg.paper],extent=p.nominal_extent_m;
 if(!/^[A-Za-z0-9 _.-]{1,40}$/.test(p.displayed_ifc_level)||typeof p.displayed_ifc_level!=='string'||!Number.isSafeInteger(cfg.storey_step_id)||cfg.storey_step_id<1||cfg.storey_step_id>2147483647||
    !['estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'].includes(cfg.discipline)||!['section','projection'].includes(cfg.mode)||!Array.isArray(paper)||![20,25,50,75,100,150,200,250,500].includes(cfg.scale)||
    !Array.isArray(extent)||extent.length!==4||extent.some(v=>!Number.isFinite(v)||Math.abs(v)>1e7)||extent[0]>extent[2]||extent[1]>extent[3]||(extent[0]===extent[2]&&extent[1]===extent[3])||
    (extent[2]-extent[0])*1000/cfg.scale>paper[0]-30||(extent[3]-extent[1])*1000/cfg.scale>paper[1]-72)throw fail();
 if(p.draft_schema!==(expanded?'large-specialty-space-documentary-draft/v1':'large-specialty-documentary-draft/v1')||cfg.schema!==(expanded?'large-specialty-storey-spaces-draft/v1':'large-specialty-draft/v1')||
    Object.keys(c).length!==countFields.length||countFields.some(k=>!Number.isSafeInteger(c[k])||c[k]<0)||c.included_elements<1||c.selected_elements>3500||countFields.slice(0,12).some(k=>c[k]>10000)||c.declared_mesh_triangles>500000||c.projected_dxf_segments>50000||c.declared_mesh_triangles<c.included_elements||c.projected_dxf_segments<c.included_elements||c.included_elements+c.selected_omitted!==c.selected_elements||c.selected_elements+c.unselected_elements+c.excluded_opening_elements!==c.model_ifc_elements_total||
    c.direct_included+c.direct_omitted!==c.direct_selected||c.space_descendant_included+c.space_descendant_omitted!==c.space_descendant_selected||c.direct_selected+c.space_descendant_selected!==c.selected_elements||c.direct_included+c.space_descendant_included!==c.included_elements||c.direct_omitted+c.space_descendant_omitted!==c.selected_omitted||(!expanded&&c.space_descendant_selected!==0))throw fail();
 const names=['manifest.json','specialty.dxf','specialty.pdf'];
 const maxPackage=48*1024*1024,minZip=22+names.reduce((n,name)=>n+76+2*name.length+1,0);
 if(!Number.isSafeInteger(a.bytes)||a.bytes<minZip||a.bytes>maxPackage||Object.keys(a.members).length!==3||names.some(n=>!a.members[n]||!HASH.test(a.members[n].sha256)||!Number.isSafeInteger(a.members[n].bytes)||a.members[n].bytes<1||a.members[n].bytes>maxPackage)||
    a.members['specialty.pdf'].bytes<5||names.reduce((n,name)=>n+a.members[name].bytes,0)>maxPackage||
    !HASH.test(p.source_reference.sha256)||!HASH.test(a.sha256)||!HASH.test(p.manifest_sha256)||!HASH.test(p.segment_content_sha256))throw fail();
 // Already bound to exact raw file SHA by validateResponse; don't stringify
 // IEEE754 numeric coordinates to recompute Python's float-preserving digest.
 // The server checked the selected receipt's canonical digest. Compare all
 // displayed counts/references/scope with the exact parsed selected bytes.
 const metrics=[['Elementos seleccionados declarados','selected_elements'],['Incluidos declarados','included_elements'],['Omitidos seleccionados declarados','selected_omitted'],['No seleccionados declarados','unselected_elements'],['Aberturas excluidas declaradas','excluded_opening_elements'],['Incluidos directos declarados','direct_included'],['Incluidos de espacios declarados','space_descendant_included'],['Segmentos DXF declarados','projected_dxf_segments']].map(([label,k])=>({label,value:c[k]}));
 const references=[{label:'IFC original declarado',sha256:p.source_reference.sha256},{label:'ZIP declarado',sha256:a.sha256},{label:'Manifiesto canónico declarado',sha256:p.manifest_sha256},{label:'Contenido de segmentos declarado',sha256:p.segment_content_sha256},...names.map(n=>({label:n,sha256:a.members[n].sha256}))];
 const scope=`Alcance declarado: ${expanded?'nivel directo + espacios explícitos':'nivel directo'}; nivel IFC ${p.displayed_ifc_level} (STEP ${cfg.storey_step_id}), ${cfg.discipline}, ${cfg.mode}, papel ${cfg.paper} escala 1:${cfg.scale}. Banda y extensión declaradas en metros, sin verificar unidad de fuente. Sólo se inspeccionó el JSON: no se recibió ni reabrió ZIP, manifiesto, IFC, DXF o PDF. El recibo declara comprobaciones locales previas, no autentica fuente, vigencia, geometría, cobertura total, diseño o aprobación. Adjuntar conserva evidencia recibida.`;
 if(canonicalArchive(report.metrics)!==canonicalArchive(metrics)||canonicalArchive(report.references)!==canonicalArchive(references)||report.scope!==scope)throw fail();
}
const fullContractSchema='documentary-contract-operator-receipt/v1',fullContractKind='full_contract_operator';
async function bindFullContractDeclaration(report,raw,parsed){
 if(parsed?.schema!==fullContractSchema&&report.kind!==fullContractKind)return;
 const fail=()=>new Error('La respuesta no coincide con el recibo exacto de reemisión completa seleccionado.');
 const p=parseReleaseJSON(raw,128*1024),c=p?.counts,i=p?.inputs;
 if(p?.schema!==fullContractSchema||report.kind!==fullContractKind||p.status!=='documentary_review_required'||report.declared_status!==p.status||report.label!=='Recibo de reemisión completa documental'||report.embedded_digest.field!=='receipt_sha256'||report.embedded_digest.sha256!==p.receipt_sha256||!c||!i||!p.operator_plan_file||!p.full_archive||!Array.isArray(p.explicit_retirement)||
    ['full_archive_bytes_reproduced','active_origin_artifacts_replayed','prior_delta_member_bytes_compared'].some(k=>p[k]!==true)||['professional_approval','authorship_authenticated','current_project_revision_verified','submission_performed','design_inferred','previous_archive_mutation_performed'].some(k=>p[k]!==false))throw fail();
 // All numeric fields in this receipt are integers. JSON.parse erases
 // 1.0/e0 and -0; reject such raw numeric lexemes before JS digesting.
 for(let j=0;j<raw.length;j++){
  if(raw[j]==='"'){for(j++;j<raw.length;j++){if(raw[j]==='\\'){j++;continue;}if(raw[j]==='"')break;}continue;}
  if(/[0-9-]/.test(raw[j])){const from=j;while(j+1<raw.length&&/[0-9eE+.-]/.test(raw[j+1]))j++;if(!/^(0|[1-9][0-9]*)$/.test(raw.slice(from,j+1)))throw fail();}
 }
 const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
 const fields=['schema','status','operator_plan_file','operator_confirmation_sha256','inputs','full_archive','manifest_sha256','core_confirmation_sha256','baseline_revision','current_revision','current_contract_sha256','counts','explicit_retirement','full_archive_bytes_reproduced','active_origin_artifacts_replayed','prior_delta_member_bytes_compared','professional_approval','authorship_authenticated','current_project_revision_verified','submission_performed','design_inferred','previous_archive_mutation_performed','limitations','receipt_sha256'];
 const limitations=['Exact bytes reproduced from supplied local archives and declared standalone contracts; a self-digest is not a signature or authenticated history.','Active origin compiler replay and prior/delta byte comparison are bounded documentary checks, not physical design, general CAD/PDF visual equivalence or professional approval.','Keep exact inputs, plan and output separately; attach as received evidence only.'];
 const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$(?![\s\S])/.test(v);
 const revision=v=>typeof v==='string'&&/^[A-Za-z0-9_.-]{1,48}$(?![\s\S])/.test(v)&&v!=='.'&&v!=='..';
 const level=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,48}$(?![\s\S])/.test(v);
 const discipline=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'];
 const M=1024*1024,identity=(x,cap,min=1)=>exact(x,['bytes','sha256'])&&Number.isSafeInteger(x.bytes)&&x.bytes>=min&&x.bytes<=cap&&hash(x.sha256);
 if(!exact(p,fields)||canonicalArchive(p.limitations)!==canonicalArchive(limitations)||!['operator_confirmation_sha256','manifest_sha256','core_confirmation_sha256','current_contract_sha256','receipt_sha256'].every(k=>hash(p[k]))||
    !revision(p.baseline_revision)||!revision(p.current_revision)||p.baseline_revision===p.current_revision||
    !exact(i,['previous_zip','current_contract_raw','delta_zip','retirement_declaration_raw'])||!identity(i.previous_zip,48*M,23)||!identity(i.delta_zip,48*M,23)||!identity(i.current_contract_raw,2*M)||!(i.retirement_declaration_raw===null||identity(i.retirement_declaration_raw,32*1024))||!identity(p.operator_plan_file,256*1024)||!identity(p.full_archive,48*M,23)||
    new Set([i.previous_zip.sha256,i.delta_zip.sha256,p.full_archive.sha256]).size!==3)throw fail();
 const {receipt_sha256,...declared}=p;if(await sha256Bytes(new TextEncoder().encode(canonicalArchive(declared)))!==receipt_sha256)throw fail();
 const countFields=['active_sheets','prior_sheets_preserved','delta_sheets_included','active_origin_contracts','retired_sheets'];
 if(!exact(c,countFields)||countFields.some(k=>!Number.isSafeInteger(c[k])||c[k]<0||c[k]>72)||c.active_sheets<1||c.prior_sheets_preserved+c.delta_sheets_included!==c.active_sheets||c.prior_sheets_preserved+c.retired_sheets>72||c.active_origin_contracts<Number(c.prior_sheets_preserved>0)+Number(c.delta_sheets_included>0)||c.active_origin_contracts>Math.min(8,c.active_sheets,c.prior_sheets_preserved+Number(c.delta_sheets_included>0))||p.explicit_retirement.length!==c.retired_sheets||p.explicit_retirement.some(k=>!Array.isArray(k)||k.length!==2||!level(k[0])||!discipline.includes(k[1]))||new Set(p.explicit_retirement.map(canonicalArchive)).size!==c.retired_sheets||(c.retired_sheets>0&&!i.retirement_declaration_raw))throw fail();
 const levels=new Set(p.explicit_retirement.map(k=>k[0]));if(levels.size>8||new Set([...levels].map(x=>x.toLowerCase())).size!==levels.size)throw fail();
 const sorted=p.explicit_retirement.slice().sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:a[1]<b[1]?-1:a[1]>b[1]?1:0);
 const zipMin=(sheets,metadata)=>22+sheets*['planos/a/otra.dxf','planos/a/otra.pdf'].reduce((n,k)=>n+77+2*k.length,0)+metadata.reduce((n,k)=>n+77+2*k.length,0);
 if(canonicalArchive(sorted)!==canonicalArchive(p.explicit_retirement)||
   p.full_archive.bytes<zipMin(c.active_sheets,['design-contract.json','baseline-contract.json','contract-reissue-manifest.json','contract-reissue-review.json',...Array(c.active_origin_contracts).fill('origins/'+'a'.repeat(64)+'.json')])||
   i.previous_zip.bytes<zipMin(Math.max(1,c.prior_sheets_preserved+c.retired_sheets),['design-contract.json','review.json'])||
   i.delta_zip.bytes<zipMin(c.delta_sheets_included,['revision-review.json','current-contract.json'])||
   i.retirement_declaration_raw!==null&&i.retirement_declaration_raw.bytes<new TextEncoder().encode(canonicalArchive(p.explicit_retirement)).length||
   i.current_contract_raw.bytes<new TextEncoder().encode(canonicalArchive({schema:'draft-contract/v1',revision:p.current_revision})).length||
   p.operator_plan_file.bytes<new TextEncoder().encode(canonicalArchive({schema:'documentary-contract-operator-plan/v1',status:p.status,inputs:i,operator_confirmation_sha256:p.operator_confirmation_sha256})).length)throw fail();
 const metrics=[['Láminas activas declaradas','active_sheets'],['Láminas previas conservadas declaradas','prior_sheets_preserved'],['Láminas delta incluidas declaradas','delta_sheets_included'],['Orígenes activos declarados','active_origin_contracts'],['Retiros explícitos declarados','retired_sheets']].map(([label,k])=>({label,value:c[k]}));
 const references=[{label:'ZIP anterior declarado',sha256:i.previous_zip?.sha256},{label:'Contrato actual crudo declarado',sha256:i.current_contract_raw?.sha256},{label:'ZIP delta declarado',sha256:i.delta_zip?.sha256}];
 if(i.retirement_declaration_raw!==null)references.push({label:'Declaración de retiros cruda',sha256:i.retirement_declaration_raw?.sha256});
 references.push({label:'Plan de operador declarado',sha256:p.operator_plan_file.sha256},{label:'Confirmación de operador declarada',sha256:p.operator_confirmation_sha256},{label:'ZIP completo declarado',sha256:p.full_archive.sha256},{label:'Manifiesto declarado',sha256:p.manifest_sha256},{label:'Confirmación del núcleo declarada',sha256:p.core_confirmation_sha256},{label:'Contrato actual canónico declarado',sha256:p.current_contract_sha256});
 const scope=`Reemisión documental declarada ${p.baseline_revision} → ${p.current_revision}. Retiros explícitos declarados: ${p.explicit_retirement.length?p.explicit_retirement.map(([l,d])=>l+' / '+d).join(', '):'ninguno'}. Sólo se inspeccionó el JSON y su estructura. No se recibió ni reprodujo el ZIP completo, anterior, delta, contratos o plan de operador. Las comprobaciones de bytes y orígenes son declaraciones previas, no verificación de autoría, vigencia, fidelidad visual, diseño o aprobación. Adjuntar conserva evidencia recibida.`;
 if(references.some(r=>!HASH.test(r.sha256))||canonicalArchive(report.metrics)!==canonicalArchive(metrics)||canonicalArchive(report.references)!==canonicalArchive(references)||report.scope!==scope)throw fail();
}
async function bindSelectedDeclaration(report,selected){
 const raw=await readFile(selected,true);let parsed;
 try{parsed=JSON.parse(raw);}catch{}
 await bindArchiveDeclaration(report,raw,parsed);
 await bindHumanDeclaration(report,raw,parsed);
 await bindSpecialtyDeclaration(report,raw,parsed);
 await bindFullContractDeclaration(report,raw,parsed);
 bindNativeDraftDeclaration(report,raw,parsed);
 await bindLargeSelectedNativeDeclaration(report,raw,parsed);
 if(parsed?.schema==='imported-draft-order-delta-receipt/v1'||parsed?.schema===MIXED_HISTORICAL_SCHEMA||requiresDestination(report.kind)){
  const bytes=await readFile(selected);if(bytes.byteLength!==report.bytes||await sha256Bytes(bytes)!==report.file_sha256)throw new Error('La respuesta no coincide con el recibo exacto seleccionado.');
  const exactRaw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);await bindImportedOrderDeltaReceipt(report,exactRaw,parsed);await bindMixedHistoricalReceipt(report,exactRaw,parsed);
 }
}
const STALE_REQUIREMENT="El expediente o el requisito cambió. Cierra esta inspección y vuelve a abrirla desde el requisito actual. No se adjuntó el recibo anterior.";
export default function ReceiptAttachmentDialog({item,project=null,onClose,onAttach,onNativeReceived,sessionReceipt=null,projectScopeCurrent=()=>true,projectReadOnly=false,projectScopeReadOnly=projectReadOnly}){
 const [agentMode,setAgentMode]=useState(false);
 const [file,setFile]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[verified,setVerified]=useState(null);
 const [source,setSource]=useState(null),[attaching,setAttaching]=useState(false),[attachedOriginal,setAttachedOriginal]=useState(null);
 const [destinationAcknowledgement,setDestinationAcknowledgement]=useState(null),acknowledgementRef=useRef(null);
 const nonempty=v=>typeof v==='string'&&v.trim().length>0;
 const destinationReady=nonempty(project?.id)&&nonempty(project?.createdAt)&&nonempty(project?.name)&&nonempty(item.id)&&nonempty(item.title)&&nonempty(item.revision);
 const destinationKey=destinationReady?JSON.stringify([project.id,project.createdAt,project.name,project.code||'',project.template,item.id,item.title,item.revision,item.description,item.role,item.discipline,item.phase,item.owner,item.applicability,item.required]):null;
 const destinationRef=useRef(destinationKey);destinationRef.current=destinationKey;
 function clearDestinationAcknowledgement(){acknowledgementRef.current=null;setDestinationAcknowledgement(null);}
 function destinationMatches(chosen,ack=acknowledgementRef.current){return !requiresDestination(chosen?.report.kind)||!!ack&&!!destinationRef.current&&ack.key===destinationRef.current&&chosen.scope.destination===destinationRef.current&&ack.version===chosen.version&&ack.sha256===chosen.meta.sha256;}

 const epoch=useRef(0),controller=useRef(null),mounted=useRef(true),selectedScope=useRef(null),activeAttach=useRef(null);
 const liveScope=useRef(null);
 liveScope.current={id:item.id,revision:item.revision,current:projectScopeCurrent,readOnly:projectReadOnly,scopeReadOnly:projectScopeReadOnly};
 const scopeStale=!projectScopeCurrent();
 useEffect(()=>{
  if(scopeStale||projectScopeReadOnly||projectReadOnly&&!activeAttach.current)clearDestinationAcknowledgement();
 },[projectReadOnly,projectScopeReadOnly,scopeStale]);
 useEffect(()=>{clearDestinationAcknowledgement();},[destinationKey]);
 function sameScope(expected,forAttachment=false,ownCommit=false){
  const current=liveScope.current;
  return !!expected&&mounted.current&&current.id===expected.id&&current.revision===expected.revision&&current.current()&&(!forAttachment||(!current.scopeReadOnly&&(ownCommit||!current.readOnly)));
 }
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;controller.current?.abort();};},[]);
 useEffect(()=>{
  if(!attaching&&!attachedOriginal&&(scopeStale||file&&selectedScope.current&&!sameScope(selectedScope.current))){
   epoch.current++;controller.current?.abort();clearDestinationAcknowledgement();selectedScope.current=null;setFile(null);setSource(null);setVerified(null);setBusy(false);setError(STALE_REQUIREMENT);
  }else if(source&&!source.isCurrent()&&!attaching){
   epoch.current++;controller.current?.abort();clearDestinationAcknowledgement();setFile(null);setSource(null);setVerified(null);setBusy(false);setError('La sesión, proyecto o requisito cambió. Vuelve a seleccionar el recibo.');
  }
  if(attachedOriginal&&!attachedOriginal.scopeCurrent())setAttachedOriginal(null);
 },[sessionReceipt,source,attachedOriginal,attaching,file,item.id,item.revision,projectScopeCurrent,scopeStale]);
 function choose(f,candidate=null){
  if(!liveScope.current.current()){setError(STALE_REQUIREMENT);return;}
  epoch.current++;controller.current?.abort();clearDestinationAcknowledgement();selectedScope.current=f?{id:item.id,revision:item.revision,destination:destinationKey}:null;setFile(f);setSource(candidate);setVerified(null);setError('');setBusy(false);
 }
 function close(){if(attaching)return;epoch.current++;controller.current?.abort();clearDestinationAcknowledgement();setVerified(null);setFile(null);setSource(null);setAttachedOriginal(null);onClose();}
 async function run(selected=file,candidate=source){
  const version=++epoch.current;
  clearDestinationAcknowledgement();
  if(!selected)return;
  const scope=selectedScope.current;
  if(!sameScope(scope)){setError(STALE_REQUIREMENT);setVerified(null);return;}
  if(candidate&&!candidate.isCurrent()){setError('La sesión, proyecto o requisito cambió.');setVerified(null);return;}
  setBusy(true);setError('');setVerified(null);
  const abort=new AbortController();controller.current=abort;
  try{
   if(selected.size>MAX_JSON)throw new Error('El recibo JSON supera 8 MB.');
   const metaPromise=evidenceMetadata(selected,item.revision);
   const form=new FormData();form.append('file',selected);
   const [meta,response]=await Promise.all([metaPromise,fetch('/api/v1/receipt-inspect/inspect',{method:'POST',body:form,signal:abort.signal})]);
   const body=await response.json();
   if(!mounted.current||version!==epoch.current)return;
   if(!response.ok)throw new Error(typeof body.detail==='string'?body.detail:'No se pudo inspeccionar el recibo.');
   validateResponse(body,meta);
   await bindSelectedDeclaration(body,selected);
   if(!mounted.current||version!==epoch.current)return;
   if(!sameScope(scope)||meta.revision!==scope.revision||requiresDestination(body.kind)&&scope.destination!==destinationRef.current)throw new Error(STALE_REQUIREMENT);
   if(candidate&&(!candidate.isCurrent()||meta.sha256!==candidate.sha256||body.kind!=='release_ledger'||
     body.embedded_digest.sha256!==candidate.manifestSha256||body.declared_status!==candidate.declaredStatus))
    throw new Error('El expediente de esta sesión cambió o su recibo no coincide. No se adjuntó.');
   setVerified({report:body,meta,version,source:candidate,scope});
  }catch(e){if(mounted.current&&version===epoch.current&&e.name!=='AbortError')setError(e.message);}
  finally{if(mounted.current&&version===epoch.current)setBusy(false);}
 }
 function inspectSession(){
  if(!sessionReceipt?.isCurrent()){setError('El expediente de la sesión ya no está disponible.');return;}
  choose(sessionReceipt.file,sessionReceipt);run(sessionReceipt.file,sessionReceipt);
 }
 function attach(){
  if(!verified||verified.version!==epoch.current||attaching||activeAttach.current)return;
  const chosen=verified;
  // A newly initiated mutation requires the fully writable UI. Only this
  // exact in-flight attachment may tolerate the workspace's own busy flag;
  // hard scope loss, stale epoch/destination/source and storage CAS still block.
  if(!sameScope(chosen.scope,true)||!destinationMatches(chosen)){setVerified(null);setError(STALE_REQUIREMENT);return;}
  activeAttach.current=chosen;
  const guard=()=>activeAttach.current===chosen&&chosen.version===epoch.current&&sameScope(chosen.scope,true,true)&&destinationMatches(chosen);
  return finishMutation(()=>{
   if(!guard()||chosen.source&&!chosen.source.isCurrent())throw new Error('La sesión, proyecto o requisito cambió. No se adjuntó.');
   return isNativeDraftKind(chosen.report.kind)?onAttach(chosen.meta,chosen.source,guard):onAttach(chosen.meta,chosen.source);
  },()=>{
   activeAttach.current=null;
   if(!mounted.current)return;
   if(chosen.source){
    setAttachedOriginal({file:chosen.source.file,sha256:chosen.meta.sha256,scopeCurrent:chosen.source.scopeCurrent});
    setVerified(null);setFile(null);setSource(null);setError('');
   }else{
    if(isNativeDraftKind(chosen.report.kind))onNativeReceived?.(chosen.meta,chosen.report.kind);
    close();
   }
  },e=>{activeAttach.current=null;if(mounted.current){clearDestinationAcknowledgement();setError(e.message);setVerified(null);}},pending=>{if(mounted.current)setAttaching(pending);});
 }
 function downloadOriginal(){
  if(!attachedOriginal?.scopeCurrent())return;
  const u=URL.createObjectURL(attachedOriginal.file),a=document.createElement('a');a.href=u;a.download=attachedOriginal.file.name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }
 const r=verified?.report;
 const acknowledgementCurrent=!!verified&&verified.version===epoch.current&&destinationMatches(verified,destinationAcknowledgement);
 function acknowledgeDestination(checked){
  clearDestinationAcknowledgement();
  if(!checked||!verified||!requiresDestination(r?.kind)||!destinationKey||verified.scope.destination!==destinationKey||verified.version!==epoch.current||!sameScope(verified.scope,true)||attaching)return;
  const ack={key:destinationKey,version:verified.version,sha256:verified.meta.sha256};acknowledgementRef.current=ack;setDestinationAcknowledgement(ack);
 }

 if(agentMode)return <AgentDossierHandoffDialog item={item} onClose={close} onBack={()=>setAgentMode(false)} onAttach={(meta,guard)=>onAttach(meta,null,guard)} scopeCurrent={projectScopeCurrent} projectReadOnly={projectReadOnly}/>;
 return <Dialog open onClose={attaching?undefined:close} fullWidth maxWidth="sm">
  <DialogTitle>Inspeccionar y adjuntar recibo</DialogTitle>
  <DialogContent><Stack spacing={1.5} sx={{pt:1}}>
   {project&&<Typography variant="body2" sx={{overflowWrap:'anywhere'}}>Destino elegido: {project.name}{project.code?' · '+project.code:''}</Typography>}
   <Typography fontWeight={700} sx={{overflowWrap:'anywhere'}}>{item.title} · REV {item.revision}</Typography>
   <Alert severity="info">Selecciona el JSON exportado de Control PDF/DXF, cierre tabular o mixto DXF, Expediente exacto, comparación/borrador/reverificación IFC, recibo de borrador nativo IFC, delta de orden importada o revisión histórica/actual, procedencia/reverificación de CSV literal, replay de control original o paquete archivado, o revisión documental interna. Si viene en un ZIP, descomprime y elige el recibo JSON. También puedes usar Adjuntar evidencia para cualquier otro archivo.</Alert>
   <Typography variant="body2" color="text.secondary">Este paso envía sólo el recibo JSON al motor de inspección aislado (máx. 8 MB); lo compara con el SHA-256 calculado en tu navegador. No se reabren archivos originales ni se autentica una firma o aprobación.</Typography>
   {sessionReceipt&&!attachedOriginal&&<Alert severity="info">Expediente exacto de la sesión de este proyecto: {sessionReceipt.file.name} · SHA-256 {sessionReceipt.sha256}. Elige inspeccionarlo para este requisito; no se adjunta automáticamente.<Button disabled={scopeStale||busy||attaching||!sessionReceipt.isCurrent()} onClick={inspectSession}>Inspeccionar expediente de esta sesión</Button></Alert>}
   {!attachedOriginal&&<Button variant="outlined" disabled={attaching||scopeStale} onClick={()=>{choose(null);setAgentMode(true);}}>Verificar paquete del agente (ZIP + recibo)</Button>}
   {!attachedOriginal&&<><Button component="label" variant="outlined" disabled={attaching||scopeStale}>Seleccionar recibo JSON<input hidden disabled={attaching||scopeStale} type="file" accept=".json,application/json" aria-label="Recibo JSON para inspección" onChange={e=>choose(e.target.files[0]||null)}/></Button>
   {file&&<Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{file.name} · {file.size.toLocaleString()} bytes</Typography>}
   <Button variant="contained" disabled={scopeStale||!file||busy||attaching} onClick={()=>run()}>Inspeccionar JSON</Button></>}
   {attachedOriginal&&<Alert severity="success">Recibo adjuntado como recibido. SHA-256 {attachedOriginal.sha256}. No se registró revisión ni aprobación. {item.applicability==='conditional'&&!item.applicabilityDecision?'La aplicabilidad sigue pendiente: al cerrar, usa «Decidir aplicabilidad» en este requisito. ':''}Conserva el original antes de cerrar la sesión; el proyecto sólo guarda sus metadatos.<Button onClick={downloadOriginal} disabled={!attachedOriginal.scopeCurrent()}>Descargar original exacto (opcional)</Button></Alert>}
   {busy&&<LinearProgress aria-label="Inspeccionando recibo"/>}{error&&<Alert severity="error">{error}</Alert>}
   {r&&<Paper variant="outlined" sx={{p:1.5}}><Stack spacing={1.2}>
    <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap><Typography variant="subtitle1" fontWeight={700}>{r.label}</Typography><Chip size="small" color="info" label="Hash y estructura coherentes"/></Stack>
    <Alert severity="warning">{STATUS_LABELS[r.declared_status]} · no autenticado, no aprobado</Alert>
    <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',sm:'minmax(0,1fr) minmax(0,1fr)'},gap:1}}>
     {r.metrics.map((m,i)=><Box key={i} sx={{p:1,bgcolor:'#f0f5fa',borderRadius:1}}><Typography variant="h6" fontWeight={700}>{m.value}</Typography><Typography variant="caption">{m.label}</Typography></Box>)}
    </Box>
    <Typography variant="body2">{r.scope}</Typography>
    {r.kind===IMPORTED_DELTA_KIND?<Alert severity="warning">Comprueba que el delta corresponde al proyecto, requisito y revisión elegidos. El recibo no contiene una revisión del proyecto ni verifica esa relación o los bytes de láminas previas. Conserva junto al recibo exacto el ZIP delta, el contrato base, la orden JSON y la vista previa exactos. Adjuntar sólo registra evidencia recibida.</Alert>:r.kind===MIXED_HISTORICAL_KIND?<Alert severity="warning">Paquete seleccionado de revisión histórica/actual, no emisión completa. Conserva el recibo y ZIP de revisión exactos junto a ambos originales, ZIP nativos, recibos de origen, comparación y plan. Los miembros HISTORICAL no equivalen a bytes actuales. No se verifica su correspondencia con el proyecto o revisión elegidos.</Alert>:isNativeDraftKind(r.kind)&&<Alert severity="warning">Comprueba que el borrador corresponde al proyecto, requisito y revisión indicados arriba. Este recibo no verifica esa relación ni relee el ZIP de borradores. Consérvalo junto con el ZIP, el plan y los originales exactos.</Alert>}
    {requiresDestination(r.kind)&&<Paper variant="outlined" sx={{p:1.25}}><Stack spacing={.75}>
     <Typography fontWeight={700} variant="body2">Declaración explícita del destino</Typography>
     {destinationReady?<Typography variant="body2" sx={{overflowWrap:'anywhere'}}>Proyecto: {project.name}{project.code?' · '+project.code:''} · Requisito: {item.title} · Revisión elegida: {item.revision}</Typography>:<Alert severity="warning">Selecciona un proyecto identificado, requisito y revisión esperada explícita antes de adjuntar.</Alert>}
     <Typography variant="caption">El recibo no contiene una relación verificada con este proyecto o revisión. Confirma tú que corresponde a este destino después de contrastar los archivos exactos; sólo es tu declaración, no una verificación ni aprobación.</Typography>
     <FormControlLabel control={<Checkbox checked={acknowledgementCurrent} disabled={!destinationReady||busy||attaching||!sameScope(verified?.scope,true)||verified?.scope.destination!==destinationKey} onChange={e=>acknowledgeDestination(e.target.checked)}/>} label="Declaro que este recibo corresponde al proyecto, requisito y revisión elegidos"/>
    </Stack></Paper>}
    {r.kind===SELECTED_NATIVE_KIND&&<Alert severity="warning">Alcance parcial de ocurrencias seleccionadas: no equivale a planta, sistema ni especialidad completa. Antes de revisar, contrasta selección, omisiones y prueba geométrica con el IFC exacto y el encargo; este recibo no contiene esos conteos.</Alert>}
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 del archivo seleccionado: {r.file_sha256}</Typography>
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Hash interno del recibo ({r.embedded_digest.field}): {r.embedded_digest.sha256}</Typography>
    {r.references.map((x,i)=><Typography key={i} variant="caption" sx={{overflowWrap:'anywhere'}}>{x.label}: {x.sha256}</Typography>)}
    <Alert severity="warning">Adjuntar registra evidencia recibida de esta revisión, no revisada ni presentada. El resultado de inspección es temporal; el dossier conserva sólo nombre, revisión, tamaño y SHA-256 del archivo (guarda el recibo original).</Alert>
   </Stack></Paper>}
  </Stack></DialogContent>
  <DialogActions><Button disabled={attaching} onClick={close}>{attachedOriginal?'Cerrar':'Cancelar'}</Button>{!attachedOriginal&&<Button variant="contained" disabled={!verified||busy||attaching||!sameScope(verified?.scope,true)||!acknowledgementCurrent||!!(verified?.source&&!verified.source.isCurrent())} onClick={attach}>Adjuntar como recibido</Button>}</DialogActions>
 </Dialog>;
}
