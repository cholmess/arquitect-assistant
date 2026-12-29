import React,{useEffect,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

export default function CadCalibration({file,inventory,onConfirmed,sourceAnalysis=null}){
  const [layer,setLayer]=useState(''),[lines,setLines]=useState(null),[filter,setFilter]=useState(''),[refs,setRefs]=useState([{handle:'',length_m:'',source_ref:''},{handle:'',length_m:'',source_ref:''}]),
        [proposal,setProposal]=useState(null),[request,setRequest]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  function reset(){setProposal(null);setRequest(null);setConfirmed(false);setError('');onConfirmed(null);}
  useEffect(()=>{setLayer('');setLines(null);setRefs([{handle:'',length_m:'',source_ref:''},{handle:'',length_m:'',source_ref:''}]);setProposal(null);setConfirmed(false);setRequest(null);setError('');},[file,inventory,sourceAnalysis]);
  const layers=inventory?.layers.filter(l=>l.entities.LINE)||[];
  const canMeasure=refs.every(r=>r.handle.trim()&&r.length_m.trim()&&Number.isFinite(Number(r.length_m))&&Number(r.length_m)>0&&r.source_ref.trim());
  function edit(i,k,v){setRefs(old=>old.map((r,n)=>n===i?{...r,[k]:v}:r));reset();}
  async function loadLines(){
    setBusy(true);setError('');
    try{
      const f=new FormData();f.append('file',file);f.append('layer',layer);if(sourceAnalysis)f.append('source_analysis',JSON.stringify(sourceAnalysis));
      const r=await fetch('/api/v1/cad-base/calibration/lines',{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo listar líneas.');}
      setLines(await r.json());
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  async function preview(){
    reset();setBusy(true);
    try{
      const req={schema:'cad-scale/v1',source_sha256:inventory.sha256,references:refs.map(r=>({...r,length_m:Number(r.length_m)})),...(sourceAnalysis?{source_analysis:sourceAnalysis}:{})};
      const f=new FormData();f.append('file',file);f.append('request',JSON.stringify(req));
      const r=await fetch('/api/v1/cad-base/calibration/preview',{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo comprobar escala.');}
      setProposal(await r.json());setRequest(req);
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Calibración explícita de escala</Typography>
    <Alert severity="info">El encabezado DXF puede indicar una unidad incorrecta. Usa dos líneas planas de direcciones diferentes y sus longitudes reales obtenidas de medición o documento autorizado. No deduzcas una longitud a partir del propio encabezado.</Alert>
    {sourceAnalysis&&<Alert severity="warning">Calibración en lectura original confirmada; las advertencias de metadatos siguen vigentes. No certifica la escala.</Alert>}
    <TextField select label="Capa de líneas de control" value={layer} disabled={busy} onChange={e=>{setLayer(e.target.value);setLines(null);}}>{layers.map(l=><MenuItem key={l.name} value={l.name}>{l.name} ({l.entities.LINE})</MenuItem>)}</TextField>
    <Button disabled={!layer||busy} onClick={loadLines}>Listar líneas de referencia</Button>
    {lines&&<>
      <Typography variant="body2">{lines.total_lines} líneas planas{lines.truncated?' (lista limitada a 1000)':''}. También puedes escribir un handle identificado en CAD.</Typography>
      <TextField label="Filtrar handle de línea" value={filter} onChange={e=>setFilter(e.target.value)}/>
      <Box sx={{maxHeight:230,overflow:'auto'}}>{lines.lines.filter(l=>l.handle.toLowerCase().includes(filter.toLowerCase())).map(l=><Stack direction={{xs:'column',sm:'row'}} alignItems={{xs:'start',sm:'center'}} key={l.handle} spacing={1}>
        <Typography variant="body2">{l.handle} · {l.length_raw.toFixed(3)} unidades · {l.start_raw.map(v=>v.toFixed(2)).join(', ')} → {l.end_raw.map(v=>v.toFixed(2)).join(', ')}</Typography>
        <Button size="small" onClick={()=>edit(0,'handle',l.handle)} disabled={busy}>Referencia 1</Button><Button size="small" onClick={()=>edit(1,'handle',l.handle)} disabled={busy}>Referencia 2</Button>
      </Stack>)}</Box>
    </>}
    {refs.map((r,i)=><Stack key={i} spacing={1}>
      <Typography>Referencia {i+1}</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}><TextField label={'Handle de referencia '+(i+1)} value={r.handle} disabled={busy} onChange={e=>edit(i,'handle',e.target.value)}/><TextField label={'Longitud real '+(i+1)+' (m)'} type="number" value={r.length_m} disabled={busy} onChange={e=>edit(i,'length_m',e.target.value)}/></Stack>
      <TextField label={'Evidencia de longitud '+(i+1)} value={r.source_ref} disabled={busy} onChange={e=>edit(i,'source_ref',e.target.value)}/>
    </Stack>)}
    <Button variant="contained" disabled={!canMeasure||busy} onClick={preview}>Comprobar dos referencias de escala</Button>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {proposal&&<>
      <Typography variant="h6">{proposal.m_per_raw_unit.toPrecision(6)} m por unidad cruda</Typography>
      <Typography>{(proposal.relative_disagreement*100).toFixed(3)}% discrepancia · {proposal.reference_angle_deg.toFixed(1)}° entre referencias</Typography>
      {proposal.header_disagrees&&<Alert severity="warning">La escala medida no coincide con INSUNITS{proposal.factor_to_header_ratio?' (factor '+proposal.factor_to_header_ratio.toFixed(3)+'×)':''}. El overlay separado mantendrá el encabezado de la fuente y convertirá medidas por las referencias confirmadas.</Alert>}
      <Alert severity="warning">{proposal.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>{setConfirmed(e.target.checked);onConfirmed(e.target.checked?{request,confirmation_sha256:proposal.confirmation_sha256}:null);}}/>} label="Confirmo ambas longitudes conocidas y sus referencias para esta escala de trabajo."/>
    </>}
  </Stack></Paper>;
}
