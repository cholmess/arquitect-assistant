import React,{useCallback,useEffect,useRef,useState} from 'react';
import {useNavigate} from 'react-router-dom';
import {Alert,Box,Button,Checkbox,Chip,Divider,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {emptyPlusForm,fictionalPlusForm,emptyFinancial,SITE_CHOICES,plusRequest,readPlusResponse} from './plusFeasibilityModel';
import {sha256Bytes} from './dossierModel';
import PlusCandidateScreen from './PlusCandidateScreen';
import PlusTransitReference from './PlusTransitReference';
import PlusHistoricalAerial from './PlusHistoricalAerial';
import PlusRetailLayout from './PlusRetailLayout';
import PlusRasterContext from './PlusRasterContext';
import PlusScenarioComparison from './PlusScenarioComparison';
import PlusPolygonScenario from './PlusPolygonScenario';
import {hasTransientPlusDraft,usePlusLossGuard} from './plusNavigationGuard';
import './PlusFeasibility.css';
import brand from '../brand.json';

const money=new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP',maximumFractionDigits:0});
const number=new Intl.NumberFormat('es-CL',{maximumFractionDigits:3});
const percentage=new Intl.NumberFormat('es-CL',{style:'percent',maximumFractionDigits:2});
const fmt=(v,formatter=number)=>v===null||v===undefined?'No definido':formatter.format(v);
const geometryLabels={
 width_m:'Ancho del rectángulo supuesto (m)',depth_m:'Fondo del rectángulo supuesto (m)',
 setback_left_m:'Retiro izquierdo supuesto (m)',setback_right_m:'Retiro derecho supuesto (m)',
 setback_front_m:'Retiro frontal supuesto (m)',setback_back_m:'Retiro posterior supuesto (m)',
 max_coverage_ratio:'Cobertura máxima supuesta (%)',max_floor_area_ratio:'Factor máx. superficie bruta / terreno (veces)',
 floors:'Pisos supuestos',floor_height_m:'Altura por piso (m)',max_height_m:'Altura máxima supuesta (m)',target_gross_m2:'Superficie bruta objetivo (m², opcional)'
};
const financialLabels={
 net_leasable_ratio:'Superficie arrendable / bruta (%)',occupancy_ratio:'Ocupación supuesta (%)',rent_clp_m2_month:'Renta supuesta (CLP/m² arrendable/mes)',
 land_cost_clp:'Costo terreno supuesto (CLP total)',build_cost_clp_m2_gross:'Costo directo de obra (CLP/m² bruto)',
 soft_cost_ratio:'Costos indirectos / obra directa (%)',contingency_ratio:'Contingencia / obra + indirectos (%)',operating_cost_ratio_of_effective_rent:'Gastos operativos / renta efectiva (%)',hurdle_yield_ratio:'Rendimiento objetivo (%, opcional)'
};
const reasons={
 geometry_blocked:'La cabida conceptual está bloqueada.',economics_blocked:'No hay una alternativa económica evaluable con estas cifras.',site_declared_unavailable:'El operador declaró el terreno no disponible.',site_declared_incompatible:'El operador declaró el uso/normativa incompatible.',
 setbacks_leave_no_positive_envelope:'Los retiros no dejan un rectángulo disponible positivo.',envelope_below_coordinate_resolution:'El rectángulo disponible no tiene resolución de coordenadas representable.',coverage_limit_zero:'La cobertura máxima declarada es cero.',floor_area_ratio_limit_zero:'El factor de superficie bruta declarado es cero.',declared_floor_count_exceeds_height_limit:'Los pisos y su altura exceden la altura máxima declarada.',target_exceeds_max_gross_area:'La superficie objetivo excede la cabida máxima con estos supuestos. No se redujo automáticamente.',no_positive_footprint_capacity:'No hay huella positiva con estos supuestos.',footprint_below_coordinate_resolution:'La huella no tiene resolución de coordenadas representable.',
 zero_gross_floor_area:'Superficie bruta cero.',zero_net_leasable_area:'Superficie arrendable cero.',zero_potential_rent:'Renta potencial cero.',zero_effective_rent:'Renta efectiva cero.',zero_net_operating_income:'Ingreso operativo neto cero.',zero_total_investment_yield_undefined:'Inversión total cero; rendimiento no definido.',positive_economic_basis_below_display_precision:'Una base económica positiva se redondearía a cero.',zero_hard_build_cost:'Costo directo de obra cero.',occupancy_hurdle_exceeds_100_percent:'La ocupación requerida supera 100% bajo estos supuestos.',occupancy_hurdle_undefined:'La ocupación requerida no se puede calcular.'
};
const sourceLabel=s=>s==='synthetic'?'EJEMPLO FICTICIO · datos inventados':'Datos declarados · sin verificación externa';
const choiceLabel=(k,v)=>SITE_CHOICES[k].find(([id])=>id===v)?.[1]||'Sin declarar';
function ReasonList({values}){
 return values?.length?<ul className="plus-reasons">{values.map((v,i)=><li key={i}>{reasons[v]||v}</li>)}</ul>:null;
}
function Field({label,value,onChange,type='text',optional=false,help,children,...props}){
 return <TextField size="small" fullWidth label={label} value={value} onChange={e=>onChange(e.target.value)} type={type} helperText={help} required={!optional} inputProps={type==='number'?{step:'any'}:undefined} {...props}>{children}</TextField>;
}
function Choice({label,value,onChange,options,help}){
 return <TextField size="small" fullWidth select label={label} value={value} onChange={e=>onChange(e.target.value)} SelectProps={{native:true}} InputLabelProps={{shrink:true}} helperText={help} required>
  <option value="">Elige explícitamente</option>{options.map(([k,v])=><option key={k} value={k}>{v}</option>)}
 </TextField>;
}
const FieldGrid=({children})=><div className="plus-fields">{children}</div>;
const Panel=({title,subtitle,children})=><Paper component="section" variant="outlined" className="plus-panel"><Stack spacing={2}><Box><Typography component="h2" variant="h6" fontWeight={700}>{title}</Typography>{subtitle&&<Typography variant="body2" color="text.secondary">{subtitle}</Typography>}</Box>{children}</Stack></Paper>;
function DiagramLegend(){
 return <ul className="plus-legend"><li><span className="plus-parcel-dot"/>Terreno supuesto</li><li><span className="plus-envelope-dot"/>Rectángulo disponible</li><li><span className="plus-footprint-dot"/>Huella propuesta</li></ul>;
}
function SitePlan({geometry}){
 const {parcel,envelope,footprint}=geometry.rectangles;
 const pad=Math.max(parcel.width,parcel.depth)*0.08;
 const draw=(r,fill,stroke,dash)=>r&&<rect x={r.x} y={r.y} width={r.width} height={r.depth} fill={fill} stroke={stroke} strokeDasharray={dash} vectorEffect="non-scaling-stroke" strokeWidth="1.5"/>;
 return <div className="plus-visual">
  <Typography component="h3" variant="subtitle1" fontWeight={700}>Planta conceptual</Typography>
  <svg role="img" aria-label="Rectángulos conceptuales de terreno, retiros y huella, sin georreferenciación" viewBox={`${parcel.x-pad} ${parcel.y-pad} ${parcel.width+2*pad} ${parcel.depth+2*pad}`} className="plus-diagram">
   <title>Planta rectangular conceptual en coordenadas locales</title><desc>El terreno, el rectángulo disponible por retiros y la huella del cálculo, sin orientación real ni dibujo de arquitectura.</desc>
   {draw(parcel,'#e6ebee','#263c48')}{draw(envelope,'#e8f2ee','#397c67','4 2')}{draw(footprint,'#1f7867','#15584b')}
  </svg>
  <DiagramLegend/><Typography variant="caption" color="text.secondary">Eje x: izquierda → derecha; eje y: frente → fondo. Terreno {fmt(parcel.width)} × {fmt(parcel.depth)} m. Sin norte, calles, imagen satelital ni linderos reales.</Typography>
 </div>;
}
function Volume({geometry}){
 const {parcel,envelope,footprint:r}=geometry.rectangles,h=geometry.building_height_m;
 if(!r||geometry.status!=='scenario_ready')return <div className="plus-visual"><Typography component="h3" variant="subtitle1" fontWeight={700}>Volumen conceptual</Typography><Alert severity="warning">No hay huella calculable para representar bajo estos supuestos.</Alert></div>;
 const project=(x,y,z=0)=>[x-y,(x+y)*0.48-z];
 const corners=(q,z=0)=>[[q.x,q.y],[q.x+q.width,q.y],[q.x+q.width,q.y+q.depth],[q.x,q.y+q.depth]].map(([x,y])=>project(x,y,z));
 const base=corners(r),top=corners(r,h),ground=corners(parcel),env=envelope?corners(envelope):[];
 const all=[...base,...top,...ground,...env],xs=all.map(p=>p[0]),ys=all.map(p=>p[1]),minX=Math.min(...xs),minY=Math.min(...ys),w=Math.max(...xs)-minX,depth=Math.max(...ys)-minY,pad=Math.max(w,depth)*0.06;
 const poly=(points,fill,stroke='#455e62',dash)=> <polygon points={points.map(x=>x.join(',')).join(' ')} fill={fill} stroke={stroke} strokeWidth="1.2" vectorEffect="non-scaling-stroke" strokeDasharray={dash}/>;
 return <div className="plus-visual">
  <Typography component="h3" variant="subtitle1" fontWeight={700}>Masa isométrica conceptual</Typography>
  <svg role="img" aria-label={`Volumen rectangular conceptual de ${geometry.floor_count} pisos y ${fmt(h)} metros de altura`} viewBox={`${minX-pad} ${minY-pad} ${w+2*pad} ${depth+2*pad}`} className="plus-diagram">
   <title>Extrusión esquemática de la huella supuesta</title><desc>Una masa rectangular repetida, no una visualización de un edificio real ni un proyecto arquitectónico.</desc>
   {poly(ground,'#e6ebee')}{env.length>0&&poly(env,'#e8f2ee','#397c67','4 2')}
   {poly([base[1],base[2],top[2],top[1]],'#226653')}{poly([base[2],base[3],top[3],top[2]],'#31917a')}{poly(top,'#a4d4c2','#15584b')}
  </svg>
  <Typography variant="caption" color="text.secondary">{geometry.floor_count} pisos supuestos · altura {fmt(h)} m · huella repetida idéntica. No demuestra diseño, estacionamientos, acceso, distribución, construcción ni apariencia real.</Typography>
 </div>;
}
function Metric({label,value,wide=false}){
 return <div className={wide?'plus-metric plus-metric-wide':'plus-metric'}><Typography variant="caption" color="text.secondary">{label}</Typography><Typography component="span" fontWeight={700}>{value}</Typography></div>;
}
function GeometryResult({geometry}){
 return <Panel title="Cabida conceptual" subtitle="Cálculo rectangular limitado a los parámetros que declaraste. No consulta CIP, OGUC ni normativa aplicable.">
  <Chip className="plus-status-chip" color={geometry.status==='scenario_ready'?'info':'warning'} label={geometry.status==='scenario_ready'?'Geometría conceptual calculada':'Geometría bloqueada'}/>
  <ReasonList values={geometry.reasons}/>
  <div className="plus-metric-grid">
   <Metric label="Terreno supuesto" value={fmt(geometry.parcel_area_m2)+' m²'}/>
   <Metric label="Disponible por retiros" value={fmt(geometry.envelope_area_m2)+' m²'}/>
   <Metric label="Tope cobertura (huella)" value={fmt(geometry.coverage_limit_m2)+' m²'}/>
   <Metric label="Tope factor (bruta)" value={fmt(geometry.far_limit_m2)+' m²'}/>
   <Metric label="Máximo bruto conceptual" value={fmt(geometry.max_gross_floor_area_m2)+' m²'}/>
   <Metric label="Superficie bruta propuesta" value={geometry.gross_floor_area_m2===null?'No calculable':fmt(geometry.gross_floor_area_m2)+' m²'}/>
   <Metric label="Huella conceptual" value={geometry.footprint_area_m2===null?'No calculable':fmt(geometry.footprint_area_m2)+' m²'}/>
   <Metric label="Altura declarada" value={fmt(geometry.building_height_m)+' m'}/>
  </div>
  <div className="plus-visual-grid"><SitePlan geometry={geometry}/><Volume geometry={geometry}/></div>
  <Typography variant="caption" color="text.secondary">Representación esquemática de las coordenadas calculadas, no un render del terreno ni una propuesta de arquitectura. Las superficies mostradas son redondeos de visualización; conserva el informe exacto.</Typography>
 </Panel>;
}
function EconomicsCard({row,synthetic}){
 const hurdle=row.occupancy_hurdle_status;
 const metrics=[
  ['Inversión total supuesta',row.total_investment_clp,money],['NOI anual supuesto',row.noi_clp_annual,money],['Rendimiento sobre costo',row.yield_on_cost_ratio,percentage],
  ['Superficie arrendable (m²)',row.net_leasable_area_m2,number],['Renta potencial anual',row.potential_rent_clp_annual,money],['Renta efectiva anual',row.effective_rent_clp_annual,money],
  ['Gastos operativos anuales',row.operating_cost_clp_annual,money],['Terreno',row.land_cost_clp,money],['Obra directa',row.hard_cost_clp,money],['Indirectos',row.soft_cost_clp,money],['Contingencia',row.contingency_cost_clp,money]
 ];
 return <Paper variant="outlined" className="plus-economic-card"><Stack spacing={1.25}>
  <Typography component="h3" variant="subtitle1" fontWeight={700}>{row.label}</Typography>
  <Chip size="small" className="plus-status-chip" color={row.status==='evaluated'?'info':'warning'} label={row.status==='evaluated'?'Aritmética evaluada':'Alternativa bloqueada'}/>
  {synthetic&&<Typography variant="caption" color="warning.dark">Cifras ficticias, no precios de mercado.</Typography>}
  {metrics.map(([label,v,f],i)=>i===3?<React.Fragment key={label}><Divider/><Metric label={label} value={fmt(v,f)}/></React.Fragment>:<Metric key={label} label={label} value={fmt(v,f)}/>)}
  {hurdle!=='not_requested'&&<Alert severity={hurdle==='feasible'?'info':'warning'}>Ocupación requerida para el rendimiento objetivo: {fmt(row.occupancy_hurdle_ratio,percentage)}. {hurdle==='infeasible_under_assumptions'?'Inalcanzable bajo estos supuestos (mayor a 100%).':hurdle==='undefined'?'No definida con estas bases.':'Umbral aritmético, no previsión de ocupación.'}</Alert>}
  <ReasonList values={row.reasons}/>
 </Stack></Paper>;
}
function Results({result,onDownload,onPrepare,downloadRequested,acknowledged,onAcknowledge}){
 const {report:r,rawSha}=result,synthetic=r.site.source_status==='synthetic',ready=r.status==='scenario_ready';
 return <Stack spacing={2} component="section" aria-label="Resultado del escenario">
  <Paper variant="outlined" className="plus-result-head"><Stack spacing={1.5}>
   <Stack direction="row" flexWrap="wrap" useFlexGap spacing={.8}><Chip color={synthetic?'warning':'default'} label={sourceLabel(r.site.source_status)}/><Chip color={ready?'info':'warning'} label={ready?'Escenario aritméticamente evaluable':'Escenario bloqueado'}/></Stack>
   <Typography component="h2" variant="h5" fontWeight={700}>{r.site.label}</Typography>
   <Typography variant="body2">{choiceLabel('planned_use',r.site.planned_use)} · Referencia {r.site.lot_reference||'sin declarar'}{r.site.latitude!==null?' · coordenadas declaradas '+r.site.latitude+', '+r.site.longitude:''}</Typography>
   <Typography variant="body2">Origen declarado: {r.site.source_note}</Typography>
   <Alert severity="warning">Disponibilidad: {choiceLabel('availability',r.site.availability)}. Uso/normativa: {choiceLabel('zoning_status',r.site.zoning_status)}. Sin verificación externa. {ready?'Es una hipótesis para investigar, no terreno apto ni inversión recomendada.':'Los bloqueos deben resolverse mediante datos explícitos, no se propone un proyecto.'}</Alert>
   <ReasonList values={r.reasons}/>
   <Typography variant="body2" color="text.secondary">Pendiente de investigación: levantamiento y titularidad, restricciones legales y urbanísticas, acceso/estacionamientos/servicios, demanda y tránsito, ventas comparables, cotizaciones de obra, rentas y vacancia real. No se buscaron ni validaron estos datos.</Typography>
  </Stack></Paper>
  <GeometryResult geometry={r.geometry}/>
  <Panel title="Comparación financiera de supuestos" subtitle="CLP nominales. NOI = ingreso operativo neto anual; rendimiento sobre costo = NOI / inversión total declarada. No equivale a ROI o TIR, ni a un flujo de caja.">
   <Alert severity="info">Sin deuda, impuestos, plazos, valor de salida ni proyección de crecimiento. No se prioriza ni recomienda ninguna alternativa. {synthetic?'Todas las cifras son inventadas.':'Los importes provienen de las declaraciones ingresadas, no de precios verificados.'}</Alert>
   <div className="plus-economic-grid">{r.economics.scenarios.map((row,i)=><EconomicsCard row={row} synthetic={synthetic} key={i}/>)}</div>
  </Panel>
  <Panel title="Conservar evidencia de este escenario" subtitle="El informe contiene supuestos, cálculos y límites, no una aprobación ni un expediente legal.">
   <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 de los bytes del informe: {rawSha}</Typography>
   <details className="plus-limitations"><summary>Límites técnicos del informe exacto</summary><ul>{[...r.limitations,...r.geometry.limitations,...r.economics.limitations].map((v,i)=><li key={i}>{v}</li>)}</ul></details>
   <Button variant="outlined" onClick={onDownload}>Descargar informe JSON exacto</Button>
   {ready&&<><Alert severity="warning">Al abrir la cartera se pierde este informe en memoria, los candidatos, los escenarios congelados y los datos ingresados. Volver a Plus no los recupera. Conserva primero el JSON exacto en una ubicación autorizada. Si tienes alternativas congeladas, puedes <a href="#plus-comparacion-congelada">descargar también su resumen de comparación</a>. Guarda cada informe original por separado; el resumen no los contiene.</Alert>
    {downloadRequested&&<Typography variant="body2">Descarga solicitada para este informe exacto. Comprueba que se guardó correctamente; la aplicación no puede comprobar tu carpeta de destino.</Typography>}
    <FormControlLabel control={<Checkbox checked={acknowledged} disabled={!downloadRequested} onChange={e=>onAcknowledge(e.target.checked)}/>} label="Confirmo que guardé el JSON exacto y entiendo que al salir se perderán los datos y comparaciones en memoria."/>
   </>}
   <Button variant="contained" disabled={!ready||!downloadRequested||!acknowledged} onClick={onPrepare}>Preparar proyecto</Button>
   <Typography variant="caption" color="text.secondary">{ready?'Preparar proyecto abre una propuesta que debes confirmar por separado. No crea ni adjunta evidencia automáticamente.':'El escenario está bloqueado; puedes conservar el informe, pero no preparar un proyecto desde este resultado.'} {synthetic?'Este escenario es ficticio.':''}</Typography>
  </Panel>
 </Stack>;
}
export default function PlusFeasibility(){
 const navigate=useNavigate();
 const [form,setForm]=useState(()=>emptyPlusForm()),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[result,setResult]=useState(null),[withdrawalEvent,setWithdrawalEvent]=useState(null);
 const [candidateFacts,setCandidateFacts]=useState(null),[downloadRequestedFor,setDownloadRequestedFor]=useState(null),[acknowledged,setAcknowledged]=useState(false),[frozenCount,setFrozenCount]=useState(0);
 const frozenChanged=useCallback(count=>{setFrozenCount(count);setAcknowledged(false);},[]);
 const epoch=useRef(0),abort=useRef(null),mounted=useRef(true),loading=useRef(false),csvScope=useRef(null);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;abort.current?.abort();};},[]);
 function invalidate(){epoch.current++;abort.current?.abort();abort.current=null;loading.current=false;setBusy(false);setResult(null);setDownloadRequestedFor(null);setAcknowledged(false);setError('');setNotice('');}
 function update(section,key,value){
  invalidate();
  if(section==='site'&&key==='source_status'&&form.site.source_status&&form.site.source_status!==value){
   csvScope.current=null;setCandidateFacts(null);setForm(emptyPlusForm(value));setNotice('Cambiaste el origen. Los datos anteriores se quitaron para no convertir un ejemplo ficticio en datos reales ni mezclar orígenes.');
  }else {if(section==='site'&&['label','latitude','longitude','source_note','lot_reference','availability','zoning_status'].includes(key))setCandidateFacts(null);setForm(f=>({...f,[section]:{...f[section],[key]:value}}));}
 }
 function updateScenario(index,key,value){
  invalidate();setForm(f=>({...f,financial_scenarios:f.financial_scenarios.map((row,i)=>i===index?{...row,[key]:value}:row)}));
 }
 function changeScenarios(index){
  invalidate();setForm(f=>({...f,financial_scenarios:index===null&&f.financial_scenarios.length<3?[...f.financial_scenarios,emptyFinancial()]:index!==null&&f.financial_scenarios.length>1?f.financial_scenarios.filter((_,i)=>i!==index):f.financial_scenarios}));
 }
 function loadExample(){invalidate();csvScope.current=null;setCandidateFacts(null);setForm(fictionalPlusForm());setNotice('Ejemplo totalmente ficticio cargado. Puedes cambiar los supuestos sin convertirlos en datos reales.');}
 function reset(){invalidate();csvScope.current=null;setCandidateFacts(null);setForm(emptyPlusForm());}
 function chooseSite(c,scope){
  invalidate();csvScope.current=scope?.csvImportId||null;
  setCandidateFacts(Object.freeze({id:c.id,label:c.label,commune:c.commune,area_m2:c.area_m2,asking_land_price_clp:c.asking_land_price_clp,source_date:c.source_date,source_status:c.source_status}));
  const blank=emptyPlusForm(c.source_status);
  setForm({...blank,site:{...blank.site,label:c.label,latitude:c.latitude===null?'':String(c.latitude),longitude:c.longitude===null?'':String(c.longitude),
    source_note:c.source_note,availability:c.availability,zoning_status:c.zoning_status==='operator_declared_reviewed_compatible'?'operator_declared_reviewed':c.zoning_status==='operator_declared_reviewed_incompatible'?'operator_declared_incompatible':'unknown'}});
  setNotice('Se copiaron solo datos declarados del sitio. Declara por separado dimensiones, restricciones, uso y costos; no se infieren del área o precio candidato.'+(c.label.length>120?' Acorta el nombre a máximo 120 caracteres antes de evaluar.':''));
  requestAnimationFrame(()=>document.getElementById('plus-site-form')?.scrollIntoView?.({block:'start'}));
 }
 function withdrawImported(importId){
  setWithdrawalEvent(previous=>({csvImportId:importId,sequence:(previous?.sequence||0)+1}));
  if(csvScope.current!==importId)return;
  reset();setNotice('Se retiró la lista importada y se descartó el escenario derivado. Los expedientes ya creados mediante otra confirmación no se modifican.');
 }
 async function evaluate(e){
  e.preventDefault();if(loading.current)return;
  let request;try{request=plusRequest(form);}catch(err){setError(err.message);setResult(null);return;}
  const v=++epoch.current,c=new AbortController();abort.current=c;loading.current=true;setBusy(true);setError('');setNotice('');setResult(null);setDownloadRequestedFor(null);setAcknowledged(false);
  const current=()=>mounted.current&&epoch.current===v&&!c.signal.aborted;
  try{
   const body=JSON.stringify(request),requestSha=await sha256Bytes(new TextEncoder().encode(body));if(!current())return;
   const response=await fetch('/api/v1/plus-feasibility/evaluate',{method:'POST',headers:{'Content-Type':'application/json'},body,signal:c.signal,credentials:'omit',mode:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});
   if(!current())return;
   if(response.status===404)throw new Error(`${brand.name} Plus experimental no está habilitado en este entorno. No se calculó ni guardó nada.`);
   if(!response.ok)throw new Error('No se pudo evaluar. Revisa los supuestos ingresados y la activación local.');
   const verified=await readPlusResponse(response,request,requestSha,current);if(current())setResult({...verified,epoch:v});
  }catch(err){if(current()&&err.name!=='AbortError')setError(err.message);}
  finally{if(current()){loading.current=false;abort.current=null;setBusy(false);}}
 }
 const source=form.site.source_status;
 const resultCurrent=!!result&&result.epoch===epoch.current&&!busy;
 const lossAcknowledged=resultCurrent&&downloadRequestedFor===result&&acknowledged;
 const warnLoss=hasTransientPlusDraft(form,resultCurrent?result:null,frozenCount)&&!lossAcknowledged;
 usePlusLossGuard(warnLoss);
 function download(){
  if(!resultCurrent)return;const u=URL.createObjectURL(new Blob([result.bytes],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download=`${brand.name.toLowerCase()}-plus-escenario.json`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);setDownloadRequestedFor(result);setAcknowledged(false);
 }
 function prepare(){
  if(!resultCurrent||result.report.status!=='scenario_ready'||downloadRequestedFor!==result||!acknowledged)return;
  navigate('/proyectos',{state:{plusDraft:{schema:'edivetra-plus-project-draft/v1',name:result.report.site.label,code:'',report_sha256:result.rawSha,source_status:result.report.site.source_status}}});
 }
 return <Stack spacing={2.5} className="plus-feasibility">
  <Paper className="plus-hero" elevation={0}><Stack spacing={1.4}>
   <Chip label={`${brand.name.toUpperCase()} PLUS · EXPERIMENTAL`} className="plus-hero-chip"/>
   <Typography component="h1" variant="h4" fontWeight={750}>Hipótesis de terreno y viabilidad inicial</Typography>
   <Typography>Explora qué cabida rectangular y qué números resultarían de tus propios supuestos, antes de estudiar un sitio real.</Typography>
   <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button variant="contained" color="warning" onClick={loadExample}>Cargar ejemplo ficticio</Button><Button variant="outlined" className="plus-hero-secondary" onClick={reset}>Nuevo escenario vacío</Button></Stack>
   <Typography variant="caption">El ejemplo reemplaza los campos actuales con valores inventados. No representa un terreno real ni precios de mercado.</Typography>
  </Stack></Paper>
  <Alert severity="warning">Piloto independiente del flujo de producción de planos. No descubre terrenos ni consulta mapas en vivo, precios, demanda, ventas, CIP o normativa. La imagen aérea histórica de referencia no corresponde a candidatos ni acredita condiciones actuales. La comparación usa solo candidatos declarados; las muestras censal y de nodos de Metro son referencias independientes y limitadas. No valida disponibilidad, rentabilidad, cumplimiento ni factibilidad profesional. Los datos son explícitos; no se guardan en el navegador ni se consultan servicios externos desde este formulario.</Alert>
  {warnLoss&&<Alert severity="warning">El escenario rectangular, su informe y las comparaciones congeladas sólo existen en memoria. Los enlaces internos que salen de Plus avisan antes de abandonar estos datos; el navegador puede advertir al recargar o cerrar. El historial o las navegaciones programáticas pueden perderlos sin aviso. Guarda por separado los informes JSON exactos; el resumen de comparación no los contiene.</Alert>}
  <PlusCandidateScreen onChoose={chooseSite} onWithdrawImported={withdrawImported} onCandidateChanged={id=>setCandidateFacts(prev=>id===null||prev?.id===id?null:prev)}/>
  <Paper component="section" variant="outlined" sx={{p:{xs:1.5,sm:2}}}><PlusHistoricalAerial/></Paper>
  <PlusPolygonScenario/>
  {source&&<Alert severity={source==='synthetic'?'warning':'info'}>{sourceLabel(source)}. {source==='synthetic'?'Los cambios a este formulario siguen siendo ficticios. Cambiar a datos declarados reinicia los campos.':'Documenta el origen y mantén como desconocido lo que no hayas confirmado.'}</Alert>}
  {notice&&<Alert severity="info">{notice}</Alert>}
  <Box id="plus-site-form" component="form" onSubmit={evaluate} noValidate>
   <Stack spacing={2.5}>
    <Panel title="1. Sitio y origen" subtitle="No georreferenciamos el rectángulo. Las coordenadas son una referencia opcional declarada.">
     <FieldGrid>
      <Choice label="Origen de los datos" value={form.site.source_status} onChange={v=>update('site','source_status',v)} options={SITE_CHOICES.source_status} help="Cambiar origen reinicia los datos anteriores."/>
      <Field label="Nombre del escenario" value={form.site.label} onChange={v=>update('site','label',v)}/>
      <Choice label="Uso previsto" value={form.site.planned_use} onChange={v=>update('site','planned_use',v)} options={SITE_CHOICES.planned_use}/>
      <Field label="Referencia del terreno (opcional)" value={form.site.lot_reference} onChange={v=>update('site','lot_reference',v)} optional/>
      <Field label="Latitud (opcional)" value={form.site.latitude} onChange={v=>update('site','latitude',v)} type="number" optional/>
      <Field label="Longitud (opcional)" value={form.site.longitude} onChange={v=>update('site','longitude',v)} type="number" optional/>
      <Choice label="Disponibilidad declarada" value={form.site.availability} onChange={v=>update('site','availability',v)} options={SITE_CHOICES.availability}/>
      <Choice label="Estado declarado de uso / normativa" value={form.site.zoning_status} onChange={v=>update('site','zoning_status',v)} options={SITE_CHOICES.zoning_status}/>
     </FieldGrid>
     <Field label="Origen y vigencia de los datos" value={form.site.source_note} onChange={v=>update('site','source_note',v)} help="Describe qué fuente o supuesto utilizas. No incluyas información sensible innecesaria."/>
    </Panel>
    <PlusTransitReference latitude={form.site.latitude} longitude={form.site.longitude} sourceStatus={form.site.source_status}/>
    {candidateFacts&&<Panel title="Referencia del candidato elegido · comparación manual" subtitle="Instantánea declarada al elegir el candidato; no se sincroniza con la lista. No integra el informe ni prueba identidad, precio o superficie real.">
     <Alert severity="warning">{candidateFacts.source_status==='synthetic'?'Ejemplo ficticio, no es una oferta real.':'Datos declarados sin comprobación externa.'} No se trasladan automáticamente dimensiones, precios ni costos; puedes usar estas cifras como referencias para formular tus propios supuestos.</Alert>
     <Typography variant="body2">{candidateFacts.label} · Comuna: {candidateFacts.commune??'no declarada'} · Fecha de fuente: {candidateFacts.source_date??'no declarada'}</Typography>
     <div className="plus-metric-grid">
      <Metric label="Superficie declarada del candidato" value={candidateFacts.area_m2===null?'No declarada':fmt(candidateFacts.area_m2)+' m²'}/>
      <Metric label="Superficie del rectángulo ingresado" value={form.geometry.width_m.trim()&&form.geometry.depth_m.trim()&&Number(form.geometry.width_m)>0&&Number(form.geometry.depth_m)>0&&Number.isFinite(Number(form.geometry.width_m)*Number(form.geometry.depth_m))?fmt(Number(form.geometry.width_m)*Number(form.geometry.depth_m))+' m²':'Sin declarar'}/>
      <Metric label="Precio pedido declarado" value={candidateFacts.asking_land_price_clp===null?'No declarado':fmt(candidateFacts.asking_land_price_clp,money)}/>
      {form.financial_scenarios.map((row,i)=><Metric key={i} label={'Costo terreno ingresado · alternativa '+(i+1)} value={row.land_cost_clp.trim()&&Number.isFinite(Number(row.land_cost_clp))?fmt(Number(row.land_cost_clp),money):'Sin declarar'}/>)}
     </div>
     <Button variant="outlined" onClick={()=>setCandidateFacts(null)}>Quitar referencia del candidato (no cambia supuestos)</Button>
    </Panel>}
    <Panel title="2. Parámetros geométricos explícitos" subtitle="Rectángulo hipotético en metros; cobertura en porcentaje y factor bruto en veces. No son parámetros legales verificados.">
     <FieldGrid>{Object.entries(geometryLabels).map(([k,label])=><Field key={k} label={label} value={form.geometry[k]} onChange={v=>update('geometry',k,v)} type="number" optional={k==='target_gross_m2'} help={k==='target_gross_m2'?'Vacío = calcular el máximo conceptual con los pisos declarados.':undefined}/>)}</FieldGrid>
    </Panel>
    <Panel title="3. Alternativas económicas (CLP)" subtitle="Hasta tres escenarios hipotéticos. Declara cada cifra; no estimamos rentas ni costos a partir de una ubicación.">
     {form.financial_scenarios.map((row,i)=><Paper variant="outlined" key={i} className="plus-scenario-input"><Stack spacing={1.5}>
      <Stack direction="row" justifyContent="space-between" alignItems="center"><Typography component="h3" variant="subtitle1" fontWeight={700}>Alternativa {i+1}</Typography><Button type="button" size="small" color="inherit" disabled={form.financial_scenarios.length===1} onClick={()=>changeScenarios(i)}>Quitar alternativa {i+1}</Button></Stack>
      <Field label={'Nombre alternativa '+(i+1)} value={row.label} onChange={v=>updateScenario(i,'label',v)}/>
      <FieldGrid>{Object.entries(financialLabels).map(([k,label])=><Field key={k} label={label+' · '+(i+1)} value={row[k]} onChange={v=>updateScenario(i,k,v)} type="number" optional={k==='hurdle_yield_ratio'}/>)}</FieldGrid>
     </Stack></Paper>)}
     <Button type="button" variant="outlined" disabled={form.financial_scenarios.length>=3} onClick={()=>changeScenarios(null)}>Agregar alternativa</Button>
    </Panel>
    {error&&<Alert severity="error" role="alert">{error}</Alert>}
    {busy&&<LinearProgress aria-label="Evaluando escenario declarado"/>}
    <Button type="submit" variant="contained" size="large" disabled={busy}>Evaluar supuestos declarados</Button>
    {busy&&<Button type="button" variant="text" onClick={()=>{invalidate();setNotice('Evaluación cancelada; no se conservó un resultado.');}}>Cancelar evaluación</Button>}
   </Stack>
  </Box>
  {resultCurrent&&<Results result={result} onDownload={download} onPrepare={prepare} downloadRequested={downloadRequestedFor===result} acknowledged={acknowledged} onAcknowledge={setAcknowledged}/>}
  <PlusScenarioComparison currentResult={resultCurrent?result:null} csvImportId={csvScope.current} withdrawal={withdrawalEvent} onFrozenChange={frozenChanged}/>
  {resultCurrent&&result.report.status==='scenario_ready'&&<PlusRetailLayout geometry={result.report.geometry.assumptions} scenarioEnvelope={result.report.geometry} sourceStatus={result.report.site.source_status} scenarioKey={result.rawSha}/>}
  {resultCurrent&&result.report.status==='scenario_ready'&&result.report.site.source_status==='operator_declared'&&<PlusRasterContext scenarioEnvelope={result.report.geometry} sourceStatus={result.report.site.source_status} scenarioKey={result.rawSha}/>}
 </Stack>;
}
