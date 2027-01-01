import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,Chip,FormControlLabel,LinearProgress,Paper,Stack,Typography} from '@mui/material';

export default function IssueAssembly(){
  const [previous,setPrevious]=useState(null),[delta,setDelta]=useState(null),[review,setReview]=useState(null),[confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const reset=()=>{setReview(null);setConfirm(false);setError('');};
  async function run(action){
    setBusy(true);setError('');if(action==='preview'){setReview(null);setConfirm(false);}
    try{
      const form=new FormData();form.append('previous',previous);form.append('delta',delta);
      if(action==='export')form.append('confirmation_sha256',review.confirmation_sha256);
      const response=await fetch('/api/v1/issue-assembly/'+action,{method:'POST',body:form});
      if(!response.ok){const j=await response.json();throw new Error(typeof j.detail==='string'?j.detail:'No se pudo verificar la emisión.');}
      if(action==='preview')setReview(await response.json());
      else{const u=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=u;a.download='emision-documental-completa.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const labels={copied_unchanged:'Conservar exacta',included_delta:'Incluir nueva versión',retired_review_required:'Retiro a revisar'};
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Ensamblar paquete documental para revisión</Typography><Typography color="text.secondary">Une una emisión previa con su delta de reemisión anclada IFC. No redibuja ni sustituye archivos del usuario.</Typography></Box>
    <Alert severity="info">Conserva la emisión previa. Las láminas sin cambios se copian byte por byte, con su procedencia histórica; las nuevas o actualizadas se toman del delta verificado.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button variant="outlined" component="label" disabled={busy}>Emisión previa (ZIP)<input type="file" hidden accept=".zip" aria-label="ZIP de emisión previa" onChange={e=>{setPrevious(e.target.files[0]);reset();}}/></Button>
      {previous&&<Typography>{previous.name}</Typography>}
      <Button variant="outlined" component="label" disabled={busy}>Delta de reemisión (ZIP)<input type="file" hidden accept=".zip" aria-label="ZIP delta de reemisión" onChange={e=>{setDelta(e.target.files[0]);reset();}}/></Button>
      {delta&&<Typography>{delta.name}</Typography>}
      <Button variant="contained" disabled={!previous||!delta||busy} onClick={()=>run('preview')}>Verificar inventario y preparar paquete</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {review&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{review.project} · {review.previous_revision} → {review.current_revision}</Typography>
      <Typography>{review.active_sheets} láminas activas (par DXF/PDF por lámina)</Typography>
      {review.actions.map((a,i)=><Stack direction={{xs:'column',sm:'row'}} alignItems={{xs:'start',sm:'center'}} spacing={1} key={i}>
        <Chip label={labels[a.action]} color={a.action==='retired_review_required'?'warning':a.action==='included_delta'?'primary':'default'}/>
        <Typography>{a.level} · {a.discipline}{a.artifact_origin&&' · origen '+a.artifact_origin.revision}</Typography>
      </Stack>)}
      {review.actions.some(a=>a.action==='retired_review_required')&&<Alert severity="warning">Las láminas retiradas no se incluyen en el paquete activo. Conserva el archivo anterior y revisa su retiro explícitamente.</Alert>}
      <Alert severity="warning">{review.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox checked={confirm} disabled={busy} onChange={e=>setConfirm(e.target.checked)}/>} label="Confirmo el inventario documental y conservaré el historial; no es una aprobación profesional."/>
      <Button variant="contained" disabled={!confirm||busy} onClick={()=>run('export')}>Exportar paquete documental cotejado</Button>
    </Stack></Paper>}
  </Stack>;
}
