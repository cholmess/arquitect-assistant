import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,MenuItem,Paper,TextField,Typography} from '@mui/material';
import axios from 'axios';
import {Link} from 'react-router-dom';
import {keepForSite} from './studio/siteHandoff';
import {numericValue} from './cabidasExperimental';

const fields=[
 ['width','Ancho del predio (m)'],['depth','Fondo del predio (m)'],
 ['street','Distancia entre líneas oficiales (m)'],['front','Antejardín declarado (m)'],
 ['angle','Rasante declarada para los cuatro lados (°)'],['setback','Mínimo local declarado para los tres vecinos (m)'],
 ['cuts','Cotas de altura (m), separadas por ;']
];
const blank={width:'',depth:'',street:'',front:'',angle:'',setback:'',cuts:'',openings:'',parcelRef:'',parcelDate:'',ruleRef:'',ruleDate:''};
const example={width:'30',depth:'40',street:'20',front:'5',angle:'70',setback:'0',cuts:'3;6;9',openings:'without_openings',parcelRef:'Ejemplo matemático sintético (no predio real)',parcelDate:'2026-10-02',ruleRef:'Ejemplo OGUC 2.6.3, revisión 02-10-2026',ruleDate:'2026-10-02'};
const fmt=(n)=>new Intl.NumberFormat('es-CL',{maximumFractionDigits:2}).format(n);
function zeroOrPositive(raw) {return /^0+(?:[.,]0+)?$/.test(raw)?0:numericValue(raw);}

export function createPlanarRequest(v,confirmed){
 if(!confirmed)throw Error('Confirma el ámbito geométrico y los datos declarados.');
 const dimensions=[v.width,v.depth,v.street,v.angle].map(x=>numericValue(x));
 const [width,depth,street,angle]=dimensions;
 const front=zeroOrPositive(v.front),setback=zeroOrPositive(v.setback);
 const cuts=v.cuts.split(';').map(x=>numericValue(x.trim()));
 if(dimensions.some(x=>x===null)||front===null||setback===null||street>100||angle<1||angle>=90||cuts.some(x=>x===null)||cuts.length>30||cuts.some((x,i)=>i&&x<=cuts[i-1]))throw Error('Revisa dimensiones, ángulo y cotas crecientes (máximo 30).');
 if(!['with_openings','without_openings'].includes(v.openings))throw Error('Declara si los tres lados vecinos tienen vanos.');
 if(!v.parcelRef.trim()||!v.ruleRef.trim()||!/^\d{4}-\d{2}-\d{2}$/.test(v.parcelDate)||!/^\d{4}-\d{2}-\d{2}$/.test(v.ruleDate))throw Error('Indica referencia y fecha del predio y de las restricciones.');
 const face={openings:v.openings,declared_angle_deg:angle,local_min_setback_m:setback};
 return {rule_snapshot:'OGUC-2026-10-02',scope_confirmed:true,scenario_type:'flat_rectangular_isolated_single_ordinary_street',
  parcel_width_m:width,parcel_depth_m:depth,height_cuts_m:cuts,front_setback_m:front,width_between_official_lines_m:street,front_angle_deg:angle,
  left:face,right:face,rear:face,parcel_evidence:{reference:v.parcelRef.trim(),date:v.parcelDate},restriction_evidence:{reference:v.ruleRef.trim(),date:v.ruleDate}};
}

function SlicePlan({dimensions,cut}){
 const width=dimensions.parcel_width_m,depth=dimensions.parcel_depth_m;
 const scale=Math.min(248/width,175/depth),w=width*scale,h=depth*scale,x=24+(248-w)/2,y=20;
 const box=cut.slice_polygon_m?.map(([a,b])=>[x+a*scale,y+(depth-b)*scale]);
 return <svg viewBox="0 0 296 236" role="img" aria-label={'Corte a '+fmt(cut.height_m)+' metros'}>
  <rect x={x} y={y} width={w} height={h} fill="#efeee7" stroke="#777b70" strokeWidth="1" strokeDasharray="4 3"/>
  {box&&<polygon points={box.map(p=>p.join(',')).join(' ')} fill="#d8dfd1" stroke="#4d664a" strokeWidth="1.5"/>}
  <path d={'M'+x+','+(y+h+5)+' h'+w} stroke="#474d44" strokeWidth="2"/>
  <text x="148" y={y+h+23} fontSize="10" textAnchor="middle" fill="#596055">Línea oficial · frente vial</text>
 </svg>
}

export default function CabidaPlanarCuts(){
 const [values,setValues]=useState(blank),[confirmed,setConfirmed]=useState(false),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const pending=useRef(null);
 useEffect(()=>()=>pending.current?.abort(),[]);
 const edit=(key,value)=>{setValues(v=>({...v,[key]:value}));setConfirmed(false);setResult(null);setError('');};
 const loadExample=()=>{setValues(example);setConfirmed(false);setResult(null);setError('');};
 const run=async()=>{
  const controller=new AbortController();setError('');setResult(null);
  try{
   const request=createPlanarRequest(values,confirmed);
   pending.current=controller;setBusy(true);
   const {data}=await axios.post('/api/v1/calculate/planar-cuts',request,{signal:controller.signal});
   if(controller.signal.aborted)return;
   if(data?.status!=='CONDITIONAL_GEOMETRY_ONLY'||data.professional_approval!==false||data.zoning_compliance_verified!==false||!Array.isArray(data.cuts)||data.cuts.length!==request.height_cuts_m.length||data.cuts.some((r,i)=>r.height_m!==request.height_cuts_m[i]||!Number.isFinite(r.rectangular_slice_area_m2)||r.rectangular_slice_area_m2<0))throw Error('Respuesta de cortes incompleta.');
   setResult({data,request});
  }catch(e){if(!controller.signal.aborted)setError(typeof e.response?.data?.detail==='string'?e.response.data.detail:e.message);}
  finally{if(!controller.signal.aborted)setBusy(false);if(pending.current===controller)pending.current=null;}
 };
 return <Paper component="section" className="cabidas-stage" variant="outlined">
  <Typography className="studio-kicker">Envolvente / cortes geométricos</Typography>
  <Typography component="h2" variant="h5">Rasantes y distanciamientos</Typography>
  <Typography variant="body2" color="text.secondary" sx={{my:1}}>Calcula cortes horizontales para un terreno rectangular plano, edificio aislado, un frente vial ordinario con ambas líneas oficiales y tres vecinos. Esta vista exige el mismo ángulo y condición de vanos en los tres vecinos; otros casos necesitan un modelo específico.</Typography>
  <Button variant="outlined" disabled={busy} onClick={loadExample} sx={{mb:2}}>Cargar ejemplo matemático</Button>
  <Box className="cabidas-envelope-fields">
   {fields.map(([k,label])=><TextField key={k} size="small" label={label} disabled={busy} value={values[k]} onChange={e=>edit(k,e.target.value)} inputProps={{inputMode:k==='cuts'?'text':'decimal'}}/>)}
   <TextField select size="small" label="Vanos en los tres lados vecinos" value={values.openings} disabled={busy} onChange={e=>edit('openings',e.target.value)}>
    <MenuItem value="">Sin declarar</MenuItem><MenuItem value="with_openings">Con vanos</MenuItem><MenuItem value="without_openings">Sin vanos</MenuItem>
   </TextField>
   {[['parcelRef','Referencia del predio'],['ruleRef','Referencia de restricciones']].map(([k,label])=><TextField key={k} size="small" label={label} value={values[k]} disabled={busy} onChange={e=>edit(k,e.target.value)} inputProps={{maxLength:512}}/>)}
   {[['parcelDate','Fecha del antecedente predial'],['ruleDate','Fecha de la regla declarada']].map(([k,label])=><TextField key={k} type="date" size="small" label={label} InputLabelProps={{shrink:true}} value={values[k]} disabled={busy} onChange={e=>edit(k,e.target.value)}/>)}
  </Box>
  <FormControlLabel sx={{my:2,alignItems:'flex-start'}} control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>{setConfirmed(e.target.checked);setResult(null);}}/>} label="Confirmo que el ámbito plano, rectangular y aislado aplica al escenario, y que declaré rasantes, antejardín y mínimos locales. No es una aprobación."/>
  <Button variant="contained" disabled={busy||!confirmed} onClick={run}>{busy?'Calculando…':'Calcular cortes'}</Button>
  {error&&<Alert severity="error" sx={{mt:2}}>{error}</Alert>}
  {result&&<Box sx={{mt:3}}>
   <Button component={Link} to="/juego" variant="outlined" sx={{mb:2}} onClick={()=>keepForSite({width:result.request.parcel_width_m,depth:result.request.parcel_depth_m,street:result.request.width_between_official_lines_m,front:result.request.front_setback_m,angle:result.request.front_angle_deg,setback:result.request.left.local_min_setback_m,source:result.request.restriction_evidence.reference})}>Usar este terreno en los planos</Button>
   <Alert severity="warning">Cortes geométricos aproximados, no área edificable legal ni áreas computables. No verifica altura permitida, densidad, ocupación, diseño ni cumplimiento.</Alert>
   <Box className="cabidas-cuts-grid">{result.data.cuts.map(cut=><div key={cut.height_m} className="cabidas-cut"><Typography className="studio-kicker">Cota +{fmt(cut.height_m)} m</Typography><SlicePlan dimensions={result.request} cut={cut}/><strong>{fmt(cut.rectangular_slice_area_m2)} m²</strong><Typography variant="caption" display="block">Área del corte rectangular</Typography></div>)}</Box>
   <Box className="cabidas-limitations"><Typography variant="subtitle1">Base y límites del modelo</Typography><ul>{result.data.limitations.map((s,i)=><li key={i}>{s}</li>)}</ul><a href="https://www.bcn.cl/leychile/navegar?idNorma=8201&idVersion=2026-10-02" target="_blank" rel="noopener noreferrer">OGUC · artículo 2.6.3, versión 02-10-2026</a></Box>
  </Box>}
 </Paper>
}
