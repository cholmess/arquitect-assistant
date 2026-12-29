import {finishMutation} from './awaitMutation';
import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Chip,Dialog,DialogActions,DialogContent,DialogTitle,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {evidenceMetadata,readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';

const MAX_JSON=8*1024*1024;
const HASH=/^[a-f0-9]{64}$/;
const KINDS=['external_sheet_gate','tabular_closure','mixed_native_closure','release_ledger','ifc_product_delta','ifc_closure_draft','ifc_closure_reverification','internal_review_handoff','office_literal_register','office_literal_reverification','gate_source_reverification','review_archive_replay','document_review_declarations'];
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
 received_only_human_declarations:'Declaraciones humanas recibidas; no revisión verificada'
};
const NEW_KIND_STATUSES={
 office_literal_register:['literal_derivative_not_approved'],
 office_literal_reverification:['literal_derivative_reverified','literal_derivative_reverification_blocked'],
 gate_source_reverification:['strict_gate_replay_metadata_match_declared','strict_gate_replay_with_pending_declared'],
 review_archive_replay:['review_archive_reproduced_pending','review_archive_reproduced_blocked'],
 document_review_declarations:['received_only_human_declarations']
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
async function bindSelectedDeclaration(report,selected){
 const raw=await readFile(selected,true);let parsed;
 try{parsed=JSON.parse(raw);}catch{}
 await bindArchiveDeclaration(report,raw,parsed);
 await bindHumanDeclaration(report,raw,parsed);
}
export default function ReceiptAttachmentDialog({item,onClose,onAttach,sessionReceipt=null}){
 const [file,setFile]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[verified,setVerified]=useState(null);
 const [source,setSource]=useState(null),[attaching,setAttaching]=useState(false),[attachedOriginal,setAttachedOriginal]=useState(null);
 const epoch=useRef(0),controller=useRef(null),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;controller.current?.abort();};},[]);
 useEffect(()=>{
  if(source&&!source.isCurrent()&&!attaching){
   epoch.current++;controller.current?.abort();setFile(null);setSource(null);setVerified(null);setBusy(false);setError('La sesión, proyecto o requisito cambió. Vuelve a seleccionar el recibo.');
  }
  if(attachedOriginal&&!attachedOriginal.scopeCurrent())setAttachedOriginal(null);
 },[sessionReceipt,source,attachedOriginal,attaching]);
 function choose(f,candidate=null){
  epoch.current++;controller.current?.abort();setFile(f);setSource(candidate);setVerified(null);setError('');setBusy(false);
 }
 function close(){if(attaching)return;epoch.current++;controller.current?.abort();setVerified(null);setFile(null);setSource(null);setAttachedOriginal(null);onClose();}
 async function run(selected=file,candidate=source){
  const version=++epoch.current;
  if(!selected)return;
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
   if(candidate&&(!candidate.isCurrent()||meta.sha256!==candidate.sha256||body.kind!=='release_ledger'||
     body.embedded_digest.sha256!==candidate.manifestSha256||body.declared_status!==candidate.declaredStatus))
    throw new Error('El expediente de esta sesión cambió o su recibo no coincide. No se adjuntó.');
   setVerified({report:body,meta,version,source:candidate});
  }catch(e){if(mounted.current&&version===epoch.current&&e.name!=='AbortError')setError(e.message);}
  finally{if(mounted.current&&version===epoch.current)setBusy(false);}
 }
 function inspectSession(){
  if(!sessionReceipt?.isCurrent()){setError('El expediente de la sesión ya no está disponible.');return;}
  choose(sessionReceipt.file,sessionReceipt);run(sessionReceipt.file,sessionReceipt);
 }
 function attach(){
  if(!verified||verified.version!==epoch.current||attaching)return;
  const chosen=verified;
  return finishMutation(()=>{
   if(chosen.source&&!chosen.source.isCurrent())throw new Error('La sesión, proyecto o requisito cambió. No se adjuntó.');
   return onAttach(chosen.meta,chosen.source);
  },()=>{
   if(!mounted.current)return;
   if(chosen.source){
    setAttachedOriginal({file:chosen.source.file,sha256:chosen.meta.sha256,scopeCurrent:chosen.source.scopeCurrent});
    setVerified(null);setFile(null);setSource(null);setError('');
   }else close();
  },e=>{if(mounted.current){setError(e.message);setVerified(null);}},pending=>{if(mounted.current)setAttaching(pending);});
 }
 function downloadOriginal(){
  if(!attachedOriginal?.scopeCurrent())return;
  const u=URL.createObjectURL(attachedOriginal.file),a=document.createElement('a');a.href=u;a.download=attachedOriginal.file.name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }
 const r=verified?.report;
 return <Dialog open onClose={attaching?undefined:close} fullWidth maxWidth="sm">
  <DialogTitle>Inspeccionar y adjuntar recibo</DialogTitle>
  <DialogContent><Stack spacing={1.5} sx={{pt:1}}>
   <Typography fontWeight={700}>{item.title} · REV {item.revision}</Typography>
   <Alert severity="info">Selecciona el JSON exportado de Control PDF/DXF, cierre tabular o mixto DXF, Expediente exacto, comparación/borrador/reverificación IFC, procedencia/reverificación de CSV literal, replay de control original o paquete archivado, o revisión documental interna. Si viene en un ZIP, descomprime y elige el recibo JSON. También puedes usar Adjuntar evidencia para cualquier otro archivo.</Alert>
   <Typography variant="body2" color="text.secondary">Este paso envía sólo el recibo JSON al motor de inspección aislado (máx. 8 MB); lo compara con el SHA-256 calculado en tu navegador. No se reabren archivos originales ni se autentica una firma o aprobación.</Typography>
   {sessionReceipt&&!attachedOriginal&&<Alert severity="info">Expediente exacto de la sesión de este proyecto: {sessionReceipt.file.name} · SHA-256 {sessionReceipt.sha256}. Elige inspeccionarlo para este requisito; no se adjunta automáticamente.<Button disabled={busy||attaching||!sessionReceipt.isCurrent()} onClick={inspectSession}>Inspeccionar expediente de esta sesión</Button></Alert>}
   {!attachedOriginal&&<><Button component="label" variant="outlined" disabled={attaching}>Seleccionar recibo JSON<input hidden disabled={attaching} type="file" accept=".json,application/json" aria-label="Recibo JSON para inspección" onChange={e=>choose(e.target.files[0]||null)}/></Button>
   {file&&<Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{file.name} · {file.size.toLocaleString()} bytes</Typography>}
   <Button variant="contained" disabled={!file||busy||attaching} onClick={()=>run()}>Inspeccionar JSON</Button></>}
   {attachedOriginal&&<Alert severity="success">Recibo adjuntado como recibido. SHA-256 {attachedOriginal.sha256}. No se registró revisión ni aprobación. Conserva el original antes de cerrar la sesión; el proyecto sólo guarda sus metadatos.<Button onClick={downloadOriginal} disabled={!attachedOriginal.scopeCurrent()}>Descargar original exacto (opcional)</Button></Alert>}
   {busy&&<LinearProgress aria-label="Inspeccionando recibo"/>}{error&&<Alert severity="error">{error}</Alert>}
   {r&&<Paper variant="outlined" sx={{p:1.5}}><Stack spacing={1.2}>
    <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap><Typography variant="subtitle1" fontWeight={700}>{r.label}</Typography><Chip size="small" color="info" label="Hash y estructura coherentes"/></Stack>
    <Alert severity="warning">{STATUS_LABELS[r.declared_status]} · no autenticado, no aprobado</Alert>
    <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',sm:'minmax(0,1fr) minmax(0,1fr)'},gap:1}}>
     {r.metrics.map((m,i)=><Box key={i} sx={{p:1,bgcolor:'#f0f5fa',borderRadius:1}}><Typography variant="h6" fontWeight={700}>{m.value}</Typography><Typography variant="caption">{m.label}</Typography></Box>)}
    </Box>
    <Typography variant="body2">{r.scope}</Typography>
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 del archivo seleccionado: {r.file_sha256}</Typography>
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Hash interno del recibo ({r.embedded_digest.field}): {r.embedded_digest.sha256}</Typography>
    {r.references.map((x,i)=><Typography key={i} variant="caption" sx={{overflowWrap:'anywhere'}}>{x.label}: {x.sha256}</Typography>)}
    <Alert severity="warning">Adjuntar registra evidencia recibida de esta revisión, no revisada ni presentada. El resultado de inspección es temporal; el dossier conserva sólo nombre, revisión, tamaño y SHA-256 del archivo (guarda el recibo original).</Alert>
   </Stack></Paper>}
  </Stack></DialogContent>
  <DialogActions><Button disabled={attaching} onClick={close}>{attachedOriginal?'Cerrar':'Cancelar'}</Button>{!attachedOriginal&&<Button variant="contained" disabled={!verified||busy||attaching||!!(verified?.source&&!verified.source.isCurrent())} onClick={attach}>Adjuntar como recibido</Button>}</DialogActions>
 </Dialog>;
}
