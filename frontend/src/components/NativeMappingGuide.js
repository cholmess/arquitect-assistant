import React,{useEffect,useRef,useState} from 'react';
import {Alert,Button,Dialog,DialogActions,DialogContent,DialogTitle,FormControl,FormControlLabel,FormLabel,LinearProgress,MenuItem,Radio,RadioGroup,Stack,TextField,Typography} from '@mui/material';
import {readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {useReleaseSession} from './ReleaseSession';

const API='/api/v1/office-format-triage/inspect',HASH=/^[a-f0-9]{64}$/;
const fmt=file=>file?.name?.split('.').pop().toLowerCase();
export const guideAvailable=file=>!!(file&&file.size>0&&file.size<=1048576&&['csv','xlsx','docx','dxf'].includes(fmt(file)));
function sameLocator(actual,expected){
 if(expected===null)return actual===null;
 return !!actual&&typeof actual==='object'&&!Array.isArray(actual)&&Object.keys(actual).length===Object.keys(expected).length&&
    Object.keys(expected).every(k=>Object.hasOwn(actual,k)&&actual[k]===expected[k]);
}
function safeOptions(report,format,scope){
 const h=report.selected_header_or_tags;
 if(!h||report.issues.some(i=>['scope_not_verified','header_ambiguous','unsupported_dxf_native'].includes(i.code)))return null;
 if(format==='dxf'){
  const block=report.inventory?.layouts?.find(l=>l.layout===scope.layout)?.insert_groups?.find(b=>b.block===scope.block);
  if(!block||!Array.isArray(block.observed_tags)||!Array.isArray(h.observed_tags)||
     block.observed_tags.length!==h.observed_tags.length||!block.observed_tags.every((t,i)=>t===h.observed_tags[i]))return null;
 }else if(Array.isArray(h.cells)){
  const coords=h.cells.map(c=>c.coordinate);
  const expectedRow=format==='csv'?1:scope.header_row;
  const validCoord=c=>typeof c==='string'&&(format==='docx'?new RegExp('^T'+scope.table_index+':R'+expectedRow+'C[1-9][0-9]*$').test(c):
    new RegExp('^[A-Z]{1,3}'+expectedRow+'$').test(c));
  if(coords.some(c=>!validCoord(c))||new Set(coords).size!==coords.length)return null;
 }
 const labels=format==='dxf'?h.observed_tags:
  h.omitted_cells===0&&h.non_literal_or_empty===0&&h.duplicate_labels===0&&Array.isArray(h.cells)?h.cells.map(c=>c.label):null;
 if(!Array.isArray(labels)||labels.length<2||labels.length>200||labels.some(s=>typeof s!=='string'||!s||s.length>512)||
    new Set(labels.map(s=>s.toLowerCase())).size!==labels.length)return null;
 return labels;
}
export default function NativeMappingGuide({file,roleLabel,disabled,onUse}){
 const release=useReleaseSession(),guideTicket=useRef(null);
 const currentTicket=()=>!release?true:guideTicket.current?.id===null?release.capture()?.id===null:release.matches(guideTicket.current);
 const [open,setOpen]=useState(false),[shape,setShape]=useState(null),[locator,setLocator]=useState({});
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const version=useRef(0),controller=useRef(null),current=useRef(file);current.current=file;
 const format=fmt(file);
 useEffect(()=>{version.current++;controller.current?.abort();setOpen(false);setShape(null);setLocator({});setBusy(false);setError('');},[file]);
 useEffect(()=>()=>{version.current++;controller.current?.abort();},[]);
 function close(){version.current++;controller.current?.abort();setOpen(false);setBusy(false);}
 function change(patch){version.current++;controller.current?.abort();setLocator(old=>({...old,...patch}));setError('');setBusy(false);}
 const row=Number(locator.header_row);
 const validRow=Number.isInteger(row)&&row>=1&&row<=5000;
 const valid=format==='csv'?[',',';'].includes(locator.delimiter):format==='xlsx'?Boolean(locator.worksheet&&validRow):
  format==='docx'?Boolean(locator.table_index&&validRow):format==='dxf'?Boolean(locator.layout&&locator.block):false;
 const selected=format==='csv'?{delimiter:locator.delimiter}:format==='xlsx'?{worksheet:locator.worksheet,header_row:row}:
  format==='docx'?{table_index:Number(locator.table_index),header_row:row}:{layout:locator.layout,block:locator.block};
 async function inspect(scope){
  const selectedFile=file,v=++version.current,abort=new AbortController();controller.current?.abort();controller.current=abort;
  setBusy(true);setError('');
  try{
   const bytes=await readFile(selectedFile);
   if(bytes.byteLength!==selectedFile.size)throw new Error('El tamaño de la fuente no coincide.');
   const hash=await sha256Bytes(bytes),form=new FormData();
   form.append('source',selectedFile);form.append('selection',JSON.stringify(scope?{locator:scope}:{}));
   if(v!==version.current||current.current!==selectedFile)return;
   if(!currentTicket())throw new Error('La sesión o sus fuentes cambiaron. Abre de nuevo la guía.');
   const response=await fetch(API,{method:'POST',body:form,signal:abort.signal}),data=await response.json();
   if(v!==version.current||current.current!==selectedFile)return;
   if(!currentTicket())throw new Error('La sesión o sus fuentes cambiaron. Abre de nuevo la guía.');
   if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'No se pudo inventariar la fuente.');
   if(data.schema!=='office-format-triage/v1'||data.format!==format||data.source_sha256!==hash||!HASH.test(hash)||data.source_bytes!==selectedFile.size||
      data.read_only!==true||data.approval_inferred!==false||data.role_inferred!==false||data.source_modified!==false||
      !data.inventory||!Array.isArray(data.issues))throw new Error('La inspección no coincide con los bytes seleccionados.');
   if(!sameLocator(data.selected_locator,scope||null))throw new Error('La respuesta no coincide con el localizador solicitado.');
   setShape(data.inventory);
   if(scope){
    const options=safeOptions(data,format,scope);
    if(!options)throw new Error('No hay encabezados o tags literales completos, únicos y seguros para seleccionar. Usa mapeo manual o solicita un registro acotado.');
    // The explicit read action declares this locator, not any field
    // binding. Show verified choices directly in the role form; no
    // redundant generic confirmation, and no inferred field selection.
    onUse({file:selectedFile,sourceSha:hash,locator:scope,options,format,formulaCount:format==='xlsx'?(data.inventory.worksheets||[]).reduce((n,s)=>n+(Number.isSafeInteger(s.formula_cells)?s.formula_cells:0),0):0});
    close();
   }
  }catch(e){if(v===version.current&&current.current===selectedFile&&!abort.signal.aborted)setError(e.message);}
  finally{if(v===version.current&&current.current===selectedFile)setBusy(false);}
 }
 function start(){guideTicket.current=release?.capture()??{id:null};setOpen(true);setShape(null);setLocator({});setError('');if(format!=='csv')inspect(null);}
 const layouts=shape?.layouts||[],blocks=layouts.find(l=>l.layout===locator.layout)?.insert_groups||[];
 return <>
  <Button variant="outlined" onClick={start} disabled={disabled||!guideAvailable(file)}>Elegir encabezados o tags observados · {roleLabel}</Button>
  {file&&!guideAvailable(file)&&<Typography variant="caption" color="text.secondary">Guía de estructura no disponible (máx. 1 MiB). El mapeo manual sigue disponible.</Typography>}
  <Dialog open={open} onClose={close} fullWidth maxWidth="sm"><DialogTitle>Localizador literal · {roleLabel}</DialogTitle>
   <DialogContent><Stack spacing={1.5} sx={{pt:1}}>
    <Alert severity="info">Para consultar las etiquetas del archivo, elige el separador, hoja y fila, tabla o bloque exacto del archivo. Luego la guía muestra las etiquetas literales disponibles para elegir ID, valor y unidad. Cambiar el localizador reinicia sólo este mapeo. No se infieren campos, alias ni aprobación.</Alert>
    <Typography variant="body2">{file?.name}</Typography>
    {busy&&<LinearProgress/>}{error&&<Alert severity="warning">{error}</Alert>}
    {format==='csv'&&<LiteralChoice label="Separador de guía CSV" value={locator.delimiter||''} disabled={busy} onChange={e=>change({delimiter:e.target.value})}
      choices={[{value:',',label:'Coma (,)'},{value:';',label:'Punto y coma (;)'}]}/>}
    {format==='xlsx'&&shape?.worksheets?.some(s=>s.formula_cells>0)&&<Alert severity="warning">El libro contiene fórmulas. El escritor nativo actual no admite libros dependientes. Puedes elegir encabezados para inspección, pero no autoriza editar; comprueba el mapeo de objetivo antes de cerrar.</Alert>}
    {format==='xlsx'&&shape&&<LiteralChoice label="Hoja observada de guía" value={locator.worksheet||''} disabled={busy} onChange={e=>change({worksheet:e.target.value})}
      choices={(shape.worksheets||[]).filter(s=>typeof s.worksheet==='string'&&s.state==='visible').map(s=>({value:s.worksheet,label:s.worksheet+' · '+s.row_records+' filas'+(s.formula_cells?' · '+s.formula_cells+' fórmula(s)':'')}))}/>}
    {format==='docx'&&shape&&<LiteralChoice label="Tabla directa observada de guía" value={String(locator.table_index||'')} disabled={busy} onChange={e=>change({table_index:e.target.value})}
      choices={(shape.direct_tables||[]).map(t=>({value:String(t.table_index),label:'Tabla '+t.table_index+' · '+t.row_records+' filas'}))}/>}
    {['xlsx','docx'].includes(format)&&shape&&<TextField label="Fila literal de encabezados de guía" type="number" value={locator.header_row||''} inputProps={{min:1,max:5000}} disabled={busy} onChange={e=>change({header_row:e.target.value})}/>}
    {format==='dxf'&&shape?.native_layout_inventory===true&&<>
     <LiteralChoice label="Layout observado de guía" value={locator.layout||''} disabled={busy} onChange={e=>change({layout:e.target.value,block:''})} choices={layouts.filter(l=>l.layout).map(l=>({value:l.layout,label:l.layout}))}/>
     <LiteralChoice label="Bloque observado de guía" value={locator.block||''} disabled={busy||!locator.layout} onChange={e=>change({block:e.target.value})} choices={blocks.filter(b=>b.block).map(b=>({value:b.block,label:b.block}))}/></>}
    <Button variant="contained" disabled={!valid||busy||disabled} onClick={()=>inspect(selected)}>Leer etiquetas y elegir campos</Button>
   </Stack></DialogContent>
   <DialogActions><Button onClick={close}>Cancelar guía</Button></DialogActions>
  </Dialog>
 </>;
}

const TOKEN=/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/;
export function parseAliasesText(raw){
 const value=parseReleaseJSON(raw,256*1024);
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.values(value).some(v=>typeof v!=='string'))throw new Error('Alias: usa un objeto JSON de IDs literales.');
 return value;
}

export function RoleAliases({ids,roleLabel,value,onChange,disabled}){
 const [rawOpen,setRawOpen]=useState(false);
 let parsed=null;
 try{parsed=parseAliasesText(value);}catch{}
 const canonical=[...new Set(ids.filter(id=>TOKEN.test(id)))];
 const extras=parsed?Object.keys(parsed).filter(id=>!canonical.includes(id)):[];
 function edit(id,next){
  if(!parsed)return;
  const aliases={...parsed};
  if(next)Object.defineProperty(aliases,id,{value:next,enumerable:true,configurable:true,writable:true});else delete aliases[id];
  onChange(JSON.stringify(aliases,null,2));
 }
 const owners=new Map();
 for(const id of new Set([...canonical,...Object.keys(parsed||{})])){
  const local=parsed&&Object.hasOwn(parsed,id)?parsed[id]:id;
  owners.set(local,(owners.get(local)||0)+1);
 }
 const invalid=parsed&&(Object.entries(parsed).some(([k,v])=>!TOKEN.test(k)||!TOKEN.test(v))||[...owners.values()].some(n=>n>1));
 return <Stack spacing={1}>
  <Typography variant="subtitle2">Alias de IDs · {roleLabel}</Typography>
  <Typography variant="caption">Si el ID local del archivo es diferente, decláralo aquí. En blanco conserva el ID canónico. El motor verificará coincidencia y ambigüedad con los registros reales.</Typography>
  {parsed?canonical.map(id=><TextField key={id} label={'Alias local '+id+' · '+roleLabel} value={Object.hasOwn(parsed,id)?parsed[id]:''} disabled={disabled} inputProps={{maxLength:128}} error={Object.hasOwn(parsed,id)&&!TOKEN.test(parsed[id])} onChange={e=>edit(id,e.target.value)}/>):<Alert severity="warning">JSON de alias no válido; corrígelo en el editor avanzado.</Alert>}
  {extras.length>0&&<Typography variant="caption">{extras.length} alias importados fuera del conjunto declarado, conservados en JSON avanzado.</Typography>}
  {invalid&&<Alert severity="warning">Alias no válido o colisión entre IDs canónicos/locales. La verificación exacta debe resolverlo antes de exportar.</Alert>}
  <Button size="small" sx={{alignSelf:'flex-start'}} onClick={()=>setRawOpen(x=>!x)} disabled={disabled}>{rawOpen?'Ocultar':'Editar'} alias JSON avanzado · {roleLabel}</Button>
  {(rawOpen||!parsed)&&<TextField multiline minRows={2} maxRows={6} label={'Alias JSON · '+roleLabel} value={value} disabled={disabled} helperText='Opcional: {"ID-canónico":"ID-local"}. Usa {} si son iguales.' onChange={e=>onChange(e.target.value)}/>}
 </Stack>;
}
function LiteralChoice({choices,value,label,onChange,disabled=false,fullWidth=false}){
 if(choices.length>0&&choices.length<=8)return <FormControl fullWidth={fullWidth} disabled={disabled}>
  <FormLabel>{label}</FormLabel>
  <RadioGroup row aria-label={label} value={value} onChange={onChange} sx={{flexWrap:'wrap'}}>
   {choices.map(c=><FormControlLabel key={c.value} value={c.value} control={<Radio size="small"/>} label={c.label}/>)}
  </RadioGroup>
 </FormControl>;
 return <TextField select label={label} value={value} onChange={onChange} disabled={disabled||choices.length===0} fullWidth={fullWidth}>
  <MenuItem value=""><em>Elegir etiqueta exacta</em></MenuItem>
  {choices.map(c=><MenuItem key={c.value} value={c.value}>{c.label}</MenuItem>)}
 </TextField>;
}
export function ObservedField({guide,value,...props}){
 if(!guide)return <TextField value={value} {...props}/>;
 const options=guide.options;
 return <LiteralChoice choices={options.map(o=>({value:o,label:o}))} value={options.includes(value)?value:''} {...props}/>;
}
