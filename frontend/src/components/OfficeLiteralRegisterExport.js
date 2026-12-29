import React,{useEffect,useRef,useState} from 'react';
import {Accordion,AccordionDetails,AccordionSummary,Alert,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Stack,TextField,Typography} from '@mui/material';
import {readFile,sha256Bytes} from './dossierModel';

const emptyFields=()=>[{column:'',label:'',kind:'id'},{column:'',label:'',kind:'literal'}];
export function exactRowRanges(text){
 const parts=text.split(',').map(x=>x.trim());
 if(!parts.length||parts.length>100)throw new Error('Declara de 1 a 100 intervalos.');
 let last=0,rows=0;
 const ranges=parts.map(p=>{
  const m=/^([1-9]\d*)(?:-([1-9]\d*))?$/.exec(p);
  if(!m)throw new Error('Usa intervalos inclusivos como 4-15,17-20.');
  const a=Number(m[1]),b=Number(m[2]||m[1]);
  if(!Number.isSafeInteger(a)||!Number.isSafeInteger(b)||a<=last||b<a||b>5001)throw new Error('Ordena intervalos no solapados entre 1 y 5001.');
  last=b;rows+=b-a+1;return [a,b];
 });
 return {ranges,rows};
}
// All returned fields are strings, booleans, bounded integers and arrays;
// keys in this schema are ASCII. Reproduce Python's canonical sorted JSON
// digest rather than trusting a stale or changed response selection.
function canonical(x){
 if(Array.isArray(x))return '['+x.map(canonical).join(',')+']';
 if(x&&typeof x==='object')return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
 return JSON.stringify(x);
}
const hash=x=>sha256Bytes(new TextEncoder().encode(canonical(x)));
const colNo=col=>[...col].reduce((n,c)=>n*26+c.charCodeAt(0)-64,0);
export async function verifyDerivative(data,file,selection,fmt){
 const e=data?.evidence,hex=/^[a-f0-9]{64}$/;
 const rows=selection.row_ranges.flatMap(([a,b])=>Array.from({length:b-a+1},(_,i)=>a+i));
 if(typeof data?.csv_utf8!=='string'||e?.schema!=='office-literal-register/v1'||e?.derived_register_approved!==false||e?.source_modified!==false||
    e?.source_approval_inferred!==false||e?.labels_are_user_declarations!==true||e?.no_unit_conversion!==true||e?.source_name!==file.name||
    e?.source_bytes!==file.size||canonical(e?.selection)!==canonical(selection)||e?.selected_rows!==rows.length||
    e?.selected_columns!==selection.columns.length||e?.selected_cells!==rows.length*selection.columns.length||
    !Array.isArray(e?.cell_provenance)||e.cell_provenance.length!==rows.length||
    !e.cell_provenance.every((r,i)=>r.output_row===i+2&&r.source_row===rows[i]&&Array.isArray(r.cells)&&r.cells.length===selection.columns.length&&r.cells.every((c,j)=>{
      const column=selection.columns[j].column,expected=fmt==='xlsx'?column+rows[i]:'R'+rows[i]+'C'+colNo(column);
      return c.output_column===j+1&&c.source_coordinate===expected&&['literal_text','raw_numeric_lexical'].includes(c.stored_kind)&&hex.test(c.value_sha256);
    })))throw new Error('La selección o procedencia del CSV no coincide.');
 const {report_sha256,...body}=e;
 if(await hash(selection)!==e.selection_sha256||await hash(body)!==report_sha256||
    await sha256Bytes(await readFile(file))!==e.source_sha256||await sha256Bytes(new TextEncoder().encode(data.csv_utf8))!==e.derived_csv_sha256)
   throw new Error('La huella de fuente, selección, evidencia o CSV derivado no coincide.');
 return true;
}
function download(raw,name,mime){
 const url=URL.createObjectURL(new Blob([raw],{type:mime})),a=document.createElement('a');
 a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export default function OfficeLiteralRegisterExport({file,shape,disabled=false}){
 const fmt=file?.name.split('.').pop().toLowerCase();
 const [worksheet,setWorksheet]=useState(''),[delimiter,setDelimiter]=useState('');
 const [rangesText,setRangesText]=useState(''),[columns,setColumns]=useState(emptyFields),[confirmed,setConfirmed]=useState(false);
 const [out,setOut]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const epoch=useRef(0);
 useEffect(()=>()=>{epoch.current++;},[]);
 function reset(){epoch.current++;setOut(null);setConfirmed(false);setError('');}
 function editColumn(i,p){reset();setColumns(old=>old.map((c,j)=>j===i?{...c,...p}:c));}
 let selection=null,validation='',nRows=0;
 try{
  if(rangesText.trim()){
   const {ranges,rows}=exactRowRanges(rangesText);nRows=rows;
   if(rows*columns.length>5000)throw new Error('Máximo 5.000 celdas seleccionadas.');
   const labelKeys=columns.map(c=>c.label.toLowerCase());
   if(columns.every(c=>/^[A-Z]{1,3}$/.test(c.column)&&c.label.trim()===c.label&&c.label.length>0)&&columns.filter(c=>c.kind==='id').length===1&&new Set(columns.map(c=>c.column)).size===columns.length&&new Set(labelKeys).size===columns.length&&(fmt==='xlsx'?worksheet:Boolean(delimiter)))
    selection={...(fmt==='xlsx'?{worksheet}:{delimiter}),row_ranges:ranges,columns};
  }
 }catch(e){validation=e.message;}
 async function derive(){
  if(!selection||!confirmed||busy||disabled)return;
  const token=++epoch.current;setBusy(true);setOut(null);setError('');
  try{
   const f=new FormData();f.append('source',file);f.append('selection',JSON.stringify(selection));
   const response=await fetch('/api/v1/office-format-triage/derive',{method:'POST',body:f}),data=await response.json();
   if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'No se pudo derivar el alcance literal.');
   await verifyDerivative(data,file,selection,fmt);
   if(epoch.current===token)setOut({data,file});
  }catch(e){if(epoch.current===token)setError(e.message);}
  finally{if(epoch.current===token)setBusy(false);}
 }
 if(!['csv','xlsx'].includes(fmt)||!file||file.size>1048576||!shape)return null;
 const locked=disabled||busy;
 return <Accordion disableGutters><AccordionSummary expandIcon={<span>▾</span>}>Opcional: crear un CSV literal separado</AccordionSummary><AccordionDetails>
  <Stack spacing={1.5}>
   <Alert severity="warning">Para registros que el escritor nativo no admite, elige celdas almacenadas exactas. El CSV separado es una copia parcial con etiquetas elegidas por ti. No modifica la fuente, no calcula fórmulas, no convierte unidades ni es un documento profesional aprobado. No se importará al cierre automáticamente.</Alert>
   {fmt==='xlsx'?<TextField select label="Hoja exacta para CSV literal" value={worksheet} disabled={locked} onChange={e=>{reset();setWorksheet(e.target.value);}}>
    {(shape.worksheets||[]).filter(s=>s.worksheet&&s.state==='visible').map(s=><MenuItem key={s.worksheet} value={s.worksheet}>{s.worksheet}</MenuItem>)}
   </TextField>:<TextField select label="Separador de la fuente CSV literal" value={delimiter} disabled={locked} onChange={e=>{reset();setDelimiter(e.target.value);}}>
    <MenuItem value=",">Coma</MenuItem><MenuItem value=";">Punto y coma</MenuItem>
   </TextField>}
   <TextField label="Intervalos exactos de filas para CSV literal" value={rangesText} disabled={locked} onChange={e=>{reset();setRangesText(e.target.value);}} helperText={fmt==='csv'?'Registros CSV desde 1 (no líneas físicas). Declara los intervalos, incluye sólo los registros que quieres copiar.':'Filas de hoja desde 1. Declara intervalos inclusivos; omite explícitamente encabezados y totales si no pertenecen al registro.'}/>
   {validation&&<Alert severity="error">{validation}</Alert>}
   <Typography variant="subtitle2">Columnas literales y etiquetas de salida · exactamente un ID</Typography>
   {columns.map((c,i)=><Stack key={i} spacing={1} direction={{xs:'column',sm:'row'}}>
    <TextField label={'Columna fuente literal '+(i+1)} value={c.column} disabled={locked} onChange={e=>editColumn(i,{column:e.target.value})} inputProps={{maxLength:3}} helperText="A, B, C…"/>
    <TextField fullWidth label={'Etiqueta de salida literal '+(i+1)} value={c.label} disabled={locked} onChange={e=>editColumn(i,{label:e.target.value})} inputProps={{maxLength:256}}/>
    <TextField select label={'Tipo columna literal '+(i+1)} value={c.kind} disabled={locked} onChange={e=>editColumn(i,{kind:e.target.value})} sx={{minWidth:150}}>
     <MenuItem value="id">ID literal</MenuItem><MenuItem value="literal">Valor literal</MenuItem><MenuItem value="unit">Unidad literal</MenuItem>
    </TextField>
    <Button color="error" disabled={locked||columns.length<=2} onClick={()=>{reset();setColumns(old=>old.filter((_,j)=>j!==i));}}>Quitar {i+1}</Button>
   </Stack>)}
   <Button disabled={locked||columns.length>=20} onClick={()=>{reset();setColumns(old=>[...old,{column:'',label:'',kind:'literal'}]);}}>Añadir columna literal</Button>
   <FormControlLabel control={<Checkbox checked={confirmed} disabled={locked||!selection} onChange={e=>{setOut(null);setError('');setConfirmed(e.target.checked);}}/>} label="Confirmo sólo estos intervalos, columnas, etiquetas e ID para un CSV derivado; no es una aprobación técnica."/>
   <Button variant="outlined" disabled={locked||!selection||!confirmed} onClick={derive}>Derivar CSV literal separado ({nRows} filas)</Button>
   {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
   {out?.file===file&&<Stack spacing={1}>
    <Alert severity="success">{out.data.evidence.selected_rows} filas y {out.data.evidence.selected_cells} celdas literales copiadas exactamente; se verificaron SHA de la fuente y CSV. No es el documento completo ni un cierre aprobado.</Alert>
    {out.data.evidence.inventory.formula_cells_outside_selection>0&&<Typography variant="body2">{out.data.evidence.inventory.formula_cells_outside_selection} fórmulas fuera del alcance no copiadas.</Typography>}
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA fuente: {out.data.evidence.source_sha256}</Typography>
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA CSV derivado: {out.data.evidence.derived_csv_sha256}</Typography>
    <Typography variant="subtitle2">Vista previa de texto del CSV (recortada, no es toda la evidencia)</Typography>
    <Typography component="pre" variant="caption" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:160,overflow:'auto'}}>{out.data.csv_utf8.slice(0,1200)}</Typography>
    <Typography variant="caption">Importa como texto si usas una hoja de cálculo para conservar IDs y literales. Los números se copian en su representación almacenada, no en formato visual. El autor debe revisar y adoptar expresamente cualquier registro de trabajo nuevo.</Typography>
    <Button onClick={()=>download(out.data.csv_utf8,'registro-literal-derivado.csv','text/csv;charset=utf-8')}>Descargar sólo CSV derivado</Button>
    <Button onClick={()=>download(JSON.stringify(out.data.evidence,null,2),'evidencia-celdas-derivadas.json','application/json')}>Descargar procedencia por celda (sin valores duplicados)</Button>
   </Stack>}
  </Stack>
 </AccordionDetails></Accordion>;
}
