import React,{useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';

export default function AnchorRevision(){
  const [baseline,setBaseline]=useState(null),[current,setCurrent]=useState(null),[recipe,setRecipe]=useState(null),[config,setConfig]=useState(''),[revision,setRevision]=useState('B'),[proposal,setProposal]=useState(null),[confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const reset=()=>{setProposal(null);setConfirm(false);setError('');};
  async function loadRecipe(file){
    reset();setRecipe(null);setConfig('');
    try{if(!file||file.size>2*1024*1024)throw new Error('Receta máxima 2 MB.');const r=JSON.parse(await file.text());if(r.schema!=='anchor-reissue-recipe/v1'||!r.config)throw new Error('Receta de reemisión inválida.');setRecipe(file);setConfig(JSON.stringify(r.config,null,2));}
    catch(e){setError(e.message);}
  }
  async function run(action){
    setBusy(true);setError('');if(action==='preview'){setProposal(null);setConfirm(false);}
    try{
      JSON.parse(config);
      const f=new FormData();f.append('baseline',baseline);f.append('current',current);f.append('recipe',recipe);f.append('config',config);f.append('revision',revision);
      if(action==='export')f.append('confirmation_sha256',proposal.confirmation_sha256);
      const r=await fetch('/api/v1/anchor-revision/'+action,{method:'POST',body:f});
      if(!r.ok){const j=await r.json();throw new Error(typeof j.detail==='string'?j.detail:'No se pudo verificar la revisión.');}
      if(action==='preview')setProposal(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='reemision-documental.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Reemisión por revisión de geometría</Typography><Typography color="text.secondary">Utiliza reissue-recipe.json del paquete de anclajes o cuadro (sin filas pendientes), la fuente original y la nueva versión para volver a proponer las mismas decisiones documentales.</Typography></Box>
    <Alert severity="warning">Conserva el paquete anterior. El delta IFC compara el contenido documental extraído, no todo el contenido del modelo. Los recintos nuevos no reciben reglas automáticamente; faltantes y posiciones bloqueadas detienen la emisión. Revisa todos los cambios. No es aprobación profesional.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" disabled={busy}>Receta del paquete anterior<input hidden type="file" accept=".json" aria-label="Receta de reemisión anterior" onChange={e=>loadRecipe(e.target.files[0])}/></Button>
      {recipe&&<Typography>{recipe.name}</Typography>}
      <Button component="label" disabled={busy}>Fuente original<input hidden type="file" accept=".ifc,.dxf" aria-label="Fuente original de reemisión" onChange={e=>{setBaseline(e.target.files[0]);reset();}}/></Button>
      {baseline&&<Typography>{baseline.name}</Typography>}
      <Button component="label" disabled={busy}>Fuente actualizada<input hidden type="file" accept=".ifc,.dxf" aria-label="Fuente actualizada de reemisión" onChange={e=>{setCurrent(e.target.files[0]);reset();}}/></Button>
      {current&&<Typography>{current.name}</Typography>}
      <TextField label="Nueva revisión" value={revision} disabled={busy} onChange={e=>{setRevision(e.target.value);reset();}}/>
      <TextField label="Configuración de niveles/capas actual" value={config} multiline minRows={3} maxRows={12} disabled={busy} onChange={e=>{setConfig(e.target.value);reset();}}/>
      <Button variant="contained" disabled={!baseline||!current||!recipe||!revision.trim()||!config||busy} onClick={()=>run('preview')}>Comparar fuente y reproponer</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {proposal&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{proposal.counts.baseline_placements} anteriores · {proposal.counts.current_placements} propuestas actuales</Typography>
      <Typography>Identidades: {proposal.changes.filter(c=>c.status==='changed').length} cambiadas · {proposal.changes.filter(c=>c.status==='new_unselected').length} nuevas sin selección · {proposal.unresolved_selections.length} selecciones no resueltas</Typography>
      <Box sx={{maxHeight:300,overflow:'auto'}}>{proposal.changes.filter(c=>c.status!=='unchanged').map((c,i)=><Typography key={i} variant="body2">{c.identity.join(' · ')} · {c.status} {c.fields?.join(', ')} {c.before?.position_m?.join(', ')} → {c.after?.position_m?.join(', ')}</Typography>)}</Box>
      {proposal.current_proposal?.blocked.map((b,i)=><Typography key={i} color="error">{b.guid} · {b.reason}</Typography>)}
      <Typography variant="h6">Impacto en láminas</Typography>
      {proposal.sheet_delta.map((s,i)=><Typography key={i}>{s.level} · {s.discipline} · {({new:'nueva',regenerate:'regenerar',keep_prior:'conservar versión anterior',not_reissued:'no reemitida: revisar'})[s.status]}</Typography>)}
      {proposal.sheet_revision_conflicts?.length>0&&<Alert severity="error">{proposal.sheet_revision_conflicts.map(s=>s.sheet_id+' ('+s.revision+')').join(', ')}: cambió contenido con revisión individual sin actualizar.</Alert>}
      {proposal.sheet_revision_conflicts?.length>0&&<Button onClick={()=>{const cfg=JSON.parse(config);const k=new Set(proposal.sheet_revision_conflicts.map(s=>s.level+'|'+s.discipline));cfg.sheet_profile.sheets=cfg.sheet_profile.sheets.map(s=>k.has(s.level+'|'+s.discipline)?{...s,revision}:s);setConfig(JSON.stringify(cfg,null,2));reset();}}>Proponer revisión {revision} para láminas cambiadas</Button>}
      <Alert severity={proposal.can_export?'warning':'error'}>{proposal.can_export?'Se conserva la emisión anterior de láminas no afectadas; sus metadatos y huellas siguen siendo los de la fuente anterior.':'No se permite emitir mientras existan selecciones o colocaciones no resueltas.'}</Alert>
      <FormControlLabel control={<Checkbox checked={confirm} disabled={busy||!proposal.can_export} onChange={e=>setConfirm(e.target.checked)}/>} label="Confirmo los cambios documentales propuestos y conservaré las láminas anteriores no afectadas."/>
      <Button variant="contained" disabled={!confirm||!proposal.can_export||busy} onClick={()=>run('export')}>Exportar reemisión revisada</Button>
      <Button component={Link} to="/emision">Siguiente: ensamblar paquete IFC para revisión</Button>
    </Stack></Paper>}
  </Stack>;
}
