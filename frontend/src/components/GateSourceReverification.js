import React, {useEffect, useRef, useState} from 'react';
import {GATE_OUTLINE_POLICY} from './gateTitleProfileModel';
import {Alert, Box, Button, LinearProgress, Paper, Stack, Typography} from '@mui/material';

const MiB = 1024 * 1024;
const limits = 'Recibo JSON hasta 8 MiB, registro CSV hasta 256 KiB, 1–12 PDF/DXF hasta 15 MiB cada uno y 50 MiB en total.';
function valid(receipt, register, files) {
  const checked = (f, pattern, max) => f && pattern.test(f.name) && f.size > 0 && f.size <= max;
  return checked(receipt, /\.json$/i, 8*MiB) && checked(register, /\.csv$/i, 256*1024) &&
    files.length > 0 && files.length <= 12 && files.every(f => checked(f, /\.(pdf|dxf)$/i, 15*MiB)) &&
    new Set(files.map(f => f.name.toLowerCase())).size === files.length &&
    receipt.size + register.size + files.reduce((n,f)=>n+f.size,0) <= 50*MiB;
}
function validProof(p) {
  return p?.schema === 'gate-source-reverification/v1' &&
    p.status === 'strict_gate_report_reproduced' && p.pdf_identity_policy === 'strict-native-literal/v2' &&
    ['document_metadata_verified','document_metadata_review_required'].includes(p.gate_status) &&
    p.source_artifact_bytes_reread === true && p.report_semantically_reproduced === true &&
    ['register_authority_authenticated','current_project_revision_verified','authorship_authenticated','professional_approval','whole_drawing_content_verified'].every(k=>p[k]===false) &&
    ['metadata_verified','review_required','unmapped_pages_layouts','unsupported_files'].every(k=>Number.isSafeInteger(p.counts?.[k])&&p.counts[k]>=0) &&
    /^[0-9a-f]{64}$/.test(p.proof_sha256 || '') &&
    ['receipt_file_sha256','gate_report_sha256','replayed_report_sha256','register_sha256','bindings_sha256','config_sha256'].every(k=>/^[0-9a-f]{64}$/.test(p.source_bindings?.[k]||'')) &&
    p.source_bindings.gate_report_sha256===p.source_bindings.replayed_report_sha256;
}
function ReplayForm() {
  const [receipt,setReceipt] = useState(null), [register,setRegister] = useState(null), [files,setFiles] = useState([]);
  const [result,setResult] = useState(null), [error,setError] = useState(''), [busy,setBusy] = useState(false);
  const pending = useRef(null);
  useEffect(()=>()=>{pending.current?.abort();pending.current=null;},[]);
  function reset() {
    pending.current?.abort(); pending.current=null;
    setBusy(false);setResult(null);setError('');
  }
  const ready=valid(receipt,register,files);
  async function reverify() {
    if(!ready||pending.current)return;
    const controller=new AbortController();pending.current=controller;
    setBusy(true);setResult(null);setError('');
    try {
      const body=new FormData();
      body.append('receipt',receipt);body.append('register',register);files.forEach(f=>body.append('files',f));
      const response=await fetch('/api/v1/issue-gate/reverify',{method:'POST',body,signal:controller.signal,cache:'no-store',redirect:'error'});
      if(!response.ok){
        let data;try{data=await response.json();}catch{}
        throw new Error(typeof data?.detail==='string'?data.detail:'No fue posible reproducir el recibo.');
      }
      const blob=await response.blob();
      if(blob.size>256*1024)throw new Error('Respuesta fuera de límites.');
      const proof=JSON.parse(await blob.text());
      if(proof?.pdf_identity_policy===GATE_OUTLINE_POLICY)throw new Error('La relectura PDF v3 por contorno sólo se admite por API manual; no se convierte a v2.');
      if(!validProof(proof))throw new Error('Respuesta de relectura no reconocida.');
      if(pending.current===controller)setResult({proof,blob});
    }catch(e){if(pending.current===controller)setError(e.message||'No fue posible reproducir el recibo.');}
    finally{if(pending.current===controller){pending.current=null;setBusy(false);}}
  }
  function download(){
    if(!result)return;
    const url=URL.createObjectURL(result.blob),a=document.createElement('a');
    a.href=url;a.download='relectura-control-documental.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <Stack spacing={2} sx={{mt:2}}>
    <Alert severity="warning">Vuelve a ejecutar el control con los originales exactos y los vínculos/configuración embebidos en un recibo de política estricta vigente. Los recibos históricos requieren un nuevo control. Esto no autentica autoría, autoridad del registro ni revisión vigente del proyecto, ni equivale a aprobación profesional.</Alert>
    <Typography variant="body2">La relectura es independiente del control actual y del expediente. Seleccionar archivos no los envía; sólo se transmiten al motor cuando pulsas Releer. No se guardan en el expediente ni se usa este resultado para aprobar o emitir.</Typography>
    <Button variant="outlined" component="label" disabled={busy}>Recibo estricto JSON<input hidden disabled={busy} type="file" accept=".json" aria-label="Recibo para relectura" onChange={e=>{reset();setReceipt(e.target.files[0]||null);e.target.value='';}}/></Button>
    {receipt&&<Typography sx={{overflowWrap:'anywhere'}} variant="body2">{receipt.name}</Typography>}
    <Button variant="outlined" component="label" disabled={busy}>Registro CSV exacto<input hidden disabled={busy} type="file" accept=".csv" aria-label="Registro para relectura" onChange={e=>{reset();setRegister(e.target.files[0]||null);e.target.value='';}}/></Button>
    {register&&<Typography sx={{overflowWrap:'anywhere'}} variant="body2">{register.name}</Typography>}
    <Button variant="outlined" component="label" disabled={busy}>Originales PDF/DXF exactos<input hidden disabled={busy} type="file" multiple accept=".pdf,.dxf" aria-label="Originales para relectura" onChange={e=>{reset();setFiles(Array.from(e.target.files));e.target.value='';}}/></Button>
    {files.map((f,i)=><Typography key={i} variant="body2" sx={{overflowWrap:'anywhere'}}>{f.name}</Typography>)}
    <Typography variant="caption">{limits} Conserva nombres y bytes sin cambios.</Typography>
    {receipt&&register&&files.length>0&&!ready&&<Alert severity="error">Selección fuera de límites, vacía, con extensiones incorrectas o nombres duplicados.</Alert>}
    <Button variant="contained" disabled={!ready||busy} onClick={reverify}>Releer originales y reproducir recibo</Button>
    {busy&&<><LinearProgress/><Typography variant="body2">Reejecutando el control estricto…</Typography></>}
    {error&&<Alert severity="error"><Typography fontWeight={700}>No se reprodujo el recibo</Typography>{error}</Alert>}
    {result&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
      <Alert severity={result.proof.gate_status==='document_metadata_review_required'?'warning':'info'}>
        <Typography fontWeight={700}>Reporte estricto reproducido con los bytes suministrados</Typography>
        {result.proof.gate_status==='document_metadata_review_required'?'El control reproducido sigue con revisión requerida; no resuelve sus pendientes.':'Coinciden los campos documentales del alcance declarado; no es aprobación.'}
      </Alert>
      <Typography variant="body2">{result.proof.counts.metadata_verified} coincidencias · {result.proof.counts.review_required} láminas pendientes · {result.proof.counts.unmapped_pages_layouts} páginas/layouts sin vínculo · {result.proof.counts.unsupported_files} archivos no verificables</Typography>
      <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 del recibo suministrado: {result.proof.source_bindings.receipt_file_sha256}</Typography>
      <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 de la prueba: {result.proof.proof_sha256}</Typography>
      <Alert severity="warning">No prueba autoría, vigencia del registro, contenido técnico completo ni aprobación. Un receptor del JSON sin los originales tampoco puede verificar independientemente la relectura.</Alert>
      <Button onClick={download}>Descargar prueba exacta de relectura JSON</Button>
    </Stack></Paper>}
  </Stack>;
}
export default function GateSourceReverification(){
  const [open,setOpen]=useState(false);
  return <Paper variant="outlined" sx={{p:2}}>
    <Box><Button sx={{textAlign:'left',justifyContent:'flex-start'}} aria-expanded={open} onClick={()=>setOpen(v=>!v)}>{open?'Cerrar y descartar relectura':'Releer recibo con originales exactos (opcional)'}</Button></Box>
    {open&&<ReplayForm/>}
  </Paper>;
}
