import React,{useCallback,useEffect,useLayoutEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {pinnedFile,validateImportedOrder,verifyImportedReview,verifyImportedExport,ORDER_CAP,BASE_CAP} from './importedChangeOrder';
const statuses={new_sheet:'Nueva',regenerate:'Regenerar',removed_sheet_review:'Baja: revisar',retain_previous_sheet:'Conservar'};

export default function ChangeOrder({baseline}){
  const [commands,setCommands]=useState(''),[revision,setRevision]=useState('B'),[source,setSource]=useState(''),[report,setReport]=useState(null),[confirmed,setConfirmed]=useState(false),[image,setImage]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [mode,setMode]=useState('controlled'),[orderFile,setOrderFile]=useState(null),[permission,setPermission]=useState(false),[baselineExpected,setBaselineExpected]=useState(''),[orderExpected,setOrderExpected]=useState(''),[importPins,setImportPins]=useState(null),[exportIntent,setExportIntent]=useState(false),[generated,setGenerated]=useState(null);
  const scope=useRef({generation:0,controller:null}),currentBaseline=useRef(baseline),inputRef=useRef(null);currentBaseline.current=baseline;
  const reset=useCallback(()=>{scope.current.generation++;scope.current.controller?.abort();scope.current.controller=null;setBusy(false);setReport(null);setConfirmed(false);setImage('');setError('');setImportPins(null);setExportIntent(false);setGenerated(null);},[]);
  const clearImport=useCallback(()=>{setPermission(false);setOrderFile(null);setBaselineExpected('');setOrderExpected('');if(inputRef.current)inputRef.current.value='';},[]);
  useLayoutEffect(()=>{reset();clearImport();},[baseline,reset,clearImport]);
  useEffect(()=>()=>{scope.current.generation++;scope.current.controller?.abort();},[]);
  useEffect(()=>()=>{if(image)URL.revokeObjectURL(image);},[image]);
  function chooseMode(next){if(next===mode)return;reset();clearImport();setCommands('');setSource('');setRevision('B');setMode(next);}
  async function run(action,selected){
    const importing=action==='import'||action==='import-export';
    if(!baseline||scope.current.controller||(importing&&(mode!=='import'||!permission||!orderFile))||(!importing&&mode!=='controlled')||(action==='import-export'&&(!exportIntent||!confirmed||!importPins||!report)))return;
    if(action==='preview'||action==='import')reset();
    if(action==='import-export'){setGenerated(null);setConfirmed(false);}
    const generation=++scope.current.generation,controller=new AbortController(),base=baseline;
    scope.current.controller=controller;const current=()=>{if(scope.current.generation!==generation||controller.signal.aborted||currentBaseline.current!==base)throw new Error('La selección cambió.');};
    setBusy(true);setError('');
    try{
      const form=new FormData();let b,o;
      if(importing){
        // The explicit preview button is the first read of the selected order.
        b=await pinnedFile(base,BASE_CAP,current,baselineExpected.trim());current();
        o=await pinnedFile(orderFile,ORDER_CAP,current,orderExpected.trim());current();validateImportedOrder(o.value);
        form.append('baseline',base);form.append('order_file',orderFile);form.append('baseline_sha256',b.pin.sha256);form.append('order_sha256',o.pin.sha256);
        if(action==='import-export'){if(b.pin.sha256!==importPins.baseline.sha256||b.pin.bytes!==importPins.baseline.bytes||o.pin.sha256!==importPins.order.sha256||o.pin.bytes!==importPins.order.bytes)throw new Error('Los archivos cambiaron; revisa de nuevo.');form.append('preview_sha256',importPins.preview.sha256);form.append('confirmation_sha256',report.confirmation_sha256);form.append('confirm_documentary_copy','true');}
      }else if(action==='sheet'){
        form.append('spec',new File([JSON.stringify(report.proposed_contract)],'proposed.json',{type:'application/json'}));
        form.append('level',selected.level);form.append('discipline',selected.discipline);form.append('confirmed_sha256',report.delta.current_sha256);
      }else{
        form.append('baseline',base);
        if(action==='preview'){form.append('commands',commands);form.append('revision',revision);form.append('source_ref',source);}
        else{if(!confirmed||!report)throw new Error('Revisa y confirma la orden vigente.');form.append('order',JSON.stringify(report.order));form.append('confirmation_sha256',report.confirmation_sha256);}
      }
      current();const path=action==='import'?'order/import-preview':action==='import-export'?'order/import-export':action==='sheet'?'contract/preview-sheet':'order/'+action;
      const res=await fetch('/api/v1/plan-compiler/'+path,{method:'POST',body:form,signal:controller.signal,credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});current();
      if(!res.ok){if(importing){res.body?.cancel?.().catch(()=>{});throw new Error('Orden importada rechazada; comprueba formato, tamaño, huellas y revisión del contrato base.');}const e=await res.json();current();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar la orden.');}
      if(action==='import'){const data=await verifyImportedReview(res,b,o,current);current();setReport(data.review);setImportPins({baseline:b.pin,order:o.pin,preview:data.preview});}
      else if(action==='import-export'){const result=await verifyImportedExport(res,importPins,report,current);current();setGenerated({...result,generation});}
      else if(action==='preview'){const data=await res.json();current();setReport(data);}
      else if(action==='sheet'){const blob=await res.blob();current();setImage(URL.createObjectURL(blob));}
      else{const blob=await res.blob();current();const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='orden-documental-borrador.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){if(scope.current.generation===generation&&!controller.signal.aborted&&currentBaseline.current===base)setError(e.message);}finally{if(scope.current.generation===generation&&currentBaseline.current===base){scope.current.controller=null;setBusy(false);}}
  }
  function downloadImported(kind){if(!generated||busy||mode!=='import'||!permission||scope.current.generation!==generated.generation||currentBaseline.current!==baseline)return;const raw=kind==='zip'?generated.zip:generated.receipt;const u=URL.createObjectURL(new Blob([raw],{type:kind==='zip'?'application/zip':'application/json'})),a=document.createElement('a');a.href=u;a.download=kind==='zip'?'delta-orden-importada.zip':'recibo-delta-orden-importada.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Orden de cambio documental</Typography>
    <Typography variant="body2">Aplica instrucciones controladas a IDs del contrato base. DX/DY son metros en coordenadas de proyecto, ROTACION es absoluta en grados. No interpreta instrucciones ambiguas ni elige trayectorias.</Typography>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
      <Button variant={mode==='controlled'?'contained':'outlined'} onClick={()=>chooseMode('controlled')}>Instrucciones controladas</Button>
      <Button variant={mode==='import'?'contained':'outlined'} onClick={()=>chooseMode('import')}>Importar orden JSON (solo revisión)</Button>
    </Stack>
    {mode==='controlled'?<>
    <Button disabled={!baseline||busy} onClick={()=>{setCommands('MOVER ELE-002 DX -0.3 DY 0.2\nRUTA ELE-003 (2,2); (2,3.8); (7.7,3.8); (7.7,2.2)');setRevision('B');setSource('Ejemplo de decisión documental explícita');reset();}}>Cargar orden de ejemplo</Button>
    <TextField multiline minRows={4} label="Instrucciones controladas" value={commands} disabled={busy} placeholder={'MOVER ELE-002 DX -0.3 DY 0.2\nETIQUETA RES-002 "Zona nueva"'} onChange={e=>{setCommands(e.target.value);reset();}}/>
    <Typography variant="caption">Comandos: MOVER ID DX n DY n; RUTA ID (x,y); (x,y); ROTACION ID n; ESPESOR ID n; ETIQUETA ID "texto"; ELIMINAR ID. Una acción por ID por orden.</Typography>
    <TextField label="Revisión resultante" value={revision} disabled={busy} onChange={e=>{setRevision(e.target.value);reset();}}/>
    <TextField label="Referencia de la decisión" value={source} disabled={busy} onChange={e=>{setSource(e.target.value);reset();}}/>
    <Button variant="contained" disabled={!baseline||!commands.trim()||!source.trim()||!revision.trim()||busy} onClick={()=>run('preview')}>Interpretar orden y proponer delta</Button>
    </>:<Stack spacing={1}>
      <Alert severity="info">Selecciona la orden JSON original de hasta 256 KiB y el contrato base actual. La huella de entrega es opcional; la coincidencia no autentica al autor. La importación inicial sólo prepara revisión; una copia nativa exige otra decisión explícita.</Alert>
      <Button component="label" variant="outlined" disabled={!baseline}>Orden JSON seleccionada<input ref={inputRef} type="file" accept=".json,application/json" hidden aria-label="Orden JSON seleccionada" onChange={e=>{reset();setOrderFile(e.target.files?.[0]||null);setPermission(false);setOrderExpected('');}}/></Button>
      <Typography variant="body2">{orderFile?.name||'Sin orden seleccionada'}</Typography>
      <FormControlLabel control={<Checkbox checked={permission} disabled={!baseline||!orderFile} onChange={e=>{reset();setPermission(e.target.checked);}}/>} label="Autorizo leer y revisar estos dos archivos seleccionados"/>
      <TextField label="SHA-256 de contrato base (opcional)" value={baselineExpected} onChange={e=>{reset();setBaselineExpected(e.target.value);}}/>
      <TextField label="SHA-256 de orden (opcional)" value={orderExpected} onChange={e=>{reset();setOrderExpected(e.target.value);}}/>
      <Button variant="contained" disabled={!baseline||!orderFile||!permission||busy} onClick={()=>run('import')}>Revisar orden JSON exacta</Button>
      {importPins&&<Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Contrato base SHA-256: {importPins.baseline.sha256} · Orden SHA-256: {importPins.order.sha256}</Typography>}
    </Stack>}
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<Stack spacing={1}>
      <Typography variant="h6">{report.evidence.length} operaciones propuestas · {report.delta.baseline_revision} → {report.delta.current_revision}</Typography>
      {report.evidence.map(e=><Paper key={e.id} variant="outlined" sx={{p:1}}>
        <Typography fontWeight={600}>{e.id} · {e.action}</Typography>
        <Box component="pre" sx={{fontSize:11,whiteSpace:'pre-wrap',overflowWrap:'anywhere',mb:0}}>Antes: {JSON.stringify(e.before)}{'\n'}Después: {JSON.stringify(e.after)}</Box>
      </Paper>)}
      {report.delta.sheets.map((s,i)=><Stack direction="row" alignItems="center" spacing={1} key={i}>
        <Typography variant="body2">{s.level} · {s.discipline} · {statuses[s.status]}</Typography>
        {mode==='controlled'&&s.after&&s.status!=='retain_previous_sheet'&&<Button disabled={busy} onClick={()=>run('sheet',s)}>Ver borrador</Button>}
      </Stack>)}
      {image&&<Box component="img" src={image} alt="Vista previa de orden documental" sx={{width:'100%',border:'1px solid #ccc'}}/>}
      <Alert severity="warning">{report.limitations.join(' ')}</Alert>
      {mode==='controlled'?<> <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo las operaciones propuestas como documentación, no diseño técnico."/>
      <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export')}>Exportar láminas afectadas y nuevo contrato</Button></>:<><Alert severity="warning">Orden importada en revisión únicamente. No habilita confirmación ni exportación automáticamente.</Alert>
        {!exportIntent&&<Button variant="outlined" disabled={busy} onClick={()=>{setExportIntent(true);setConfirmed(false);}}>Elegir generación de copia nativa revisada</Button>}
        {exportIntent&&<Stack spacing={1}><Alert severity="warning">Sólo láminas nuevas o modificadas, no una emisión completa. No modifica originales ni acredita aprobación profesional.</Alert>
          <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo generar copia documental de esta revisión exacta"/>
          <Button disabled={!confirmed||busy||!importPins||!report.delta.sheets.some(s=>['new_sheet','regenerate'].includes(s.status))} variant="contained" onClick={()=>run('import-export')}>Generar delta nativo verificado</Button>
        </Stack>}
        {generated&&<Stack spacing={1}><Alert severity="info">Delta nativo verificado por reproducción del compilador. Sólo revisión documental; no emisión completa ni aprobación. Guarda ZIP y recibo JSON exactos junto al contrato base, orden y vista previa; vuelve al requisito y revisión elegidos de tu proyecto, usa «Inspeccionar recibo JSON» con el recibo (no el ZIP), declara expresamente el destino elegido y adjunta como recibido sólo si corresponde. No se asocia automáticamente.</Alert><Button onClick={()=>downloadImported('zip')}>Descargar delta nativo ZIP</Button><Button onClick={()=>downloadImported('receipt')}>Descargar recibo exacto JSON</Button></Stack>}
      </>}
    </Stack>}
  </Stack></Paper>;
}
