import React from 'react';
import {Accordion,AccordionDetails,AccordionSummary,Alert,Box,Button,Chip,Paper,Stack,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import {useReleaseSession} from './ReleaseSession';
import {localCivilDate} from './dossierReportModel';
import {deriveWorkPlan} from './projectWorkPlan';

export default function ProjectDeliveryPlan({dossier,readOnly=false,onFocusItem}){
 const release=useReleaseSession(),plan=deriveWorkPlan(dossier,localCivilDate(),release?.current(),{readOnly});
 if(!plan)return null;
 const {next,summary}=plan;
 return <Paper component="section" aria-label="Plan de trabajo del cambio" variant="outlined" sx={{p:1.5,borderColor:'primary.main'}}>
  <Stack spacing={1}>
   <Typography component="h2" variant="h6">Plan de trabajo · cambio documental</Typography>
   <Typography variant="body2">Objetivo: reunir evidencia revisable de un único cambio autorizado. Plan sugerido por la plantilla elegida y sus estados vigentes, no por inferencia de documentos.</Typography>
   <Stack direction="row" useFlexGap flexWrap="wrap" spacing={.5}>
    <Chip size="small" label={summary.blockers+' bloqueos documentales'} color={summary.blockers?'warning':'default'}/>
    <Chip size="small" label={summary.pendingRequiredApplicability+' requeridos sin aplicabilidad confirmada'}/>
    <Chip size="small" label={plan.inSession?plan.entriesCount+' archivos en memoria de esta sesión':'Sin sesión vigente de este proyecto'}/>
   </Stack>
   {(plan.archived||plan.readOnly)?<Alert severity="warning">Proyecto archivado o edición no disponible ahora. No se propone ejecutar acciones desde este plan.</Alert>:
    next?<Box sx={{p:1.2,bgcolor:'#f0f6fb',borderRadius:1}}>
      <Typography variant="overline" color="text.secondary">Siguiente acción sugerida · {next.action.kind==='item'?'humana':'herramienta verificable'}</Typography>
      <Typography fontWeight={700}>{next.itemTitle||next.title}</Typography>
      <Typography variant="body2">{next.status}. {next.reason}</Typography>
      {next.action.kind==='route'&&!plan.inSession&&<Typography variant="caption" display="block">Para conservar resultados en este proyecto, inicia una sesión explícita desde la cabecera. También puedes trabajar con archivos manualmente.</Typography>}
      <Button variant="contained" size="small" sx={{mt:1}} {...(next.action.kind==='route'?{component:Link,to:next.action.path}:{onClick:()=>onFocusItem?.(next.action.id)})}>{next.action.label}</Button>
    </Box>:<Alert severity="info">No hay siguiente acción requerida en este plan. Revisa si el alcance está completo y si procede una entrega; no es aprobación ni presentación.</Alert>}
   {plan.scopeChanged&&<Alert severity="warning">Hay requisitos de plantilla excluidos, opcionales o modificados en su alcance. Contrasta el plan con la decisión real; no se infiere completitud.</Alert>}
   <Accordion disableGutters variant="outlined"><AccordionSummary expandIcon={<span aria-hidden="true">⌄</span>}><Typography fontWeight={600}>Ver etapas, límites y decisiones pendientes</Typography></AccordionSummary>
    <AccordionDetails><Stack spacing={1}>
      {plan.rows.map((row,index)=><Box key={row.id} data-workplan-step={row.id} sx={{borderTop:index?'1px solid':'none',borderColor:'divider',pt:index?1:0}}>
       <Typography variant="body2" fontWeight={700}>{index+1}. {row.title} · {row.kind==='tool'?'Herramienta disponible':'Decisión humana'}</Typography>
       <Typography variant="body2">{row.status}. {row.reason}</Typography>
       {row.sessionEvidence&&<Typography variant="caption" display="block">{row.sessionEvidence}</Typography>}
       {row.boundary&&<Typography color="text.secondary" variant="caption" display="block">{row.boundary}</Typography>}
       <Typography variant="caption" color="text.secondary" display="block">Responsable: {row.owner||'sin asignar'} · Revisión: {row.revision||'sin declarar'}</Typography>
      </Box>)}
    </Stack></AccordionDetails>
   </Accordion>
   <Typography variant="caption" color="text.secondary">Sólo orientación de trabajo: no ejecuta, modifica, asigna, aprueba ni presenta documentos. Un recibo conservado o una revisión declarada no validan contenido técnico.</Typography>
  </Stack>
 </Paper>;
}
