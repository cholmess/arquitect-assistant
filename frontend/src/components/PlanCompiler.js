import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
const disciplines=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','residuos','aguas_lluvias','incendios','otra'];
export default function PlanCompiler(){
  const [files,setFiles]=useState([]),[disc,setDisc]=useState({}),[levels,setLevels]=useState([{level:'Nivel 1',section_z:'1.2',band_bottom:'0',band_top:'3'}]),[scale,setScale]=useState(100),[paper,setPaper]=useState('A3'),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState(false);
  const valid=files.length>0&&files.every(f=>disc[f.name])&&Object.values(disc).includes('arquitectura')&&new Set(Object.values(disc)).size===files.length&&confirmed&&levels.every(l=>l.level.trim()&&[l.section_z,l.band_bottom,l.band_top].every(v=>v.trim()!==''&&Number.isFinite(Number(v)))&&Number(l.band_bottom)<Number(l.section_z)&&Number(l.section_z)<Number(l.band_top));
  async function generate(){
    setBusy(true);setError('');setDone(false);
    try{
      const f=new FormData();files.forEach(x=>f.append('files',x));
      f.append('manifest',JSON.stringify({levels:levels.map(l=>({...l,section_z:Number(l.section_z),band_bottom:Number(l.band_bottom),band_top:Number(l.band_top)})),scale,paper,disciplines:disc,confirm_common_coordinates:confirmed}));
      const r=await fetch('/api/v1/plan-compiler/generate',{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo generar el paquete.');}
      const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='planos-borrador.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);setDone(true);
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Stack spacing={3}>
    <Box><Typography variant="h4">Producción de planos desde modelos IFC</Typography><Typography color="text.secondary">Compila plantas editables por especialidad desde geometría existente: corte horizontal, proyección en banda, base de arquitectura y manifest de procedencia.</Typography></Box>
    <Alert severity="warning">Borradores documentales, no diseño de ingeniería ni aprobación. DXF en metros de proyecto, PDF A3/A2/A1 a escala nominal. No DWG. Los modelos deben compartir coordenadas; el solapamiento no comprueba registro. Los elementos no representados se enumeran en el manifiesto.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" variant="outlined" disabled={busy}>Cargar modelos IFC<input aria-label="Modelos IFC para planos" type="file" hidden multiple accept=".ifc" onChange={e=>{const fs=Array.from(e.target.files);setFiles(fs);setDisc(Object.fromEntries(fs.map(f=>[f.name,''])));setConfirmed(false);setDone(false);}}/></Button>
      {files.map((f,i)=><TextField key={i} select label={'Especialidad '+f.name} value={disc[f.name]||''} disabled={busy} onChange={e=>{setDisc(p=>({...p,[f.name]:e.target.value}));setConfirmed(false);setDone(false);}}>
        <MenuItem value="">Seleccionar</MenuItem>{disciplines.map(d=><MenuItem key={d} value={d}>{d}</MenuItem>)}
      </TextField>)}
      <FormControlLabel control={<Checkbox disabled={busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo que los IFC comparten las coordenadas del proyecto y que puedo usar su geometría."/>
      <Typography variant="h6">Niveles a producir (máximo ocho)</Typography>
      {levels.map((l,i)=><Paper key={i} variant="outlined" sx={{p:2}}><Stack spacing={2}>
        {Object.entries({level:'Nombre del nivel',section_z:'Corte arquitectura/estructura Z (m)',band_bottom:'Banda inferior Z (m)',band_top:'Banda superior Z (m)'}).map(([key,label])=><TextField key={key} label={label+' '+(i+1)} type={key==='level'?'text':'number'} inputProps={{step:'any'}} value={l[key]} disabled={busy} onChange={e=>setLevels(prev=>prev.map((v,n)=>n===i?{...v,[key]:e.target.value}:v))}/>)}
        <Button disabled={busy||levels.length===1} onClick={()=>setLevels(prev=>prev.filter((_,n)=>n!==i))}>Quitar nivel</Button>
      </Stack></Paper>)}
      <Button disabled={busy||levels.length>=8} onClick={()=>setLevels(prev=>[...prev,{level:'Nivel '+(prev.length+1),section_z:'',band_bottom:'',band_top:''}])}>Agregar nivel</Button>
      <TextField select label="Formato de lámina" value={paper} disabled={busy} onChange={e=>setPaper(e.target.value)}>{['A3','A2','A1'].map(n=><MenuItem key={n} value={n}>{n}</MenuItem>)}</TextField>
      <TextField select label="Escala" value={scale} disabled={busy} onChange={e=>setScale(Number(e.target.value))}>{[20,25,50,75,100,150,200,250,500].map(n=><MenuItem key={n} value={n}>1:{n}</MenuItem>)}</TextField>
      <Button variant="contained" disabled={!valid||busy} onClick={generate}>Generar paquete de planos PDF + DXF</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {done&&<Alert severity="success">ZIP generado. Abre los DXF editables y PDF; consulta manifest.json para omisiones, fuentes y alcance antes de revisar.</Alert>}
  </Stack>;
}
