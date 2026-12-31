import React from 'react';
import {Box,Typography} from '@mui/material';
import './StudioWorkspace.css';

export default function StudioWorkspaceHeader({selected,mode='v1',children}){
 const p=selected?.project;
 return <Box component="header" className="studio-workspace-header">
  <Box sx={{minWidth:0}}>
   {(p||mode==='v2')&&<Typography className="studio-kicker">{p?`Cartera, ${p.code||'sin código'}${mode==='v2'?', v2 local':''}`:mode==='v2'?'Cartera v2 local':null}</Typography>}
   <Typography component="h1" className="studio-workspace-title">{p?p.name:'Proyectos y expedientes'}</Typography>
   <Typography className="studio-workspace-deck">{p?'Checklist, evidencias, responsables y avance documental de este proyecto.':'Prepara borradores, actualiza registros y verifica entregas. La revisión profesional sigue a cargo del equipo.'}</Typography>
  </Box>
  <Box className="studio-header-actions">{children}</Box>
 </Box>;
}
