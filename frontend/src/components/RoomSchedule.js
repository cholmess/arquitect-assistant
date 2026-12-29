import React,{useEffect,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,Typography} from '@mui/material';
export default function RoomSchedule({model,config,catalog,sourceMode="ifc"}){
  const [schedule,setSchedule]=useState(null),[templates,setTemplates]=useState(null),[proposal,setProposal]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  function reset(){setProposal(null);setConfirmed(false);setError('');}
  useEffect(()=>{setProposal(null);setConfirmed(false);setError('');},[catalog]);
  function download(blob,name){const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
  function catalogCSV(){
    const quote=s=>'"'+String(s||'').replaceAll('"','""')+'"';
    const lines=['level,room,discipline,symbol,template,quantity,source_ref',...catalog.anchors.map(a=>[a.level,a.guid,'','','','',''].map(quote).join(','))];
    download(new Blob([lines.join('\n')+'\n'],{type:'text/csv;charset=utf-8'}),'cuadro-recintos-para-completar.csv');
  }
  function templateExample(){
    const obj={project:'Ejemplo documental',revision:'A',scale:100,paper:'A3',symbols:{DEMO_TERMINAL:[{kind:'circle',center:[0,0],radius:.1}]},templates:{TWO:[{offset_m:[-.5,0],rotation_deg:0},{offset_m:[.5,0],rotation_deg:0}]}};
    download(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}),'plantillas-ilustrativas.json');
  }
  async function run(action){
    setBusy(true);setError('');
    try{
      const f=new FormData();f.append(sourceMode==='cad'?'file':'model',model);f.append('manifest',JSON.stringify(config));f.append('schedule',schedule);f.append('templates',templates);
      if(action==='export')f.append('confirmation_sha256',proposal.confirmation_sha256);
      else{setProposal(null);setConfirmed(false);}
      const base=sourceMode==='cad'?'/api/v1/cad-base/schedule/':'/api/v1/plan-compiler/anchors/schedule/';
      const r=await fetch(base+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar el cuadro.');}
      if(action==='propose')setProposal(await r.json());else download(await r.blob(),'planos-cuadro-borrador.zip');
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Producción por cuadro de recintos y plantillas</Typography>
    <Typography variant="body2">Importa las cantidades ya definidas por recinto y una biblioteca de posiciones/símbolos explícita. Las cantidades deben coincidir con la plantilla; no se decide cuántos dispositivos necesita un recinto.</Typography>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button disabled={!catalog||busy} onClick={catalogCSV}>Descargar cuadro base con GUIDs</Button><Button onClick={templateExample}>Descargar plantilla ilustrativa</Button></Stack>
    <Button component="label" disabled={busy} variant="outlined">Cuadro de equipos CSV<input type="file" hidden accept=".csv" aria-label="Cuadro de equipos CSV" onChange={e=>{setSchedule(e.target.files[0]||null);reset();}}/></Button>
    {schedule&&<Typography variant="body2">{schedule.name}</Typography>}
    <Button component="label" disabled={busy} variant="outlined">Biblioteca de plantillas JSON<input type="file" hidden accept=".json" aria-label="Biblioteca de plantillas JSON" onChange={e=>{setTemplates(e.target.files[0]||null);reset();}}/></Button>
    {templates&&<Typography variant="body2">{templates.name}</Typography>}
    <Button variant="contained" disabled={!model||!catalog||!schedule||!templates||busy} onClick={()=>run('propose')}>Proponer documentación por cuadro</Button>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {proposal&&<Stack spacing={1}>
      <Typography variant="h6">{proposal.proposed}/{proposal.requested_placements} colocaciones · {proposal.rules_count} reglas agrupadas</Typography>
      <Typography variant="body2">{proposal.resolved_rows.length} filas localizadas · {proposal.schedule_blockers.length} bloqueos del cuadro · {proposal.placement_proposal.blocked.length} bloqueos geométricos.</Typography>
      <Box sx={{maxHeight:250,overflow:'auto'}}>{proposal.schedule_blockers.map((b,i)=><Typography key={i} color="error" variant="body2">Fila {b.row} · {b.room} · {b.reason}</Typography>)}
        {proposal.placement_proposal.blocked.map((b,i)=><Typography key={i} color="error" variant="body2">{b.level} · {b.guid} · {b.reason}</Typography>)}</Box>
      <Alert severity="warning">{proposal.limitations.join(' ')} {proposal.placement_proposal.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo los datos y plantillas aportados para estos borradores documentales."/>
      <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export')}>Exportar paquete generado desde cuadro</Button>
    </Stack>}
  </Stack></Paper>;
}
