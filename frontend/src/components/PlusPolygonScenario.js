import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Chip,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {emptyPolygonForm,fictionalPolygonForm,emptyFinancial,polygonRequest,serializePolygonRequest,readPolygonResponse} from './plusPolygonScenarioModel';
import {SITE_CHOICES} from './plusFeasibilityModel';
import PlusRasterContext from './PlusRasterContext';
import {sha256Bytes} from './dossierModel';
import './PlusPolygonScenario.css';
import brand from '../brand.json';

const num=new Intl.NumberFormat('es-CL',{maximumFractionDigits:6}),clp=new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP',maximumFractionDigits:0}),pct=new Intl.NumberFormat('es-CL',{style:'percent',maximumFractionDigits:2});
const fmt=(v,f=num)=>v===null?'No calculable':f.format(v);
const choices={source_status:'Origen de datos poligonales',planned_use:'Uso previsto',availability:'Disponibilidad declarada',zoning_status:'Estado declarado de uso / normativa'};
const labels={label:'Nombre del escenario poligonal',lot_reference:'Referencia de terreno (opcional)',latitude:'Latitud de referencia (opcional)',longitude:'Longitud de referencia (opcional)',source_note:'Origen y vigencia de los datos'};
const geoLabels={setback_m:'Retiro uniforme declarado (m)',max_coverage_ratio:'Cobertura máxima supuesta (%)',max_floor_area_ratio:'Factor bruto máximo (veces)',floors:'Pisos declarados',floor_height_m:'Altura por piso (m)',max_height_m:'Altura máxima supuesta (m)'};
const finLabels={net_leasable_ratio:'Superficie arrendable / bruta (%)',occupancy_ratio:'Ocupación supuesta (%)',rent_clp_m2_month:'Renta supuesta (CLP/m² arrendable/mes)',land_cost_clp:'Costo terreno supuesto (CLP total)',build_cost_clp_m2_gross:'Costo directo de obra (CLP/m² bruto)',soft_cost_ratio:'Costos indirectos / obra directa (%)',contingency_ratio:'Contingencia / obra + indirectos (%)',operating_cost_ratio_of_effective_rent:'Gastos operativos / renta efectiva (%)',hurdle_yield_ratio:'Rendimiento objetivo (%, opcional)'};
const reasons={
 setback_leaves_no_conservative_envelope:'El retiro no deja una envolvente conservadora positiva.',
 split_or_holed_inset_not_supported:'El retiro produce una envolvente dividida o con huecos, fuera de alcance.',
 conservative_inset_not_verified:'No se pudo verificar la envolvente conservadora.',
 serialized_inset_not_verified:'La envolvente no se pudo reproducir con sus coordenadas serializadas.',
 declared_footprint_exceeds_coverage:'La huella declarada excede la cobertura máxima supuesta.',
 declared_gross_exceeds_floor_area_ratio:'La superficie bruta declarada excede el factor máximo supuesto.',
 declared_floors_exceed_height:'La altura declarada excede el límite supuesto.',
 footprint_outside_or_touching_setback:'La huella queda fuera o toca el límite de retiro.',
 footprint_outside_or_touching_conservative_inset:'La huella queda fuera o toca la envolvente conservadora.',
 footprint_containment_not_verified:'No se pudo comprobar la contención de la huella.',
 geometry_blocked:'La geometría declarada está bloqueada.',
 economics_blocked:'No hay una alternativa económica evaluable.',
 site_declared_unavailable:'El sitio se declaró no disponible.',
 site_declared_incompatible:'El uso / normativa se declaró incompatible.',
 zero_gross_floor_area:'Superficie bruta cero.',zero_net_leasable_area:'Superficie arrendable cero.',zero_potential_rent:'Renta potencial cero.',zero_effective_rent:'Renta efectiva cero.',zero_net_operating_income:'NOI cero.',zero_total_investment_yield_undefined:'Inversión total cero.',positive_economic_basis_below_display_precision:'Base positiva redondearía a cero.',zero_hard_build_cost:'Costo directo de obra cero.',occupancy_hurdle_exceeds_100_percent:'Umbral de ocupación sobre 100%.',occupancy_hurdle_undefined:'Umbral de ocupación no calculable.'
};
function Choice({name,value,onChange}){return <TextField fullWidth size="small" select label={choices[name]} value={value} onChange={e=>onChange(e.target.value)} SelectProps={{native:true}} InputLabelProps={{shrink:true}} required><option value="">Elige explícitamente</option>{SITE_CHOICES[name].map(([k,v])=><option key={k} value={k}>{v}</option>)}</TextField>;}
const Field=({label,value,onChange,number=false,optional=false,...rest})=><TextField fullWidth size="small" label={label} value={value} required={!optional} inputProps={number?{inputMode:'decimal'}:undefined} onChange={e=>onChange(e.target.value)} {...rest}/>;
function Metric({name,value}){return <div className="plus-polygon-metric"><Typography variant="caption" color="text.secondary">{name}</Typography><Typography fontWeight={700}>{value}</Typography></div>;}
function ReasonList({items=[]}){return items.length?<ul>{items.map(x=><li key={x}>{reasons[x]||x}</li>)}</ul>:null;}
function Diagram({geometry}){
 const {parcel,proposed_footprint:proposed}=geometry.polygons,ready=geometry.status==='scenario_ready';
 const all=[...parcel,...proposed],xs=all.map(v=>v[0]),ys=all.map(v=>v[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y,pad=Math.max(w,h)*.06;
 const points=p=>p.map(a=>a.join(',')).join(' ');
 return <div className="plus-polygon-diagram-box">
  <Typography component="h4" variant="subtitle1" fontWeight={700}>Parcela y huella expresamente declaradas</Typography>
  <svg role="img" aria-label={ready?'Polígonos locales declarados: parcela y huella con encaje geométrico conceptual':'Polígonos locales declarados: parcela y propuesta no aceptada'} viewBox={`${x-pad} ${y-pad} ${w+2*pad} ${h+2*pad}`} className="plus-polygon-svg">
   <title>Polígonos locales conceptuales, sin georreferenciación</title><desc>{ready?'Huella idéntica a propuesta, sin ajuste.':'Huella propuesta no aceptada; sólo se dibuja lo declarado.'} No se representa la envolvente conservadora del retiro ni se estima terreno real.</desc>
   <polygon points={points(parcel)} fill="#ebf2ef" stroke="#264f5b" strokeWidth="2" vectorEffect="non-scaling-stroke"/>
   <polygon points={points(proposed)} fill={ready?'#70b9a4':'rgba(201,79,56,.10)'} stroke={ready?'#176c59':'#a43d2d'} strokeDasharray={ready?undefined:'5 3'} strokeWidth="2" vectorEffect="non-scaling-stroke"/>
  </svg>
  <Stack direction="row" flexWrap="wrap" gap={1}><Chip size="small" label="Parcela declarada"/><Chip size="small" color={ready?'info':'warning'} label={ready?'Huella declarada con encaje conceptual':'Huella propuesta bloqueada'}/></Stack>
  <Typography variant="caption" color="text.secondary">Ejes locales X/Y en metros, no norte ni coordenadas geográficas. No se representa la envolvente aproximada del retiro; no se dibuja un límite legal, diseño o área vendible.</Typography>
 </div>;
}
function EconCard({row,synthetic}){
 return <Paper variant="outlined" sx={{p:1.3,minWidth:0}}><Stack spacing={1}>
  <Typography component="h4" fontWeight={700}>{row.label}</Typography><Chip size="small" label={row.status==='evaluated'?'Aritmética evaluada':'Alternativa bloqueada'} color={row.status==='evaluated'?'info':'warning'} sx={{alignSelf:'flex-start'}}/>
  {synthetic&&<Typography variant="caption" color="warning.dark">Cifras enteramente ficticias.</Typography>}
  <div className="plus-polygon-grid">{[['Inversión total supuesta',row.total_investment_clp,clp],['NOI anual supuesto',row.noi_clp_annual,clp],['Rendimiento sobre costo',row.yield_on_cost_ratio,pct],['Superficie arrendable supuesta (m²)',row.net_leasable_area_m2,num],['Renta efectiva anual',row.effective_rent_clp_annual,clp],['Gastos operativos anuales',row.operating_cost_clp_annual,clp]].map(([name,v,f])=><Metric key={name} name={name} value={fmt(v,f)}/>)}</div>
  {row.occupancy_hurdle_status!=='not_requested'&&<Alert severity={row.occupancy_hurdle_status==='feasible'?'info':'warning'}>Umbral aritmético de ocupación: {fmt(row.occupancy_hurdle_ratio,pct)}. No es una previsión de ocupación.</Alert>}
  <ReasonList items={row.reasons}/>
  <details><summary>Detalle de supuestos y costos calculados</summary><div className="plus-polygon-grid">{[['Renta potencial anual',row.potential_rent_clp_annual],['Terreno',row.land_cost_clp],['Obra directa',row.hard_cost_clp],['Indirectos',row.soft_cost_clp],['Contingencia',row.contingency_cost_clp]].map(([name,v])=><Metric key={name} name={name} value={fmt(v,clp)}/>)}</div></details>
 </Stack></Paper>;
}
function Result({result,onDownload}){
 const r=result.report,g=r.geometry,ready=r.status==='scenario_ready',synthetic=r.site.source_status==='synthetic';
 return <Stack component="section" aria-label="Resultado poligonal verificado" spacing={1.5}>
  <Stack direction="row" gap={.75} flexWrap="wrap"><Chip color={ready?'info':'warning'} label={ready?'Hipótesis aritméticamente evaluable':'Escenario bloqueado'}/><Chip color={synthetic?'warning':'default'} label={synthetic?'FICTICIO · no terreno real':'Datos declarados · no verificados'}/></Stack>
  <Typography component="h3" variant="h6" fontWeight={700}>{r.site.label}</Typography>
  <Typography variant="body2">Referencia: {r.site.lot_reference||'no declarada'} · Origen: {r.site.source_note}. Disponibilidad y normativa no verificadas.</Typography>
  {!ready&&<Alert severity="warning">No se propone ni ajusta otra huella. Una hipótesis bloqueada no demuestra incompatibilidad legal ni se convierte en proyecto.</Alert>}
  <ReasonList items={[...r.reasons,...g.reasons]}/>
  <div className="plus-polygon-grid">
   <Metric name="Parcela declarada (m²)" value={fmt(g.parcel_area_m2)}/><Metric name="Huella propuesta (m²)" value={fmt(g.proposed_footprint_area_m2)}/><Metric name="Superficie bruta propuesta (m²)" value={fmt(g.proposed_gross_floor_area_m2)}/><Metric name="Tope cobertura supuesto (m²)" value={fmt(g.coverage_limit_m2)}/><Metric name="Tope factor bruto supuesto (m²)" value={fmt(g.far_limit_m2)}/><Metric name="Superficie bruta con encaje conceptual (m²)" value={fmt(g.gross_floor_area_m2)}/><Metric name="Pisos declarados" value={fmt(g.floor_count)}/><Metric name="Altura declarada (m)" value={fmt(g.building_height_m)}/>
  </div>
  <Diagram geometry={g}/>
  {ready&&!synthetic&&<PlusRasterContext scenarioEnvelope={g} sourceStatus={r.site.source_status} scenarioKey={result.rawSha}/>}
  <Alert severity="info">Superficies de los polígonos comprobadas por cálculo entero de milímetros. La forma aproximada del retiro no se muestra. No se evalúan catastro, deslindes, CIP, normativa, demanda, acceso ni diseño constructivo.</Alert>
  <Typography component="h3" variant="h6">Alternativas económicas explícitas (CLP)</Typography><Typography variant="body2" color="text.secondary">NOI = renta efectiva anual menos gasto operativo declarado. Rendimiento sobre costo = NOI / inversión total; no equivale a ROI/TIR, flujo de caja ni recomendación. No usa datos de mercado.</Typography>
  {r.economics.scenarios.map((row,i)=><EconCard key={i} row={row} synthetic={synthetic}/>)}
  <details className="plus-polygon-details"><summary>Huella exacta y límites del informe JSON</summary><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 de bytes: {result.rawSha}</Typography><ul>{[...r.limitations,...g.limitations,...r.economics.limitations].map((v,i)=><li key={i}>{v}</li>)}</ul></details>
  <Button variant="outlined" sx={{alignSelf:'flex-start'}} onClick={onDownload}>Descargar informe poligonal JSON exacto</Button>
  <Typography variant="caption">No crea ni adjunta evidencia o proyecto automáticamente. Conservar el archivo no equivale a aprobación.</Typography>
 </Stack>;
}
export default function PlusPolygonScenario(){
 const [expanded,setExpanded]=useState(false),[form,setForm]=useState(()=>emptyPolygonForm()),[busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState(null);
 const epoch=useRef(0),abort=useRef(null),running=useRef(false),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;abort.current?.abort();running.current=false;};},[]);
 function invalidate(){epoch.current++;abort.current?.abort();abort.current=null;running.current=false;setResult(null);setBusy(false);setError('');}
 function change(section,k,v){invalidate();if(section==='site'&&k==='source_status'){setForm(emptyPolygonForm(v));return;}setForm(f=>({...f,[section]:{...f[section],[k]:v}}));}
 function financial(i,k,v){invalidate();setForm(f=>({...f,financial_scenarios:f.financial_scenarios.map((r,j)=>i===j?{...r,[k]:v}:r)}));}
 function rows(i){invalidate();setForm(f=>({...f,financial_scenarios:i===null&&f.financial_scenarios.length<3?[...f.financial_scenarios,emptyFinancial()]:i!==null&&f.financial_scenarios.length>1?f.financial_scenarios.filter((_,j)=>j!==i):f.financial_scenarios}));}
 async function evaluate(){
  if(running.current)return;let request;try{request=polygonRequest(form);}catch(e){setResult(null);setError(e.message);return;}
  const v=++epoch.current,c=new AbortController();abort.current?.abort();abort.current=c;running.current=true;setBusy(true);setError('');setResult(null);
  const current=()=>mounted.current&&v===epoch.current&&!c.signal.aborted;
  try{const body=serializePolygonRequest(request),requestSha=await sha256Bytes(new TextEncoder().encode(body));if(!current())return;
   const r=await fetch('/api/v1/plus-feasibility/polygon-scenario',{method:'POST',headers:{'Content-Type':'application/json'},body,signal:c.signal,credentials:'omit',mode:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});
   if(!current())return;if(r.status===404)throw new Error('El escenario poligonal experimental no está habilitado en este entorno.');if(!r.ok)throw new Error('No se pudo evaluar este escenario. Revisa la validez de los polígonos, precisión y límites explícitos; no se ha ajustado ni optimizado nada.');
   const verified=await readPolygonResponse(r,request,requestSha,current);if(current())setResult({...verified,epoch:v});
  }catch(e){if(current()&&e.name!=='AbortError')setError(e.message);}
  finally{if(current()){running.current=false;abort.current=null;setBusy(false);}}
 }
 function download(){if(!result||busy||result.epoch!==epoch.current)return;const url=URL.createObjectURL(new Blob([result.bytes],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=`${brand.name.toLowerCase()}-plus-escenario-poligonal.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 return <Paper component="section" aria-label="Escenario poligonal experimental" variant="outlined" sx={{p:{xs:1.5,sm:2},minWidth:0,overflowWrap:'anywhere'}}>
  <details className="plus-polygon-main" open={expanded}><summary onClick={e=>{e.preventDefault();if(expanded&&running.current)invalidate();setExpanded(v=>!v);}}>Opcional · hipótesis poligonal local experimental</summary>
   {expanded&&<Stack spacing={2} sx={{mt:1.5}}>
    <Typography component="h2" variant="h6" fontWeight={700}>Parcela y huella poligonales explícitas</Typography>
    <Alert severity="warning">Declara dos polígonos simples en metros locales sobre malla de 1 mm. No se dibuja, mueve, repara ni optimiza una huella automáticamente. No hay georreferenciación, levantamiento, CIP, cumplimiento legal, diseño, precios de mercado ni recomendación de inversión.</Alert>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button variant="outlined" color="warning" onClick={()=>{invalidate();setForm(fictionalPolygonForm());}}>Cargar ejemplo poligonal ficticio</Button><Button onClick={()=>{invalidate();setForm(emptyPolygonForm());}}>Nuevo escenario poligonal vacío</Button></Stack>
    {form.site.source_status&&<Alert severity={form.site.source_status==='synthetic'?'warning':'info'}>{form.site.source_status==='synthetic'?'FICTICIO: todos los cambios de este ejemplo siguen siendo inventados. Cambiar origen reinicia los campos.':'Datos declarados por operador; sin verificación externa. No se reutilizan supuestos de otros escenarios.'}</Alert>}
    <Typography component="h3" variant="subtitle1" fontWeight={700}>1. Sitio y origen declarado</Typography>
    <div className="plus-polygon-grid">
     {Object.keys(choices).map(k=><Choice key={k} name={k} value={form.site[k]} onChange={v=>change('site',k,v)}/>)}
     {Object.entries(labels).map(([k,label])=><Field key={k} label={label} value={form.site[k]} optional={['latitude','longitude','lot_reference'].includes(k)} number={['latitude','longitude'].includes(k)} onChange={v=>change('site',k,v)}/>)}
    </div>
    <Typography variant="caption" color="text.secondary">Latitud/longitud son referencias opcionales, nunca origen, escalado o ubicación del polígono local.</Typography>
    <Typography component="h3" variant="subtitle1" fontWeight={700}>2. Geometría declarada y límites explícitos</Typography>
    <Typography variant="body2">Escribe un vértice por línea: X,Y en metros (separador coma, decimal con punto). 3–100 vértices de cada polígono, sin repetir el primero, recorrido consecutivo y sin cruce de aristas. Se conservan las coordenadas; sólo se normaliza el sentido y comienzo al comparar el resultado.</Typography>
    <Field label="Vértices de parcela (X,Y locales en m)" value={form.geometry.parcel_vertices_m} multiline minRows={5} placeholder={'0,0\n40,0\n40,30\n0,30'} onChange={v=>change('geometry','parcel_vertices_m',v)} inputProps={{maxLength:6400}}/>
    <Field label="Vértices de huella propuesta (X,Y locales en m)" value={form.geometry.footprint_vertices_m} multiline minRows={5} placeholder={'5,5\n25,5\n25,20\n5,20'} onChange={v=>change('geometry','footprint_vertices_m',v)} inputProps={{maxLength:6400}}/>
    <div className="plus-polygon-grid">{Object.entries(geoLabels).map(([k,label])=><Field key={k} label={label} number value={form.geometry[k]} onChange={v=>change('geometry',k,v)}/>)}</div>
    <Typography variant="caption">Los retiros son uniformes euclidianos supuestos, con margen conservador; cobertura/constructibilidad/altura no son legales. La misma huella se repite en cada piso, sin inferir áreas útiles o vendibles.</Typography>
    <Typography component="h3" variant="subtitle1" fontWeight={700}>3. Alternativas económicas explícitas (CLP)</Typography>
    {form.financial_scenarios.map((row,i)=><Paper key={i} variant="outlined" sx={{p:1.25,minWidth:0}}><Stack spacing={1.25}><Stack direction="row" justifyContent="space-between" alignItems="center"><Typography fontWeight={700}>Alternativa {i+1}</Typography><Button disabled={form.financial_scenarios.length===1} size="small" onClick={()=>rows(i)}>Quitar alternativa {i+1}</Button></Stack>
     <Field label={'Nombre alternativa poligonal '+(i+1)} value={row.label} onChange={v=>financial(i,'label',v)}/>
     <div className="plus-polygon-grid">{Object.entries(finLabels).map(([k,label])=><Field key={k} label={label+' · poligonal '+(i+1)} optional={k==='hurdle_yield_ratio'} number value={row[k]} onChange={v=>financial(i,k,v)}/>)}</div>
    </Stack></Paper>)}
    <Button variant="outlined" sx={{alignSelf:'flex-start'}} disabled={form.financial_scenarios.length>=3} onClick={()=>rows(null)}>Agregar alternativa económica poligonal</Button>
    <Typography variant="caption">No se consultan terrenos, mapas, arriendos, demanda o costos reales. No se guardan los datos en el navegador. El cálculo es independiente del escenario rectangular y de los borradores nativos.</Typography>
    {error&&<Alert severity="error">{error}</Alert>}
    {busy&&<LinearProgress aria-label="Evaluando hipótesis poligonal"/>}
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button variant="contained" disabled={busy} onClick={evaluate}>Evaluar polígonos y supuestos declarados</Button>{busy&&<Button onClick={invalidate}>Cancelar evaluación poligonal</Button>}</Stack>
    {!busy&&result?.epoch===epoch.current&&<Result result={result} onDownload={download}/>}
   </Stack>}
  </details>
 </Paper>;
}
