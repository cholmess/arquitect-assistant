import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';
import {readFile,sha256Bytes} from './dossierModel';
import {useReleaseSession} from './ReleaseSession';
import {TRIAGE_MAX_BYTES,parseTriageMapping,boundedTriageResponse,verifyTriage} from './officeTriageSource';
import OfficeLiteralRegisterExport from './OfficeLiteralRegisterExport';
import OfficeLiteralRegisterReverify from './OfficeLiteralRegisterReverify';
import ManualLiteralOperator from './ManualLiteralOperator';
import {Alert,Box,Button,Chip,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

const format=f=>f?.name.split('.').pop().toLowerCase();
const API='/api/v1/office-format-triage/inspect';
function download(raw){
 const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');
 a.href=url;a.download='triage-formato-oficina.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function Evidence({value}){return <Typography component="pre" variant="caption" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:250,overflow:'auto',m:0}}>{JSON.stringify(value,null,2)}</Typography>;}
export default function OfficeFormatTriage({disabled=false}){
 const [sourceKey,setSourceKey]=useState(0),[scopeKey,setScopeKey]=useState(0);
 const release=useReleaseSession(),releaseRef=useRef(release);releaseRef.current=release;
 const scope=release?.capture()??null;
 const seenScope=useRef(scope),epoch=useRef(0),controller=useRef(null),fileRef=useRef(null),disabledRef=useRef(disabled);disabledRef.current=disabled;
 const sameScope=(a,b)=>a===null?b===null:!!b&&a.id===b.id&&a.version===b.version;
 const [file,setFile]=useState(null),[shape,setShape]=useState(null),[report,setReport]=useState(null),[raw,setRaw]=useState('');
 const [locator,setLocator]=useState({}),[mapping,setMapping]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const fmt=format(file),locked=disabled||busy;
 function cancel(){epoch.current++;controller.current?.abort();controller.current=null;}
 function clearResult(){cancel();setBusy(false);setReport(null);setRaw('');setError('');}
 function choose(f){fileRef.current=f;setSourceKey(k=>k+1);setFile(f);setShape(null);setLocator({});setMapping('');clearResult();}
 function change(patch){setLocator(old=>({...old,...patch}));clearResult();}
 useEffect(()=>()=>{epoch.current++;controller.current?.abort();},[]);
 useLayoutEffect(()=>{
  if(!sameScope(seenScope.current,scope)){
   seenScope.current=scope;choose(null);setScopeKey(k=>k+1);setError('La sesión o sus fuentes cambiaron. Selecciona de nuevo la fuente de triage.');
  }
 },[scope?.id,scope?.version]);
 useLayoutEffect(()=>{if(disabled&&controller.current)clearResult();},[disabled]);
 async function inspect(selection){
  if(!available||locked||fileRef.current!==file)return;
  clearResult();
  const version=epoch.current,selectedFile=file,selectedScope=releaseRef.current?.capture()??null,abort=new AbortController();controller.current=abort;
  const current=()=>version===epoch.current&&fileRef.current===selectedFile&&!disabledRef.current&&!abort.signal.aborted&&
    sameScope(selectedScope,releaseRef.current?.capture()??null);
  setBusy(true);
  try{
   const bytes=await readFile(selectedFile);
   if(bytes.byteLength!==selectedFile.size)throw new Error('El tamaño de la fuente no coincide.');
   const sha=await sha256Bytes(bytes);if(!current())return;
   const form=new FormData();form.append('source',selectedFile);form.append('selection',JSON.stringify(selection));
   const response=await fetch(API,{method:'POST',body:form,signal:abort.signal,cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
   const {raw:text,data}=await boundedTriageResponse(response,current);
   if(!current())return;
   if(!response.ok)throw new Error(typeof data?.detail==='string'?data.detail:'No se pudo inventariar la fuente.');
   await verifyTriage(data,{file:selectedFile,fmt,sha,selection});
   if(!current())return;
   setReport(data);setRaw(text);setShape(data.inventory);
  }catch(e){if(current())setError(e.message);}finally{if(version===epoch.current){controller.current=null;setBusy(false);}}
 }
 const row=Number(locator.header_row);
 const validRow=Number.isInteger(row)&&row>=1&&row<=5000;
 const validLoc=fmt==='csv'?[',',';'].includes(locator.delimiter):fmt==='xlsx'?Boolean(locator.worksheet&&validRow):fmt==='docx'?Boolean(locator.table_index&&validRow):fmt==='dxf'?Boolean(locator.layout&&locator.block):false;
 const selectedLocator=fmt==='csv'?{delimiter:locator.delimiter}:fmt==='xlsx'?{worksheet:locator.worksheet,header_row:row}:fmt==='docx'?{table_index:Number(locator.table_index),header_row:row}:{layout:locator.layout,block:locator.block};
 const available=Boolean(file&&file.size>0&&file.size<=TRIAGE_MAX_BYTES&&['csv','xlsx','docx','dxf'].includes(fmt));
 const chosenLayout=shape?.layouts?.find(l=>l.layout===locator.layout);
 function checkMapping(){
  let parsed;try{parsed=parseTriageMapping(mapping);}
  catch(e){setError(e.message);return;}
  inspect({mapping:parsed});
 }
 return <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
  <Typography variant="h6">Inspección de formato (triage) · sólo lectura</Typography>
  <Alert severity="info">¿No sabes qué hoja, tabla o bloque usar? Carga una fuente de hasta 1 MiB y haz un inventario de su estructura antes de mapear. No modifica el archivo ni ejecuta relaciones externas. Tú eliges los campos e IDs exactos.</Alert>
  <input type="file" aria-label="Fuente para triage de formato" accept=".csv,.xlsx,.docx,.dxf" disabled={disabled} onChange={e=>{choose(e.target.files?.[0]||null);e.target.value="";}}/>
  {file&&<Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Fuente seleccionada: {file.name} · {file.size} B</Typography>}
  {file&&!available&&<Alert severity="error">{!file.size?'La fuente está vacía.':file.size>TRIAGE_MAX_BYTES?'La fuente supera 1 MiB; no se leyó ni envió al servidor.':'Formato no admitido; no se leyó ni envió al servidor.'} No reduzcas ni alteres el original para forzar el control. Solicita al autor o responsable autorizado un CSV/exportación independiente de alcance acotado, con ID estable, valores y unidades literales explícitos. Confirma su alcance y relación con el original antes de mapear; no es aprobación ni garantía de fidelidad visual o seguridad del nativo.</Alert>}
  <Button variant="outlined" disabled={locked||!available} onClick={()=>inspect({})}>Inventariar fuente sin modificarla</Button>
  {shape&&<Stack spacing={1}>
    <Typography fontWeight={600}>Estructura observada</Typography>
    {shape.worksheets?.map((s,i)=><Paper variant="outlined" key={i} sx={{p:1}}>
      <Typography fontWeight={600}>{s.worksheet||'Nombre no admitido'} · {s.state}</Typography><Typography variant="body2">{s.row_records} filas registradas · última columna {s.last_column} · {s.formula_cells} fórmulas · {s.merged_ranges} rangos combinados · {s.hidden_rows} filas ocultas</Typography>
    </Paper>)}
    {shape.direct_tables?.map(t=><Paper key={t.table_index} variant="outlined" sx={{p:1}}>
      <Typography fontWeight={600}>Tabla directa {t.table_index}</Typography><Typography variant="body2">{t.row_records} filas · {t.grid_columns} columnas declaradas · {t.merged_cells} celdas combinadas · {t.rows_with_omitted_columns} filas con columnas omitidas</Typography>
    </Paper>)}
    {shape.direct_paragraphs!==undefined&&<Typography variant="body2">{shape.direct_paragraphs} párrafos directos; no se interpreta el texto narrativo.</Typography>}
    {shape.layouts?.map((l,i)=><Box key={i}><Typography fontWeight={600}>Layout {l.layout||'No admitido'}</Typography>{l.insert_groups.map((b,j)=><Typography key={j} variant="body2">{b.block||'No admitido'} · {b.instances} INSERT · {b.attributed_instances} con ATTRIB</Typography>)}</Box>)}
    {shape.dxf_version&&<Typography variant="body2">DXF {shape.dxf_version}{shape.binary_header_observed?' · encabezado binario observado':''}{!shape.native_layout_inventory?' · sin inventario nativo de layouts':''}</Typography>}
    {shape.raw_entities_records&&<Evidence value={shape.raw_entities_records}/>}
    {shape.row_records!==undefined&&fmt==='csv'&&<Typography variant="body2">{shape.row_records} filas · {shape.header_width} columnas · {shape.ragged_rows} filas de ancho distinto</Typography>}
    <Typography variant="subtitle2">Selecciona localizador literal (opcional)</Typography>
    {fmt==='csv'&&<TextField select label="Separador CSV de triage" value={locator.delimiter||''} disabled={locked} onChange={e=>change({delimiter:e.target.value})}><MenuItem value=",">Coma</MenuItem><MenuItem value=";">Punto y coma</MenuItem></TextField>}
    {fmt==='xlsx'&&<TextField select label="Hoja de triage" value={locator.worksheet||''} disabled={locked} onChange={e=>change({worksheet:e.target.value})}>{(shape.worksheets||[]).filter(s=>s.worksheet).map(s=><MenuItem key={s.worksheet} value={s.worksheet}>{s.worksheet} · {s.state}</MenuItem>)}</TextField>}
    {fmt==='docx'&&<TextField select label="Tabla directa de triage" value={locator.table_index||''} disabled={locked} onChange={e=>change({table_index:e.target.value})}>{(shape.direct_tables||[]).map(t=><MenuItem key={t.table_index} value={t.table_index}>Tabla {t.table_index}</MenuItem>)}</TextField>}
    {['xlsx','docx'].includes(fmt)&&<TextField label="Fila literal de encabezados de triage" type="number" value={locator.header_row||''} disabled={locked} inputProps={{min:1,max:5000}} onChange={e=>change({header_row:e.target.value})}/>}
    {fmt==='dxf'&&shape.native_layout_inventory&&<>
      <TextField select label="Layout de triage" value={locator.layout||''} disabled={locked} onChange={e=>change({layout:e.target.value,block:''})}>{shape.layouts.filter(l=>l.layout).map(l=><MenuItem key={l.layout} value={l.layout}>{l.layout}</MenuItem>)}</TextField>
      <TextField select label="Bloque de triage" value={locator.block||''} disabled={locked||!chosenLayout} onChange={e=>change({block:e.target.value})}>{(chosenLayout?.insert_groups||[]).filter(x=>x.block).map(x=><MenuItem value={x.block} key={x.block}>{x.block}</MenuItem>)}</TextField>
    </>}
    <Button disabled={locked||!available||!validLoc} onClick={()=>inspect({locator:selectedLocator})}>Leer encabezados o tags declarados</Button>
    <Typography variant="subtitle2">Comprobar un mapeo explícito existente (opcional)</Typography>
    <Typography variant="caption">Pega un único mapeo de rol de Cierre (incluye localizador, ID, fields y aliases, incluso vacío). No es un contrato ni se aplicará automáticamente.</Typography>
    <TextField label="Mapeo explícito de triage JSON" multiline minRows={3} maxRows={8} value={mapping} inputProps={{maxLength:32768}} disabled={locked} onChange={e=>{setMapping(e.target.value);clearResult();}}/>
    <Button variant="outlined" disabled={locked||!available||!mapping.trim()} onClick={checkMapping}>Comprobar únicamente este mapeo</Button>
  </Stack>}
  <OfficeLiteralRegisterExport key={sourceKey} file={file} shape={shape} disabled={locked}/>
  <OfficeLiteralRegisterReverify key={scopeKey} disabled={locked}/>
  <ManualLiteralOperator key={'manual-'+scopeKey} disabled={locked}/>
  {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
  {report&&<Stack spacing={1}>
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA fuente: {report.source_sha256} · {report.source_bytes} B</Typography>
    {report.package&&<Stack direction="row" gap={1} flexWrap="wrap"><Chip label={report.package.members+' miembros OOXML'}/><Chip label={report.package.external_relationships+' relaciones externas'}/><Chip label={report.package.binary_or_active_parts+' partes binarias/activas'}/></Stack>}
    {report.issues.map(i=><Alert severity="warning" key={i.code}>{i.next_action}</Alert>)}
    {report.selected_header_or_tags&&<>
      <Typography variant="subtitle2">Encabezados/tags del localizador elegido</Typography>
      {report.selected_header_or_tags.cells?.map(c=><Typography key={c.coordinate} variant="body2">{c.coordinate} · {c.label??'No literal, vacío o inseguro'} ({c.kind})</Typography>)}
      {report.selected_header_or_tags.observed_tags&&<Typography variant="body2">{report.selected_header_or_tags.observed_tags.join(' · ')||'Sin tags observados'}</Typography>}
      {report.selected_header_or_tags.declared_id_counts&&<Evidence value={report.selected_header_or_tags.declared_id_counts}/>}
    </>}
    <Alert severity={report.selected_mapping_check.status==='mapped_structure_verified'?'success':report.selected_mapping_check.status==='mapped_structure_blocked'?'warning':'info'}>{report.selected_mapping_check.status==='mapped_structure_verified'?'Estructura del mapeo declarado verificada. ':report.selected_mapping_check.status==='mapped_structure_blocked'?'Mapeo declarado bloqueado. ':''}{report.selected_mapping_check.reason}</Alert>
    {(report.selected_mapping_check.status==='mapped_structure_blocked'||report.issues.some(i=>['binary_or_active_part','external_relationship','defined_names','unsupported_relationship','non_scalar_dependencies','no_direct_tables','merged_or_omitted_table','unsupported_dxf_native','scope_not_verified','row_identity_not_token'].includes(i.code)))&&<Alert severity="info">Si el alcance no es verificable, conserva el original intacto. Pide al responsable una exportación independiente (por ejemplo CSV) de los registros pertinentes con IDs y unidades explícitos, y declara su alcance antes del cierre. No se infiere autorización, identidad ni equivalencia nativa/visual del derivado.</Alert>}
    <Typography variant="caption">La respuesta se vinculó a los bytes y alcance seleccionados; no autentica su autoría. No hay comprobación de valores futuros, aprobación, diseño, geometría ni fidelidad visual. Ningún documento fue reemitido.</Typography>
    <Button disabled={locked} onClick={()=>download(raw)}>Descargar inventario de sólo lectura</Button>
  </Stack>}
 </Stack></Paper>;
}
