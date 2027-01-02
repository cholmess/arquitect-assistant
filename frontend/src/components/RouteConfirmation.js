import React from 'react';
import {Alert,Checkbox,FormControlLabel,TextField} from '@mui/material';
import DeclaredName from './DeclaredName';

export const noRoute=()=>({confirmed:false,professional:'',reference:''});
export const routeReady=(route,actor)=>!!(route.confirmed&&route.professional.trim()&&route.reference.trim()&&actor.trim());
export const routeValue=route=>({confirmed:true,professional:route.professional.trim(),reference:route.reference.trim()});

// Some templates follow a permit route: a professional confirms it before the list exists.
export default function RouteConfirmation({route,onRoute,actor,onActor}){
 return <>
  <Alert severity="warning">Esta es una plantilla documental orientativa; no determina el trámite ni acredita cumplimiento. Confirma el alcance o la ruta con un profesional competente antes de crearla.</Alert>
  <TextField label="Profesional que confirmó el alcance o trámite" value={route.professional} onChange={e=>onRoute({...route,professional:e.target.value,confirmed:false})} inputProps={{maxLength:120}}/>
  <TextField label="Referencia y fundamento de confirmación" value={route.reference} onChange={e=>onRoute({...route,reference:e.target.value,confirmed:false})} helperText="Fecha, informe, alcance y versión revisada; identidad y referencia declaradas, no verificadas." multiline inputProps={{maxLength:1000}}/>
  <DeclaredName label="Nombre declarado de quien registra" value={actor} onChange={e=>{onActor(e.target.value);onRoute({...route,confirmed:false});}} inputProps={{maxLength:120}}/>
  <FormControlLabel control={<Checkbox checked={route.confirmed} onChange={e=>onRoute({...route,confirmed:e.target.checked})}/>} label="Confirmo que el profesional indicado determinó este alcance o trámite para este proyecto."/>
 </>;
}
