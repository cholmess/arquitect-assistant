import React,{useEffect,useRef,useState} from 'react';
import {Alert,Button,Paper,Stack,Typography,LinearProgress} from '@mui/material';
import {readFile,sha256Bytes} from './dossierModel';
import {boundedReplayResponse,verifyArchiveReplay} from './reviewArchiveReplaySource';
import {parseReleaseJSON} from './releaseConfigJSON';
const MAX=42*1024*1024;
export default function ReviewArchiveReplay(){
 const [file,setFile]=useState(null),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const epoch=useRef(0),abort=useRef(null);
 useEffect(()=>()=>{epoch.current++;abort.current?.abort();},[]);
 function choose(f){epoch.current++;abort.current?.abort();setFile(f);setResult(null);setError('');setBusy(false);}
 async function inspect(){
  const f=file,v=++epoch.current,c=new AbortController();abort.current?.abort();abort.current=c;setBusy(true);setError('');setResult(null);
  try{
   const archiveBytes=await readFile(f),sha=await sha256Bytes(archiveBytes);if(v!==epoch.current)return;
   const form=new FormData();form.append('archive',f);
   const res=await fetch('/api/v1/release-ledger/review-archive-replay',{method:'POST',body:form,signal:c.signal,cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'}),raw=await boundedReplayResponse(res,()=>v===epoch.current);
   if(v!==epoch.current)return;
   const d=parseReleaseJSON(raw,32*1024);
   if(!res.ok)throw new Error(typeof d.detail==='string'?d.detail:'Paquete no verificable.');
   await verifyArchiveReplay(archiveBytes,sha,d,()=>v===epoch.current);
   if(v!==epoch.current)return;
   setResult({data:d,raw});
  }catch(e){if(v===epoch.current&&!c.signal.aborted)setError(e.message);}finally{if(v===epoch.current)setBusy(false);}
 }
 function download(){if(!result)return;const u=URL.createObjectURL(new Blob([result.raw],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download='replay-paquete-revision.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
 return <Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
  <Typography variant="h6">Reabrir paquete de revisión archivado</Typography>
  <Alert severity="info">Sólo lectura: reproduce un ZIP ya descargado, sin seleccionar proyecto ni modificar la sesión. No autentica autoría, vigencia, planos originales, aprobación o presentación.</Alert>
  <Button component="label" variant="outlined">Seleccionar ZIP de revisión<input hidden type="file" accept=".zip" aria-label="ZIP de revisión archivado" onChange={e=>choose(e.target.files[0]||null)}/></Button>
  {file&&<Typography>{file.name}</Typography>}
  <Button disabled={!file||!file.size||file.size>MAX||!file.name.toLowerCase().endsWith('.zip')||busy} onClick={inspect}>Reproducir paquete archivado</Button>
  {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
  {result&&<><Alert severity={result.data.status.endsWith('blocked')?'warning':'info'}>{result.data.status.endsWith('blocked')?'Paquete reproducido: sigue bloqueado':'Paquete reproducido: revisión humana pendiente'}</Alert>
  <Typography sx={{overflowWrap:'anywhere'}} variant="caption">SHA ZIP: {result.data.archive_sha256} · SHA expediente: {result.data.ledger_manifest_sha256}</Typography>
  {result.data.members.map(m=><Typography sx={{overflowWrap:'anywhere'}} key={m.name} variant="caption">{m.name} · {m.bytes} B · {m.sha256}</Typography>)}
  <Button onClick={download}>Descargar constancia JSON de replay (no aprobado)</Button></>}
 </Stack></Paper>;
}
