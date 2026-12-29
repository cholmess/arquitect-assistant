import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Chip,Dialog,DialogActions,DialogContent,DialogTitle,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {evidenceMetadata} from './dossierModel';

const MAX_JSON=8*1024*1024;
const HASH=/^[a-f0-9]{64}$/;
const KINDS=['external_sheet_gate','tabular_closure','mixed_native_closure','release_ledger','ifc_product_delta','ifc_closure_draft','ifc_closure_reverification','internal_review_handoff'];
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
 documentary_notes_recorded:'Notas documentales registradas (no aprobación)'
};
function validateResponse(r,e){
 if(!r||r.schema!=='dossier-receipt-inspection/v1'||!KINDS.includes(r.kind)||r.receipt_integrity!=='self_digest_and_declared_structure_consistent'||
   r.file_sha256!==e.sha256||r.bytes!==e.bytes||!r.embedded_digest||!HASH.test(r.embedded_digest.sha256)||
   !Object.hasOwn(STATUS_LABELS,r.declared_status)||r.source_artifact_bytes_reread!==false||r.current_project_revision_verified!==false||
   r.authorship_authenticated!==false||r.professional_approval!==false||!Array.isArray(r.metrics)||!Array.isArray(r.references))
  throw new Error('La respuesta no coincide con los bytes seleccionados o el alcance de inspección esperado. No se adjuntó.');
}
export default function ReceiptAttachmentDialog({item,onClose,onAttach}){
 const [file,setFile]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[verified,setVerified]=useState(null);
 const epoch=useRef(0),controller=useRef(null),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;controller.current?.abort();};},[]);
 function choose(f){
  epoch.current++;controller.current?.abort();setFile(f);setVerified(null);setError('');setBusy(false);
 }
 function close(){epoch.current++;controller.current?.abort();setVerified(null);setFile(null);onClose();}
 async function run(){
  const selected=file,version=++epoch.current;
  if(!selected)return;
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
   setVerified({report:body,meta,version});
  }catch(e){if(mounted.current&&version===epoch.current&&e.name!=='AbortError')setError(e.message);}
  finally{if(mounted.current&&version===epoch.current)setBusy(false);}
 }
 function attach(){
  if(!verified||verified.version!==epoch.current)return;
  try{onAttach(verified.meta);close();}
  catch(e){setError(e.message);setVerified(null);}
 }
 const r=verified?.report;
 return <Dialog open onClose={close} fullWidth maxWidth="sm">
  <DialogTitle>Inspeccionar y adjuntar recibo</DialogTitle>
  <DialogContent><Stack spacing={1.5} sx={{pt:1}}>
   <Typography fontWeight={700}>{item.title} · REV {item.revision}</Typography>
   <Alert severity="info">Selecciona el JSON exportado de Control PDF/DXF, cierre tabular o mixto DXF, Expediente exacto, comparación/borrador/reverificación IFC o revisión documental interna. Si viene en un ZIP, descomprime y elige el recibo JSON. También puedes usar Adjuntar evidencia para cualquier otro archivo.</Alert>
   <Typography variant="body2" color="text.secondary">Este paso envía sólo el recibo JSON al motor de inspección aislado (máx. 8 MB); lo compara con el SHA-256 calculado en tu navegador. No se reabren archivos originales ni se autentica una firma o aprobación.</Typography>
   <Button component="label" variant="outlined">Seleccionar recibo JSON<input hidden type="file" accept=".json,application/json" aria-label="Recibo JSON para inspección" onChange={e=>choose(e.target.files[0]||null)}/></Button>
   {file&&<Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{file.name} · {file.size.toLocaleString()} bytes</Typography>}
   <Button variant="contained" disabled={!file||busy} onClick={run}>Inspeccionar JSON</Button>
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
  <DialogActions><Button onClick={close}>Cancelar</Button><Button variant="contained" disabled={!verified||busy} onClick={attach}>Adjuntar como recibido</Button></DialogActions>
 </Dialog>;
}
