import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,Paper,Stack,TextField,Typography} from '@mui/material';
import {mappingCSV} from './guidedChangeSheetModel';
export default function GuidedChangeSheet({guide,busy,onEdited,onUse}){
 const [choices,setChoices]=useState(()=>guide.changes.map(()=>['']));const [checked,setChecked]=useState(false);
 function update(i,next){onEdited();setChecked(false);setChoices(v=>v.map((x,j)=>i===j?next:x));}
 let csv='',message='';try{csv=mappingCSV(guide,choices);}catch(e){message=e.message;}
 const total=choices.reduce((n,v)=>n+v.length,0);
 return <Paper variant="outlined" sx={{p:1.5}}><Stack spacing={1.5}>
  <Typography variant="subtitle1" fontWeight={700}>Vinculación guiada · selección explícita</Typography>
  <Alert severity="warning">Elige las láminas del registro actual que deban revisarse para cada cambio. No hay coincidencias automáticas. Sin vínculo declarado queda pendiente y bloqueará el expediente. La revisión se toma del registro exacto; no implica que el contenido sea correcto ni que el alcance esté completo.</Alert>
  {guide.changes.map((c,i)=><Box key={JSON.stringify([c.canonical_id,c.field])} sx={{p:1.5,border:1,borderColor:'divider',borderRadius:1}}><Stack spacing={1}>
   <Typography fontWeight={700}>{c.canonical_id} · {c.field}</Typography>
   <Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{c.old} → {c.new} ({c.unit})</Typography>
   {choices[i].map((v,j)=><Stack key={j} direction={{xs:'column',sm:'row'}} spacing={1}>
    <TextField select fullWidth SelectProps={{native:true}} InputLabelProps={{shrink:true}} label={`Lámina para cambio ${i+1} · vínculo ${j+1}`} value={v} disabled={busy} onChange={e=>update(i,choices[i].map((x,k)=>k===j?e.target.value:x))}>
      <option value="">Seleccionar explícitamente</option>{choices[i].length===1&&<option value="pending">Pendiente sin vínculo declarado</option>}
      {guide.sheets.map((s,k)=><option key={s.sheet_id} value={String(k)} disabled={choices[i].some((x,n)=>n!==j&&x===String(k))}>{s.sheet_id} · REV {s.revision} · {s.discipline}</option>)}
    </TextField>
    {choices[i].length>1&&<Button color="error" disabled={busy} onClick={()=>update(i,choices[i].filter((_,k)=>k!==j))}>Quitar vínculo {i+1}.{j+1}</Button>}
   </Stack>)}
   <Button size="small" variant="outlined" disabled={busy||total>=1000||choices[i].length>=guide.sheets.length||choices[i].includes('pending')||choices[i].includes('')} onClick={()=>update(i,[...choices[i],''])}>Añadir otra lámina al cambio {i+1}</Button>
  </Stack></Box>)}
  {!csv&&<Typography variant="caption" color="text.secondary">{message}</Typography>}
  <FormControlLabel label="Revisé los vínculos declarados y los pendientes sin vínculo del alcance actual. No declaro revisión de planos ni aprobación." control={<Checkbox checked={checked} disabled={!csv||busy} onChange={e=>{onEdited();setChecked(e.target.checked);}}/>}/>
  <Button variant="contained" disabled={!checked||!csv||busy} onClick={()=>onUse(csv)}>Usar mapeo guiado confirmado</Button>
 </Stack></Paper>;
}
