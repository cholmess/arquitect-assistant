import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import axios from 'axios';
import Results from './Results';
import {CERTIFICATE_NUMBERS,createCabidaRequest,isPreliminaryCabida} from './cabidasExperimental';

const blankScenario={floors:'',floor_height_m:'',zone_type:'',min_dwelling_area:''};
const errorText=(err)=>{
 const detail=err.response?.data?.detail;
 if(typeof detail==='string')return detail;
 if(Array.isArray(detail))return detail.map(d=>d.msg).filter(Boolean).join(' · ')||'Datos inválidos.';
 return err.message||'La solicitud no pudo completarse.';
};
const numberField=(label,name,value,onChange,disabled,helperText)=>
 <TextField key={name} label={label} value={value} name={name} type="number" fullWidth size="small" inputProps={{step:'any'}} onChange={onChange} disabled={disabled} helperText={helperText}/>;

export function CabidasUnavailable(){
 return <Box sx={{maxWidth:780,py:4}}><Typography variant="overline">Módulo experimental</Typography><Typography component="h1" variant="h4" gutterBottom>Cabidas en revisión</Typography><Typography sx={{mb:3}}>La estimación de cabidas permanece fuera del entorno comercial mientras se valida la extracción, el modelo de cálculo y las reglas urbanísticas con profesionales. No se emiten aprobaciones ni informes desde esta vista.</Typography><Button component={Link} to="/proyectos" variant="contained">Volver a cartera</Button></Box>;
}

export default function Upload(){
 const [file,setFile]=useState(null),[original,setOriginal]=useState(null),[reviewed,setReviewed]=useState({}),[scenario,setScenario]=useState(blankScenario);
 const [confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[completed,setCompleted]=useState(null);
 const resetResult=()=>{setCompleted(null);setConfirmed(false);setError('');};
 const selectFile=e=>{setFile(e.target.files?.[0]||null);setOriginal(null);setReviewed({});resetResult();};
 const extract=async()=>{
  if(!file)return;
  setBusy(true);setError('');setOriginal(null);setReviewed({});resetResult();
  try{
   const form=new FormData();form.append('file',file);
   const response=await axios.post('/api/v1/upload/certificate',form);
   if(response.data?.success!==true||!response.data.certificate_data)throw Error('No se pudo extraer el certificado.');
   const data=response.data.certificate_data;
   setOriginal(data);setReviewed(Object.fromEntries(CERTIFICATE_NUMBERS.map(([key])=>[key,data[key]??''])));
  }catch(err){setError(errorText(err));}finally{setBusy(false);}
 };
 const changeReviewed=e=>{const {name,value}=e.target;setReviewed(prev=>({...prev,[name]:value}));resetResult();};
 const changeScenario=e=>{const {name,value}=e.target;setScenario(prev=>({...prev,[name]:value}));resetResult();};
 const calculate=async()=>{
  setCompleted(null);setError('');
  try{
   if(!confirmed)throw Error('Confirma la revisión de los valores antes de calcular.');
   const request=createCabidaRequest(original,reviewed,scenario);
   setBusy(true);
   const response=await axios.post('/api/v1/calculate/cabida',request);
   if(!isPreliminaryCabida(response.data))throw Error('La API no devolvió una estimación preliminar verificable. No se mostrará el resultado.');
   setCompleted({request,result:response.data});
  }catch(err){setError(errorText(err));}finally{setBusy(false);}
 };
 return <Stack spacing={3} sx={{maxWidth:1000,mx:'auto'}}>
  <Box><Typography variant="overline">Laboratorio / cabidas</Typography><Typography component="h1" variant="h4" gutterBottom>Estimación preliminar de cabida</Typography><Typography color="text.secondary">Modelo aritmético de escenario. No valida cumplimiento urbanístico ni sustituye una revisión profesional.</Typography></Box>
  <Alert severity="warning">Experimental. No usar para compras de terreno, permisos, evaluación comercial o decisiones de edificación.</Alert>
  <Paper variant="outlined" sx={{p:3}}>
   <Typography component="h2" variant="h6" gutterBottom>01 · Certificado de Informaciones Previas</Typography>
   <Stack direction={{xs:'column',sm:'row'}} spacing={2} alignItems={{sm:'center'}}>
    <Button component="label" variant="outlined" disabled={busy}>Seleccionar archivo<input type="file" accept=".pdf,.jpg,.jpeg,.png" hidden onChange={selectFile} disabled={busy}/></Button>
    <Typography sx={{overflowWrap:'anywhere'}}>{file?.name||'PDF, JPG o PNG · máximo 10 MB'}</Typography>
    <Button variant="contained" disabled={!file||busy} onClick={extract}>Extraer datos</Button>
   </Stack>
  </Paper>
  {original&&<Paper variant="outlined" sx={{p:3}}>
   <Typography component="h2" variant="h6" gutterBottom>02 · Revisar datos de origen</Typography>
   <Typography color="text.secondary" variant="body2" sx={{mb:2}}>Comprueba cada valor contra tu certificado. Los campos vacíos no se estiman. Una corrección se identifica como declaración del operador, no como extracción certificada.</Typography>
   <Typography variant="body2" sx={{mb:2}}>Rol: {original.rol||'No extraído'} · Comuna: {original.comuna||'No extraída'} · Zona CIP: {original.zona||'No extraída'}</Typography>
   <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',sm:'1fr 1fr'},gap:2}}>
    {CERTIFICATE_NUMBERS.map(([name,label])=>numberField(label,name,reviewed[name]??'',changeReviewed,busy,original[name]==null?(original.additional_data?.numeric_extraction_issues?.[name]||'No extraído.')+' Declara solo un valor verificado.':`Extraído: ${original[name]}`))}
   </Box>
  </Paper>}
  {original&&<Paper variant="outlined" sx={{p:3}}>
   <Typography component="h2" variant="h6" gutterBottom>03 · Definir escenario</Typography>
   <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',sm:'1fr 1fr'},gap:2}}>
    {numberField('Número de pisos','floors',scenario.floors,changeScenario,busy,'Cantidad modelada, no permiso.')}
    {numberField('Altura supuesta por piso (m)','floor_height_m',scenario.floor_height_m,changeScenario,busy,'Declara una altura para el modelo.')}
    <TextField select size="small" label="Uso de escenario" name="zone_type" value={scenario.zone_type} onChange={changeScenario} disabled={busy} helperText="Categoría de cálculo, no zonificación oficial.">
     <MenuItem value="">Seleccionar</MenuItem>{['residencial','comercial','industrial','mixto'].map(x=><MenuItem key={x} value={x}>{x}</MenuItem>)}
    </TextField>
    {['residencial','mixto'].includes(scenario.zone_type)&&numberField('Superficie bruta supuesta por vivienda (m²)','min_dwelling_area',scenario.min_dwelling_area,changeScenario,busy,'Supuesto aritmético; no mínimo legal.')}
   </Box>
   <FormControlLabel sx={{mt:2,display:'flex'}} control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>{setConfirmed(e.target.checked);setCompleted(null);}}/>} label="He revisado los datos de origen y los supuestos de este escenario. Entiendo que no es una aprobación."/>
   <Button variant="contained" disabled={!confirmed||busy} onClick={calculate}>Calcular estimación</Button>
  </Paper>}
  {busy&&<Typography role="status">Procesando…</Typography>}
  {error&&<Alert severity="error">{error}</Alert>}
  {completed&&<Results key={JSON.stringify(completed.request)} request={completed.request} result={completed.result}/>}
 </Stack>;
}
