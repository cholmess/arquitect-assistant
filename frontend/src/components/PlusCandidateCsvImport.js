import React,{useCallback,useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Card,CardContent,Checkbox,FormControlLabel,Stack,Typography} from '@mui/material';
import {sha256Bytes} from './dossierModel';
import {CANDIDATE_CSV_CAP,CANDIDATE_CSV_COLUMNS,CANDIDATE_CSV_TEMPLATE,parseCandidateCsv} from './plusCandidateCsv';

export default function PlusCandidateCsvImport({rows,criteria,validate,onReplace}){
 const [permission,setPermission]=useState(false),[file,setFile]=useState(null),[preview,setPreview]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const access=useRef(false),selected=useRef(null),epoch=useRef(0),input=useRef(null),currentPreview=useRef(null),latest=useRef({rows,criteria});
 latest.current={rows,criteria};
 const invalidate=useCallback(()=>{epoch.current++;currentPreview.current=null;setPreview(null);setBusy(false);setError('');},[]);
 const clear=useCallback(()=>{invalidate();selected.current=null;setFile(null);if(input.current)input.current.value='';},[invalidate]);
 useEffect(()=>{clear();},[rows,criteria,clear]); // Existing edits invalidate replacement confirmation.
 useEffect(()=>()=>{access.current=false;selected.current=null;currentPreview.current=null;epoch.current++;},[]);
 const changePermission=checked=>{access.current=checked;setPermission(checked);clear();};
 const choose=e=>{
  invalidate();selected.current=null;setFile(null);
  if(!access.current){e.target.value='';return;}
  const files=e.target.files;
  if(!files?.length)return;
  const f=files[0];
  if(files.length!==1||!(/\.csv$/i.test(f.name))||f.size<1||f.size>CANDIDATE_CSV_CAP){setError('Selecciona exactamente un archivo CSV de 1 a 64 KiB.');e.target.value='';return;}
  selected.current=f;setFile(f);
 };
 async function read(){
  const f=selected.current;if(!access.current||!f||f!==file)return;
  invalidate();const run=epoch.current,basis=latest.current;setBusy(true);
  const current=()=>access.current&&epoch.current===run&&selected.current===f&&latest.current.rows===basis.rows&&latest.current.criteria===basis.criteria;
  try{
   const bytes=new Uint8Array(await f.arrayBuffer());
   if(!current())return;
   if(bytes.length!==f.size)throw new Error('El tamaño de los bytes no coincide con el archivo seleccionado.');
   const imported=parseCandidateCsv(bytes);
   validate(imported,basis.criteria); // Existing exact request shape and 32KiB aggregate bound.
   const sha=await sha256Bytes(bytes);if(!current())return;
   const result={rows:imported,sha,file:f,basis,run};currentPreview.current=result;setPreview(result);
  }catch(e){if(current())setError(e.message);}finally{if(current())setBusy(false);}
 }
 const replace=()=>{
  const p=currentPreview.current;
  if(!access.current||!p||p!==preview||p.file!==selected.current||p.run!==epoch.current||p.basis.rows!==latest.current.rows||p.basis.criteria!==latest.current.criteria)return;
  try{validate(p.rows,latest.current.criteria);const imported=p.rows.map(r=>({...r}));access.current=false;setPermission(false);clear();onReplace(imported,p.sha);}catch(e){setError(e.message);}
 };
 return <Card variant="outlined"><CardContent><Stack spacing={1.25}>
  <Typography fontWeight={700}>Importar lista propia (CSV)</Typography>
  <Typography variant="body2">Autoriza sólo la lectura del CSV seleccionado. Previsualizar lee localmente, sin transmitir el archivo. Aplicar las filas es una decisión adicional de uso: reemplaza las declaraciones actuales y cierra el permiso de lectura. Comparar después envía únicamente las filas declaradas al servicio de comparación. Puedes retirar la lista aplicada por separado.</Typography>
  <Button component="a" href={'data:text/csv;charset=utf-8,'+encodeURIComponent(CANDIDATE_CSV_TEMPLATE)} download="plus-candidatos-plantilla.csv" variant="outlined">Descargar plantilla CSV vacía</Button>
  <Typography variant="caption">Encabezados exactos, UTF-8 sin BOM, comas y decimales con punto. Máximo 30 filas y 64 KiB; fecha AAAA-MM-DD opcional, fuente declarada y nombre obligatorios. En source_status escribe operator_declared; no se aceptan ejemplos sintéticos. Estados de disponibilidad: unknown, operator_declared_available, operator_declared_unavailable. Zonificación: unknown, operator_declared_reviewed_compatible, operator_declared_reviewed_incompatible.</Typography>
  <FormControlLabel label="Tengo autorización para leer el CSV seleccionado" control={<Checkbox checked={permission} onChange={e=>changePermission(e.target.checked)}/>}/>
  <Box><input ref={input} type="file" accept=".csv,text/csv" aria-label="Seleccionar lista CSV propia" disabled={!permission} onChange={choose}/></Box>
  <Button variant="outlined" disabled={!permission||!file||busy} onClick={read}>{busy?'Leyendo CSV local…':'Previsualizar CSV local'}</Button>
  {error&&<Alert severity="error">{error}</Alert>}
  {preview&&<Stack spacing={1} aria-label="Vista previa de lista CSV propia">
   <Alert severity="warning">{preview.rows.length} filas declaradas sin verificar. Aplicarlas es la confirmación explícita de uso y reemplazo de los {rows.length} candidatos actuales; conserva los filtros y no inicia una comparación ni selecciona un terreno.</Alert>
   <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Archivo: {preview.file.name} · SHA-256: {preview.sha}</Typography>
   <Box sx={{overflowX:'auto'}}><table style={{borderCollapse:'collapse',fontSize:'0.8rem'}}><thead><tr>{CANDIDATE_CSV_COLUMNS.map(k=><th key={k} scope="col" style={{padding:6,textAlign:'left'}}>{k}</th>)}</tr></thead><tbody>{preview.rows.map(r=><tr key={r.id}>{CANDIDATE_CSV_COLUMNS.map(k=><td key={k} style={{padding:6,borderTop:'1px solid #ccc',maxWidth:260,overflowWrap:'anywhere'}}>{r[k]||'—'}</td>)}</tr>)}</tbody></table></Box>
   <Button variant="contained" onClick={replace}>Reemplazar candidatos con estas filas declaradas</Button>
   <Button onClick={clear}>Descartar vista previa CSV</Button>
  </Stack>}
 </Stack></CardContent></Card>;
}
