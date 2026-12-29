import React,{useEffect,useState} from 'react';
import {Alert,Box,Button,Chip,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {localCivilDate} from './dossierReportModel';
import {deriveV2Readiness,v2ReadinessReportHTML} from './workspaceV2ReadinessModel';

function download(html,scope){
 const url=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=scope?'coordinacion-proyecto-v2.html':'coordinacion-portafolio-v2.html';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
const plural=(n,single,many)=>n+' '+(n===1?single:many);
const tabLabel={dependencies:'Dependencias',milestones:'Hitos contractuales'};
function Metric({label,value,warning=false}){return <Box sx={{border:'1px solid',borderColor:warning?'warning.light':'divider',borderRadius:1,p:1,minWidth:0}}><Typography variant="h6" fontWeight={700}>{value}</Typography><Typography variant="caption">{label}</Typography></Box>;}
export default function WorkspaceV2Readiness({snapshot,scopeProjectId=null,onNavigate,asOf=localCivilDate(),busy=false,conflict=false}){
 const [computed,setComputed]=useState(null),[showAll,setShowAll]=useState(false);
 useEffect(()=>{
  let active=true;setShowAll(false);
  if(conflict)return()=>{active=false;};
  deriveV2Readiness(snapshot,asOf,scopeProjectId).then(report=>{if(active)setComputed({snapshot,asOf,scopeProjectId,report});}).catch(error=>{if(active)setComputed({snapshot,asOf,scopeProjectId,error:error.message});});
  return()=>{active=false;};
 },[snapshot,asOf,scopeProjectId,conflict]);
 const current=!conflict&&computed?.snapshot===snapshot&&computed?.asOf===asOf&&computed?.scopeProjectId===scopeProjectId?computed:null,report=current?.report;
 return <Paper component="section" aria-label={scopeProjectId?'Coordinación documental V2 del proyecto':'Coordinación documental V2 del portafolio'} variant="outlined" sx={{p:{xs:1.5,sm:2},minWidth:0}}>
  <Stack spacing={1.5}>
   <Stack direction={{xs:'column',sm:'row'}} spacing={1} justifyContent="space-between" alignItems={{sm:'center'}}>
    <Box><Typography variant="h6" component="h2">Coordinación documental V2</Typography><Typography variant="body2" color="text.secondary">{scopeProjectId?'Dependencias e hitos de este proyecto':'Dependencias e hitos de proyectos activos'} · corte {asOf}</Typography></Box>
    <Button variant="outlined" size="small" disabled={!report||busy} onClick={()=>download(v2ReadinessReportHTML(report),scopeProjectId)}>Exportar coordinación V2 HTML</Button>
   </Stack>
   <Typography variant="caption" color="text.secondary">Lectura de diarios V2 validados, no porcentaje de revisión del checklist. No mide avance físico, aceptación autenticada ni programa de obra. Sólo usa fechas y relaciones declaradas; no reconstruye estados históricos.</Typography>
   {conflict&&<Alert severity="warning">La copia local v2 cambió. Recarga antes de consultar la coordinación vigente; no se muestran métricas ni exportación de una copia desactualizada.</Alert>}
   {!current&&!conflict&&<LinearProgress aria-label="Calculando coordinación documental v2"/>}
   {current?.error&&<Alert severity="error">No se pudo calcular la coordinación vigente. {current.error}</Alert>}
   {report&&<>
    <Box sx={{display:'grid',gridTemplateColumns:{xs:'repeat(2,minmax(0,1fr))',md:'repeat(4,minmax(0,1fr))'},gap:1}}>
     <Metric label="Preparados / vinculados al grafo" value={report.summary.linkedReady+'/'+report.summary.linkedDocuments}/>
     <Metric label="Documentos vinculados bloqueados" value={report.summary.linkedBlocked} warning={!!report.summary.linkedBlocked}/>
     <Metric label="Hitos con declaraciones desactualizadas" value={report.summary.milestoneStale} warning={!!report.summary.milestoneStale}/>
     <Metric label="Fechas contractuales vencidas sin presentación vigente" value={report.summary.milestoneOverdue} warning={!!report.summary.milestoneOverdue}/>
    </Box>
    <Stack direction="row" flexWrap="wrap" useFlexGap spacing={.6}><Chip size="small" variant="outlined" label={report.summary.milestoneSubmissionCurrent+'/'+report.summary.milestones+' hitos con presentación vigente'}/><Chip size="small" variant="outlined" label={report.summary.milestoneAcceptedCurrent+'/'+report.summary.milestones+' aceptaciones externas declaradas vigentes'}/><Chip size="small" color={report.summary.dateOrderConflicts?'warning':'default'} variant="outlined" label={report.summary.dateOrderConflicts+' conflictos de fechas'}/><Chip size="small" variant="outlined" label={report.summary.undatedActions+' acciones sin fecha'}/></Stack>
    <Typography variant="caption" color="text.secondary">{plural(report.summary.projects,'proyecto activo incluido','proyectos activos incluidos')} · {plural(report.summary.archivedExcluded,'archivado excluido','archivados excluidos')} · {report.summary.graphProjects} con grafo declarado · {report.summary.milestoneProjects} con registro de hitos; ausencia de registros no supone preparación.</Typography>
    <Typography variant="subtitle1" fontWeight={700}>Próximas acciones</Typography>
    {report.actions.length===0?<Alert severity="info">No hay acciones derivadas de los registros declarados. Esto no significa que todos los expedientes estén completos.</Alert>:<>
     <Typography variant="caption" color="text.secondary">Primero fechas vencidas con acción documental, después fecha declarada más próxima e impacto sobre dependientes bloqueados. Sin fecha queda al final; no es una ruta crítica física.</Typography>
     {(showAll?report.actions:report.actions.slice(0,5)).map(a=><Box key={a.id} sx={{border:'1px solid',borderColor:'divider',borderRadius:1,p:1.2,minWidth:0}}><Stack direction={{xs:'column',sm:'row'}} spacing={1} justifyContent="space-between" alignItems={{sm:'center'}}>
      <Box sx={{minWidth:0,overflowWrap:'anywhere'}}><Typography fontWeight={700} variant="body2">{a.projectName} · {a.title}</Typography><Typography variant="body2">{a.reason}</Typography><Stack direction="row" useFlexGap flexWrap="wrap" spacing={.5} sx={{mt:.5}}>
       <Chip size="small" label={a.dueDate?a.dueDate+' · '+a.dueKind:'Sin fecha declarada'} color={a.overdue?'warning':'default'} variant="outlined" sx={{maxWidth:'100%',height:'auto','& .MuiChip-label':{whiteSpace:'normal',overflowWrap:'anywhere'}}}/>
       {a.tab==='dependencies'&&<Chip size="small" label={plural(a.impact,'dependiente bloqueado','dependientes bloqueados')} variant="outlined"/>}
       <Typography variant="caption">{a.ownerKind} declarado: {a.owner||'Sin asignar'}</Typography>
      </Stack></Box>
      <Button size="small" variant="outlined" disabled={busy||!onNavigate} aria-label={'Abrir '+tabLabel[a.tab]+' · '+a.projectName+' · '+a.title} onClick={()=>onNavigate(a)} sx={{flexShrink:0}}>Abrir {tabLabel[a.tab].toLowerCase()}</Button>
     </Stack></Box>)}
     {report.actions.length>5&&<Button size="small" onClick={()=>setShowAll(v=>!v)}>{showAll?'Mostrar menos':'Ver las '+report.actions.length+' acciones'}</Button>}
    </>}
    <Typography variant="subtitle1" fontWeight={700}>Vigencia por proyecto</Typography>
    {report.projects.map(p=><Box key={p.projectId+'|'+p.projectCreatedAt} sx={{border:'1px solid',borderColor:'divider',borderRadius:1,p:1.2,overflowWrap:'anywhere'}}><Stack spacing={.5}>
     <Typography variant="body2" fontWeight={700}>{p.projectName}</Typography>
     <Typography variant="body2">{p.graph.declared?p.graph.ready+'/'+p.graph.linked+' preparados respecto del grafo · '+p.graph.blocked+' bloqueados':'Sin grafo declarado'} · {p.milestones.declared?p.milestones.total+' hitos · '+p.milestones.acceptedCurrent+' aceptaciones externas declaradas vigentes · '+p.milestones.stale+' con referencias desactualizadas':'Sin registro de hitos'}</Typography>
     {p.graph.dateOrderConflicts>0&&<Typography variant="caption" color="warning.main">{p.graph.dateOrderConflicts} relaciones con prerrequisito fechado después de dependiente.</Typography>}
     {!!p.milestones.rows.length&&<Stack spacing={.25}>{(scopeProjectId?p.milestones.rows:[...p.milestones.rows].sort((a,b)=>Number(b.stale||b.overdue)-Number(a.stale||a.overdue)).slice(0,3)).map(m=><Typography key={m.id} variant="caption">{m.name} · {m.statusLabel}{m.stale?' · Declaraciones históricas desactualizadas':''}{m.overdue?' · Fecha vencida sin presentación vigente':''}</Typography>)}{!scopeProjectId&&p.milestones.rows.length>3&&<Typography variant="caption" color="text.secondary">+ {p.milestones.rows.length-3} otros hitos en informe/proyecto</Typography>}</Stack>}
    </Stack></Box>)}
   </>}
  </Stack>
 </Paper>;
}
