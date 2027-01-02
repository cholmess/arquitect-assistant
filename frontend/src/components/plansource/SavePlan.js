import React,{useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Button,MenuItem,Stack,TextField,Typography} from '@mui/material';
import {ask,isClient,savedKey} from '../shared/officeClient';

const FIELD={InputLabelProps:{shrink:true},size:'small'};

/** The storey on screen as a typical plan of the office, to design with it on any lot. */
export default function SavePlan({floor,ready,disabled}){
  const [key]=useState(()=>isClient()?'':savedKey()),[memory,setMemory]=useState(null),[name,setName]=useState(''),[kind,setKind]=useState('departamentos'),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState('');
  useEffect(()=>{let here=true;if(key)ask(key,'/memory').then(r=>{if(here)setMemory(r);},()=>{});return()=>{here=false;};},[key]);
  if(!memory?.can)return null;
  const old=memory.plans.find(p=>p.name.toLocaleLowerCase()===name.trim().toLocaleLowerCase());
  async function save(e){
    e.preventDefault();setBusy(true);setError('');setDone('');
    const drawing={walls:floor.walls.map(({a,b,t})=>({a,b,t})),openings:floor.openings,labels:floor.labels.map(({name:n,at})=>({name:n,at}))};
    try{await ask(key,'/memory',{method:'POST',json:{kind:'planta',orient:true,plan:{name,kind,drawing},...(old?{id:old.id}:{})}});setDone(name.trim());setMemory(await ask(key,'/memory'));}
    catch(x){setError(x.message);}finally{setBusy(false);}
  }
  return <details className="compiler-more"><summary>Guardar como planta tipo de la oficina</summary><form onSubmit={save}><Stack spacing={2} sx={{mt:1}}>
    <Typography variant="body2" color="text.secondary">Guarda la distribución de «{floor.name}» para repetirla al diseñar en un terreno. Debe ser una vivienda de una planta, rectangular, de uno a tres dormitorios con su nombre escrito.</Typography>
    <TextField {...FIELD} required label="Nombre de la planta" value={name} disabled={busy} inputProps={{maxLength:60}} onChange={e=>{setName(e.target.value);setDone('');}}/>
    <TextField {...FIELD} select label="Para" value={kind} disabled={busy} onChange={e=>setKind(e.target.value)}><MenuItem value="departamentos">Edificios de departamentos</MenuItem><MenuItem value="casas">Casas pareadas en fila</MenuItem></TextField>
    {!ready&&<Typography variant="body2">Primero confirma la escala.</Typography>}
    <Button type="submit" variant="outlined" sx={{alignSelf:'flex-start'}} disabled={disabled||busy||!ready||!name.trim()}>{old?'Actualizar en la oficina':'Guardar en la oficina'}</Button>
    {error&&<Alert severity="error">{error}</Alert>}{done&&<Alert severity="success">«{done}» quedó en la <Link to="/oficina/memoria">memoria de la oficina</Link>.</Alert>}
  </Stack></form></details>;
}
