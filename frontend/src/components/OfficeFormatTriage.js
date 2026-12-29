import React,{useState} from 'react';
import OfficeLiteralRegisterExport from './OfficeLiteralRegisterExport';
import OfficeLiteralRegisterReverify from './OfficeLiteralRegisterReverify';
import {Alert,Box,Button,Chip,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

const format=f=>f?.name.split('.').pop().toLowerCase();
const API='/api/v1/office-format-triage/inspect';
function download(raw){
 const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');
 a.href=url;a.download='triage-formato-oficina.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function Evidence({value}){return <Typography component="pre" variant="caption" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:250,overflow:'auto',m:0}}>{JSON.stringify(value,null,2)}</Typography>;}
export default function OfficeFormatTriage({disabled=false}){
 const [sourceKey,setSourceKey]=useState(0);
 const [file,setFile]=useState(null),[shape,setShape]=useState(null),[report,setReport]=useState(null),[raw,setRaw]=useState('');
 const [locator,setLocator]=useState({}),[mapping,setMapping]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const fmt=format(file),locked=disabled||busy;
 function clearResult(){setReport(null);setRaw('');setError('');}
 function choose(f){setSourceKey(k=>k+1);setFile(f);setShape(null);setLocator({});setMapping('');clearResult();}
 function change(patch){setLocator(old=>({...old,...patch}));clearResult();}
 async function inspect(selection){
  clearResult();setBusy(true);
  try{
   const form=new FormData();form.append('source',file);form.append('selection',JSON.stringify(selection));
   const response=await fetch(API,{method:'POST',body:form}),text=await response.text(),data=JSON.parse(text);
   if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'No se pudo inventariar la fuente.');
   setReport(data);setRaw(text);setShape(data.inventory);
  }catch(e){setError(e.message);}finally{setBusy(false);}
 }
 const row=Number(locator.header_row);
 const validRow=Number.isInteger(row)&&row>=1&&row<=5000;
 const validLoc=fmt==='csv'?[',',';'].includes(locator.delimiter):fmt==='xlsx'?Boolean(locator.worksheet&&validRow):fmt==='docx'?Boolean(locator.table_index&&validRow):fmt==='dxf'?Boolean(locator.layout&&locator.block):false;
 const selectedLocator=fmt==='csv'?{delimiter:locator.delimiter}:fmt==='xlsx'?{worksheet:locator.worksheet,header_row:row}:fmt==='docx'?{table_index:Number(locator.table_index),header_row:row}:{layout:locator.layout,block:locator.block};
 const available=Boolean(file&&file.size>0&&file.size<=1048576&&['csv','xlsx','docx','dxf'].includes(fmt));
 const chosenLayout=shape?.layouts?.find(l=>l.layout===locator.layout);
 function checkMapping(){
  let parsed;try{parsed=JSON.parse(mapping);if(!parsed||Array.isArray(parsed)||typeof parsed!=='object')throw new Error('El mapeo debe ser un objeto JSON de un rol.');}
  catch(e){setError(e.message);return;}
  inspect({mapping:parsed});
 }
 return <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
  <Typography variant="h6">Inspección de formato (triage) · sólo lectura</Typography>
  <Alert severity="info">¿No sabes qué hoja, tabla o bloque usar? Carga una fuente de hasta 1 MB y haz un inventario de su estructura antes de mapear. No modifica el archivo ni ejecuta relaciones externas. Tú eliges los campos e IDs exactos.</Alert>
  <input type="file" aria-label="Fuente para triage de formato" accept=".csv,.xlsx,.docx,.dxf" disabled={locked} onChange={e=>choose(e.target.files?.[0]||null)}/>
  {file&&!available&&<Alert severity="error">Formato no admitido o supera 1 MB. Solicita al autor un registro independiente de alcance acotado.</Alert>}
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
  <OfficeLiteralRegisterReverify disabled={locked}/>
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
    <Typography variant="caption">No hay comprobación de valores futuros, aprobación, diseño, geometría ni fidelidad visual. Ningún documento fue reemitido.</Typography>
    <Button disabled={locked} onClick={()=>download(raw)}>Descargar inventario de sólo lectura</Button>
  </Stack>}
 </Stack></Paper>;
}
