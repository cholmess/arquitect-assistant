import {finishMutation} from './awaitMutation';
import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Chip,Dialog,DialogActions,DialogContent,DialogTitle,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {evidenceMetadata} from './dossierModel';

const MAX_JSON=8*1024*1024;
const HASH=/^[a-f0-9]{64}$/;
const KINDS=['external_sheet_gate','tabular_closure','mixed_native_closure','release_ledger','ifc_product_delta','ifc_closure_draft','ifc_closure_reverification','internal_review_handoff','office_literal_register','office_literal_reverification','gate_source_reverification'];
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
 strict_gate_replay_with_pending_declared:'Replay de control con pendientes declarados (no conforme)'
};
const NEW_KIND_STATUSES={
 office_literal_register:['literal_derivative_not_approved'],
 office_literal_reverification:['literal_derivative_reverified','literal_derivative_reverification_blocked'],
 gate_source_reverification:['strict_gate_replay_metadata_match_declared','strict_gate_replay_with_pending_declared']
};
function validateResponse(r,e){
 if(!r||r.schema!=='dossier-receipt-inspection/v1'||!KINDS.includes(r.kind)||r.receipt_integrity!=='self_digest_and_declared_structure_consistent'||
   r.file_sha256!==e.sha256||r.bytes!==e.bytes||!r.embedded_digest||!HASH.test(r.embedded_digest.sha256)||
   !Object.hasOwn(STATUS_LABELS,r.declared_status)||(NEW_KIND_STATUSES[r.kind]&&!NEW_KIND_STATUSES[r.kind].includes(r.declared_status))||
   (Object.values(NEW_KIND_STATUSES).some(statuses=>statuses.includes(r.declared_status))&&!NEW_KIND_STATUSES[r.kind])||r.source_artifact_bytes_reread!==false||r.current_project_revision_verified!==false||
   r.authorship_authenticated!==false||r.professional_approval!==false||!Array.isArray(r.metrics)||!Array.isArray(r.references))
  throw new Error('La respuesta no coincide con los bytes seleccionados o el alcance de inspección esperado. No se adjuntó.');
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
   <Alert severity="info">Selecciona el JSON exportado de Control PDF/DXF, cierre tabular o mixto DXF, Expediente exacto, comparación/borrador/reverificación IFC, procedencia/reverificación de CSV literal, replay de control original o revisión documental interna. Si viene en un ZIP, descomprime y elige el recibo JSON. También puedes usar Adjuntar evidencia para cualquier otro archivo.</Alert>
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
