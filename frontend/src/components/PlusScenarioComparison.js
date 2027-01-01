import React,{useCallback,useEffect,useLayoutEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Divider,Paper,Stack,TextField,Typography} from '@mui/material';
import {MAX_FROZEN_SCENARIOS,selectableRows,freezeScenario,addFrozenScenario,withdrawFrozenScenarios} from './plusScenarioComparisonModel';
import brand from '../brand.json';
const money=new Intl.NumberFormat('es-CL',{style:'currency',currency:'CLP',maximumFractionDigits:2});
const num=new Intl.NumberFormat('es-CL',{maximumFractionDigits:6});
const pct=new Intl.NumberFormat('es-CL',{style:'percent',maximumFractionDigits:6});
const show=(x,f=num)=>x===null?'No definido':f.format(x);
const metrics=[['Superficie bruta (m²)','gross_floor_area_m2',num],['Superficie arrendable (m²)','net_leasable_area_m2',num],['Inversión total supuesta (CLP)','total_investment_clp',money],['Ingreso operativo neto (NOI) anual supuesto','noi_clp_annual',money],['Rendimiento sobre costo','yield_on_cost_ratio',pct],['Renta potencial anual','potential_rent_clp_annual',money],['Renta efectiva anual','effective_rent_clp_annual',money],['Gastos operativos anuales','operating_cost_clp_annual',money],['Terreno','land_cost_clp',money],['Obra directa','hard_cost_clp',money],['Indirectos','soft_cost_clp',money],['Contingencia','contingency_cost_clp',money]];
const finance=[['Arrendable / bruta','net_leasable_ratio',pct],['Ocupación supuesta','occupancy_ratio',pct],['Renta por m² arrendable / mes','rent_clp_m2_month',money],['Terreno total','land_cost_clp',money],['Obra por m² bruto','build_cost_clp_m2_gross',money],['Indirectos / obra','soft_cost_ratio',pct],['Contingencia / obra + indirectos','contingency_ratio',pct],['Gastos operativos / renta efectiva','operating_cost_ratio_of_effective_rent',pct],['Rendimiento objetivo','hurdle_yield_ratio',pct]];
const geometry=[['Ancho (m)','width_m',num],['Fondo (m)','depth_m',num],['Retiro izquierdo (m)','setback_left_m',num],['Retiro derecho (m)','setback_right_m',num],['Retiro frontal (m)','setback_front_m',num],['Retiro posterior (m)','setback_back_m',num],['Cobertura máxima supuesta','max_coverage_ratio',pct],['Factor superficie bruta / terreno','max_floor_area_ratio',num],['Pisos','floors',num],['Altura por piso (m)','floor_height_m',num],['Altura máxima supuesta (m)','max_height_m',num],['Objetivo bruto (m²)','target_gross_m2',num]];
const hurdle={not_requested:'No declarado',feasible:'Umbral aritmético, no pronóstico',infeasible_under_assumptions:'Inalcanzable bajo estos supuestos (>100%)',undefined:'No definido'};
const groups=[['synthetic','Ejemplos ficticios · cifras inventadas'],['operator_declared','Datos declarados · sin verificación externa']];
const useLabels={strip_center:'Strip center',retail_pad:'Local / retail pad',other:'Otro uso declarado'};
const th={textAlign:'left',padding:'8px 10px',verticalAlign:'top',borderBottom:'1px solid #c8c8c8',fontWeight:600};
const td={...th,fontWeight:400,minWidth:210,maxWidth:320,overflowWrap:'anywhere'};
function assumptions(fields,values){return <dl style={{margin:0}}>{fields.map(([label,key,formatter])=><React.Fragment key={key}><dt>{label}</dt><dd style={{margin:'0 0 5px'}}>{show(values[key],formatter)}{values[key]!==null&&<Typography component="span" variant="caption" display="block">Valor exacto declarado: {String(values[key])}</Typography>}</dd></React.Fragment>)}</dl>;}
function Group({label,entries,onRemove}){
 if(!entries.length)return null;
 return <Stack spacing={1} component="section" aria-label={label}>
  <Typography component="h3" variant="subtitle1" fontWeight={700}>{label}</Typography>
  <Box sx={{overflowX:'auto',maxWidth:'100%',border:'1px solid',borderColor:'divider',borderRadius:1}} tabIndex={0} aria-label={'Tabla desplazable '+label}>
   <table aria-label={'Comparación congelada: '+label} style={{borderCollapse:'collapse',width:'100%',fontSize:'0.85rem'}}>
    <thead><tr><th scope="col" style={th}>Métrica / supuesto</th>{entries.map(e=><th scope="col" style={td} key={e.id}><Stack spacing={.5}><Typography fontWeight={700}>{e.siteLabel}</Typography><Typography variant="body2">Alternativa {e.row.label} · {useLabels[e.plannedUse]}</Typography><Typography variant="caption">{e.csvImportId?'Derivada de lista CSV propia':'Sin origen CSV importado'} · Congelada</Typography><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Informe SHA-256: {e.rawSha} · fila {e.rowIndex+1}</Typography><Button size="small" variant="outlined" onClick={()=>onRemove(e.id)} aria-label={`Quitar ${e.siteLabel}, ${e.row.label}, fila ${e.rowIndex+1}`}>Quitar</Button></Stack></th>)}</tr></thead>
    <tbody>{metrics.map(([label,key,formatter])=><tr key={key}><th scope="row" style={th}>{label}</th>{entries.map(e=><td key={e.id} style={td}>{show(e.row[key],formatter)}</td>)}</tr>)}
    <tr><th scope="row" style={th}>Ocupación requerida para rendimiento objetivo</th>{entries.map(e=><td style={td} key={e.id}>{show(e.row.occupancy_hurdle_ratio,pct)} · {hurdle[e.row.occupancy_hurdle_status]}</td>)}</tr>
    <tr><th scope="row" style={th}>Origen declarado</th>{entries.map(e=><td style={td} key={e.id}>{e.sourceNote}</td>)}</tr>
    <tr><th scope="row" style={th}>Supuestos completos</th>{entries.map(e=><td style={td} key={e.id}><details><summary>Financieros y geométricos</summary>{assumptions(finance,e.row.assumptions)}<Divider sx={{my:1}}/>{assumptions(geometry,e.geometryAssumptions)}</details></td>)}</tr></tbody>
   </table>
  </Box>
 </Stack>;
}
export default function PlusScenarioComparison({currentResult=null,csvImportId=null,withdrawal=null,onFrozenChange}){
 const [entries,setEntries]=useState([]),[selection,setSelection]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const live=useRef({currentResult,csvImportId,withdrawal}),stored=useRef([]),chosen=useRef(''),version=useRef(0),pending=useRef(null),lastWithdrawal=useRef(null),mounted=useRef(true);
 live.current={currentResult,csvImportId,withdrawal};
 // Every actual list mutation revokes any earlier exit acknowledgment, even
 // if an alternative is later replaced by another at the same count.
 useLayoutEffect(()=>{onFrozenChange?.(entries.length);},[entries,onFrozenChange]);
 const resetSelection=useCallback(()=>{version.current++;pending.current=null;chosen.current='';setSelection('');setBusy(false);setError('');},[]);
 useEffect(()=>{resetSelection();},[currentResult,csvImportId,resetSelection]); // Old report choice never survives a new result.
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;version.current++;pending.current=null;stored.current=[];};},[]);
 useEffect(()=>{
  if(!withdrawal||!Number.isSafeInteger(withdrawal.sequence)||withdrawal.sequence<1||withdrawal.sequence<=(lastWithdrawal.current??0)||!(/^[a-f0-9]{64}$/.test(withdrawal.csvImportId)))return;
  lastWithdrawal.current=withdrawal.sequence;
  const before=stored.current,after=withdrawFrozenScenarios(before,withdrawal.csvImportId);stored.current=after;setEntries(after);
  if(pending.current?.csvImportId===withdrawal.csvImportId||live.current.csvImportId===withdrawal.csvImportId)resetSelection();
  if(after.length!==before.length)setNotice(`Se retiraron ${before.length-after.length} alternativas congeladas derivadas de esa lista CSV. Las demás alternativas se conservaron.`);
 },[withdrawal,resetSelection]);
 const choices=selectableRows(currentResult);
 const select=v=>{version.current++;pending.current=null;chosen.current=v;setSelection(v);setBusy(false);setError('');};
 const remove=id=>{stored.current=stored.current.filter(e=>e.id!==id);setEntries(stored.current);setError('');};
 const clear=()=>{resetSelection();stored.current=[];setEntries([]);setNotice('Comparación vaciada; no se modificó el escenario actual.');};
 async function add(){
  const v=chosen.current;
  if(v===''||pending.current||!choices.some(r=>String(r.index)===v)||stored.current.length>=MAX_FROZEN_SCENARIOS)return;
  const snapshot={result:live.current.currentResult,csvImportId:live.current.csvImportId,withdrawalSequence:live.current.withdrawal?.sequence,version:++version.current,selection:v};pending.current=snapshot;setBusy(true);setError('');setNotice('');
  const current=()=>mounted.current&&pending.current===snapshot&&version.current===snapshot.version&&chosen.current===v&&live.current.currentResult===snapshot.result&&live.current.csvImportId===snapshot.csvImportId&&!(snapshot.csvImportId&&live.current.withdrawal?.csvImportId===snapshot.csvImportId&&live.current.withdrawal.sequence!==snapshot.withdrawalSequence);
  try{
   const e=await freezeScenario(snapshot.result,Number(v),snapshot.csvImportId,current);
   if(!current())return;
   stored.current=addFrozenScenario(stored.current,e);setEntries(stored.current);chosen.current='';setSelection('');setNotice('Alternativa congelada. Cambios al formulario no la actualizan automáticamente.');
  }catch(err){if(current())setError(err.message);}
  finally{if(pending.current===snapshot){pending.current=null;setBusy(false);}}
 }
 function downloadSummary(){
  // This is a summary of the exact frozen verified rows, not the original report bytes.
  if(!stored.current.length||pending.current)return;
  const value={schema:'edivetra-plus-frozen-comparison-summary/v1',scope:'Resumen temporal de filas congeladas: no contiene informes originales, no verifica fuentes, no recomienda inversión ni acredita aprobación profesional.',professional_approval:false,investment_recommendation:false,rows:stored.current.map(({csvImportId,...row})=>row)};
  const u=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download=`${brand.name.toLowerCase()}-plus-comparacion-resumen.json`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }
 const duplicate=selection!==''&&entries.some(e=>e.id===currentResult?.rawSha+':'+selection);
 return <Paper variant="outlined" component="section" id="plus-comparacion-congelada" aria-label="Comparación de escenarios congelados" sx={{p:{xs:1.5,sm:2},minWidth:0}}><Stack spacing={1.5}>
  <Typography component="h2" variant="h6" fontWeight={700}>Comparar escenarios congelados de distintos sitios · experimental</Typography>
  <Alert severity="info">Sólo conserva temporalmente alternativas elegidas de informes aritméticamente evaluados, hasta seis. Cada columna es una copia de los supuestos del momento; el nombre del sitio no prueba su identidad. No se actualiza al editar un escenario; no hay ranking, recomendación de inversión ni verificación de mercado. Los ficticios siempre van separados. No se guardan ni se transmiten datos desde esta comparación.</Alert>
  <Typography variant="body2">CLP nominales; el rendimiento sobre costo es NOI anual / inversión total, no ROI, TIR ni flujo de caja. Sin deuda, impuestos, plazos, salida ni predicción de ocupación.</Typography>
  <Stack direction={{xs:'column',sm:'row'}} spacing={1} alignItems={{sm:'center'}}>
   <TextField select size="small" fullWidth label="Alternativa del informe actual" SelectProps={{native:true}} InputLabelProps={{shrink:true}} value={selection} onChange={e=>select(e.target.value)} disabled={!choices.length||busy||entries.length>=MAX_FROZEN_SCENARIOS}>
    <option value="">Elige una alternativa explícitamente</option>{choices.map(x=><option key={x.index} value={String(x.index)}>{x.label}</option>)}
   </TextField>
   <Button variant="outlined" disabled={!choices.length||selection===''||busy||duplicate||entries.length>=MAX_FROZEN_SCENARIOS} onClick={add}>{busy?'Verificando informe exacto…':'Agregar alternativa congelada'}</Button>
  </Stack>
  <Typography variant="caption">{entries.length} de {MAX_FROZEN_SCENARIOS} alternativas. {!choices.length?'No hay informe actual aritméticamente evaluable.':''}{duplicate?' Esta fila del mismo informe ya está congelada.':''}</Typography>
  {error&&<Alert severity="error">{error}</Alert>}{notice&&<Alert severity="info">{notice}</Alert>}
  {groups.map(([source,label])=><Group key={source} label={label} entries={entries.filter(e=>e.sourceStatus===source)} onRemove={remove}/>)}
  {entries.length>0&&<><Typography variant="caption">La comparación desaparece al salir de Plus. El resumen JSON contiene sólo las filas congeladas y referencias SHA-256; no contiene los informes originales. Guarda por separado cada informe exacto que necesites conservar.</Typography><Stack direction={{xs:"column",sm:"row"}} spacing={1}><Button variant="outlined" disabled={busy} onClick={downloadSummary}>Descargar resumen de comparación JSON</Button><Button variant="outlined" onClick={clear}>Vaciar comparación congelada</Button></Stack></>}
 </Stack></Paper>;
}
