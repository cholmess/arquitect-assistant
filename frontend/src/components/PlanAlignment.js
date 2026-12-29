import React, { useState } from 'react';
import { Alert, Box, Button, Chip, LinearProgress, MenuItem, Paper, Stack, TextField, Typography } from '@mui/material';

const asImage = png => `data:image/png;base64,${png}`;
const download = (href, filename) => {const a = document.createElement('a'); a.href=href; a.download=filename; a.click();};

function AnchoredPage({ title, preview, points, onPoints, disabled }) {
  const place = event => {
    if (disabled || points.length >= 3) return;
    const r = event.currentTarget.getBoundingClientRect();
    const clamp = v => Math.max(0, Math.min(1,v));
    onPoints([...points, [clamp((event.clientX-r.left)/r.width),clamp((event.clientY-r.top)/r.height)]]);
  };
  return <Stack spacing={1} sx={{ flex:1,minWidth:0 }}>
    <Typography fontWeight={600}>{title}</Typography>
    <Typography variant="caption">{points.length}/3 puntos marcados. Usa esquinas o cruces de ejes separados.</Typography>
    <Box sx={{position:'relative',width:'100%',border:'1px solid',borderColor:'divider',lineHeight:0}}>
      <Box component="img" src={asImage(preview.png_base64)} alt={`Vista ${title}`} onClick={place} sx={{width:'100%',display:'block',cursor:disabled?'default':'crosshair'}} />
      {points.map(([x,y],i)=><Box key={i} sx={{position:'absolute',left:`${x*100}%`,top:`${y*100}%`,transform:'translate(-50%,-50%)',pointerEvents:'none',width:22,height:22,borderRadius:'50%',backgroundColor:'#d32f2f',color:'white',display:'grid',placeItems:'center',fontWeight:700,fontSize:12,lineHeight:1,border:'1px solid white'}}>{i+1}</Box>)}
    </Box>
    <Button size="small" disabled={disabled||!points.length} onClick={()=>onPoints(points.slice(0,-1))}>Quitar último punto</Button>
    {points.map(([x,y],i)=><Typography key={i} variant="caption">Punto {i+1}: {(x*100).toFixed(2)}%, {(y*100).toFixed(2)}%</Typography>)}
  </Stack>;
}

export default function PlanAlignment({ files, pages }) {
  const [base,setBase]=useState(''); const [moving,setMoving]=useState('');
  const [previews,setPreviews]=useState(null); const [basePoints,setBasePoints]=useState([]); const [movingPoints,setMovingPoints]=useState([]);
  const [result,setResult]=useState(null); const [error,setError]=useState(''); const [busy,setBusy]=useState(false);
  const reset=()=>{setPreviews(null);setResult(null);setBasePoints([]);setMovingPoints([]);setError('');};
  const fileFor=p=>files.find(x=>x.file.name===p.file)?.file;
  const label=p=>`${p.file} · pág. ${p.page} · ${p.effective_sheet_code||'sin código'}`;
  async function post(endpoint,form) {
    const res=await fetch(`/api/v1/coordination/alignment/${endpoint}`,{method:'POST',body:form});
    const data=await res.json();
    if(!res.ok) throw new Error(typeof data.detail==='string'?data.detail:'No se pudo procesar el plano.');
    return data;
  }
  async function load() {
    reset();setBusy(true);
    try {
      const get=async p=>{const f=new FormData();f.append('file',fileFor(p));f.append('page',String(p.page));const data=await post('preview',f);
        if(data.file_sha256!==p.file_sha256) throw new Error('El PDF no coincide con el revisado. Vuelve a revisar el paquete.');
        return data;};
      const [a,b]=await Promise.all([get(pages[Number(base)]),get(pages[Number(moving)])]);
      setPreviews({a,b});
    } catch(e){setError(e.message);} finally{setBusy(false);}
  }
  async function align() {
    setBusy(true);setResult(null);setError('');
    try {
      const a=pages[Number(base)],b=pages[Number(moving)];
      const form=new FormData();form.append('base',fileFor(a));form.append('moving',fileFor(b));form.append('manifest',JSON.stringify({base_page:a.page,moving_page:b.page,base_fingerprint:previews.a.fingerprint,moving_fingerprint:previews.b.fingerprint,base_anchors:basePoints,moving_anchors:movingPoints}));
      setResult(await post('overlay',form));
    } catch(e){setError(e.message);} finally{setBusy(false);}
  }
  const selected=base!==''&&moving!==''&&base!==moving;
  return <Paper variant="outlined" sx={{p:3}}><Stack spacing={2}>
    <Typography variant="h6">4. Superposición de planos</Typography>
    <Alert severity="info">Selecciona hojas que representen el mismo nivel y vista. Marca dos puntos comunes separados y un tercer punto fuera de esa línea, en el mismo orden. El tercer punto valida el encaje local; si no coincide, no se muestra una superposición. No detecta interferencias automáticamente.</Alert>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
      <TextField select fullWidth label="Plano base (azul)" value={base} disabled={busy} onChange={e=>{setBase(e.target.value);reset();}}>{pages.map((p,i)=><MenuItem key={i} value={String(i)}>{label(p)}</MenuItem>)}</TextField>
      <TextField select fullWidth label="Especialidad a comparar (naranja)" value={moving} disabled={busy} onChange={e=>{setMoving(e.target.value);reset();}}>{pages.map((p,i)=><MenuItem key={i} value={String(i)}>{label(p)}</MenuItem>)}</TextField>
    </Stack>
    <Button variant="outlined" disabled={!selected||busy} onClick={load}>Preparar vistas</Button>
    {error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress />}
    {previews&&<>
      <Stack direction={{xs:'column',md:'row'}} spacing={2} alignItems="flex-start">
        <AnchoredPage title="Base" preview={previews.a} points={basePoints} disabled={busy} onPoints={p=>{setBasePoints(p);setResult(null);}}/>
        <AnchoredPage title="Especialidad" preview={previews.b} points={movingPoints} disabled={busy} onPoints={p=>{setMovingPoints(p);setResult(null);}}/>
      </Stack>
      <Button variant="contained" disabled={busy||basePoints.length!==3||movingPoints.length!==3} onClick={align}>Comprobar alineación y superponer</Button>
    </>}
    {result&&<Stack spacing={2}>
      <Stack direction="row" spacing={1}><Chip label={`Error local: ${result.residual_px} px`}/><Chip label={`Tolerancia: ${result.tolerance_px} px`}/></Stack>
      {result.status==='alignment_rejected'?<Alert severity="warning">{result.reason} No se generó vista alineada.</Alert>:<>
        <Alert severity="success">Los tres puntos son compatibles con la transformación visual. Inspecciona el resto del plano antes de sacar conclusiones.</Alert>
        <Box component="img" src={asImage(result.png_base64)} alt="Superposición visual de plano base azul y especialidad naranja" sx={{width:'100%',border:'1px solid',borderColor:'divider'}}/>
        <Button variant="outlined" onClick={()=>download(asImage(result.png_base64),'superposicion.png')}>Guardar imagen de comparación</Button>
        <Button variant="outlined" onClick={()=>{const {png_base64,...evidence}=result; const url=URL.createObjectURL(new Blob([JSON.stringify(evidence,null,2)],{type:'application/json'}));download(url,'alineacion-evidencia.json');setTimeout(()=>URL.revokeObjectURL(url),1000);}}>Guardar datos de alineación</Button>
      </>}
      <Alert severity="warning">{result.limitations.join(' ')}</Alert>
    </Stack>}
  </Stack></Paper>;
}
