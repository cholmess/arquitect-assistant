import React,{useEffect,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
const statuses={new_sheet:'Nueva',regenerate:'Regenerar',removed_sheet_review:'Baja: revisar',retain_previous_sheet:'Conservar'};

export default function ChangeOrder({baseline}){
  const [commands,setCommands]=useState(''),[revision,setRevision]=useState('B'),[source,setSource]=useState(''),[report,setReport]=useState(null),[confirmed,setConfirmed]=useState(false),[image,setImage]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  function reset(){setReport(null);setConfirmed(false);setImage('');setError('');}
  useEffect(()=>{setReport(null);setConfirmed(false);setImage('');setError('');},[baseline]);
  useEffect(()=>()=>{if(image)URL.revokeObjectURL(image);},[image]);
  async function run(action,selected){
    setBusy(true);setError('');
    try{
      const form=new FormData();
      if(action==='sheet'){
        form.append('spec',new File([JSON.stringify(report.proposed_contract)],'proposed.json',{type:'application/json'}));
        form.append('level',selected.level);form.append('discipline',selected.discipline);form.append('confirmed_sha256',report.delta.current_sha256);
      }else{
        form.append('baseline',baseline);
        if(action==='preview'){reset();form.append('commands',commands);form.append('revision',revision);form.append('source_ref',source);}
        else{form.append('order',JSON.stringify(report.order));form.append('confirmation_sha256',report.confirmation_sha256);}
      }
      const path=action==='sheet'?'contract/preview-sheet':'order/'+action;
      const res=await fetch('/api/v1/plan-compiler/'+path,{method:'POST',body:form});
      if(!res.ok){const e=await res.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar la orden.');}
      if(action==='preview')setReport(await res.json());
      else if(action==='sheet')setImage(URL.createObjectURL(await res.blob()));
      else{const u=URL.createObjectURL(await res.blob()),a=document.createElement('a');a.href=u;a.download='orden-documental-borrador.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Orden de cambio documental</Typography>
    <Typography variant="body2">Aplica instrucciones controladas a IDs del contrato base. DX/DY son metros en coordenadas de proyecto, ROTACION es absoluta en grados. No interpreta instrucciones ambiguas ni elige trayectorias.</Typography>
    <Button disabled={!baseline||busy} onClick={()=>{setCommands('MOVER ELE-002 DX -0.3 DY 0.2\nRUTA ELE-003 (2,2); (2,3.8); (7.7,3.8); (7.7,2.2)');setRevision('B');setSource('Ejemplo de decisión documental explícita');reset();}}>Cargar orden de ejemplo</Button>
    <TextField multiline minRows={4} label="Instrucciones controladas" value={commands} disabled={busy} placeholder={'MOVER ELE-002 DX -0.3 DY 0.2\nETIQUETA RES-002 "Zona nueva"'} onChange={e=>{setCommands(e.target.value);reset();}}/>
    <Typography variant="caption">Comandos: MOVER ID DX n DY n; RUTA ID (x,y); (x,y); ROTACION ID n; ESPESOR ID n; ETIQUETA ID "texto"; ELIMINAR ID. Una acción por ID por orden.</Typography>
    <TextField label="Revisión resultante" value={revision} disabled={busy} onChange={e=>{setRevision(e.target.value);reset();}}/>
    <TextField label="Referencia de la decisión" value={source} disabled={busy} onChange={e=>{setSource(e.target.value);reset();}}/>
    <Button variant="contained" disabled={!baseline||!commands.trim()||!source.trim()||!revision.trim()||busy} onClick={()=>run('preview')}>Interpretar orden y proponer delta</Button>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<Stack spacing={1}>
      <Typography variant="h6">{report.evidence.length} operaciones propuestas · {report.delta.baseline_revision} → {report.delta.current_revision}</Typography>
      {report.evidence.map(e=><Paper key={e.id} variant="outlined" sx={{p:1}}>
        <Typography fontWeight={600}>{e.id} · {e.action}</Typography>
        <Box component="pre" sx={{fontSize:11,whiteSpace:'pre-wrap',overflowWrap:'anywhere',mb:0}}>Antes: {JSON.stringify(e.before)}{'\n'}Después: {JSON.stringify(e.after)}</Box>
      </Paper>)}
      {report.delta.sheets.map((s,i)=><Stack direction="row" alignItems="center" spacing={1} key={i}>
        <Typography variant="body2">{s.level} · {s.discipline} · {statuses[s.status]}</Typography>
        {s.after&&s.status!=='retain_previous_sheet'&&<Button disabled={busy} onClick={()=>run('sheet',s)}>Ver borrador</Button>}
      </Stack>)}
      {image&&<Box component="img" src={image} alt="Vista previa de orden documental" sx={{width:'100%',border:'1px solid #ccc'}}/>}
      <Alert severity="warning">{report.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo las operaciones propuestas como documentación, no diseño técnico."/>
      <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export')}>Exportar láminas afectadas y nuevo contrato</Button>
    </Stack>}
  </Stack></Paper>;
}
