// Independent, versioned arithmetic calculator. It does not populate the
// constraints of the envelope automatically and does not return a legal cap.
import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,MenuItem,TextField,Typography} from '@mui/material';
import axios from 'axios';
import {numericValue} from './cabidasExperimental';
const VERSION='OGUC-2026-10-02';
const SOURCE='https://www.bcn.cl/leychile/navegar?idNorma=8201&idVersion=2026-10-02';

function rational(value){
 if(!value||typeof value.numerator!=='string'||typeof value.denominator!=='string'||typeof value.approximate!=='number'||!Number.isFinite(value.approximate))return 'No calculado';
 return value.numerator+'/'+value.denominator+' (≈ '+new Intl.NumberFormat('es-CL',{maximumFractionDigits:6}).format(value.approximate)+')';
}
export default function CabidaDensityEquivalence(){
 const [values,setValues]=useState({unit:'',density:'',reference:'',date:'',gross:'',grossReference:'',grossDate:''});
 const [snapshot,setSnapshot]=useState(false),[dwelling,setDwelling]=useState(false),[error,setError]=useState(''),[result,setResult]=useState(null),[busy,setBusy]=useState(false);
 const active=useRef(null);
 useEffect(()=>()=>active.current?.abort(),[]);
 const change=(key,value)=>{setValues(prev=>({...prev,[key]:value}));setSnapshot(false);setDwelling(false);setResult(null);setError('');};
 const run=async()=>{
  if(!snapshot||!dwelling||busy)return;
  setError('');setResult(null);
  const controller=new AbortController();
  try{
   const quantity=numericValue(values.density),gross=numericValue(values.gross);
   if(!quantity||!values.unit||!values.reference.trim()||!values.date)throw Error('Completa la densidad, unidad, referencia y fecha.');
   if(values.gross!==''&&(!gross||!values.grossReference.trim()||!values.grossDate))throw Error('Completa superficie bruta de densidad, referencia y fecha, o déjala vacía.');
   const request={rule_snapshot:VERSION,applicable_snapshot_confirmed:true,residential_dwelling_destination:true,density_unit:values.unit,density_value:quantity,density_evidence:{reference:values.reference,date:values.date},scenario:'base'};
   if(gross)Object.assign(request,{gross_density_area_m2:gross,gross_area_evidence:{reference:values.grossReference,date:values.grossDate}});
   active.current=controller;setBusy(true);
   const response=await axios.post('/api/v1/calculate/density-equivalence',request,{signal:controller.signal});
   if(controller.signal.aborted)return;
   const data=response.data;
   if(!['CONDITIONAL_EQUIVALENCE','INCOMPLETE'].includes(data?.status)||data.rule_snapshot!==VERSION||data.professional_approval!==false||data.legal_dwelling_limit!==null)throw Error('No se devolvió una equivalencia condicionada válida.');
   setResult(data);
  }catch(e){if(!controller.signal.aborted)setError(typeof e.response?.data?.detail==='string'?e.response.data.detail:e.message);}
  finally{if(!controller.signal.aborted)setBusy(false);if(active.current===controller)active.current=null;}
 };
 const input=(key,label,date=false)=><TextField size="small" fullWidth label={label} value={values[key]} disabled={busy} onChange={e=>change(key,e.target.value)} {...(date?{type:'date',InputLabelProps:{shrink:true}}:{})}/>;
 return <Box sx={{mt:2}}>
  <Typography variant="body2">Equivalencia aritmética base para destino vivienda según <a href={SOURCE} target="_blank" rel="noopener noreferrer">OGUC art. 2.1.22 · D.S. 68, D.O. 02-10-2026</a>. No determina qué versión es aplicable; no incluye proximidad, regímenes transitorios ni redondeo administrativo.</Typography>
  <Box className="cabidas-scenario" sx={{my:2}}>
   <TextField size="small" select label="Unidad de densidad bruta declarada" value={values.unit} disabled={busy} onChange={e=>change('unit',e.target.value)}>
    <MenuItem value="">Seleccionar</MenuItem><MenuItem value="gross_habitants_per_ha">Habitantes / ha bruta</MenuItem><MenuItem value="prc_dwellings_per_ha">Viviendas / ha del PRC</MenuItem>
   </TextField>
   {input('density','Densidad declarada')}{input('reference','Referencia de densidad')}{input('date','Fecha de referencia de densidad',true)}
   {input('gross','Superficie bruta de densidad (m²), opcional')}
   {values.gross!==''&&<>{input('grossReference','Referencia de superficie bruta de densidad')}{input('grossDate','Fecha de referencia de superficie bruta',true)}</>}
  </Box>
  <FormControlLabel control={<Checkbox checked={snapshot} disabled={busy} onChange={e=>{setSnapshot(e.target.checked);setResult(null);}}/>} label="Confirmo que selecciono esta versión normativa de fecha fija para una equivalencia aritmética."/>
  <FormControlLabel control={<Checkbox checked={dwelling} disabled={busy} onChange={e=>{setDwelling(e.target.checked);setResult(null);}}/>} label="El escenario declarado tiene destino vivienda."/>
  <Button variant="outlined" disabled={!snapshot||!dwelling||busy} onClick={run}>{busy?'Consultando…':'Consultar equivalencia condicionada'}</Button>
  {error&&<Alert severity="error" sx={{mt:2}}>{error}</Alert>}
  {result&&<Box className="cabidas-limitations">
   <Typography component="h4" variant="subtitle1">{result.status==='INCOMPLETE'?'Equivalencia no disponible':'Equivalencia condicionada · no límite legal'}</Typography>
   {result.blocker&&<Typography>{result.blocker}</Typography>}
   <Typography>Viviendas equivalentes/ha: {rational(result.equivalent_dwellings_per_ha)}</Typography>
   <Typography>Cociente bruto sin redondeo: {rational(result.unrounded_equivalent_dwelling_count)}</Typography>
   <Typography variant="caption">No se transfiere automáticamente al cálculo de cabida ni se usa como número de viviendas permitido.</Typography>
   {!!result.limitations?.length&&<ul>{result.limitations.map((s,i)=><li key={i}>{s}</li>)}</ul>}
  </Box>}
 </Box>;
}
