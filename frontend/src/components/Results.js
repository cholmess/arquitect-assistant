import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Paper,Stack,Table,TableBody,TableCell,TableRow,Typography} from '@mui/material';
import axios from 'axios';
import {CERTIFICATE_NUMBERS,certificateUnit,formatCabida as format,reportFromCabidaRequest,matchesCabidaRequest,sourceLabel} from './cabidasExperimental';

export default function Results({result,request}){
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const active=useRef(null);
 useEffect(()=>()=>active.current?.abort(),[]);
 if(!matchesCabidaRequest(result,request))return null;
 const c=request.certificate_data;
 const limits=[
  {title:'Constructibilidad',formula:[format(c.superficie_terreno,' m²'),format(c.coeficiente_constructibilidad)].join(' × '),value:result.constructibility_limit_surface},
  {title:'Ocupación y pisos',formula:[format(result.max_occupation_surface,' m²'),format(result.allowed_floors)+' pisos modelados'].join(' × '),value:result.occupation_floor_limit_surface}
 ];
 const rows=[
  ['Terreno declarado',format(result.total_surface,' m²')],
  ['Huella máxima aritmética',format(result.max_occupation_surface,' m²')],
  ['Pisos solicitados / modelados',format(result.requested_floors)+' / '+format(result.allowed_floors)],
  ['Altura máxima declarada',format(result.max_height,' m')],
  ['Altura supuesta por piso',format(result.floor_height_m,' m')],
  ['Cociente bruto de vivienda',result.dwelling_units_max===null?'No aplica a este escenario':format(result.dwelling_units_max)],
  ['Utilización teórica del coeficiente','≈ '+new Intl.NumberFormat('es-CL',{maximumFractionDigits:2}).format(result.constructibility_utilization)+'%']
 ];
 const download=async()=>{
  if(busy)return;
  const controller=new AbortController();active.current=controller;setBusy(true);setError('');
  try{
   const response=await axios.post('/api/v1/reports/generate-pdf',reportFromCabidaRequest(request),{responseType:'blob',signal:controller.signal});
   if(controller.signal.aborted)return;
   if(response.headers?.['content-type']?.split(';')[0]!=='application/pdf')throw Error('La respuesta no es un PDF.');
   const url=URL.createObjectURL(response.data),link=document.createElement('a');
   link.href=url;link.download='estimacion_preliminar_cabida.pdf';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch{if(!controller.signal.aborted)setError('No se generó el PDF. Reintenta o revisa los datos del escenario.');}finally{if(!controller.signal.aborted)setBusy(false);if(active.current===controller)active.current=null;}
 };
 return <Paper component="section" variant="outlined" className="cabidas-stage cabidas-results">
  <Stack direction={{xs:'column',sm:'row'}} justifyContent="space-between" alignItems={{sm:'center'}} gap={2}>
   <Box><Typography className="studio-kicker">04 · Resultado aritmético</Typography><Typography component="h2" variant="h5">Estimación preliminar</Typography></Box>
   <Button variant="outlined" onClick={download} disabled={busy}>{busy?'Generando…':'Descargar estimación PDF'}</Button>
  </Stack>
  <Box className="cabidas-result-hero">
   <div><span>Menor de las dos cotas aritméticas</span><strong>{format(result.max_building_surface,' m²')}</strong></div>
   <p>Escenario bruto, no superficie legalmente edificable ni un diseño de planta.</p>
  </Box>
  <Box className="cabidas-limits" aria-label="Comparación de cotas aritméticas">
   {limits.map(limit=><div key={limit.title} data-controlling={limit.value===result.max_building_surface}>
    <span>{limit.title} {limit.value===result.max_building_surface&&<small>Limita escenario</small>}</span>
    <strong>{format(limit.value,' m²')}</strong><p>{limit.formula}</p>
   </div>)}
  </Box>
  <Alert severity="warning" sx={{my:2}}>Cumplimiento urbanístico no verificado. No es una aprobación profesional ni permiso. No se han modelado todas las restricciones del predio.</Alert>
  {error&&<Alert severity="error">{error}</Alert>}
  <Table size="small"><TableBody>{rows.map(([label,value])=><TableRow key={label}><TableCell component="th" scope="row">{label}</TableCell><TableCell align="right">{value}</TableCell></TableRow>)}</TableBody></Table>
  <Typography component="h3" variant="subtitle1" sx={{mt:3,mb:1}}>Datos efectivos del cálculo</Typography>
  <Table size="small"><TableBody>{CERTIFICATE_NUMBERS.map(([field,label])=><TableRow key={field}><TableCell component="th" scope="row">{label}<Typography display="block" variant="caption">{sourceLabel(result.input_sources[field])} · no autenticado</Typography></TableCell><TableCell align="right">{format(c[field],certificateUnit(field))}</TableCell></TableRow>)}</TableBody></Table>
  <Box className="cabidas-limitations"><Typography component="h3" variant="subtitle1">Qué no puede concluir este escenario</Typography><ul>{result.limitations.map((s,i)=><li key={i}>{s}</li>)}</ul></Box>
  {!!result.recommendations?.length&&<Box className="cabidas-limitations"><Typography component="h3" variant="subtitle1">Qué revisar a continuación</Typography><ul>{result.recommendations.map((s,i)=><li key={i}>{s}</li>)}</ul></Box>}
  <Typography variant="caption" color="text.secondary">PDF: se recalculan los mismos datos del escenario y se incluyen sus fuentes declaradas. Cambiar cualquier valor invalida este resultado.</Typography>
 </Paper>;
}
