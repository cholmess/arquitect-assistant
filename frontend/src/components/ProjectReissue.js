import React,{useState} from 'react';
import {Link} from 'react-router-dom';
import {Accordion,AccordionDetails,AccordionSummary,Alert,Box,Button,Checkbox,Chip,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';

export default function ProjectReissue(){
  const [previous,setPrevious]=useState(null),[baseline,setBaseline]=useState(null),[current,setCurrent]=useState(null),[info,setInfo]=useState(null),[config,setConfig]=useState(''),[revision,setRevision]=useState(''),[result,setResult]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(''),[error,setError]=useState('');
  const clearReview=()=>{setResult(null);setConfirmed(false);setError('');};
  const clearProject=()=>{setInfo(null);setBaseline(null);setCurrent(null);setConfig('');setRevision('');clearReview();};
  async function run(action){
    setBusy(action);setError('');if(action==='inspect')clearProject();if(action==='preview')clearReview();
    try{
      const form=new FormData();form.append('previous',previous);
      if(action!=='inspect'){
        JSON.parse(config);form.append('baseline',baseline);form.append('current',current);form.append('config',config);form.append('revision',revision);
      }
      if(action==='export')form.append('confirmation_sha256',result.confirmation_sha256);
      const r=await fetch('/api/v1/project-reissue/'+action,{method:'POST',body:form});
      if(!r.ok){const j=await r.json();throw new Error(typeof j.detail==='string'?j.detail:'No se pudo procesar la emisión.');}
      if(action==='inspect'){
        const i=await r.json();setInfo(i);setConfig(JSON.stringify(i.config,null,2));
        setRevision(/^[A-Y]$/.test(i.revision)?String.fromCharCode(i.revision.charCodeAt(0)+1):'');
      }else if(action==='preview')setResult(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='proyecto-emision-completa.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy('');}
  }
  const review=result?.review;
  return <Stack spacing={3}>
    <Box sx={{p:{xs:2,sm:4},borderRadius:3,bgcolor:'#102b47',color:'white'}}><Typography variant="overline" sx={{letterSpacing:2}}>Espacio de producción documental</Typography><Typography variant="h4" gutterBottom>Actualiza un proyecto sin repetir el trabajo</Typography><Typography sx={{color:'#c7d8e9',maxWidth:720}}>Parte de las decisiones documentales de una emisión IFC anterior. Detecta cambios, reaplica reglas aprobadas previamente como propuestas y reúne el paquete documental del alcance declarado, con evidencia por lámina y revisión profesional pendiente.</Typography></Box>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">1. Abre la emisión anterior</Typography>
      <Typography color="text.secondary">Carga el ZIP de producción por anclajes, cuadro resuelto o una emisión completa ya ensamblada. No necesitas extraer archivos JSON ni crear un delta manual.</Typography>
      <Button component="label" variant="outlined" disabled={!!busy}>Cargar emisión anterior<input type="file" hidden accept=".zip" aria-label="Paquete previo del proyecto" onChange={e=>{setPrevious(e.target.files[0]);clearProject();}}/></Button>
      {previous&&<Typography>{previous.name}</Typography>}
      <Button variant="contained" disabled={!previous||!!busy} onClick={()=>run('inspect')}>Abrir proyecto desde emisión</Button>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button component={Link} to="/anclajes">Crear primera emisión IFC</Button><Button component={Link} to="/cad-base">Trabajar desde CAD 2D</Button></Stack>
    </Stack></Paper>
    {info&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{info.project} · Revisión {info.revision}</Typography>
      <Typography>{info.sheets.length} láminas con inventario cotejado · Fuente IFC requerida: {info.source_file}</Typography><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 fuente previa: {info.source_sha256}</Typography>
      <Box sx={{display:'flex',gap:1,flexWrap:'wrap'}}>{info.sheets.map(s=><Chip key={s.level+'-'+s.discipline} label={s.level+' · '+s.discipline+' · origen '+s.artifact_origin.revision} size="small"/>)}</Box>
      <Typography variant="h6">2. Carga fuente original y versión actual</Typography>
      <Button component="label" variant="outlined" disabled={!!busy}>IFC original<input type="file" hidden accept=".ifc" aria-label="IFC original del proyecto" onChange={e=>{setBaseline(e.target.files[0]);clearReview();}}/></Button>
      {baseline&&<Typography>{baseline.name}</Typography>}
      <Button component="label" variant="outlined" disabled={!!busy}>IFC actual<input type="file" hidden accept=".ifc" aria-label="IFC revisado del proyecto" onChange={e=>{setCurrent(e.target.files[0]);clearReview();}}/></Button>
      {current&&<Typography>{current.name}</Typography>}
      <TextField label="Revisión de nueva emisión" value={revision} disabled={!!busy} onChange={e=>{setRevision(e.target.value);clearReview();}}/>
      <Accordion disableGutters><AccordionSummary expandIcon={<span>▾</span>}><Typography>Configuración de niveles (heredada de la emisión anterior)</Typography></AccordionSummary><AccordionDetails><TextField fullWidth label="Niveles y cortes actuales" value={config} multiline minRows={4} maxRows={14} disabled={!!busy} onChange={e=>{setConfig(e.target.value);clearReview();}}/></AccordionDetails></Accordion>
      <Button variant="contained" disabled={!baseline||!current||!revision.trim()||!!busy} onClick={()=>run('preview')}>Revisar impacto y preparar nueva emisión</Button>
    </Stack></Paper>}
    {busy&&<Box><LinearProgress/><Typography variant="caption">{busy==='inspect'?'Verificando inventario y huellas…':busy==='preview'?'Extrayendo geometría y comparando decisiones; un IFC grande puede tardar más de un minuto.':'Recalculando y generando únicamente las láminas afectadas…'}</Typography></Box>}{error&&<Alert severity="error">{error}</Alert>}
    {result&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">3. Revisa y confirma · {result.previous_revision} → {result.current_revision}</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>{Object.entries({retained:'Conservar',regenerate:'Regenerar',new:'Nuevas',retired_review:'Retiro pendiente'}).map(([k,label])=><Chip key={k} label={result.counts[k]+' '+label} color={k==='retired_review'&&result.counts[k]?'warning':k==='regenerate'?'primary':'default'}/>)}</Stack>
      <Typography>{review.counts.baseline_placements} colocaciones anteriores · {review.counts.current_placements} actuales</Typography>
      {review.sheet_delta.map(s=><Typography key={s.level+'-'+s.discipline}>{s.level} · {s.discipline} · {({keep_prior:'Conservar exacta',regenerate:'Regenerar',new:'Nueva',not_reissued:'Retiro a revisar'})[s.status]}</Typography>)}
      <Typography variant="subtitle2">Cambios de recintos y pendientes</Typography>
      <Box sx={{maxHeight:250,overflow:'auto'}}>{review.changes.filter(c=>c.status!=='unchanged').map((c,i)=><Typography key={i} variant="body2">{c.identity.join(' · ')} · {c.status} · {c.fields?.join(', ')}</Typography>)}
        {review.unresolved_selections.map((s,i)=><Typography color="error" key={'u'+i}>{s.rule} · {s.reason}</Typography>)}
        {review.current_proposal?.blocked.map((b,i)=><Typography color="error" key={'b'+i}>{b.guid} · {b.reason}</Typography>)}</Box>
      {review.sheet_revision_conflicts?.length>0&&<Alert severity="error">{review.sheet_revision_conflicts.map(s=>s.sheet_id+' ('+s.revision+')').join(', ')}: cambió el contenido sin nueva revisión individual. Actualiza el registro y vuelve a revisar.</Alert>}
      {review.sheet_revision_conflicts?.length>0&&<Button onClick={()=>{const cfg=JSON.parse(config);const k=new Set(review.sheet_revision_conflicts.map(s=>s.level+'|'+s.discipline));cfg.sheet_profile.sheets=cfg.sheet_profile.sheets.map(s=>k.has(s.level+'|'+s.discipline)?{...s,revision}:s);setConfig(JSON.stringify(cfg,null,2));clearReview();}}>Proponer revisión {revision} únicamente a láminas cambiadas</Button>}
      <Alert severity={review.can_export?'warning':'error'}>{review.can_export?result.limitations.join(' '):'Corrige todas las selecciones o colocaciones no resueltas antes de emitir. Los recintos nuevos no reciben reglas automáticamente.'}</Alert>
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={!!busy||!review.can_export} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo el impacto y el paquete documental; conservaré la emisión anterior y revisaré profesionalmente."/>
      <Button variant="contained" disabled={!confirmed||!review.can_export||!!busy} onClick={()=>run('export')}>Generar paquete de revisión del alcance declarado</Button>
    </Stack></Paper>}
  </Stack>;
}
