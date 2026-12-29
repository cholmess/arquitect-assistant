import React,{useEffect,useState} from 'react';
import {Alert,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,Typography} from '@mui/material';
export default function DirectCadOverlay({file,unit,level,unitsConfirmed}){
  const [spec,setSpec]=useState(null),[coordinates,setCoordinates]=useState(false),[separate,setSeparate]=useState(false),[proposal,setProposal]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  function reset(){setProposal(null);setConfirmed(false);setError('');}
  useEffect(()=>{setProposal(null);setConfirmed(false);setCoordinates(false);setError('');},[file,unit,level,unitsConfirmed]);
  async function run(action){
    setBusy(true);setError('');
    try{
      const f=new FormData();f.append('file',file);f.append('spec',spec);f.append('unit',unit);f.append('level',level);f.append('confirm_coordinates',String(coordinates));f.append('separate',String(separate));
      if(action==='export')f.append('confirmation_sha256',proposal.confirmation_sha256);else reset();
      const r=await fetch('/api/v1/cad-base/overlay/'+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar contrato CAD.');}
      if(action==='preview')setProposal(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download=separate?'overlay-cad-documental.zip':'copias-cad-contrato.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Añadir contrato de operaciones al CAD existente</Typography>
    <Typography variant="body2">Importa un contrato de geometría, símbolos, rutas, etiquetas y cotas explícitos en metros. No requiere catálogo de recintos; vincula copia a SHA y unidades del CAD base.</Typography>
    <Button component="label" disabled={busy} variant="outlined">Contrato CAD JSON<input hidden type="file" accept=".json" aria-label="Contrato para CAD existente" onChange={e=>{setSpec(e.target.files[0]||null);reset();}}/></Button>
    {spec&&<Typography variant="body2">{spec.name}</Typography>}
    <FormControlLabel control={<Checkbox disabled={busy||!unitsConfirmed} checked={coordinates} onChange={e=>{setCoordinates(e.target.checked);reset();}}/>} label="Confirmo coordenadas y unidades del contrato y CAD base."/>
    <FormControlLabel control={<Checkbox checked={separate} disabled={busy} onChange={e=>{setSeparate(e.target.checked);reset();}}/>} label="Generar DXF separado sin reserializar geometría base."/>
    <Button variant="contained" disabled={!file||!spec||!unitsConfirmed||!coordinates||busy} onClick={()=>run('preview')}>Revisar operaciones sobre CAD base</Button>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {proposal&&<Stack spacing={1}>
      <Typography variant="h6">{proposal.operations.length} operaciones · {proposal.level}</Typography>
      {proposal.operations.map(o=><Typography key={o.id} variant="body2">{o.id} · {o.discipline} · {o.kind} · {o.source_ref}</Typography>)}
      <Alert severity="warning">{proposal.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox disabled={busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo estas operaciones documentales explícitas sobre la copia CAD."/>
      <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export')}>{separate?'Exportar overlay CAD separado':'Exportar copia CAD con operaciones'}</Button>
    </Stack>}
  </Stack></Paper>;
}
