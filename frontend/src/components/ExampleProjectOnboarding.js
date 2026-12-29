import React,{useRef,useState} from 'react';
import {Alert,Button,Checkbox,FormControlLabel,Paper,Stack,Typography} from '@mui/material';
import {buildExampleWorkspace,canCreateExample} from './exampleDossierModel';

// onCommit(next, expectedWorkspace) must reject a changed current workspace before publishing.
export default function ExampleProjectOnboarding({workspace,today,onCommit,disabled=false,compact=false}){
 const [evidence,setEvidence]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const running=useRef(false);
 const available=canCreateExample(workspace);
 async function create(){
  if(running.current||disabled||!available)return;
  running.current=true;setBusy(true);setError('');
  try{
   const next=await buildExampleWorkspace(workspace,{today,includeEvidence:evidence});
   await onCommit(next,workspace);
  }catch(e){setError(e.message);}
  finally{running.current=false;setBusy(false);}
 }
 return <Paper variant="outlined" sx={{p:compact?1.5:2}}><Stack spacing={compact?.8:1.2}>
  <Typography component="h3" variant="h6">Explorar con un local retail MEP sintético</Typography>
  <Typography color="text.secondary" variant="body2">{compact?"Ficha ficticia de planos sanitarios, equipos, presupuesto y EETT. No es un permiso.":"Crea una ficha independiente con responsables ficticios, plazos de ejemplo y requisitos de planos sanitarios, equipos, presupuesto y EETT. No es un proyecto real ni un permiso."}</Typography>
  {compact&&<Button variant="contained" disabled={disabled||busy||!available} onClick={create}>{busy?'Preparando ejemplo…':'Crear proyecto de ejemplo'}</Button>}
  <FormControlLabel control={<Checkbox checked={evidence} disabled={disabled||busy||!available} onChange={e=>setEvidence(e.target.checked)}/>} label="Adjuntar también los seis archivos sintéticos incluidos (hash de bytes)"/>
  {evidence&&<Alert severity="info">Sólo se registrará evidencia recibida, sin revisar. No se guardan los bytes, no se confirma aplicabilidad y no se aprueba ni presenta ningún documento.</Alert>}
  {!compact&&<Button variant="contained" disabled={disabled||busy||!available} onClick={create}>{busy?'Preparando ejemplo…':'Crear proyecto de ejemplo'}</Button>}
  {!available&&<Typography color="text.secondary" variant="caption">El ejemplo ya está en la cartera o se alcanzó el límite de proyectos. No se reemplaza una ficha existente.</Typography>}
  {error&&<Alert severity="error">{error}</Alert>}
 </Stack></Paper>;
}
