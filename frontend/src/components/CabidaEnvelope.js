import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,MenuItem,Paper,TextField,Typography} from '@mui/material';
import axios from 'axios';
import {formatCabida,numericValue,SCENARIO_ZONES} from './cabidasExperimental';
import CabidaDensityEquivalence from './CabidaDensityEquivalence';

const BASES=[['gross_parcel','Terreno bruto'],['net_parcel','Terreno neto']];
const groups=[
 {title:'01 · Datos normativos declarados',note:'Indica el texto y fecha de la referencia aplicable al predio. Los datos y referencias no se comprueban automáticamente.',fields:[
  ['gross_parcel_area_m2','Superficie bruta del predio (m²)',true],
  ['net_parcel_area_m2','Superficie neta tras afectaciones (m²)',true],
  ['constructibility_coefficient','Coeficiente de constructibilidad',true],
  ['constructibility_basis','Base del coeficiente',true,BASES],
  ['occupation_basis','Base de ocupación',true,BASES],
  ['max_occupation_first_pct','Ocupación máxima primer nivel (%)',true],
  ['max_occupation_upper_pct','Ocupación máxima niveles superiores (%)',true],
  ['max_height_m','Altura máxima declarada (m)',true],
  ['max_floors','Tope de pisos declarado',true]
 ]},
 {title:'02 · Huella geométrica declarada',note:'Área disponible tras retiros, rasantes u otras restricciones. No se calcula a partir de la superficie del terreno. Si no conoces la huella, déjala sin declarar.',fields:[
  ['first_floor_buildable_area_m2','Huella geométrica primer nivel (m²)',true],
  ['upper_floor_buildable_area_m2','Huella geométrica niveles superiores (m²)',true]
 ]},
 {title:'03 · Hipótesis del escenario',note:'No son normas. Usa punto o coma decimal sin separador de miles; separa las alturas de pisos con punto y coma.',fields:[
  ['floor_heights_m','Alturas por piso (m), separadas por ;',false],
  ['additional_height_m','Altura adicional de techumbre u otros (m)',false],
  ['computable_fraction','Fracción computable / bruta (0 < valor ≤ 1)',false],
 ]},
 {title:'04 · Viviendas y densidad (si aplica)',note:'La falta de densidad o superficie útil impide obtener una cota de viviendas. Usa la densidad aplicable y su área bruta específica (no necesariamente la superficie predial), o un máximo explícito de unidades, si consta.',housing:true,fields:[
  ['density_limit_dwellings_per_ha','Densidad límite (viviendas/ha)',true],
  ['density_basis','Base de densidad',true,[['gross_density_area','Área bruta de densidad declarada']]],
  ['gross_density_area_m2','Área bruta de densidad (m², independiente del predio)',true],
  ['density_limit_max_dwellings','Tope explícito de viviendas',true],
  ['housing_net_fraction','Fracción neta vivienda / bruta',false],
  ['target_dwelling_area_m2','Superficie neta objetivo por vivienda (m²)',false]
 ]}
];
const BOUNDS=[
 ['gross_upper_bound_m2','Cota bruta del escenario',' m²'],
 ['computable_upper_bound_m2','Cota de superficie computable',' m²'],
 ['first_floor_footprint_limit_m2','Huella primer nivel',' m²'],
 ['upper_floor_footprint_limit_m2','Huella niveles superiores',' m²'],
 ['height_modeled_floor_count','Pisos modelados',''],
 ['modeled_height_m','Altura modelada',' m'],
 ['dwelling_upper_bound','Cota de viviendas',''],
 ['density_dwelling_limit','Cota por densidad',''],
 ['constructibility_limit_computable_m2','Cota computable por constructibilidad',' m²'],
 ['first_floor_occupation_limit_m2','Cota por ocupación primer nivel',' m²'],
 ['upper_floor_occupation_limit_m2','Cota por ocupación niveles superiores',' m²']
];
const labels=Object.fromEntries(groups.flatMap(g=>g.fields.map(f=>[f[0],f[1]])));
const constraintLabels={constructibility:'Constructibilidad declarada',sum_of_modeled_floor_footprints:'Suma de huellas de pisos modelados',declared_max_height:'Altura máxima declarada',declared_max_floors:'Tope de pisos declarado',no_modeled_floors:'Sin pisos modelados',no_first_floor_footprint:'Huella de primer nivel igual a cero',housing_net_area_division:'División de área neta por superficie objetivo',density:'Densidad declarada'};
const housing=zone=>['residencial','mixto'].includes(zone);
const integers=['max_floors','density_limit_max_dwellings'];
const zeroAllowed=['additional_height_m','density_limit_max_dwellings','density_limit_dwellings_per_ha','net_parcel_area_m2','first_floor_buildable_area_m2','upper_floor_buildable_area_m2','constructibility_coefficient','max_occupation_first_pct','max_occupation_upper_pct','max_height_m','max_floors'];
const NA_FIELDS=['max_floors','max_height_m','constructibility_coefficient','max_occupation_first_pct','max_occupation_upper_pct'];

export function createEnvelopeRequest(values,evidence,notApplicable=[]){
 if(!SCENARIO_ZONES.includes(values.use_category))throw Error('Selecciona el uso del escenario.');
 const body={use_category:values.use_category,evidence:{}};
 if(notApplicable.some(x=>!NA_FIELDS.includes(x)))throw Error('Declaración de inaplicabilidad inválida.');
 if(notApplicable.length)body.not_applicable=[...new Set(notApplicable)];
 for(const group of groups){
  if(group.housing&&!housing(values.use_category))continue;
  for(const [key,label,documentary,options] of group.fields){
   const raw=values[key];
   const exempt=notApplicable.includes(key);
   if(!exempt&&(raw==null||raw===''))continue;
   if(exempt&&raw!==''&&raw!=null)throw Error(label+': no declares un valor y una ausencia de límite a la vez.');
   let value;
   if(exempt){value=null;}else if(options){
    if(!options.some(([v])=>v===raw))throw Error(label+': selección inválida.');
    value=raw;
   }else if(key==='floor_heights_m'){
    value=String(raw).split(';').map(x=>numericValue(x.trim()));
    if(!value.length||value.length>200||value.some(x=>x===null))throw Error(label+': ingresa una lista de alturas positivas (hasta 200 pisos).');
   }else{
    const limit=key.endsWith('_pct')?100:key.endsWith('_fraction')?1:Infinity;
    value=zeroAllowed.includes(key)&&/^[0]+(?:[.,]0+)?$/.test(String(raw))?0:numericValue(raw,integers.includes(key),limit);
    if(value===null)throw Error(label+': número inválido.');
   }
   if(!exempt)body[key]=value;
   if(documentary){
    const source=evidence[key];
    if(source?.reference&&source?.date){
     if(source.reference.trim()!==source.reference||source.reference.length>300||!/^\d{4}-\d{2}-\d{2}$/.test(source.date))throw Error(label+': identifica una referencia y fecha válidas.');
     body.evidence[key]={reference:source.reference,date:source.date};
    }
   }
  }
 }
 return body;
}

export default function CabidaEnvelope({seed=null}){
 const [values,setValues]=useState(()=>({use_category:'',...(seed||{})})),[evidence,setEvidence]=useState({}),[notApplicable,setNotApplicable]=useState([]),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const pending=useRef(null);
 useEffect(()=>()=>pending.current?.abort(),[]);
 const invalidate=()=>{setResult(null);setError('');};
 const change=(key,value)=>{setValues(prev=>({...prev,[key]:value}));setEvidence(prev=>({...prev,[key]:{}}));invalidate();};
 const toggleNA=(key,checked)=>{setNotApplicable(prev=>checked?[...prev,key]:prev.filter(f=>f!==key));change(key,'');};
 const sourceChange=(key,field,value)=>{setEvidence(prev=>({...prev,[key]:{...prev[key],[field]:value}}));invalidate();};
 const run=async()=>{
  if(busy)return;setError('');setResult(null);
  const controller=new AbortController();
  try{
   const request=createEnvelopeRequest(values,evidence,notApplicable);
   setBusy(true);pending.current=controller;
   const response=await axios.post('/api/v1/calculate/cabida-envelope',request,{signal:controller.signal});
   if(controller.signal.aborted)return;
   const data=response.data;
   if(!['INSUFFICIENT_DATA','BOUNDED_SCENARIO'].includes(data?.status)||data.professional_approval!==false||data.zoning_compliance_verified!==false||
      !Array.isArray(data.missing_inputs)||!Array.isArray(data.active_constraints)||!Array.isArray(data.limitations)||!data.bounds||
      (data.status==='BOUNDED_SCENARIO'&&(typeof data.bounds.gross_upper_bound_m2!=='number'||!Number.isFinite(data.bounds.gross_upper_bound_m2)||data.bounds.gross_upper_bound_m2<0)))throw Error('El servidor no devolvió una evaluación acotada válida.');
   setResult(data);
  }catch(e){if(!controller.signal.aborted)setError(typeof e.response?.data?.detail==='string'?e.response.data.detail:e.message||'No se pudo calcular.');}
  finally{if(!controller.signal.aborted)setBusy(false);if(pending.current===controller)pending.current=null;}
 };
 return <Paper component="section" className="cabidas-stage" variant="outlined">
  <Typography component="h2" variant="h6">Modelo por restricciones adicionales</Typography>
  <Typography color="text.secondary" variant="body2" sx={{mt:1,mb:2}}>Este cálculo independiente combina límites declarados de terreno, ocupación, constructibilidad, altura y huella. No interpreta normas ni genera geometría: si falta información necesaria, el servidor se abstiene de presentar una cota general. Los campos vacíos permanecen vacíos.</Typography>
  {seed&&<Alert severity="info" sx={{mb:2}}>Copiamos los límites y supuestos revisados como punto de partida, no su aplicabilidad. Declara las referencias, las superficies brutas/netas y las restricciones que faltan; no se presupone que toda la superficie del CIP tenga la misma base de cálculo.</Alert>}
  <TextField fullWidth select size="small" label="Uso del escenario acotado" value={values.use_category} disabled={busy} onChange={e=>change('use_category',e.target.value)}>
   <MenuItem value="">Seleccionar</MenuItem>{SCENARIO_ZONES.map(zone=><MenuItem key={zone} value={zone}>{zone}</MenuItem>)}
  </TextField>
  {groups.filter(group=>!group.housing||housing(values.use_category)).map(group=><section className="cabidas-envelope-group" key={group.title}>
   <Typography component="h3" variant="subtitle1">{group.title}</Typography><Typography variant="body2" color="text.secondary" sx={{mb:2}}>{group.note}</Typography>
   <Box className="cabidas-envelope-fields">
    {group.fields.map(([key,label,documentary,options])=><div key={key}>
     {options?<TextField fullWidth size="small" select label={label} value={values[key]??''} disabled={busy} onChange={e=>change(key,e.target.value)}>
      <MenuItem value="">Sin declarar</MenuItem>{options.map(([value,text])=><MenuItem key={value} value={value}>{text}</MenuItem>)}
     </TextField>:<TextField fullWidth size="small" label={label} value={values[key]??''} disabled={busy||notApplicable.includes(key)} onChange={e=>change(key,e.target.value)} inputProps={{inputMode:key==='floor_heights_m'?'text':'decimal'}}/>}
     {NA_FIELDS.includes(key)&&<FormControlLabel control={<Checkbox size="small" checked={notApplicable.includes(key)} disabled={busy} onChange={e=>toggleNA(key,e.target.checked)}/>} label="Sin límite específico declarado (requiere fuente)"/>}
     {documentary&&(values[key]||notApplicable.includes(key))&&<details className="cabidas-envelope-evidence"><summary>{evidence[key]?.reference&&evidence[key]?.date?'Referencia declarada · no verificada':'Indicar referencia y fecha (necesarias)'}</summary>
      <Box className="cabidas-envelope-evidence-fields">
       <TextField size="small" fullWidth label={'Referencia · '+label} value={evidence[key]?.reference??''} disabled={busy} onChange={e=>sourceChange(key,'reference',e.target.value)} inputProps={{maxLength:300}}/>
       <TextField size="small" fullWidth label={'Fecha · '+label} type="date" InputLabelProps={{shrink:true}} value={evidence[key]?.date??''} disabled={busy} onChange={e=>sourceChange(key,'date',e.target.value)}/>
      </Box></details>}
    </div>)}
   </Box>
  </section>)}
  {housing(values.use_category)&&<details className="cabidas-envelope-group"><summary>Consultar equivalencia de densidad bruta · regla de fecha fija</summary><CabidaDensityEquivalence/></details>}
  <Button variant="contained" disabled={!values.use_category||busy} onClick={run}>{busy?'Evaluando…':'Evaluar restricciones declaradas'}</Button>
  {error&&<Alert severity="error" sx={{mt:2}}>{error}</Alert>}
  {result&&<Box className="cabidas-envelope-result" sx={{mt:3}}>
   <Typography component="h3" variant="h6">{(result.geometry_status||result.status)==='INSUFFICIENT_DATA'?'Sin datos suficientes para una cota general':'Cota del escenario declarado'}</Typography>
   {result.housing_status==='INSUFFICIENT_DATA'&&<Typography variant="body2" color="text.secondary">Sin datos suficientes para una cota de viviendas, aunque existan cotas geométricas parciales o generales.</Typography>}
   <Alert severity="warning" sx={{my:2}}>No valida cumplimiento urbanístico, geometría del predio ni permisos. {result.polygon_geometry_verified===false?'Las áreas son declaraciones del operador, sin polígono verificado.':''}</Alert>
   <dl>{BOUNDS.map(([key,label,unit])=><React.Fragment key={key}><dt>{label}</dt><dd>{result.bounds[key]==null?'No calculado':formatCabida(result.bounds[key],unit)}</dd></React.Fragment>)}</dl>
   {!!result.missing_inputs.length&&<Box className="cabidas-limitations"><Typography component="h4" variant="subtitle1">Datos o fuentes pendientes</Typography><ul>{result.missing_inputs.map((item,i)=><li key={i}>{labels[item.field]||item.field}: {item.reason}</li>)}</ul></Box>}
   {!!result.active_constraints.length&&<Box className="cabidas-limitations"><Typography component="h4" variant="subtitle1">Restricciones activas del escenario</Typography><ul>{result.active_constraints.map((item,i)=><li key={i}>{constraintLabels[item]||String(item).replaceAll('_',' ')}</li>)}</ul></Box>}
   <Box className="cabidas-limitations"><Typography component="h4" variant="subtitle1">Límites del modelo</Typography><ul>{result.limitations.map((item,i)=><li key={i}>{item}</li>)}</ul></Box>
   {result.input_evidence&&Object.keys(result.input_evidence).length>0&&<details className="cabidas-limitations"><summary>Referencias y aplicabilidad declaradas · no verificadas</summary><dl>{Object.entries(result.input_evidence).map(([field,source])=><React.Fragment key={field}><dt>{labels[field]||field}</dt><dd>{source.reference} · {source.date}{result.applicability?.[field]==='NO_SPECIFIC_LIMIT_DECLARED'?' · sin límite específico declarado':''}</dd></React.Fragment>)}</dl></details>}
   {result.exact_bounds&&<details className="cabidas-limitations"><summary>Detalle aritmético exacto del escenario</summary><dl>{Object.entries(result.exact_bounds).map(([field,value])=><React.Fragment key={field}><dt>{BOUNDS.find(row=>row[0]===field)?.[1]||field.replaceAll('_',' ')}</dt><dd>{value}</dd></React.Fragment>)}</dl>{result.scenario_sha256&&<Typography variant="caption">Huella del escenario (no acredita fuente): {result.scenario_sha256}</Typography>}</details>}
   <Typography variant="caption">Este modelo no emite informes PDF ni sustituye un estudio normativo. El PDF del escenario básico no documenta estas restricciones adicionales.</Typography>
  </Box>}
 </Paper>;
}
