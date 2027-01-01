import React from 'react';
import {Box,Button,LinearProgress,Typography} from '@mui/material';
import {deriveProject,localCivilDate} from './dossierReportModel';
import {TEMPLATES} from './dossierModel';
import './StudioWorkspace.css';

const plural=(n,one,many)=>n+' '+(n===1?one:many);
export function readableDate(value){
 const [y,m,d]=String(value).split('-').map(Number),date=new Date(y,m-1,d);
 return y>=1000&&date.getFullYear()===y&&date.getMonth()===m-1&&date.getDate()===d?date.toLocaleDateString('es-CL',{day:'numeric',month:'long',year:'numeric'}):value;
}
// Portfolio is a register of commissions, not a grid of interchangeable cards.
// Data and callbacks remain the original typed workspace model. Counts that are
// zero are left out: the row only says what is there or what needs attention.
export default function StudioProjectRow({d,onOpen,onEdit,onLife,openDisabled=false,mutationDisabled=false,extra=null}){
 const report=deriveProject(d,localCivilDate()),s=report.summary,date=report.nextMilestone,p=d.project,overdue=report.overdueMilestones.length;
 const notes=[
  s.present&&plural(s.present,'recibido','recibidos'),s.requiredByStatus.received&&s.requiredByStatus.received+' por revisar',s.submitted&&plural(s.submitted,'presentado','presentados'),
  s.notApplicable&&plural(s.notApplicable,'no aplica','no aplican'),s.openWithoutDate&&s.openWithoutDate+' sin fecha',s.pendingRequiredApplicability&&s.pendingRequiredApplicability+' sin aplicabilidad confirmada',
 ].filter(Boolean);
 return <Box component="section" aria-label={p.name} className="studio-project-row" data-archived={!!p.archivedAt||undefined}>
  <Box sx={{minWidth:0}}>
    <Typography component="h3" className="studio-project-name">{p.name}</Typography>
    <Typography className="studio-project-meta">{[p.code||'Sin código',TEMPLATES[p.template].label,p.owner||'Sin responsable'].join(' · ')}</Typography>
    {p.archivedAt&&<Typography className="studio-project-meta">Archivado</Typography>}
    {extra&&<Typography className="studio-project-meta">{extra}</Typography>}
  </Box>
  <Box sx={{minWidth:0}}>
   <Typography className="studio-project-count">{s.reviewed} de {s.required} revisados</Typography>
   <LinearProgress className="studio-project-progress" variant="determinate" value={s.required?100*s.reviewed/s.required:0} aria-label={'Revisados documentales de '+p.name}/>
   <Typography className="studio-project-meta">{plural(s.blockers,'bloqueo o faltante','bloqueos o faltantes')}</Typography>
   {!!notes.length&&<Typography className="studio-project-meta">{notes.join(' · ')}</Typography>}
  </Box>
  <Box className="studio-project-details" sx={{minWidth:0}}>
   {date?<><Typography className="studio-project-date">{readableDate(date.date)}</Typography><Typography className="studio-project-meta">{date.title}</Typography></>:<Typography className="studio-project-meta">Sin próxima fecha</Typography>}
   {!!overdue&&<Typography className="studio-project-blockers">{plural(overdue,'hito vencido','hitos vencidos')}</Typography>}
  </Box>
  <Box className="studio-project-actions">
   <Button variant="outlined" className="studio-project-open" disabled={openDisabled} onClick={onOpen}>Abrir proyecto</Button>
   <Box className="studio-project-action-secondary">{!p.archivedAt&&<Button size="small" disabled={mutationDisabled} onClick={onEdit}>Editar</Button>}<Button size="small" disabled={mutationDisabled} onClick={()=>onLife(p.archivedAt?'restore':'archive')}>{p.archivedAt?'Restaurar':'Archivar'}</Button><Button size="small" disabled={mutationDisabled} className="studio-quiet-delete" onClick={()=>onLife('delete')}>Eliminar</Button></Box>
  </Box>
 </Box>;
}
