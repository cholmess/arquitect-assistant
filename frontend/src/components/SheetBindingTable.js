import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
import {buildSheetBinding,emptySheetBinding,inspectBindingInputs} from './sheetBindingModel';
import {CandidateNote} from './GateBindingCandidates';

export default function SheetBindingTable({info,files,inventories,disabled,active,onDraftChange,onInspect,onUse,initialRows=null,initialNotes=null}){
 const [open,setOpen]=useState(!!initialRows),[rows,setRows]=useState(initialRows),[edited,setEdited]=useState({}),[confirmed,setConfirmed]=useState(false),[hashFiles,setHashFiles]=useState(false);
 const [error,setError]=useState(''),[hashResult,setHashResult]=useState(null),[busy,setBusy]=useState(false);
 const epoch=useRef(0),mounted=useRef(true),panel=useRef(null);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;};},[]);
 useEffect(()=>{if(initialRows)panel.current?.focus();},[initialRows]);
 let choices=null,issue='';
 try{choices=inspectBindingInputs(info,files);}catch(e){issue=e.message;}
 const current=rows||Object.fromEntries((choices?.ids||[]).map(s=>[s,emptySheetBinding()]));
 let preview=null,problem='';
 if(choices)try{preview=buildSheetBinding({info,files,rows:current,inventories});}catch(e){problem=e.message;}
 const previewRaw=preview?.raw??null;
 // A newly reread CAD inventory can invalidate a manually typed layout.
 // Do not retain a previously confirmed generated CSV after that discovery.
 useEffect(()=>{
  if(active&&!previewRaw){epoch.current++;setConfirmed(false);setHashResult(null);onDraftChange();}
 },[active,previewRaw,onDraftChange]);
 function patch(id,key,value){
  epoch.current++;setConfirmed(false);setHashResult(null);setError('');onDraftChange();
  setEdited(old=>({...old,[id]:true}));setRows({...current,[id]:{...current[id],[key]:value,...(key==='pdf_file'?{pdf_page:''}:key==='dxf_file'?{dxf_layout:''}:{})}});
 }
 async function generate(){
  if(disabled||busy||!confirmed||!preview)return;
  const n=++epoch.current;setBusy(true);setError('');setHashResult(null);
  try{
   const result=await onUse(preview.raw,{hashFiles,guard:()=>mounted.current&&epoch.current===n});
   if(mounted.current&&epoch.current===n)setHashResult(result);
  }catch(e){if(mounted.current&&epoch.current===n)setError(e.message);}
  finally{if(mounted.current)setBusy(false);}
 }
 const locked=disabled||busy;
 return <Paper variant="outlined" sx={{p:1.5}} component="section" aria-label="Tabla guiada de vínculos" ref={panel} tabIndex={-1}>
  <Stack spacing={1.2}>
   <Typography component="h3" variant="subtitle1" fontWeight={700}>Vincula láminas sin preparar otro CSV</Typography>
   <Typography variant="body2" color="text.secondary">Elige el archivo y la página o layout exactos por código del registro. No se deducen coincidencias por nombre y ningún vínculo aprueba una lámina.</Typography>
   <Button aria-expanded={open} aria-controls="sheet-binding-fields" disabled={locked||(!choices&&!open)} variant="outlined" onClick={()=>setOpen(v=>!v)}>{open?'Ocultar tabla guiada':'Abrir tabla guiada de vínculos'}</Button>
   {!choices&&<Typography variant="caption" color="text.secondary">{issue}</Typography>}
   {open&&choices&&<Box id="sheet-binding-fields"><Stack spacing={1.2}>
    {choices.ids.map(id=>{
     const row=current[id],sheet=info.sheets.find(s=>s.sheet_id===id);
     const cadFile=files.find(f=>f.name===row.dxf_file),inventory=inventories.find(x=>x.file===cadFile);
     return <Paper key={id} component="section" aria-label={'Vínculo '+id} variant="outlined" sx={{p:1.2}}><Stack spacing={1}>
      <Typography fontWeight={700}>{id} · REV {sheet.revision} · {sheet.discipline}</Typography>
      {!edited[id]&&<CandidateNote note={initialNotes?.[id]}/>}
      <Box sx={{display:'grid',gridTemplateColumns:{xs:'minmax(0,1fr)',sm:'minmax(0,2fr) minmax(0,1fr)'},gap:1}}>
       <TextField select fullWidth size="small" label={'PDF '+id} value={row.pdf_file} disabled={locked} onChange={e=>patch(id,'pdf_file',e.target.value)}><MenuItem value="">Sin vínculo PDF</MenuItem>{choices.pdfs.map(f=><MenuItem key={f.name} value={f.name}>{f.name}</MenuItem>)}</TextField>
       <TextField size="small" fullWidth label={'Página PDF '+id} type="number" inputProps={{min:1,max:999,step:1}} value={row.pdf_page} disabled={locked||!row.pdf_file} onChange={e=>patch(id,'pdf_page',e.target.value)}/>
       <TextField select fullWidth size="small" label={'DXF '+id} value={row.dxf_file} disabled={locked} onChange={e=>patch(id,'dxf_file',e.target.value)}><MenuItem value="">Sin vínculo DXF</MenuItem>{choices.dxfs.map(f=><MenuItem key={f.name} value={f.name}>{f.name}</MenuItem>)}</TextField>
       {inventory?<TextField select fullWidth size="small" label={'Layout DXF '+id} value={inventory.layouts.includes(row.dxf_layout)?row.dxf_layout:''} disabled={locked||!row.dxf_file} onChange={e=>patch(id,'dxf_layout',e.target.value)}><MenuItem value="">Elegir layout literal</MenuItem>{inventory.layouts.map(l=><MenuItem key={l} value={l}>{l}</MenuItem>)}</TextField>:
        <TextField size="small" fullWidth label={'Layout DXF '+id} value={row.dxf_layout} disabled={locked||!row.dxf_file} inputProps={{maxLength:80}} onChange={e=>patch(id,'dxf_layout',e.target.value)}/>}
      </Box>
      {cadFile&&!inventory&&<Button size="small" disabled={locked} onClick={()=>onInspect(cadFile)}>Leer layouts de {cadFile.name}</Button>}
      {inventory&&row.dxf_layout&&!inventory.layouts.includes(row.dxf_layout)&&<Alert severity="warning">Selecciona el nombre exacto del inventario; no se sustituye automáticamente.</Alert>}
      {(!row.pdf_file||!row.dxf_file)&&<Typography variant="caption" color="text.secondary">Vínculo incompleto: quedará pendiente en la verificación.</Typography>}
     </Stack></Paper>;
    })}
    {problem&&<Alert severity="warning">{problem}</Alert>}
    {preview&&<Typography variant="body2">{preview.total-preview.unresolved} de {preview.total} láminas con ambos vínculos declarados · {preview.unresolved} incompletas. La verificación posterior es obligatoria.</Typography>}
    <FormControlLabel control={<Checkbox checked={hashFiles} disabled={locked} onChange={e=>{onDraftChange();setHashFiles(e.target.checked);setHashResult(null);setConfirmed(false);}}/>} label="Calcular también las huellas SHA-256 de los archivos seleccionados (opcional, no modifica el registro)"/>
    <FormControlLabel control={<Checkbox checked={confirmed} disabled={locked||!preview} onChange={e=>{epoch.current++;setConfirmed(e.target.checked);if(!e.target.checked){setHashResult(null);onDraftChange();}}}/>} label="Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido."/>
    <Button variant="contained" disabled={locked||!preview||!confirmed||active} onClick={generate}>{busy?'Preparando CSV…':'Usar tabla guiada en el control'}</Button>
    {error&&<Alert severity="error">{error}</Alert>}
    {active&&<Alert severity="info">CSV generado activo. Ejecuta el control de código y revisión; los vínculos aún no se han verificado.</Alert>}
    {active&&hashResult?.files?.map(x=><Typography key={x.name} variant="caption" sx={{overflowWrap:'anywhere'}}>{x.name} · SHA-256 {x.sha256}</Typography>)}
   </Stack></Box>}
  </Stack>
 </Paper>;
}
