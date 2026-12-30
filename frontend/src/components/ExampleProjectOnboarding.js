import React,{useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,Stack,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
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
 return <Box component="section" className="studio-onboarding" aria-label="Prueba con una entrega ficticia">
  <Box><Typography className="studio-kicker">MUESTRA / 01</Typography><Typography component="h3">Prueba con una entrega ficticia</Typography>
   <Typography color="text.secondary" variant="body2">{compact?"Actualiza registros y verifica títulos de planos. Sin proyecto ni datos propios en el flujo guiado.":"Usa un ejemplo de planos sanitarios, equipos, presupuesto y especificaciones técnicas. No es un proyecto real ni un permiso."}</Typography></Box>
  <Stack spacing={compact?.35:.7}>
   <Stack direction="row" flexWrap="wrap" useFlexGap spacing={.5} alignItems="center"><Button component={Link} to="/caso-entrega" variant="outlined">Probar flujo guiado <span aria-hidden="true">↗</span></Button>
   <Button variant="text" disabled={disabled||busy||!available} onClick={create}>{busy?'Preparando ejemplo…':'Crear proyecto de ejemplo'}</Button></Stack>
   <FormControlLabel control={<Checkbox size="small" checked={evidence} disabled={disabled||busy||!available} onChange={e=>setEvidence(e.target.checked)}/>} label="Adjuntar también los seis archivos sintéticos incluidos (hash de bytes)"/>
   {evidence&&<Alert severity="info">Sólo se registrará evidencia recibida, sin revisar. No se guardan los bytes, no se confirma aplicabilidad y no se aprueba ni presenta ningún documento.</Alert>}
   {!available&&<Typography color="text.secondary" variant="caption">El ejemplo ya está en la cartera o se alcanzó el límite de proyectos. No se reemplaza una ficha existente.</Typography>}
   {error&&<Alert severity="error">{error}</Alert>}
  </Stack>
 </Box>;
}
