import React,{useState} from 'react';
import {Alert,Box,Button,Paper,Stack,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import NativePartialOperatorGuide from './NativePartialOperatorGuide';

export default function ProjectWorkflowDispatcher({project,readOnly=false,onReturn}){
 const [nativeOpen,setNativeOpen]=useState(false);
 return <Box component="section" aria-label="Elegir trabajo para este proyecto">
  <Stack spacing={.8}>
   <Typography component="h3" variant="subtitle1" fontWeight={700}>¿Qué necesitas hacer en este proyecto?</Typography>
   <Typography variant="caption" color="text.secondary">Elige sólo según el encargo, no se asigna un requisito ni se inicia una sesión automáticamente.</Typography>
   {readOnly&&<Alert severity="info">Proyecto archivado o de sólo lectura. Estas instrucciones son consulta, no un encargo vigente.</Alert>}
   <Box sx={{display:'grid',gridTemplateColumns:{xs:'minmax(0,1fr)',sm:'repeat(2,minmax(0,1fr))'},gap:1}}>
    <Paper variant="outlined" sx={{p:1.1,minWidth:0}}><Stack spacing={.6}>
     <Typography variant="body2" fontWeight={700}>Actualizar valores literales · registros y DXF</Typography>
     <Typography variant="caption">CSV, XLSX, DOCX y ATTRIB DXF existentes admitidos, con ID/valor/unidad explícitos. Sin cambiar geometría ni PDF.</Typography>
     {readOnly?<Button variant="outlined" size="small" disabled>Ir a cierre de cambios literales</Button>:<Button component={Link} to="/cierre-cambios" variant="outlined" size="small" sx={{alignSelf:{sm:'flex-start'}}}>Ir a cierre de cambios literales</Button>}
    </Stack></Paper>
    <Paper variant="outlined" sx={{p:1.1,minWidth:0}}><Stack spacing={.6}>
     <Typography variant="body2" fontWeight={700}>Producir DXF/PDF de ocurrencias IFC seleccionadas</Typography>
     <Typography variant="caption">Operador local dedicado, selección de ocurrencias y viñeta revisada. No planta completa ni inventario solamente.</Typography>
     <Button variant="outlined" size="small" aria-expanded={nativeOpen} aria-controls="native-partial-disclosure" onClick={()=>setNativeOpen(v=>!v)} sx={{alignSelf:{sm:'flex-start'}}}>{nativeOpen?'Ocultar instrucciones del operador IFC parcial':'Ver operador IFC parcial y archivos de retorno'}</Button>
    </Stack></Paper>
   </Box>
   <Box id="native-partial-disclosure" hidden={!nativeOpen}>{nativeOpen&&<NativePartialOperatorGuide project={project} readOnly={readOnly} onReturn={onReturn}/>}</Box>
  </Stack>
 </Box>;
}
