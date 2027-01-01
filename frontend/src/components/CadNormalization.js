import React,{useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,Typography} from '@mui/material';

export default function CadNormalization(){
  const [file,setFile]=useState(null),[report,setReport]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  function reset(){setReport(null);setConfirmed(false);setError('');}
  async function run(action){
    setBusy(true);setError('');if(action==='preview')reset();
    try{
      const f=new FormData();f.append('file',file);if(action==='export')f.append('confirmation_sha256',report.confirmation_sha256);
      const r=await fetch('/api/v1/cad-base/normalize/'+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo verificar el DXF.');}
      if(action==='preview')setReport(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='normalizacion-cad-verificada.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Preflight de normalización CAD</Typography><Typography color="text.secondary">Solo para DXF de texto rechazados por metadatos huérfanos específicos. No repara geometría, tablas, layouts ni dibujos corruptos.</Typography></Box>
    <Alert severity="warning">La copia puede perder metadatos no gráficos obsoletos que usa software propietario. Se exige verificación de huellas gráficas y se conserva el DXF original sin cambios.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" variant="outlined" disabled={busy}>Cargar DXF original<input hidden type="file" accept=".dxf" aria-label="DXF para normalización" onChange={e=>{setFile(e.target.files[0]);reset();}}/></Button>
      {file&&<Typography>{file.name}</Typography>}
      <Button variant="contained" disabled={!file||busy} onClick={()=>run('preview')}>Auditar metadatos sin modificar original</Button>
      {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
      {report&&<Stack spacing={2}>
        <Typography variant="h6">{report.original_graphical_entities_verified} entidades gráficas verificadas</Typography>
        {report.status==='already_strict'?<Alert severity="success">El DXF no requiere normalización; usa el original.</Alert>:<>
          <Typography>{report.changes.length} correcciones de metadatos propuestas · {report.removed_bytes} bytes</Typography>
          <Box sx={{maxHeight:300,overflow:'auto'}}>{report.changes.map((c,i)=><Typography variant="body2" key={i}>{c.kind==='remove_invalid_dictionary_key'?'Diccionario: '+c.key:'IDBUFFER huérfano'} · handle {c.handle}</Typography>)}</Box>
          <Alert severity="warning">{report.limitations.join(' ')}</Alert>
          <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo la eliminación de los metadatos listados y conservaré el archivo original."/>
          <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export')}>Exportar original, copia normalizada y auditoría</Button>
          <Typography variant="caption">Extrae normalizado/base.dxf del ZIP y comprueba apertura en CAD antes de usarlo.</Typography>
        </>}
        <Button component={Link} to="/cad-anotaciones">Continuar con overlay separado de anotaciones</Button>
      </Stack>}
    </Stack></Paper>
  </Stack>;
}
