import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Chip,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {emptyRetailProgram,fictionalRetailProgram,validRetailParent,retailRequest,readRetailResponse} from './plusRetailLayoutModel';
import {sha256Bytes} from './dossierModel';
import './PlusRetailLayout.css';
import PlusRetailConceptExport from './PlusRetailConceptExport';
import brand from '../brand.json';

const number=new Intl.NumberFormat('es-CL',{maximumFractionDigits:6});
const fmt=v=>v===null?'No calculable':number.format(v);
const reasonText={
 site_envelope_blocked:'La cabida conceptual de origen está bloqueada.',
 unit_row_exceeds_footprint_width:'La fila de recintos excede el ancho de la huella.',
 unit_depth_plus_aisle_exceeds_footprint_depth:'El fondo de recintos más la banda peatonal excede el fondo de la huella.',
 program_exceeds_ground_footprint_area:'El área requerida por el programa excede el área de planta baja de la huella.',
 parking_rectangle_outside_parcel:'El rectángulo declarado de estacionamiento queda fuera del terreno supuesto.',
 parking_rectangle_overlaps_building_footprint:'El rectángulo declarado de estacionamiento se solapa con la huella completa.',
 program_has_no_millimetre_grid_placement:'No hay posición admisible del programa en la malla de 1 mm.',
 layout_geometry_unverified:'No se pudo comprobar la relación geométrica de los rectángulos.'
};
const fields={unit_count:'Cantidad explícita de recintos iguales',unit_frontage_m:'Frente por recinto (m)',unit_depth_m:'Fondo por recinto (m)',aisle_depth_m:'Fondo de banda peatonal (m)'};
const parkingFields={x_m:'X desde izquierda (m)',y_m:'Y desde frente (m)',width_m:'Ancho del rectángulo (m)',depth_m:'Fondo del rectángulo (m)'};
const metrics={
 required_program_width_m:['Ancho requerido','m'],required_program_depth_m:['Fondo requerido','m'],unit_area_m2:['Área esquemática por recinto','m²'],total_unit_area_m2:['Área esquemática total recintos','m²'],aisle_area_m2:['Área de banda','m²'],required_program_area_m2:['Área requerida del programa','m²'],ground_footprint_area_m2:['Área de huella planta baja','m²'],unassigned_ground_footprint_area_m2:['Área de huella sin asignar','m²'],declared_parking_rectangle_area_m2:['Área del rectángulo declarado de estacionamiento','m²']
};
function Field({label,value,onChange,step='0.001'}){
 return <TextField fullWidth size="small" label={label} type="number" inputProps={{step,min:0}} value={value} onChange={e=>onChange(e.target.value)} required/>;
}
function RetailDiagram({layout}){
 const {parcel,envelope,footprint}=layout.site_envelope.rectangles,{units,aisle,parking}=layout.rectangles,pad=Math.max(parcel.width,parcel.depth)*.055;
 const draw=(r,fill,stroke,dash,key)=>r&&<rect key={key} x={r.x} y={r.y} width={r.width} height={r.depth} fill={fill} stroke={stroke} strokeWidth="1.45" strokeDasharray={dash} vectorEffect="non-scaling-stroke"/>;
 return <div className="plus-retail-diagram-box">
  <Typography component="h3" variant="subtitle1" fontWeight={700}>Fila conceptual dentro de la huella declarada</Typography>
  <svg className="plus-retail-diagram" role="img" aria-label={`Esquema rectangular: ${units.length} recintos idénticos, una banda peatonal${parking?', y un rectángulo de estacionamiento declarado':''}; no diseño arquitectónico`} viewBox={`${parcel.x-pad} ${parcel.y-pad} ${parcel.width+pad*2} ${parcel.depth+pad*2}`}>
   <title>Programa rectangular conceptual de planta baja</title><desc>La huella previa no cambia. Recintos idénticos en fila, banda peatonal declarada y, si existe, rectángulo de estacionamiento fuera de la huella. No son locales diseñados, circulación comprobada ni plazas.</desc>
   {draw(parcel,'#e6ebec','#344d53')}{draw(envelope,'#e9f2ed','#5e8574','3 2')}{draw(footprint,'#ffffff','#276f5d')}
   {parking&&draw(parking,'#d8e1f4','#45669d','5 3')}
   {draw(aisle,'#f9e7a9','#9b791e')}
   {units.map(u=>draw(u,'#91c9b4','#1b6c55',undefined,u.unit_index))}
   {units.length<=12&&units.map(u=><text key={'label'+u.unit_index} x={u.x+u.width/2} y={u.y+u.depth/2} dominantBaseline="central" textAnchor="middle" fontSize={Math.min(u.width,u.depth)*.25} fill="#15382c">{u.unit_index}</text>)}
  </svg>
  <ul className="plus-retail-legend"><li><i className="plus-retail-parcel"/>Terreno supuesto</li><li><i className="plus-retail-envelope"/>Rectángulo disponible</li><li><i className="plus-retail-footprint"/>Huella previa</li><li><i className="plus-retail-unit"/>Recintos</li><li><i className="plus-retail-aisle"/>Banda peatonal</li>{parking&&<li><i className="plus-retail-parking"/>Rectángulo de estacionamiento declarado</li>}</ul>
  <Typography variant="caption" color="text.secondary">Ejes locales X izquierda→derecha, Y frente→fondo. La huella no cambia. No se representan plazas, rampas, recorridos, accesos, muros, estructura ni instalaciones.</Typography>
  <details className="plus-retail-details"><summary>Ver coordenadas exactas de los rectángulos (m)</summary><ul>{units.map(u=><li key={u.unit_index}>Recinto {u.unit_index}: X {u.x}, Y {u.y}; ancho {u.width}, fondo {u.depth}</li>)}<li>Banda: X {aisle.x}, Y {aisle.y}; ancho {aisle.width}, fondo {aisle.depth}</li>{parking&&<li>Rectángulo declarado: X {parking.x}, Y {parking.y}; ancho {parking.width}, fondo {parking.depth}</li>}</ul></details>
 </div>;
}
function RetailResult({result,sourceStatus,onDownload}){
 const l=result.layout,ready=l.status==='layout_ready';
 return <Stack spacing={1.5} component="section" aria-label="Resultado del programa conceptual">
  <Stack direction="row" flexWrap="wrap" useFlexGap spacing={.6}><Chip size="small" color={ready?'info':'warning'} label={ready?'Programa rectangular calculado':'Programa bloqueado'}/>{sourceStatus==='synthetic'&&<Chip size="small" color="warning" label="FICTICIO · supuestos inventados"/>}</Stack>
  <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Referencia declarada al informe de escenario SHA-256: {result.parentScenarioSha}. No se reabrió ni verificó ese informe ni la fuente del sitio.</Typography>
  {!ready&&<Alert severity="warning">No se propone una distribución parcial ni se ajustan automáticamente cantidades, dimensiones o estacionamiento. Revisa tus supuestos y evalúa de nuevo.</Alert>}
  {l.reasons.length>0&&<ul>{l.reasons.map(k=><li key={k}>{reasonText[k]||k}</li>)}</ul>}
  <div className="plus-retail-metrics">{Object.entries(metrics).map(([k,[label,unit]])=><div className="plus-retail-metric" key={k}><Typography variant="caption" color="text.secondary">{label}</Typography><Typography fontWeight={700}>{l.metrics[k]===null?(k==='declared_parking_rectangle_area_m2'?'No declarado':'No calculable'):fmt(l.metrics[k])+' '+unit}</Typography></div>)}</div>
  {ready&&<RetailDiagram layout={l}/>}
  <Alert severity="warning">Es un test de encaje de rectángulos en planta baja, no un diseño de strip center, área útil/vendible, comprobación de accesibilidad, estacionamientos legales, seguridad, normativa o demanda. Los pisos superiores no se distribuyen.</Alert>
  <details className="plus-retail-details"><summary>Límites y huella exacta del informe conceptual</summary><ul>{l.limitations.map(v=><li key={v}>{v}</li>)}</ul><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 del informe recibido: {result.rawSha}</Typography></details>
  <Button variant="outlined" sx={{alignSelf:'flex-start'}} onClick={onDownload}>Descargar informe conceptual JSON exacto</Button>
  {ready&&<PlusRetailConceptExport geometry={l.site_envelope.assumptions} program={l.program} layout={l} layoutBytes={result.bytes} scopeKey={result.rawSha}/>}
 </Stack>;
}
export default function PlusRetailLayout({geometry,scenarioEnvelope,sourceStatus,scenarioKey}){
 const envelopeReady=validRetailParent(geometry,scenarioEnvelope,sourceStatus,scenarioKey);
 // Include the exact parent assumptions and envelope, not merely the visible
 // project name or a digest passed with different object contents.
 const key=JSON.stringify([scenarioKey,sourceStatus,geometry,scenarioEnvelope]);
 const [form,setForm]=useState(()=>emptyRetailProgram()),[formKey,setFormKey]=useState(key),[notice,setNotice]=useState(''),[busyKey,setBusyKey]=useState(null),[result,setResult]=useState(null),[error,setError]=useState(null);
 const parentReady=envelopeReady&&formKey===key;
 const current=useRef(key),epoch=useRef(0),abort=useRef(null),mounted=useRef(true),running=useRef(null);current.current=key;
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;abort.current?.abort();running.current=null;};},[]);
 useEffect(()=>{epoch.current++;abort.current?.abort();abort.current=null;running.current=null;setBusyKey(null);setResult(null);setError(null);setForm(emptyRetailProgram());setFormKey(key);setNotice('');},[key]);
 function clear(){epoch.current++;abort.current?.abort();abort.current=null;running.current=null;setBusyKey(null);setResult(null);setError(null);setNotice('');}
 function change(k,v){clear();setForm(f=>({...f,[k]:v,...(k==='parkingMode'&&v==='none'?{parking:emptyRetailProgram().parking}:{})}));}
 function changeParking(k,v){clear();setForm(f=>({...f,parking:{...f.parking,[k]:v}}));}
 function example(){if(sourceStatus!=='synthetic'||!parentReady)return;clear();setForm(fictionalRetailProgram());setNotice('Programa inventado de 4 recintos. No se ajustó automáticamente a tu huella: evalúa si es compatible.');}
 const busy=busyKey===key;
 async function evaluate(){
  if(!parentReady||running.current===key)return;
  let request;try{request=retailRequest(form,geometry,scenarioEnvelope,sourceStatus,scenarioKey);}catch(e){setResult(null);setError({key,message:e.message});return;}
  const v=++epoch.current,c=new AbortController();abort.current?.abort();abort.current=c;running.current=key;
  const isCurrent=()=>mounted.current&&current.current===key&&epoch.current===v&&!c.signal.aborted;
  setBusyKey(key);setResult(null);setNotice('');setError(null);
  try{
   const body=JSON.stringify(request),requestSha=await sha256Bytes(new TextEncoder().encode(body));if(!isCurrent())return;
   const response=await fetch('/api/v1/plus-feasibility/retail-layout',{method:'POST',headers:{'Content-Type':'application/json'},body,signal:c.signal,credentials:'omit',cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
   if(!isCurrent()){try{await response.body?.cancel?.();}catch{}return;}
   if(response.status===404)throw new Error('El programa rectangular experimental no está habilitado en este entorno.');
   if(!response.ok){try{await response.body?.cancel?.();}catch{}throw new Error('No se pudo evaluar el programa. Revisa las dimensiones declaradas.');}
   const checked=await readRetailResponse(response,request,requestSha,scenarioEnvelope,isCurrent);
   if(isCurrent())setResult({key,...checked});
  }catch(e){if(isCurrent()&&e.name!=='AbortError')setError({key,message:e.message});}
  finally{if(isCurrent()){running.current=null;abort.current=null;setBusyKey(null);}}
 }
 function download(){
  if(!parentReady||busy||result?.key!==key)return;const u=URL.createObjectURL(new Blob([result.bytes],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download=`${brand.name.toLowerCase()}-plus-programa-conceptual.json`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }
 return <Paper component="section" aria-label="Programa rectangular retail experimental" variant="outlined" sx={{p:{xs:1.5,sm:2},borderRadius:2,minWidth:0,overflowWrap:'anywhere'}}><Stack spacing={1.6}>
  <Box><Typography component="h2" variant="h6" fontWeight={700}>Programa retail rectangular · experimental</Typography><Typography variant="body2" color="text.secondary">Prueba un programa explícito de recintos idénticos y una banda peatonal dentro de la huella conceptual ya evaluada. No crea ni modifica el edificio.</Typography></Box>
  <Alert severity="warning">Sólo una fila orientada al eje X local y centrada en una malla de 1 mm, no diseño arquitectónico. Sin optimización de cantidad/locales, plazas, circulación, accesibilidad, normativa, seguridad, demanda o capacidad comercial.</Alert>
  {!parentReady?<Alert severity="info">Primero evalúa y conserva un escenario Plus listo y vigente. No se consultará ni se inferirá un programa.</Alert>:<>
   {sourceStatus==='synthetic'?<Stack spacing={.6}><Chip size="small" color="warning" label="Escenario ficticio" sx={{alignSelf:'flex-start'}}/><Button variant="outlined" color="warning" sx={{alignSelf:'flex-start'}} onClick={example}>Cargar programa ficticio de ejemplo</Button><Typography variant="caption">Reemplaza los campos del programa con cifras inventadas; no es una recomendación ni una cantidad optimizada.</Typography></Stack>:<Typography variant="body2">Programa declarado por operador; no verificado. No se copiarán supuestos de otros escenarios.</Typography>}
   {notice&&<Alert severity="info">{notice}</Alert>}
   <div className="plus-retail-fields">{Object.entries(fields).map(([k,label])=><Field key={k} label={label} value={form[k]} onChange={v=>change(k,v)} step={k==='unit_count'?'1':'0.001'}/>)}</div>
   <TextField fullWidth size="small" select label="Rectángulo de estacionamiento" required value={form.parkingMode} onChange={e=>change('parkingMode',e.target.value)} SelectProps={{native:true}} InputLabelProps={{shrink:true}}>
    <option value="">Elige explícitamente</option><option value="none">No declarar rectángulo de estacionamiento</option><option value="declared">Declarar un rectángulo explícito fuera de la huella</option>
   </TextField>
   {form.parkingMode==='declared'&&<><Typography variant="body2" color="text.secondary">Declara un rectángulo de terreno íntegramente fuera de la huella, sin inventar plazas ni inferir capacidad. X/Y desde los ejes locales del terreno supuesto.</Typography><div className="plus-retail-fields">{Object.entries(parkingFields).map(([k,label])=><Field key={k} label={label} value={form.parking[k]} onChange={v=>changeParking(k,v)}/>)}</div></>}
   <Typography variant="caption" color="text.secondary">Dimensiones y coordenadas en metros, malla exacta de 1 mm (p. ej., 2,5 m equivale a 2500 mm). No se recortan ni redondean tus decisiones. Editar requiere una nueva evaluación. No se guarda el programa en el navegador ni se envían datos al editar.</Typography>
   {error?.key===key&&<Alert severity="error">{error.message}</Alert>}
   {busy&&<LinearProgress aria-label="Evaluando programa rectangular declarado"/>}
   <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button variant="contained" disabled={busy} onClick={evaluate}>Evaluar programa declarado</Button>{busy&&<Button variant="text" onClick={()=>{clear();setNotice('Evaluación cancelada.');}}>Cancelar evaluación del programa</Button>}</Stack>
   {!busy&&result?.key===key&&<RetailResult result={result} sourceStatus={sourceStatus} onDownload={download}/>}
  </>}
 </Stack></Paper>;
}
