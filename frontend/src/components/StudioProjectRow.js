import React from 'react';
import {Box,Button,LinearProgress,Typography} from '@mui/material';
import {deriveProject,localCivilDate} from './dossierReportModel';
import {TEMPLATES} from './dossierModel';
import './StudioWorkspace.css';

// Portfolio is a register of commissions, not a grid of interchangeable cards.
// Data and callbacks remain the original typed workspace model.
export default function StudioProjectRow({d,onOpen,onEdit,onLife,openDisabled=false,mutationDisabled=false,extra=null}){
 const report=deriveProject(d,localCivilDate()),s=report.summary,date=report.nextMilestone,p=d.project;
 return <Box component="section" aria-label={p.name} className="studio-project-row">
  <Box sx={{minWidth:0}}>
    <Typography className="studio-project-id">{p.code||'Sin código'} · {TEMPLATES[p.template].label}</Typography>
    <Typography component="h3" className="studio-project-name">{p.name}</Typography>
    <Typography className="studio-project-meta">{p.owner?'Responsable: '+p.owner:'Sin responsable asignado'}</Typography>
  </Box>
  <Box sx={{minWidth:0}}>
   <span className="studio-project-state" data-archived={!!p.archivedAt}><i aria-hidden="true"/>{p.archivedAt?'Archivado':'Activo'}</span>
   <Typography className="studio-project-count">{s.reviewed}/{s.required}</Typography>
   <Typography className="studio-project-meta">Revisados documentales</Typography>
   <LinearProgress className="studio-project-progress" variant="determinate" value={s.required?100*s.reviewed/s.required:0} aria-label={'Revisados documentales de '+p.name}/>
   <Typography className="studio-project-meta">{s.present} recibidos · {s.submitted} presentados</Typography>
  </Box>
  <Box className="studio-project-details" sx={{minWidth:0}}>
   <Typography className="studio-project-meta">{date?'Próxima fecha: '+date.date+' · '+date.title:'Sin próximo hito fechado'}</Typography>
   <Typography className={s.blockers?'studio-project-blockers':'studio-project-meta'}>{s.blockers} bloqueos / faltantes</Typography>
   <Typography className="studio-project-meta">{s.requiredByStatus.received} por revisar · {s.notApplicable} N/A</Typography>
   <Typography className="studio-project-meta">{report.overdueMilestones.length} hitos vencidos · {s.openWithoutDate} requeridos pendientes sin fecha · {s.pendingRequiredApplicability} requeridos sin aplicabilidad confirmada</Typography>
   {extra&&<Typography className="studio-project-meta">{extra}</Typography>}
  </Box>
  <Box className="studio-project-actions">
   <Button variant="contained" size="small" className="studio-project-open" disabled={openDisabled} onClick={onOpen}>Abrir proyecto <span aria-hidden="true">↗</span></Button>
   <Box className="studio-project-action-secondary">{!p.archivedAt&&<Button size="small" disabled={mutationDisabled} onClick={onEdit}>Editar</Button>}<Button size="small" disabled={mutationDisabled} onClick={()=>onLife(p.archivedAt?'restore':'archive')}>{p.archivedAt?'Restaurar':'Archivar'}</Button><Button size="small" disabled={mutationDisabled} color="error" onClick={()=>onLife('delete')}>Eliminar</Button></Box>
  </Box>
 </Box>;
}
