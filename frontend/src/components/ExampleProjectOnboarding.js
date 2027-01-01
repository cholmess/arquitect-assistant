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
 if(compact&&!available)return null;
 return <Box component="section" className={'studio-onboarding'+(compact?' studio-onboarding-compact':'')} aria-label="Prueba con una entrega ficticia">
  <Box><Typography component="h2">{compact?'¿Quieres ver un proyecto completo?':'Empieza con un proyecto ficticio'}</Typography>
   <Typography className="studio-project-meta">Un local comercial con planos sanitarios, equipos, presupuesto y especificaciones. No es un proyecto real ni un permiso.</Typography></Box>
  <Box>
   <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1} alignItems="center"><Button variant="outlined" disabled={disabled||busy||!available} onClick={create}>{busy?'Preparando ejemplo…':'Crear proyecto de ejemplo'}</Button>
   <Button component={Link} to="/caso-entrega" variant="text">Probar flujo guiado</Button></Stack>
   <FormControlLabel control={<Checkbox size="small" checked={evidence} disabled={disabled||busy||!available} onChange={e=>setEvidence(e.target.checked)}/>} label="Adjuntar también los seis archivos sintéticos incluidos (hash de bytes)"/>
   {evidence&&<Alert severity="info">Sólo se registrará evidencia recibida, sin revisar. No se guardan los bytes, no se confirma aplicabilidad y no se aprueba ni presenta ningún documento.</Alert>}
   {!available&&<Typography className="studio-project-meta">Se alcanzó el límite de proyectos o el ejemplo ya existe.</Typography>}
   {error&&<Alert severity="error">{error}</Alert>}
  </Box>
 </Box>;
}
