import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Chip,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
import DeclaredName,{useSigned} from './DeclaredName';
import {readFile} from './dossierModel';
import {localCivilDate,STATUS_LABELS} from './dossierReportModel';
import {createGraph,deriveDependencies,addDependency,removeDependency,discardConfirmation,confirmDependencies,importGraph,exportGraph,MAX_GRAPH_BYTES} from './dependencyGraphModel';

function download(text){
 const url=URL.createObjectURL(new Blob([text],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='dependencias-expediente.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export default function DossierDependencies({dossier,asOf=localCivilDate(),initialGraph=null,onGraphChange=null,durable=false,externalBusy=false,focusItemId=null}){
 const signed=useSigned(),[graph,setGraph]=useState(()=>initialGraph?.projectId===dossier.project.id&&initialGraph?.projectCreatedAt===dossier.project.createdAt?initialGraph:createGraph(dossier));
 const [computed,setComputed]=useState(null),[downstream,setDownstream]=useState(''),[prerequisite,setPrerequisite]=useState(''),[actor,setActor]=useState(signed),[reason,setReason]=useState('');
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const source=useRef(dossier),current=useRef(graph),running=useRef(false),mounted=useRef(true);
 source.current=dossier;current.current=graph;
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 const belongs=graph.projectId===dossier.project.id&&graph.projectCreatedAt===dossier.project.createdAt;
 useEffect(()=>{
  if(!belongs){setGraph(createGraph(dossier));setDownstream('');setPrerequisite('');setActor(signed);setReason('');setError('');setNotice('');}
 },[belongs,dossier,signed]);
 useEffect(()=>{
  let active=true;if(belongs)deriveDependencies(graph,dossier,asOf).then(report=>{if(active)setComputed({graph,dossier,asOf,report});}).catch(e=>{if(active){setComputed({graph,dossier,asOf,report:null});setError(e.message);}});
  return()=>{active=false;};
 },[graph,dossier,asOf,belongs]);
 const report=computed?.graph===graph&&computed?.dossier===dossier&&computed?.asOf===asOf&&belongs?computed.report:null;
 const calculating=belongs&&(!computed||computed.graph!==graph||computed.dossier!==dossier||computed.asOf!==asOf);
 const focusHandled=useRef(null);
 useEffect(()=>{if(focusItemId&&focusHandled.current!==focusItemId&&report?.rows.some(r=>r.id===focusItemId)){focusHandled.current=focusItemId;const target=document.getElementById('dependency-item-'+focusItemId);target?.focus();target?.scrollIntoView?.({block:'nearest'});}},[focusItemId,report]);
 const active=dossier.items.filter(i=>!i.archived),items=new Map(dossier.items.map(i=>[i.id,i])),label=id=>items.get(id)?.title||id;
 const editable=!dossier.project.archivedAt&&belongs,disabled=busy||externalBusy||!editable,declared=actor.trim()&&reason.trim(),canEdit=!disabled&&declared;
 async function operation(fn,message,{write=true,journal=null}={}){
  if(running.current||!belongs)return;running.current=true;setBusy(true);setError('');setNotice('');
  const d=source.current,g=current.current;
  try{
   const value=await fn(g,d);
   if(!mounted.current||source.current!==d||current.current!==g)throw new Error('El expediente o grafo cambió durante la operación. Vuelve a revisar.');
   if(write){const result=onGraphChange?.(value,journal?journal(value):null);const committed=result&&typeof result.then==='function'?await result:result;const next=durable?committed:value;if(!next)throw new Error('No se guardó el grafo.');if(!mounted.current)return;current.current=next;setGraph(next);}else download(value);
   setNotice(message);
  }catch(e){if(mounted.current)setError(e.message);}
  finally{running.current=false;if(mounted.current)setBusy(false);}
 }
 const event=(kind,payload,at)=>({kind,payload,at,actor:actor.trim(),note:reason.trim()});
 const edit=(fn,journal)=>operation(fn,signed?'Decisión guardada en la oficina.':durable?'Decisión guardada en cartera v2.':'Decisión registrada en el grafo de sesión.',{journal});
 const add=()=>edit((g,d)=>addDependency(g,d,downstream,prerequisite,actor.trim(),reason.trim()),g=>event('graph_add',{downstream,prerequisite},g.edges.at(-1).at));
 const remove=e=>edit((g,d)=>removeDependency(g,d,e.downstream,e.prerequisite,actor.trim(),reason.trim()),g=>event('graph_remove',{downstream:e.downstream,prerequisite:e.prerequisite},g.scopeMarks.find(m=>m.itemId===e.downstream).at));
 async function intake(file){
  if(!file)return;
  if(!editable||externalBusy||file.size>MAX_GRAPH_BYTES){setError('Importación no disponible o archivo mayor a 1 MB.');return;}
  if(durable&&!declared){setError('Indica responsable y justificación antes de migrar un grafo.');return;}
  if(durable&&(graph.edges.length||graph.scopeMarks.length||graph.confirmations.length)){setError('El historial se conserva: no se reemplaza un grafo existente.');return;}
  if(graph.edges.length||graph.scopeMarks.length||graph.confirmations.length){if(!window.confirm('¿Reemplazar el grafo de sesión por el archivo importado? Exporta primero si necesitas conservarlo.'))return;}
  await operation(async(g,d)=>importGraph(await readFile(file,true),d),durable?'Grafo migrado; sus confirmaciones previas quedan históricas y requieren nueva declaración.':'Grafo importado. Se recalculó su vigencia respecto del expediente actual.',{journal:g=>event('graph_migrate',{legacyGraph:g},new Date().toISOString())});
 }
 return <Stack spacing={2}>
  <Box><Typography component="h2" variant="h5" fontWeight={700}>Dependencias entre entregables</Typography><Typography variant="body2" color="text.secondary">Declara qué documento necesita a otro antes de considerarse preparado. No inferimos dependencias ni modificamos las revisiones del expediente.</Typography></Box>
  <Alert severity="info">{signed?'Se guarda en el proyecto de la oficina, con su historial.':durable?'Grafo guardado en la cartera local v2 con historial de decisiones. Exporta la cartera completa como respaldo.':'Grafo independiente de esta sesión. Exporta el JSON para conservarlo y volver a importarlo.'} La preparación aquí es documental, relativa únicamente a las dependencias declaradas. No certifica ingeniería, aprobación externa, autenticidad ni un programa de obra.</Alert>
  {error&&<Alert severity="error">{error}</Alert>}{notice&&<Alert severity="success">{notice}</Alert>}
  <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
   <Button variant="outlined" disabled={busy||!belongs} onClick={()=>operation(exportGraph,'Grafo exportado.',{write:false})}>Exportar grafo JSON</Button>
   <Button variant="outlined" component="label" disabled={disabled}>Importar grafo JSON<input aria-label="Importar grafo JSON" type="file" accept=".json,application/json" hidden disabled={disabled} onChange={e=>{const f=e.target.files?.[0];e.target.value='';intake(f);}}/></Button>
  </Stack>
  <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
   <Typography variant="h6">Declarar dependencia</Typography>
   <TextField select fullWidth label="Entregable dependiente" value={active.some(i=>i.id===downstream)?downstream:''} disabled={disabled} onChange={e=>setDownstream(e.target.value)}>{active.map(i=><MenuItem value={i.id} key={i.id}>{i.title} · {i.id}</MenuItem>)}</TextField>
   <TextField select fullWidth label="Prerrequisito" value={active.some(i=>i.id===prerequisite)?prerequisite:''} disabled={disabled} onChange={e=>setPrerequisite(e.target.value)}>{active.filter(i=>i.id!==downstream).map(i=><MenuItem value={i.id} key={i.id}>{i.title} · {i.id}</MenuItem>)}</TextField>
   <DeclaredName label="Nombre declarado" value={actor} disabled={disabled} onChange={e=>setActor(e.target.value)} inputProps={{maxLength:120}}/>
   <TextField label="Justificación de la acción" multiline minRows={2} value={reason} disabled={disabled} onChange={e=>setReason(e.target.value)} inputProps={{maxLength:1000}}/>
   <Button variant="contained" disabled={!canEdit||!active.some(i=>i.id===downstream)||!active.some(i=>i.id===prerequisite)||downstream===prerequisite} onClick={add}>Agregar dependencia</Button>
  </Stack></Paper>
  {graph.edges.length>0&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
   <Typography variant="h6">Relaciones declaradas ({graph.edges.length})</Typography>
   {graph.edges.map(e=><Box key={e.sequence} sx={{borderBottom:1,borderColor:'divider',pb:1,overflowWrap:'anywhere'}}>
    <Typography fontWeight={600}>{label(e.prerequisite)} → {label(e.downstream)}</Typography>
    <Typography variant="caption" display="block">{e.actor} · {e.at} · {e.reason}</Typography>
    <Button size="small" disabled={!canEdit} onClick={()=>remove(e)}>Retirar relación</Button>
   </Box>)}
  </Stack></Paper>}
  {calculating&&<LinearProgress aria-label="Recalculando dependencias"/>}
  {report&&<>
   <Typography variant="h6">Preparación vigente: {report.ready}/{report.rows.length} documentos vinculados</Typography>
   {!report.rows.length&&<Alert severity="info">No hay relaciones declaradas. Esto no significa que el expediente esté completo ni que sus documentos sean independientes.</Alert>}
   {report.priorities.length>0&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
    <Typography variant="h6">Qué resolver primero</Typography>
    <Typography variant="caption">Orden: fecha declarada más próxima dentro de los documentos afectados; después cantidad de dependientes bloqueados. No calculamos duración, holgura ni camino crítico de obra.</Typography>
    {report.priorities.map(p=><Box key={p.id}><Typography fontWeight={600}>{p.title} · {p.owner||'Sin responsable'}</Typography>
     <Typography variant="body2">{p.reason} · {p.blocked.length} dependiente(s) bloqueado(s) · fecha declarada más próxima: {p.earliestDeclaredDue||'Sin fecha'}</Typography>
     {p.blocked.length>0&&<Typography variant="caption" display="block">Impacto: {p.blocked.map(label).join(' · ')}</Typography>}</Box>)}
   </Stack></Paper>}
   {report.dateConflicts.length>0&&<Alert severity="warning">Fechas declaradas incompatibles con el orden elegido: {report.dateConflicts.map(e=>label(e.prerequisite)+' vence después de '+label(e.downstream)).join('; ')}. Revisa el calendario con el responsable.</Alert>}
   {report.rows.map(r=><Paper variant="outlined" key={r.id} id={'dependency-item-'+r.id} tabIndex={-1} sx={{p:2,overflowWrap:'anywhere'}}><Stack spacing={1}>
    <Typography fontWeight={700}>{r.title}</Typography>
    <Box><Chip size="small" color={r.ready?'info':'warning'} label={r.ready?(r.state?.validNA?'N/A justificado · dependencias vigentes':'Preparado respecto del grafo'):'Preparación bloqueada'}/></Box>
    <Typography variant="body2">Estado del expediente: {r.state?.archived?'Archivado':STATUS_LABELS[r.state?.declaredStatus]||'Desconocido'} · revisión {r.state?.revision||'sin revisión'} · {r.owner||'sin responsable'}</Typography>
    {r.selfBlock&&<Typography variant="body2">{r.selfBlock}</Typography>}
    {r.upstreamBlockers.length>0&&<Typography variant="body2">Bloqueo aguas arriba: {r.upstreamBlockers.map(label).join(' · ')}</Typography>}
    {r.scopeMark&&<Typography variant="caption" display="block">Alcance declarado: {r.scopeMark.actor} · {r.scopeMark.at} · {r.scopeMark.reason}</Typography>}
    {r.confirmation&&<Typography variant="caption" display="block">Confirmación {r.confirmationCurrent?'coincide con instantánea vigente':'histórica / desactualizada'} · {r.confirmation.actor} · {r.confirmation.at} · {r.confirmation.reason}</Typography>}
    <Typography variant="caption" display="block">SHA-256 instantánea actual: {r.fingerprint}</Typography>
    {r.confirmation&&<Typography variant="caption" display="block">SHA-256 declarado: {r.confirmation.fingerprint}</Typography>}
    {r.canConfirm&&<Button variant="outlined" disabled={!canEdit||calculating} onClick={()=>edit((g,d)=>confirmDependencies(g,d,r.id,actor.trim(),reason.trim()),g=>event('graph_confirm',{itemId:r.id},g.confirmations.find(c=>c.itemId===r.id).at))}>Confirmar dependencias vigentes de {r.title}</Button>}
    {(r.confirmation||r.scopeMark)&&(!r.state||r.state.archived)&&<Button disabled={!canEdit} onClick={()=>edit((g,d)=>discardConfirmation(g,d,r.id,actor.trim(),reason.trim()),()=>event('graph_discard',{itemId:r.id},new Date().toISOString()))}>Retirar declaración archivada</Button>}
   </Stack></Paper>)}
  </>}
 </Stack>;
}
