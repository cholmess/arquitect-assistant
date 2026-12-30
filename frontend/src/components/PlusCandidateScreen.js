import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Card,CardContent,Checkbox,FormControlLabel,MenuItem,Stack,TextField,Typography} from '@mui/material';
import {sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import PlusCandidateCsvImport from './PlusCandidateCsvImport';

const CAP=64*1024,REQUEST_CAP=32*1024,MAX=30;
const FLAGS=['source_verified','availability_verified','zoning_verified','professional_approval','ranked','roi_estimated'];
const STATUSES=['passes_declared_filters','blocked_by_declared_constraint','needs_information'];
const AVAIL={unknown:'Desconocida',operator_declared_available:'Disponible según declaración',operator_declared_unavailable:'No disponible según declaración'};
const ZONING={unknown:'Desconocida',operator_declared_reviewed_compatible:'Revisada y compatible según declaración',operator_declared_reviewed_incompatible:'Revisada e incompatible según declaración'};
const SOURCE={operator_declared:'Datos declarados sin verificar',synthetic:'Ejemplo sintético, ficticio'};
const STATUS={passes_declared_filters:'Pasa sólo los filtros declarados',blocked_by_declared_constraint:'Bloqueado por restricción declarada',needs_information:'Falta información requerida'};
const REASONS={commune_mismatch:'Comuna distinta',asking_land_price_above_maximum:'Precio pedido supera el máximo',area_below_minimum:'Superficie inferior al mínimo',declared_unavailable:'No disponible, según declaración',declared_zoning_incompatible:'Zonificación incompatible, según declaración',commune_missing:'Falta comuna',asking_land_price_missing:'Falta precio pedido',area_missing:'Falta superficie',availability_unknown:'Disponibilidad desconocida',zoning_review_unknown:'Revisión de zonificación desconocida',coordinates_missing:'Coordenadas no declaradas',source_date_missing:'Fecha de fuente no declarada',synthetic_not_a_listing:'Ejemplo ficticio, no es una oferta real',operator_facts_unverified:'Datos del operador no verificados',no_requested_filters:'No seleccionaste ningún filtro'};
const limits=[
 'Only supplied candidate facts and explicit filters are compared; input order is retained, not ranked.',
 'Source notes, dates, coordinates, size, prices, availability and zoning are unverified declarations; synthetic rows are fictional examples, not listings.',
 'Unknown required facts cannot pass their filter. Unknown availability and zoning remain explicit warnings even if not required.',
 'Neither an asking price nor a stated compatible zoning review establishes ownership, current availability, development rights, buildability, permitting or project feasibility.',
 'No satellite imagery, population, parcel, market, traffic, regulation or other external data was acquired or inferred; no valuation, ROI, professional approval or investment recommendation.'
];
const contextLimits=['Conteos de residentes por comuna; no equivalen a población de área de influencia, ventas, afluencia ni disponibilidad de terrenos.','Muestra transcrita de una fuente pública oficial. No incluye parcelas ni captura de imágenes satelitales. No consulta datos en tiempo real.'];
const CONTEXT_SHA='7b28b36460692fef8db7a9225df594f6e7695de18b687a7c25d4527878896d5b';
const SOURCE_URL='https://censo2024.ine.gob.cl/wp-content/uploads/2025/03/13_PRESENTACION-R_REGIONAL-RM.pdf#page=6';
const LICENSE_URL='https://creativecommons.org/licenses/by-sa/4.0/';
const CONTEXT_SOURCE={"schema":"public-reference-sample/v1","data_file":"comunas_sample.csv","bytes":381,"sha256":"7b28b36460692fef8db7a9225df594f6e7695de18b687a7c25d4527878896d5b","row_count":6,"publisher":"Instituto Nacional de Estadísticas (INE), Chile","product":"Censo de Población y Vivienda 2024, presentación de resultados Región Metropolitana, lámina 6","reference_period":"Censo 2024 (marzo–julio)","release_date":"2025-03-27","consulted_date_utc":"2026-12-30","source_url":"https://censo2024.ine.gob.cl/wp-content/uploads/2025/03/13_PRESENTACION-R_REGIONAL-RM.pdf#page=6","release_calendar_url":"https://censo2024.ine.gob.cl/cronograma-de-resultados/","license":"CC-BY-SA-4.0","license_url":"https://creativecommons.org/licenses/by-sa/4.0/","publisher_terms_url":"https://www.ine.gob.cl/terminos-de-uso-y-licencia-de-datos-abiertos","source_access":"official PDF table inspected via public web source; original PDF bytes not retained or hashed","changes":"transcribed six named aggregate rows, removed thousands separators, sorted names for illustration, added region/year columns; counts unchanged","geography":"commune-level aggregate only; no geometry or parcel IDs","interpretation":"resident population census count, not catchment population, demand, foot traffic, land inventory, sales or recommendation","reidentification_prohibited":true,"no_endorsement":true,"not_a_site_candidate_dataset":true};
const initialCriteria=()=>({commune:'',max_land_price_clp:'',min_area_m2:'',require_declared_available:false,require_declared_zoning_reviewed:false});
const blank=(id,status='operator_declared')=>({id,label:'',commune:'',latitude:'',longitude:'',area_m2:'',availability:'unknown',zoning_status:'unknown',asking_land_price_clp:'',source_status:status,source_note:'',source_date:''});
const seed=()=>[
 {...blank('DEMO-1','synthetic'),label:'Terreno ficticio A',commune:'Comuna ficticia',area_m2:'950',asking_land_price_clp:'150000000',availability:'operator_declared_available',zoning_status:'operator_declared_reviewed_compatible',source_note:'Datos inventados para practicar; no corresponden a un terreno real.'},
 {...blank('DEMO-2','synthetic'),label:'Terreno ficticio B',commune:'Comuna ficticia',area_m2:'1200',source_note:'Ejemplo ficticio con datos pendientes.'},
 {...blank('DEMO-3','synthetic'),label:'Terreno ficticio C',commune:'Comuna ficticia',area_m2:'1400',asking_land_price_clp:'125000000',availability:'operator_declared_unavailable',source_note:'Ejemplo ficticio declarado no disponible.'}
];
const need=(ok,msg='La respuesta no corresponde exactamente a la selección actual.')=>{if(!ok)throw new Error(msg);};
const enc=s=>new TextEncoder().encode(s),hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const eq=(a,b)=>canon(a)===canon(b),keys=(x,list)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===list.length&&list.every(k=>Object.prototype.hasOwnProperty.call(x,k));
const optional=s=>s===''?null:s;
const text=(s,n,nullable=false)=>{if(nullable&&s==='')return null;need(typeof s==='string'&&[...s].length>0&&[...s].length<=n&&s.trim()===s&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(s),'Completa textos declarados sin espacios exteriores ni controles.');return s;};
function numeric(raw,min,max,{integer=false,positive=false}={}){
 if(raw==='')return null;
 need(typeof raw==='string'&&(integer?/^(?:0|[1-9][0-9]*)$/:/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$/).test(raw),'Usa números decimales con punto, sin separadores; precio en CLP entero.');
 const n=Number(raw);need(Number.isFinite(n)&&n>=min&&n<=max&&(!integer||Number.isSafeInteger(n))&&(!positive||n>0)&&!(n===0&&/[1-9]/.test(raw)),'Número fuera de límite o precisión admitida.');return n;
}
export function declaredScreenRequest(rows,filter){
 need(rows.length>=1&&rows.length<=MAX,'Declara entre 1 y 30 candidatos.');
 const candidates=rows.map(r=>{
  const latitude=numeric(r.latitude,-90,90),longitude=numeric(r.longitude,-180,180);
  need((latitude===null)===(longitude===null),'Declara ambas coordenadas o deja ambas vacías.');
  need(Object.hasOwn(AVAIL,r.availability)&&Object.hasOwn(ZONING,r.zoning_status)&&Object.hasOwn(SOURCE,r.source_status),'Estado declarado no admitido.');
  need(r.source_date===''||/^\d{4}-\d{2}-\d{2}$/.test(r.source_date),'Fecha de fuente inválida.');
  return {id:r.id,label:text(r.label,160),commune:text(r.commune,100,true),latitude,longitude,
   area_m2:numeric(r.area_m2,0,1e9,{positive:true}),availability:r.availability,zoning_status:r.zoning_status,
   asking_land_price_clp:numeric(r.asking_land_price_clp,0,1e15,{integer:true}),source_status:r.source_status,source_note:text(r.source_note,500),source_date:optional(r.source_date)};
 });
 const criteria={commune:text(filter.commune,100,true),max_land_price_clp:numeric(filter.max_land_price_clp,0,1e15,{integer:true}),
  min_area_m2:numeric(filter.min_area_m2,0,1e9,{positive:true}),require_declared_available:filter.require_declared_available,require_declared_zoning_reviewed:filter.require_declared_zoning_reviewed};
 const request={schema:'edivetra-plus-screen-request/v1',candidates,criteria};
 need(enc(JSON.stringify(request)).length<=REQUEST_CAP,'La solicitud supera 32 KiB. Reduce las notas o el número de candidatos.');
 return request;
}
function expectedRow(c,f){
 const blocking_reasons=[],missing_required_information=[],warnings=[],matched_filters=[];
 const compare=(field,criterion,predicate,blocked,missing)=>{
  if(criterion===null)return;
  if(c[field]===null)missing_required_information.push(missing);
  else if(predicate(c[field],criterion))matched_filters.push(field);
  else blocking_reasons.push(blocked);
 };
 // Accent-preserving comparison for Spanish text; unsupported unusual Unicode
 // casefold behavior may fail closed at receipt verification, not normalize a label.
 const fold=s=>s.normalize('NFC').toLowerCase().replace(/ß/g,'ss').replace(/ς/g,'σ');
 compare('commune',f.commune,(a,b)=>fold(a)===fold(b),'commune_mismatch','commune_missing');
 compare('asking_land_price_clp',f.max_land_price_clp,(a,b)=>a<=b,'asking_land_price_above_maximum','asking_land_price_missing');
 compare('area_m2',f.min_area_m2,(a,b)=>a>=b,'area_below_minimum','area_missing');
 if(c.availability==='operator_declared_unavailable')blocking_reasons.push('declared_unavailable');
 else if(c.availability==='unknown'){warnings.push('availability_unknown');if(f.require_declared_available)missing_required_information.push('availability_unknown');}
 else if(f.require_declared_available)matched_filters.push('availability');
 if(c.zoning_status==='operator_declared_reviewed_incompatible')blocking_reasons.push('declared_zoning_incompatible');
 else if(c.zoning_status==='unknown'){warnings.push('zoning_review_unknown');if(f.require_declared_zoning_reviewed)missing_required_information.push('zoning_review_unknown');}
 else if(f.require_declared_zoning_reviewed)matched_filters.push('zoning_status');
 if(c.latitude===null)warnings.push('coordinates_missing');
 if(c.source_date===null)warnings.push('source_date_missing');
 warnings.push(c.source_status==='synthetic'?'synthetic_not_a_listing':'operator_facts_unverified');
 if(f.commune===null&&f.max_land_price_clp===null&&f.min_area_m2===null&&!f.require_declared_available&&!f.require_declared_zoning_reviewed)warnings.push('no_requested_filters');
 return {candidate:c,status:blocking_reasons.length?STATUSES[1]:missing_required_information.length?STATUSES[2]:STATUSES[0],matched_filters,blocking_reasons,missing_required_information,warnings};
}
async function checkedBody(response,current){
 if(!response.ok){try{await response.body?.cancel();}catch{}throw new Error('No se pudo obtener el informe experimental local. Revisa los campos o la habilitación del servicio.');}
 const sha=response.headers.get('X-Plus-Report-SHA256'),length=response.headers.get('Content-Length');
 if(!(hex(sha)&&response.headers.get('Content-Type')?.split(';')[0]==='application/json'&&(length===null||(/^\d+$/.test(length)&&Number(length)>0&&Number(length)<=CAP)))){try{await response.body?.cancel();}catch{}throw new Error('Encuadre del informe experimental inválido.');}
 const reader=response.body?.getReader();need(reader,'Lectura acotada del informe no disponible.');
 let bytes=0;const parts=[];
 try{while(true){need(current());const {done,value}=await reader.read();need(current());if(done)break;need(value instanceof Uint8Array);bytes+=value.byteLength;need(bytes<=CAP&&(length===null||bytes<=Number(length)));parts.push(value);}}
 finally{try{await reader.cancel();}catch{}reader.releaseLock();}
 need(bytes>0&&(length===null||bytes===Number(length)));
 const raw=new Uint8Array(bytes);let offset=0;for(const p of parts){raw.set(p,offset);offset+=p.length;}
 need(await sha256Bytes(raw)===sha&&current(),'Huella de respuesta distinta o selección obsoleta.');
 let decoded,report;try{decoded=new TextDecoder('utf-8',{fatal:true}).decode(raw);report=parseReleaseJSON(decoded,CAP);}catch{throw new Error('Informe JSON ambiguo o inválido.');}
 // Server canonical report adds this exact sorted top-level field. Removing
 // only its raw occurrence preserves Python float lexemes and Unicode bytes.
 const field='"report_sha256":"'+report.report_sha256+'",';
 need(hex(report.report_sha256)&&decoded.indexOf(field)>=0&&decoded.indexOf(field)===decoded.lastIndexOf(field));
 need(await sha256Bytes(enc(decoded.replace(field,'')))===report.report_sha256&&current(),'Huella interna del informe incorrecta.');
 return {report,raw};
}
export async function verifyScreen(response,request,requestRaw,current=()=>true){
 const checked=await checkedBody(response,current),r=checked.report,rows=request.candidates.map(c=>expectedRow(c,request.criteria)),counts=Object.fromEntries(STATUSES.map(s=>[s,rows.filter(x=>x.status===s).length])),synthetic=rows.filter(x=>x.candidate.source_status==='synthetic').length;
 need(keys(r,['schema','method','criteria','candidate_count','status_counts','synthetic_candidate_count','operator_declared_candidate_count','candidates',...FLAGS,'limitations','request_sha256','report_sha256'])&&r.schema==='plus-candidate-screen/v1'&&r.method==='explicit_declared_filters_only_input_order'&&FLAGS.every(k=>r[k]===false)&&eq(r.criteria,request.criteria)&&eq(r.candidates,rows)&&r.candidate_count===rows.length&&eq(r.status_counts,counts)&&r.synthetic_candidate_count===synthetic&&r.operator_declared_candidate_count===rows.length-synthetic&&eq(r.limitations,limits)&&r.request_sha256===await sha256Bytes(requestRaw)&&current());
 return checked;
}
export async function verifyContext(response,current=()=>true){
 const checked=await checkedBody(response,current),r=checked.report,s=r.source,flags=['ranked','land_inventory','sales_prediction','actual_site_geometry'];
 need(keys(r,['schema','source','communes',...flags,'limitations','report_sha256'])&&r.schema==='edivetra-plus-public-context/v1'&&flags.every(k=>r[k]===false)&&eq(r.limitations,contextLimits));
 need(eq(s,CONTEXT_SOURCE),'Procedencia de la muestra pública distinta.');
 need(Array.isArray(r.communes)&&r.communes.length===6&&r.communes.every(x=>keys(x,['commune','region','census_year','resident_population_count'])&&typeof x.commune==='string'&&x.region==='Región Metropolitana de Santiago'&&x.census_year===2024&&Number.isSafeInteger(x.resident_population_count)&&x.resident_population_count>0));
 const csv='comuna,region,census_year,poblacion_censada\n'+r.communes.map(x=>[x.commune,x.region,x.census_year,x.resident_population_count].join(',')+'\n').join('');
 need(enc(csv).length===381&&await sha256Bytes(enc(csv))===CONTEXT_SHA&&current(),'Conteos censales no coinciden con la muestra pública fija.');
 return checked;
}
const options={credentials:'omit',mode:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'};
const grid={display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,210px),1fr))',gap:1.5};
const field=(label,value,change,extra={})=><TextField size="small" label={label} value={value} onChange={e=>change(e.target.value)} fullWidth {...extra}/>;
const select=(label,value,change,values)=>field(label,value,change,{select:true,children:Object.entries(values).map(([k,v])=><MenuItem key={k} value={k}>{v}</MenuItem>)});
const decimal={inputProps:{inputMode:'decimal',maxLength:64}},integer={inputProps:{inputMode:'numeric',maxLength:16}};
const download=(raw,name)=>{const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};

export default function PlusCandidateScreen({onChoose,onWithdrawImported,onCandidateChanged}){
 const [rows,setRows]=useState(()=>[blank('C-1')]),[criteria,setCriteria]=useState(initialCriteria),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [importScope,setImportScope]=useState(null);const importedRef=useRef(null);
 const [context,setContext]=useState(null),[contextBusy,setContextBusy]=useState(false),[contextError,setContextError]=useState('');
 const serial=useRef(1),epoch=useRef(0),abort=useRef(null),contextEpoch=useRef(0),contextAbort=useRef(null),currentResult=useRef(null);
 useEffect(()=>()=>{epoch.current++;contextEpoch.current++;abort.current?.abort();contextAbort.current?.abort();currentResult.current=null;},[]);
 const invalidate=()=>{epoch.current++;abort.current?.abort();abort.current=null;currentResult.current=null;setResult(null);setBusy(false);setError('');};
 const edit=(id,key,value)=>{invalidate();onCandidateChanged?.(id);setRows(r=>r.map(x=>x.id!==id?x:key==='source_status'&&value!==x.source_status?blank(id,value):{...x,[key]:value}));};
 const updateFilter=(key,value)=>{invalidate();setCriteria(c=>({...c,[key]:value}));};
 const discardImport=()=>{const old=importedRef.current;if(!old)return;importedRef.current=null;setImportScope(null);if(typeof onWithdrawImported==='function')onWithdrawImported(old.id);};
 const sample=()=>{invalidate();onCandidateChanged?.(null);discardImport();setRows(seed());setCriteria({commune:'Comuna ficticia',max_land_price_clp:'160000000',min_area_m2:'900',require_declared_available:true,require_declared_zoning_reviewed:true});};
 async function compare(){
  invalidate();const v=epoch.current,c=new AbortController();abort.current=c;setBusy(true);const current=()=>epoch.current===v&&!c.signal.aborted;
  try{const request=declaredScreenRequest(rows,criteria),raw=enc(JSON.stringify(request));
   const response=await fetch('/api/v1/plus-feasibility/screen',{...options,method:'POST',headers:{'Content-Type':'application/json'},body:raw,signal:c.signal});
   if(!current()){try{await response.body?.cancel();}catch{}return;}
   const verified=await verifyScreen(response,request,raw,current);
   if(current()){currentResult.current=verified;setResult(verified);}
  }catch(e){if(current())setError(e.message);}finally{if(current()){setBusy(false);abort.current=null;}}
 }
 async function loadContext(){
  const v=++contextEpoch.current,c=new AbortController();contextAbort.current?.abort();contextAbort.current=c;setContext(null);setContextError('');setContextBusy(true);const current=()=>contextEpoch.current===v&&!c.signal.aborted;
  try{const res=await fetch('/api/v1/plus-feasibility/context',{...options,method:'GET',signal:c.signal});
   if(!current()){try{await res.body?.cancel();}catch{}return;}const verified=await verifyContext(res,current);if(current())setContext(verified);
  }catch(e){if(current())setContextError(e.message);}finally{if(current()){setContextBusy(false);contextAbort.current=null;}}
 }
 const replaceImported=(imported,id)=>{invalidate();onCandidateChanged?.(null);discardImport();const scope={id,ids:new Set(imported.map(r=>r.id))};importedRef.current=scope;setImportScope(scope);setRows(imported);};
 const withdrawImported=()=>{const scope=importedRef.current;if(!scope)return;invalidate();discardImport();setRows(r=>{const retained=r.filter(x=>!scope.ids.has(x.id));return retained.length?retained:[blank('C-'+(++serial.current))];});};
 const choose=(row)=>{if(result&&currentResult.current===result&&row.status!==STATUSES[1]&&typeof onChoose==='function'){const scope=importedRef.current;if(scope?.ids.has(row.candidate.id))onChoose({...row.candidate},{csvImportId:scope.id});else onChoose({...row.candidate});}};
 return <Stack spacing={2} aria-label="Comparación experimental de candidatos">
  <Typography variant="h6">Explorar sitios declarados · experimental</Typography>
  <Alert severity="warning">No es una búsqueda de terrenos reales. Compara únicamente datos que declaras; no verifica titularidad, disponibilidad, zonificación, demanda, tráfico ni ventas. No hay ranking, recomendación de compra, aprobación ni predicción. Los ejemplos sintéticos son ficticios.</Alert>
  <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
   <Button variant="outlined" onClick={sample}>Cargar 3 ejemplos sintéticos (reemplaza la selección)</Button>
   <Button variant="outlined" disabled={rows.length>=MAX} onClick={()=>{invalidate();setRows(r=>{let id;do{id='C-'+(++serial.current);}while(r.some(x=>x.id.toLowerCase()===id.toLowerCase())||[...(importedRef.current?.ids||[])].some(x=>x.toLowerCase()===id.toLowerCase()));return [...r,blank(id)];});}}>Añadir candidato</Button>
  </Stack>
  <PlusCandidateCsvImport rows={rows} criteria={criteria} validate={declaredScreenRequest} onReplace={replaceImported}/>
  {importScope&&<Alert severity="info">Lista aplicada mediante confirmación explícita, sólo en memoria y sin verificar. El permiso de lectura del archivo se cerró. Puedes retirar las filas importadas (incluidas sus ediciones); se conservan los candidatos añadidos por separado.<Box sx={{mt:1}}><Button variant="outlined" onClick={withdrawImported}>Retirar filas importadas y sus resultados</Button></Box></Alert>}
  {rows.map((r,i)=><Card key={r.id} variant="outlined"><CardContent><Stack spacing={1.5}>
   <Stack direction="row" justifyContent="space-between" alignItems="center"><Typography fontWeight={700}>Candidato {i+1} · {SOURCE[r.source_status]}</Typography><Button size="small" disabled={rows.length===1} onClick={()=>{invalidate();onCandidateChanged?.(r.id);setRows(xs=>xs.filter(x=>x.id!==r.id));}}>Quitar</Button></Stack>
   {r.source_status==='synthetic'&&<Alert severity="info">Ficticio: no corresponde a un terreno real.</Alert>}
   {select('Origen del candidato '+(i+1),r.source_status,v=>edit(r.id,'source_status',v),SOURCE)}
   <Typography variant="caption">Cambiar origen borra los datos anteriores de este candidato.</Typography>
   <Box sx={grid}>
    {field('Nombre sitio '+(i+1),r.label,v=>edit(r.id,'label',v),{inputProps:{maxLength:160}})}
    {field('Comuna '+(i+1),r.commune,v=>edit(r.id,'commune',v),{inputProps:{maxLength:100}})}
    {field('Latitud '+(i+1),r.latitude,v=>edit(r.id,'latitude',v),decimal)}
    {field('Longitud '+(i+1),r.longitude,v=>edit(r.id,'longitude',v),decimal)}
    {field('Superficie m² '+(i+1),r.area_m2,v=>edit(r.id,'area_m2',v),decimal)}
    {field('Precio pedido CLP '+(i+1),r.asking_land_price_clp,v=>edit(r.id,'asking_land_price_clp',v),integer)}
    {select('Disponibilidad '+(i+1),r.availability,v=>edit(r.id,'availability',v),AVAIL)}
    {select('Zonificación '+(i+1),r.zoning_status,v=>edit(r.id,'zoning_status',v),ZONING)}
    {field('Fecha fuente '+(i+1),r.source_date,v=>edit(r.id,'source_date',v),{type:'date',InputLabelProps:{shrink:true}})}
    {field('Fuente declarada '+(i+1),r.source_note,v=>edit(r.id,'source_note',v),{multiline:true,maxRows:3,inputProps:{maxLength:500}})}
   </Box>
  </Stack></CardContent></Card>)}
  <Typography fontWeight={700}>Filtros explícitos (vacío = no exigido)</Typography>
  <Box sx={grid}>{field('Comuna requerida',criteria.commune,v=>updateFilter('commune',v),{inputProps:{maxLength:100}})}
   {field('Máximo precio CLP',criteria.max_land_price_clp,v=>updateFilter('max_land_price_clp',v),integer)}
   {field('Mínima superficie m²',criteria.min_area_m2,v=>updateFilter('min_area_m2',v),decimal)}</Box>
  <FormControlLabel label="Exigir disponibilidad declarada" control={<Checkbox checked={criteria.require_declared_available} onChange={e=>updateFilter('require_declared_available',e.target.checked)}/>}/>
  <FormControlLabel label="Exigir revisión declarada de zonificación compatible" control={<Checkbox checked={criteria.require_declared_zoning_reviewed} onChange={e=>updateFilter('require_declared_zoning_reviewed',e.target.checked)}/>}/>
  <Button variant="contained" disabled={busy} onClick={compare}>{busy?'Comparando declaraciones…':'Comparar candidatos declarados'}</Button>
  {error&&<Alert severity="error">{error}</Alert>}
  {result&&<Stack spacing={1} aria-label="Resultado de comparación declarado">
   <Typography fontWeight={700}>Resultado en el orden original (sin ranking)</Typography>
   <Typography variant="body2">{STATUSES.map(k=>STATUS[k]+': '+result.report.status_counts[k]).join(' · ')}. {result.report.synthetic_candidate_count} ficticios, {result.report.operator_declared_candidate_count} declarados.</Typography>
   {result.report.candidates.map(row=><Card key={row.candidate.id} variant="outlined"><CardContent><Stack spacing={0.75}>
    <Typography fontWeight={700}>{row.candidate.label} · {SOURCE[row.candidate.source_status]}</Typography>
    <Alert severity={row.status===STATUSES[1]?'error':row.status===STATUSES[2]?'warning':'info'}>{STATUS[row.status]}</Alert>
    <Typography variant="body2">Comuna: {row.candidate.commune??'desconocida'} · Superficie: {row.candidate.area_m2??'desconocida'} · Precio pedido CLP: {row.candidate.asking_land_price_clp??'desconocido'}</Typography>
    <Typography variant="body2">Fuente: {row.candidate.source_note} · {row.candidate.source_date??'sin fecha declarada'}</Typography>
    {[['Restricciones',row.blocking_reasons],['Información requerida',row.missing_required_information],['Advertencias',row.warnings]].map(([label,values])=>values.length>0&&<Typography key={label} variant="body2"><strong>{label}:</strong> {values.map(k=>REASONS[k]).join(' · ')}</Typography>)}
    {row.status!==STATUSES[1]&&typeof onChoose==='function'&&<Button onClick={()=>choose(row)} variant="outlined">Evaluar escenario de este sitio</Button>}
   </Stack></CardContent></Card>)}
   <Typography variant="caption">Evaluar un escenario sólo copia la referencia declarada; no define cabida, diseño, arriendo, costos ni rentabilidad. El informe no es una recomendación.</Typography>
   <Button onClick={()=>{if(currentResult.current===result)download(result.raw,'plus-comparacion-declarada.json');}}>Descargar informe JSON exacto</Button>
  </Stack>}
  <Card variant="outlined"><CardContent><Stack spacing={1}><Typography fontWeight={700}>Contexto público independiente</Typography>
   <Typography variant="body2">Muestra fija del Censo 2024 por comuna: contexto de residentes, no una lista de sitios ni una medida de ventas, demanda o flujo peatonal. No cambia ningún candidato ni filtro.</Typography>
   <Button variant="outlined" disabled={contextBusy} onClick={loadContext}>{contextBusy?'Leyendo muestra pública…':'Ver contexto público INE'}</Button>
   {contextError&&<Alert severity="error">{contextError}</Alert>}
   {context&&<Stack spacing={1}><Typography variant="body2">Instituto Nacional de Estadísticas (INE), Chile · Censo 2024, Región Metropolitana, lámina 6. Transcripción de seis filas; no datos en tiempo real.</Typography>
    {context.report.communes.map(r=><Typography key={r.commune} variant="body2">{r.commune}: {r.resident_population_count.toLocaleString('es-CL')} residentes censados (2024)</Typography>)}
    <Typography variant="caption">No equivale a población de área de influencia, ventas, afluencia ni disponibilidad; no incluye parcelas ni imágenes.</Typography>
    <Box><a href={SOURCE_URL} target="_blank" rel="noreferrer noopener">Fuente oficial INE</a> · <a href={LICENSE_URL} target="_blank" rel="noreferrer noopener">Licencia CC BY-SA 4.0</a></Box>
    <Button onClick={()=>download(context.raw,'plus-contexto-ine.json')}>Descargar muestra JSON exacta</Button>
   </Stack>}
  </Stack></CardContent></Card>
 </Stack>;
}
