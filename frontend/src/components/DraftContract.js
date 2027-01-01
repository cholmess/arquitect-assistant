import React,{useEffect,useState} from 'react';
import ChangeOrder from './ChangeOrder';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

const labels={new_sheet:'Nueva lámina',regenerate:'Regenerar',removed_sheet_review:'Baja declarada: revisar',retain_previous_sheet:'Conservar lámina anterior'};
export default function DraftContract(){
  const [spec,setSpec]=useState(null),[next,setNext]=useState(null),[review,setReview]=useState(null),[diff,setDiff]=useState(null),[image,setImage]=useState(''),[selection,setSelection]=useState(''),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  useEffect(()=>()=>{if(image)URL.revokeObjectURL(image);},[image]);
  function reset(){setReview(null);setDiff(null);setImage('');setSelection('');setConfirmed(false);setError('');}
  async function example(){
    setBusy(true);reset();try{
      const res=await fetch('/examples/document_contract.json');if(!res.ok)throw new Error('No se pudo cargar el ejemplo.');
      const data=await res.json();setSpec(new File([JSON.stringify(data)],'ejemplo-A.json',{type:'application/json'}));
      const variant=JSON.parse(JSON.stringify(data));variant.revision='B';variant.operations.find(o=>o.id==='ELE-003').points=[[2,2],[2,4.2],[8,4.2],[8,2]];
      setNext(new File([JSON.stringify(variant)],'ejemplo-B.json',{type:'application/json'}));
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  async function run(action,selected){
    setBusy(true);setError('');
    if(action==='preview'||action==='compare'){setConfirmed(false);setImage('');setDiff(null);setReview(null);}
    const form=new FormData();
    if(action==='compare'||action==='regenerate'){
      form.append('baseline',spec);form.append('current',next);
      if(action==='regenerate')form.append('confirmed_diff_sha256',diff.diff_sha256);
    }else{
      form.append('spec',spec);
      if(action==='generate'||action==='preview-sheet')form.append('confirmed_sha256',review.spec_sha256);
      if(action==='preview-sheet'){
        form.append('level',selected.level);form.append('discipline',selected.discipline);
      }
    }
    try{
      const res=await fetch('/api/v1/plan-compiler/contract/'+action,{method:'POST',body:form});
      if(!res.ok){const e=await res.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar el contrato.');}
      if(action==='preview'){const data=await res.json();setReview(data);setSelection('');}
      else if(action==='compare')setDiff(await res.json());
      else if(action==='preview-sheet')setImage(URL.createObjectURL(await res.blob()));
      else{const u=URL.createObjectURL(await res.blob()),a=document.createElement('a');a.href=u;a.download=action==='generate'?'planos-contrato-borrador.zip':'delta-docs-borrador.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Producción desde decisiones de diseño</Typography><Typography color="text.secondary">Contrato versionado de geometría, etiquetas, cotas y símbolos explícitos. Produce DXF con entidades editables y PDF vectorial; regenera solo láminas afectadas por una revisión.</Typography></Box>
    <Alert severity="warning">No dimensiona ni diseña instalaciones. Geometría y operaciones declaradas por autor; ejemplo sintético ilustrativo. Revisión profesional obligatoria.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button variant="outlined" onClick={example} disabled={busy}>Probar ejemplo sintético A → B</Button>
      <Button component="label" variant="outlined" disabled={busy}>Contrato base JSON<input type="file" accept=".json" hidden aria-label="Contrato base JSON" onChange={e=>{setSpec(e.target.files[0]||null);reset();}}/></Button>
      <Typography variant="body2">{spec?.name||'Sin contrato'}</Typography>
      <Button component="label" variant="outlined" disabled={busy}>Contrato nueva revisión (opcional)<input type="file" accept=".json" hidden aria-label="Contrato nueva revisión" onChange={e=>{setNext(e.target.files[0]||null);reset();}}/></Button>
      <Typography variant="body2">{next?.name||'Sin siguiente revisión'}</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
        <Button variant="contained" disabled={!spec||busy} onClick={()=>run('preview')}>Revisar operaciones y láminas</Button>
        <Button variant="contained" disabled={!spec||!next||busy} onClick={()=>run('compare')}>Comparar revisiones</Button>
      </Stack>
    </Stack></Paper>
    <ChangeOrder baseline={spec}/>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {review&&<Stack spacing={2}>
      <Typography variant="h6">{review.sheets.length} láminas · {review.operations.length} operaciones</Typography>
      <TextField select label="Vista previa de lámina" value={selection} disabled={busy} onChange={e=>{const i=e.target.value;setSelection(i);setImage('');if(i!=='')run('preview-sheet',review.sheets[Number(i)]);}}>
        <MenuItem value="">Seleccionar lámina</MenuItem>{review.sheets.map((s,i)=><MenuItem value={String(i)} key={i}>{s.level} · {s.discipline}</MenuItem>)}
      </TextField>
      {image&&<Box component="img" src={image} alt="Vista previa documental de lámina" sx={{width:'100%',border:'1px solid #ccc'}}/>}
      <Paper variant="outlined" sx={{p:2,maxHeight:300,overflow:'auto'}}>{review.operations.map(o=><Typography key={o.id} variant="body2">{o.id} · {o.level} · {o.discipline} · {o.kind} · {o.source_ref}</Typography>)}</Paper>
      <Alert severity="info">{review.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo estas operaciones como decisiones documentales a representar, no aprobación técnica."/>
      <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('generate')}>Generar todas las láminas PDF + DXF</Button>
    </Stack>}
    {diff&&<Stack spacing={2}>
      <Typography variant="h6">Revisión {diff.baseline_revision} → {diff.current_revision}</Typography>
      {diff.sheets.map((s,i)=><Paper variant="outlined" sx={{p:1}} key={i}><Typography>{s.level} · {s.discipline} · {labels[s.status]}</Typography></Paper>)}
      {diff.operation_changes.map(c=><Typography variant="body2" key={c.id}>{c.id} · {c.status} · {c.after?.source_ref||c.before?.source_ref}</Typography>)}
      <Alert severity="warning">{diff.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo el delta documental actual."/>
      <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('regenerate')}>Regenerar solo láminas afectadas</Button>
    </Stack>}
  </Stack>;
}
