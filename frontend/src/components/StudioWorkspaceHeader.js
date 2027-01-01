import React from 'react';
import {Box,Typography} from '@mui/material';
import {TEMPLATES} from './dossierModel';
import {readableDate} from './StudioProjectRow';
import './StudioWorkspace.css';

export default function StudioWorkspaceHeader({selected,back=null,children}){
 const p=selected?.project;
 return <Box component="header" className="studio-workspace-header">
  <Box sx={{minWidth:0}}>
   {p&&back}
   <Typography component="h1" className="studio-workspace-title">{p?p.name:'Cartera de proyectos'}</Typography>
   <Typography className="studio-workspace-deck">{p?[p.code||'Sin código',TEMPLATES[p.template].label,p.owner||'Sin responsable',p.dueDate?'entrega '+readableDate(p.dueDate):'sin fecha objetivo'].join(' · '):'Qué falta, quién responde y cuándo se entrega cada proyecto. La revisión profesional sigue a cargo del equipo.'}</Typography>
   {p?.archivedAt&&<Typography className="studio-workspace-deck">Archivado, sólo lectura</Typography>}
  </Box>
  <Box className="studio-header-actions">{children}</Box>
 </Box>;
}
