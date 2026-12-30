import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Paper,Stack,Table,TableBody,TableCell,TableRow,Typography} from '@mui/material';
import axios from 'axios';
import {reportFromCabidaRequest,isPreliminaryCabida} from './cabidasExperimental';
const format=(value,unit='')=>typeof value==='number'&&Number.isFinite(value)?new Intl.NumberFormat('es-CL',{maximumFractionDigits:3}).format(value)+unit:'No calculado';

export default function Results({result,request}){
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const active=useRef(null);
 useEffect(()=>()=>active.current?.abort(),[]);
 if(!isPreliminaryCabida(result))return null;
 const rows=[
  ['Terreno declarado',format(result.total_surface,' m²')],
  ['Límite por coeficiente',format(result.constructibility_limit_surface,' m²')],
  ['Huella máxima aritmética',format(result.max_occupation_surface,' m²')],
  ['Límite por huella y pisos',format(result.occupation_floor_limit_surface,' m²')],
  ['Superficie edificada estimada',format(result.max_building_surface,' m²')],
  ['Pisos modelados',format(result.allowed_floors)],
  ['Altura máxima declarada',format(result.max_height,' m')],
  ['Cociente bruto de vivienda',format(result.dwelling_units_max)],
  ['Utilización del coeficiente',format(result.constructibility_utilization,'%')]
 ];
 const download=async()=>{
  const controller=new AbortController();active.current=controller;setBusy(true);setError('');
  try{
   const response=await axios.post('/api/v1/reports/generate-pdf',reportFromCabidaRequest(request),{responseType:'blob',signal:controller.signal});
   if(controller.signal.aborted)return;
   if(response.headers?.['content-type']?.split(';')[0]!=='application/pdf')throw Error('La respuesta no es un PDF.');
   const url=URL.createObjectURL(response.data),link=document.createElement('a');
   link.href=url;link.download='estimacion_preliminar_cabida.pdf';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch{if(!controller.signal.aborted)setError('No se generó el PDF. Reintenta o revisa los datos del escenario.');}finally{if(!controller.signal.aborted)setBusy(false);if(active.current===controller)active.current=null;}
 };
 return <Paper variant="outlined" sx={{p:3}}>
  <Stack direction={{xs:'column',sm:'row'}} justifyContent="space-between" alignItems={{sm:'center'}} gap={2}>
   <Box><Typography variant="overline">Resultado / revisión pendiente</Typography><Typography component="h2" variant="h5">Estimación preliminar</Typography></Box>
   <Button variant="outlined" onClick={download} disabled={busy}>{busy?'Generando…':'Descargar estimación PDF'}</Button>
  </Stack>
  <Alert severity="warning" sx={{my:2}}>Cumplimiento urbanístico no verificado. No es una aprobación profesional ni una autorización para construir.</Alert>
  {error&&<Alert severity="error">{error}</Alert>}
  <Table size="small"><TableBody>{rows.map(([label,value])=><TableRow key={label}><TableCell component="th" scope="row">{label}</TableCell><TableCell align="right">{value}</TableCell></TableRow>)}</TableBody></Table>
  {!!result.limitations?.length&&<Box sx={{mt:3}}><Typography component="h3" variant="subtitle1">Límites del escenario</Typography><ul>{result.limitations.map((s,i)=><li key={i}>{s}</li>)}</ul></Box>}
 </Paper>;
}
