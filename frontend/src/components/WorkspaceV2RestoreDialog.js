import React,{useEffect,useRef,useState} from 'react';
import {Alert,Button,Checkbox,Dialog,DialogActions,DialogContent,DialogTitle,FormControlLabel,LinearProgress,Stack,TextField,Typography} from '@mui/material';
import {readFile} from './dossierModel';
import {MAX_V2_BYTES} from './workspaceExtensionsModel';
import {CORRUPT_RESTORE_TEXT,inspectV2Backup,rawRecoveryBackup,restoreLocalV2Backup,hasWorkspaceLock} from './workspaceV2Storage';
import {saveJSON} from './DossierDashboard';

export default function WorkspaceV2RestoreDialog({expectedV1Raw,expectedV2Raw,onClose,onRestore,beforeWrite}){
 const corrupt=expectedV2Raw!==null,needsBackup=expectedV1Raw!==null||corrupt;
 const [selected,setSelected]=useState(null),[backedUp,setBackedUp]=useState(false),[confirmed,setConfirmed]=useState(false),[backupAck,setBackupAck]=useState(false),[typed,setTyped]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const mounted=useRef(true),running=useRef(false);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 async function choose(file){
  if(!file||running.current)return;running.current=true;setBusy(true);setError('');setSelected(null);setConfirmed(false);setTyped('');
  try{
   if(file.size>MAX_V2_BYTES)throw new Error('El archivo supera 8 MB.');
   const bytes=await readFile(file),raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes),value=await inspectV2Backup(raw);
   if(mounted.current)setSelected({name:file.name,...value});
  }catch(e){if(mounted.current)setError(e.message);}finally{running.current=false;if(mounted.current)setBusy(false);}
 }
 async function restore(){
  if(!selected||running.current||!confirmed||needsBackup&&!backupAck||corrupt&&typed!==CORRUPT_RESTORE_TEXT)return;
  const exact=selected;running.current=true;setBusy(true);setError('');
  try{
   const result=await restoreLocalV2Backup(exact.raw,{expectedV1Raw,expectedV2Raw,confirmed,backupAcknowledged:backupAck,typed,beforeWrite:()=>{
    if(!mounted.current)throw new Error('Se cerró la restauración; no se modificó ninguna clave.');
    beforeWrite?.();
   }});
   if(mounted.current)onRestore(result);
  }catch(e){if(mounted.current)setError(e.message);}finally{running.current=false;if(mounted.current)setBusy(false);}
 }
 return <Dialog open onClose={busy?undefined:onClose} fullWidth maxWidth="sm">
  <DialogTitle>{corrupt?'Recuperar cartera v2 dañada':'Restaurar respaldo v2 validado'}</DialogTitle>
  <DialogContent><Stack spacing={1.5} sx={{pt:1}}>
   <Alert severity={corrupt?'error':'warning'}>{corrupt?'Sólo se reemplaza la clave v2 si la copia actual no se puede validar y confirmas exactamente el respaldo elegido. Se conserva el texto original exacto en un respaldo JSON escapado.':'Se restaura el respaldo completo elegido en una nueva clave v2. Si ya hay expedientes v1, la historia debe ser igual o posterior; no se oculta una historia divergente.'} La v1 no se modifica ni se sincroniza; ningún documento se aprueba automáticamente.</Alert>
   {!hasWorkspaceLock()&&<Alert severity="warning">Web Locks no disponible: no se puede restaurar en este navegador.</Alert>}
   <Button component="label" variant="outlined" disabled={busy}>Seleccionar respaldo v2 JSON<input hidden type="file" accept=".json,application/json" aria-label="Seleccionar respaldo v2 JSON" disabled={busy} onChange={e=>{const f=e.target.files?.[0];e.target.value='';choose(f);}}/></Button>
   {selected&&<Alert severity="info"><Typography fontWeight={600} sx={{overflowWrap:'anywhere'}}>{selected.name}</Typography><Typography variant="body2">{selected.body.workspace.projects.length} proyectos · {selected.body.extensions.length} extensiones · actualización {selected.body.workspace.updatedAt}</Typography><Typography variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>SHA-256 del respaldo v2: {selected.sha256}</Typography></Alert>}
   {needsBackup&&<>
    <Button variant="outlined" disabled={busy} onClick={()=>{saveJSON(rawRecoveryBackup(expectedV1Raw,expectedV2Raw),'respaldo-claves-locales-raw.json');setBackedUp(true);}}>Descargar claves locales originales</Button>
    <FormControlLabel control={<Checkbox disabled={busy||!backedUp} checked={backupAck} onChange={e=>setBackupAck(e.target.checked)}/>} label="Conservo el respaldo de las claves locales originales, incluidas copias dañadas o históricas."/>
   </>}
   <FormControlLabel control={<Checkbox disabled={busy||!selected} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo restaurar exactamente la versión v2 seleccionada, sin combinar otros historiales."/>
   {corrupt&&<TextField label={'Escribe '+CORRUPT_RESTORE_TEXT} value={typed} disabled={busy} onChange={e=>setTyped(e.target.value)} helperText="No se puede usar recuperación para reemplazar una v2 válida."/>}
   {busy&&<LinearProgress aria-label="Validando respaldo v2"/>}{error&&<Alert severity="error">{error}</Alert>}
  </Stack></DialogContent><DialogActions><Button disabled={busy} onClick={onClose}>Cancelar</Button><Button variant="contained" color={corrupt?'error':'primary'} disabled={busy||!hasWorkspaceLock()||!selected||!confirmed||needsBackup&&!backupAck||corrupt&&typed!==CORRUPT_RESTORE_TEXT} onClick={restore}>Restaurar versión seleccionada</Button></DialogActions>
 </Dialog>;
}
