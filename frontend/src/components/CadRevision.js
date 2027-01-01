import React, { useState } from 'react';
import { Alert, Box, Button, Checkbox, FormControlLabel, LinearProgress, Paper, Stack, TextField, Typography } from '@mui/material';

const empty = {id:'',before:'',after:''};
const labels = {unsupported_file:'Archivo no compatible',not_located:'ID no localizado',duplicate_id:'ID duplicado',ambiguous_id:'ID ambiguo',unsupported_attribute:'Atributo no compatible',unexpected_value:'Valor actual distinto',already_current:'Ya actualizado',raw_attribute_not_unique:'Atributo no verificable'};

export default function CadRevision() {
  const [files,setFiles]=useState([]);
  const [mapping,setMapping]=useState({block:'ROOM',id_tag:'ROOM_ID',label_tag:'ROOM_NAME'});
  const [changes,setChanges]=useState([{...empty}]);
  const [report,setReport]=useState(null);
  const [approved,setApproved]=useState([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [downloaded,setDownloaded]=useState(false);
  const reset=()=>{setReport(null);setApproved([]);setError('');setDownloaded(false);};
  async function run(apply) {
    setBusy(true);setError('');setDownloaded(false);
    if (!apply) {setReport(null);setApproved([]);}
    const form=new FormData();
    files.forEach(f=>form.append('files',f));
    form.append('manifest',JSON.stringify({...mapping,changes,...(apply?{approved_ids:approved}:{})}));
    try {
      const res=await fetch('/api/v1/cad-revision/'+(apply?'apply':'preview'),{method:'POST',body:form});
      if (!res.ok) {
        const d=await res.json(); throw new Error(typeof d.detail==='string'?d.detail:'No se pudo procesar.');
      }
      if (!apply) setReport(await res.json());
      else {
        const url=URL.createObjectURL(await res.blob());
        const a=document.createElement('a'); a.href=url; a.download='copias-dxf.zip'; a.click();
        setTimeout(()=>URL.revokeObjectURL(url),1000);setDownloaded(true);
      }
    } catch (e) {setError(e.message);}
    finally {setBusy(false);}
  }
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Actualización de documentación CAD</Typography><Typography color="text.secondary">Propón y aplica correcciones de etiquetas ya decididas por el equipo.</Typography></Box>
    <Alert severity="warning">Experimento: DXF de texto UTF-8 R2007–R2018, bloques con ID explícito único por archivo, atributos simples en modelspace. No diseña instalaciones, no modifica geometría, no comprueba encaje de texto ni identifica otras dependencias. Revisa las copias en CAD antes de usarlas.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">1. Archivos y esquema de atributos</Typography>
      <Button component="label" variant="outlined" disabled={busy}>Cargar DXF<input aria-label="Archivos DXF" type="file" hidden multiple accept=".dxf" onChange={e=>{setFiles(Array.from(e.target.files));reset();}}/></Button>
      <Typography variant="body2">{files.map(f=>f.name).join(', ') || 'Máximo 12 archivos y 15 MB totales.'}</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>{[['block','Nombre de bloque'],['id_tag','Atributo ID'],['label_tag','Atributo editable']].map(([k,label])=><TextField key={k} label={label} value={mapping[k]} disabled={busy} onChange={e=>{setMapping(p=>({...p,[k]:e.target.value}));reset();}}/>)}</Stack>
      <Typography variant="h6">2. Cambios de texto autorizados para evaluar</Typography>
      {changes.map((c,i)=><Stack key={i} direction={{xs:'column',sm:'row'}} spacing={1}>{[['id','ID'],['before','Valor anterior'],['after','Valor nuevo']].map(([k,label])=><TextField key={k} fullWidth label={label+' '+(i+1)} disabled={busy} value={c[k]} onChange={e=>{setChanges(prev=>prev.map((v,n)=>n===i?{...v,[k]:e.target.value}:v));reset();}}/>)}<Button disabled={busy||changes.length===1} onClick={()=>{setChanges(prev=>prev.filter((_,n)=>n!==i));reset();}}>Quitar</Button></Stack>)}
      <Button disabled={busy||changes.length>=100} onClick={()=>{setChanges(prev=>[...prev,{...empty}]);reset();}}>Agregar cambio</Button>
      <Button variant="contained" disabled={busy||!files.length||changes.some(c=>!c.id||!c.before||!c.after)} onClick={()=>run(false)}>Generar propuestas</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<Stack spacing={2}>
      <Typography variant="h6">3. Revisión individual ({report.proposals.length} propuestas)</Typography>
      {report.proposals.map(p=><Paper key={p.proposal_id} variant="outlined" sx={{p:2}}>
        <FormControlLabel control={<Checkbox disabled={busy} checked={approved.includes(p.proposal_id)} onChange={()=>{setApproved(prev=>prev.includes(p.proposal_id)?prev.filter(x=>x!==p.proposal_id):[...prev,p.proposal_id]);setDownloaded(false);}}/>} label={p.file+' · '+p.id+' · '+p.before+' → '+p.after}/>
        <Typography variant="caption" display="block">Bloque {p.block} · entidad {p.insert_handle}, atributo {p.attribute_handle} · posición {p.position.join(', ')} · versión {p.sha256.slice(0,12)}</Typography>
      </Paper>)}
      <Typography variant="h6">Casos no modificables / cobertura</Typography>
      {report.blockers.map((b,i)=><Typography key={i} variant="body2">{b.file}{b.id?' · '+b.id:''}: {labels[b.reason]||b.reason}{b.actual?' ('+b.actual+')':''}</Typography>)}
      {report.coverage.map((c,i)=><Typography key={i} variant="body2">{c.file}: {c.unkeyed_matching_blocks} bloques sin ID único, {c.matching_blocks_outside_modelspace} fuera de modelspace.</Typography>)}
      <Alert severity="info">{report.limitations.join(' ')}</Alert>
      <Button variant="contained" disabled={!approved.length||busy} onClick={()=>run(true)}>Descargar copias seleccionadas ({approved.length})</Button>
      {downloaded&&<Alert severity="success">ZIP generado con copias editables y registro de cambios. Los originales no se sobrescriben.</Alert>}
    </Stack>}
  </Stack>;
}
