import React,{useCallback,useEffect,useState} from 'react';
import {Alert,Box,Button,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import {ask,isClient,savedKey} from './shared/officeClient';
import {origin,readPortfolio,sameCopy} from './localPortfolio';

const ALONE={ready:true,member:false,kept:new Map(),pending:0};
// Which projects of this browser already live in the office of whoever uses it.
// Without an office nothing is asked and the portfolio works as always.
export function useOfficeCopies(){
 const [office,setOffice]=useState(()=>savedKey()&&!isClient()?{...ALONE,ready:false}:ALONE),{ready}=office;
 useEffect(()=>{
  if(ready)return;
  let here=true;
  (async()=>{
   const state=await ask(savedKey(),'/state?rev=0');
   const kept=new Map(state.projects.filter(p=>p.documents).map(p=>[p.documents.origin,{id:p.id,...p.documents}]));
   // A portfolio that cannot be read is not an empty one: its own screen explains what happened.
   const pending=await readPortfolio().then(rows=>rows.filter(r=>!kept.has(r.origin)||!sameCopy(r.dossier,r.extensions,kept.get(r.origin))).length,()=>1);
   if(here)setOffice({ready:true,member:!!state.me.can,kept,pending});
  })().catch(()=>{if(here)setOffice(ALONE);});
  return()=>{here=false;};
 },[ready]);
 const {kept}=office;
 // null, or where the project lives and whether this copy is still what moved.
 const find=useCallback((d,extensions=[])=>{
  const row=d&&kept.get(origin(d));
  return row?{to:`/oficina/proyecto/${row.id}/documentos`,same:sameCopy(d,extensions.filter(e=>e.project.id===d.project.id),row)}:null;
 },[kept]);
 return {...office,find};
}

export const CopyBanner=({member})=>member?<Alert severity="info" action={<Button color="inherit" component={Link} to="/oficina">Ir a la oficina</Button>}>Los proyectos de tu equipo están en la oficina. Aquí queda lo que se guardó sólo en este navegador.</Alert>:null;

export const CopyNotice=({copy})=>copy?<Alert severity={copy.same?'info':'warning'} action={<Button color="inherit" component={Link} to={copy.to}>Abrir en la oficina</Button>}>
 {copy.same?'Este proyecto ya está en la oficina. Esta copia queda como respaldo y no se edita.':'Este proyecto también está en la oficina, con un historial distinto. Lo que cambies aquí no le llega al equipo.'}</Alert>:null;

export const CopiesInOffice=({rows,onOpen})=>rows.length?<Box component="section" aria-label="Ya en la oficina"><Typography component="h2" variant="h6">Ya en la oficina</Typography>
 {rows.map(({d,copy})=><Box key={origin(d)} sx={{display:'flex',flexWrap:'wrap',alignItems:'center',columnGap:2}}><Typography component={Link} to={copy.to} sx={{color:'inherit',textUnderlineOffset:4,overflowWrap:'anywhere'}}>{d.project.name}</Typography><Button size="small" onClick={()=>onOpen(d.project.id)} aria-label={'Ver copia de '+d.project.name}>Ver la copia de este navegador</Button></Box>)}</Box>:null;
