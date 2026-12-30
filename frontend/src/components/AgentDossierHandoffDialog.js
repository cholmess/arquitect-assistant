import React,{useEffect,useRef,useState} from 'react';
import {Alert,Button,Checkbox,Dialog,DialogActions,DialogContent,DialogTitle,FormControlLabel,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {evidenceMetadata} from './dossierModel';
import {finishMutation} from './awaitMutation';
import {AGENT_ARCHIVE_MAX,AGENT_RECEIPT_MAX,verifyAgentDossierPair} from './agentDossierHandoff';
const STALE='El requisito, la selección o la revisión cambiaron. Vuelve a verificar los archivos exactos.';
export default function AgentDossierHandoffDialog({item,onClose,onBack,onAttach,scopeCurrent=()=>true,projectReadOnly=false}){
 const [archive,setArchive]=useState(null),[receipt,setReceipt]=useState(null),[result,setResult]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[attaching,setAttaching]=useState(false),[error,setError]=useState('');
 const epoch=useRef(0),abort=useRef(null),mounted=useRef(true),scope=useRef(scopeCurrent),readOnly=useRef(projectReadOnly);scope.current=scopeCurrent;readOnly.current=projectReadOnly;
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;abort.current?.abort();};},[]);
 function clear(){epoch.current++;abort.current?.abort();setResult(null);setConfirmed(false);setBusy(false);setError('');}
 useEffect(()=>{if((!scopeCurrent()||projectReadOnly)&&!attaching){clear();setArchive(null);setReceipt(null);setError(STALE);}},[scopeCurrent,projectReadOnly,attaching]);
 function choose(which,f){clear();if(which==='archive')setArchive(f);else setReceipt(f);}
 function close(back=false){if(attaching)return;clear();back?onBack():onClose();}
 const ready=archive&&receipt&&archive.size>0&&archive.size<=AGENT_ARCHIVE_MAX&&receipt.size>0&&receipt.size<=AGENT_RECEIPT_MAX&&/\.zip$/i.test(archive.name)&&/\.json$/i.test(receipt.name)&&scopeCurrent()&&!projectReadOnly;
 async function inspect(){
  if(!ready||busy||attaching)return;
  const a=archive,r=receipt,v=++epoch.current,c=new AbortController();abort.current?.abort();abort.current=c;setResult(null);setConfirmed(false);setBusy(true);setError('');
  const current=()=>mounted.current&&v===epoch.current&&!c.signal.aborted&&scope.current()&&!readOnly.current;
  try{const proof=await verifyAgentDossierPair(a,r,current,c.signal);if(!current())return;const meta=await evidenceMetadata(r,item.revision);if(!current())return;if(meta.sha256!==proof.receiptSha)throw Error(STALE);setResult({...proof,meta,version:v});}
  catch(e){if(current())setError(e.message);}finally{if(mounted.current&&v===epoch.current)setBusy(false);}
 }
 function attach(){
  if(!result||!confirmed||attaching||busy||projectReadOnly)return;const chosen=result;
  const guard=()=>mounted.current&&chosen.version===epoch.current&&scope.current();
  return finishMutation(()=>{if(!guard())throw Error(STALE);return onAttach(chosen.meta,guard);},()=>{if(mounted.current)onClose();},e=>{if(mounted.current){setResult(null);setConfirmed(false);setError(e.message);}},p=>{if(mounted.current)setAttaching(p);});
 }
 function downloadReplay(){if(!result||result.version!==epoch.current||!scope.current()||readOnly.current)return;const u=URL.createObjectURL(new Blob([result.replayRaw],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download='replay-paquete-agente.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
 return <Dialog open onClose={attaching?undefined:()=>close()} fullWidth maxWidth="sm"><DialogTitle>Verificar paquete del agente documental</DialogTitle><DialogContent><Stack spacing={1.5} sx={{pt:1}}>
  <Typography fontWeight={700}>{item.title} · REV {item.revision}</Typography>
  <Alert severity="info">Selecciona el ZIP de revisión y el recibo JSON descargados del operador local. El ZIP seleccionado se envía al motor de replay existente de esta aplicación y se coteja con el recibo en tu navegador. No se conecta al portal local ni guarda archivos fuente.</Alert>
  <Typography variant="body2" color="text.secondary">Sólo paquete de revisión (máx. 42 MiB) y recibo exacto del agente (máx. 64 KiB). No se aportan orden, plan ni originales PDF/DXF del control aquí; el cierre anidado puede contener su DXF original de atributos. Sus huellas en el recibo siguen declaradas, sin autenticar ni verificar vigencia, decisión o contenido de planos.</Typography>
  <Button component="label" variant="outlined" disabled={attaching||projectReadOnly}>Seleccionar ZIP del agente<input hidden disabled={attaching||projectReadOnly} type="file" accept=".zip" aria-label="ZIP de revisión del agente" onChange={e=>{choose('archive',e.target.files[0]||null);e.target.value='';}}/></Button>{archive&&<Typography variant="caption" sx={{overflowWrap:'anywhere'}}>{archive.name} · {archive.size} bytes</Typography>}
  <Button component="label" variant="outlined" disabled={attaching||projectReadOnly}>Seleccionar recibo del agente<input hidden disabled={attaching||projectReadOnly} type="file" accept=".json,application/json" aria-label="Recibo de ejecución del agente" onChange={e=>{choose('receipt',e.target.files[0]||null);e.target.value='';}}/></Button>{receipt&&<Typography variant="caption" sx={{overflowWrap:'anywhere'}}>{receipt.name} · {receipt.size} bytes</Typography>}
  {(archive&&archive.size>AGENT_ARCHIVE_MAX||receipt&&receipt.size>AGENT_RECEIPT_MAX)&&<Alert severity="warning">Archivo supera el límite del paquete o recibo; no se enviará.</Alert>}
  <Button variant="contained" disabled={!ready||busy||attaching} onClick={inspect}>Reproducir ZIP y cotejar recibo del agente</Button>{busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
  {result&&<Paper variant="outlined" sx={{p:1.5}}><Stack spacing={1}>
   <Alert severity="info">Paquete reproducido y recibo coincidente: revisión humana de planos pendiente.</Alert>
   <Typography variant="body2">Orden declarada: {result.run.work_order_id} · {result.run.counts.changes} cambios, {result.run.counts.role_checks} roles verificados en copias, {result.run.counts.sheet_links} vínculos de metadatos, 0 contenidos revisados.</Typography>
   {Object.entries({'SHA-256 ZIP reproducido':result.archiveSha,'SHA-256 recibo seleccionado':result.receiptSha,'SHA expediente':result.replay.ledger_manifest_sha256,'SHA replay reproducido':result.replay.replay_sha256,'SHA declarado de orden':result.run.work_order_raw.sha256,'SHA declarado de plan':result.run.plan_file.sha256,'Confirmación declarada del plan':result.run.confirmation_sha256}).map(([label,value])=><Typography key={label} variant="caption" sx={{overflowWrap:'anywhere'}}>{label}: {value}</Typography>)}
   <Alert severity="warning">El recibo coincide con el ZIP exacto y el replay actual del paquete. No demuestra origen del agente, orden/plan originales, vigencia del proyecto, aprobación profesional, contenido ni presentación. Adjuntar conserva sólo el nombre, revisión, tamaño y SHA del recibo seleccionado como recibido; guarda ambos archivos y, si quieres, la constancia de replay.</Alert>
   <Button onClick={downloadReplay} disabled={attaching||projectReadOnly}>Descargar constancia JSON de replay actual</Button>
   <FormControlLabel label="Declaro que este paquete corresponde al requisito y revisión seleccionados. No registro revisión ni aprobación." control={<Checkbox checked={confirmed} disabled={attaching||projectReadOnly} onChange={e=>setConfirmed(e.target.checked)}/>}/>
  </Stack></Paper>}
 </Stack></DialogContent><DialogActions><Button disabled={attaching} onClick={()=>close(true)}>Volver al inspector JSON</Button><Button disabled={attaching} onClick={()=>close()}>Cancelar</Button><Button variant="contained" disabled={!result||!confirmed||busy||attaching||!scopeCurrent()||projectReadOnly} onClick={attach}>Adjuntar recibo del agente como recibido</Button></DialogActions></Dialog>;
}
