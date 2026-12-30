import {GATE_OUTLINE_POLICY} from './gateTitleProfileModel';
import {verifyClosureGuide} from './closureArchiveSource';
import React,{useCallback,useEffect,useLayoutEffect,useRef,useState} from 'react';
import {ReleaseSessionBanner,useReleaseSession} from './ReleaseSession';
import {Alert,Box,Button,Checkbox,Chip,Divider,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import GuidedChangeSheet from './GuidedChangeSheet';
import {sourceProof,validateGuide,sameProof} from './guidedChangeSheetModel';
import {readFile} from './dossierModel';
import ReviewArchiveReplay from './ReviewArchiveReplay';
import DocumentReviewDeclarations from './DocumentReviewDeclarations';
import {parseReleaseJSON} from './releaseConfigJSON';
import {exactReviewEntries,requestReviewPackage} from './reviewPackageSource';

const paths={closure:'/cierre-cambios',gate:'/control-entrega'};
const labels={
  gate_package_review_required:'El control de entrega contiene pendientes, archivos no verificables o documentos sin vínculo.',
  missing_sheet_mapping:'Falta indicar la lámina afectada por este cambio.',
  missing_current_sheet:'La lámina indicada no existe en el registro actual.',
  stale_or_conflicting_sheet_revision:'La revisión declarada para el cambio no coincide con la revisión actual.',
  sheet_metadata_review_required:'El control de código y revisión de la lámina todavía tiene pendientes.',
  metadata_receipt_matches_current_register:'Código y revisión coinciden según el recibo del control.'
};
function download(data,name,mime){
  const url=URL.createObjectURL(new Blob([data],{type:mime})), a=document.createElement('a');
  a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function cellLocation(r){
  if(r.format==='dxf')return 'layout '+r.layout+' · INSERT '+r.insert_handle+' · ATTRIB '+r.attribute_tag+' ('+r.attribute_handle+')';
  if(r.format==='xlsx')return r.worksheet+'!'+r.cell_reference;
  if(r.format==='docx')return 'tabla '+r.table_index+' · fila '+r.table_row+' · columna '+r.cell_column+' ('+r.cell_reference+')';
  return 'registro '+r.record+' · '+r.column;
}
export function sessionRetentionReason(state,files,valid=true,canRetain=false){
  if(!state?.session||canRetain)return '';
  const e=state.entries||{};
  if(!valid)return 'La sesión o sus fuentes cambiaron. Pulsa «Usar archivos de esta sesión» y revisa de nuevo.';
  if(!e.closure)return 'Falta conservar el ZIP de cierre en esta sesión. Descargarlo o seleccionarlo aquí no lo conserva. Vuelve a Cierre de cambios y usa «Descargar y conservar ZIP exacto en esta sesión»; si ya lo descargaste, puedes recuperarlo explícitamente cuando el control y registro de esta sesión estén seleccionados.';
  if(!e.gate||!e.register)return 'Falta conservar el control y el registro exactos. En Control de entrega, verifica las fuentes y pulsa «Usar control y registro exactos en expediente».';
  if(['closure','gate','register'].some(k=>e[k].file!==files[k]))return 'Las fuentes seleccionadas no son las copias exactas conservadas en esta sesión. Pulsa «Usar archivos de esta sesión»; no basta que un archivo tenga el mismo nombre o se haya vuelto a cargar manualmente.';
  if(!files.mapping)return 'Declara cuáles son las láminas afectadas y confirma el mapeo.';
  if(e.mapping?.file!==files.mapping)return 'El mapeo seleccionado aún no está conservado. Pulsa «Conservar mapeo exacto en sesión» antes de conservar el expediente.';
  return 'No se pueden vincular las cuatro evidencias exactas a esta sesión. Revisa el cierre, el control y el registro actuales antes de volver a preparar el expediente.';
}
function FileInput({label,accept,value,disabled,onChange,description}){
  return <Box sx={{p:1.5,border:'1px solid',borderColor:'divider',borderRadius:2}}>
    <Typography fontWeight={600}>{label}</Typography>
    <Typography variant="body2" color="text.secondary" sx={{mb:1}}>{description}</Typography>
    <Stack direction={{xs:'column',sm:'row'}} alignItems={{sm:'center'}} spacing={1}>
      <Button variant="outlined" component="label" disabled={disabled}>Seleccionar archivo<input hidden disabled={disabled} type="file" aria-label={label} accept={accept} onChange={e=>onChange(e.target.files[0]||null)}/></Button>
      <Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{value?.name||'Sin archivo'}</Typography>
    </Stack>
  </Box>;
}
export default function ReleaseLedger(){
  const release=useReleaseSession();
  const attached=useRef(null);
  const [mappingText,setMappingText]=useState(''),[notice,setNotice]=useState('');
  const [guide,setGuide]=useState(null),[recoveryAck,setRecoveryAck]=useState(null);const guideSerial=useRef(0);
  const [files,setFiles]=useState({closure:null,gate:null,register:null,mapping:null});
  const [report,setReport]=useState(null),[template,setTemplate]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState('');
  const epoch=useRef(0),reviewAbort=useRef(null);
  useEffect(()=>()=>{epoch.current++;reviewAbort.current?.abort();},[]);
  const change=(key,value)=>{
    epoch.current++;setRecoveryAck(null);setFiles(f=>({...f,[key]:value,...(key!=='mapping'?{mapping:null}: {})}));
    setReport(null);setError('');setNotice('');
    if(key==='closure'){setTemplate(null);setMappingText('');}
    if(key!=='mapping'){
      setGuide(null);
      if(attached.current){delete attached.current[key];delete attached.current.mapping;}
      if(release?.state.session)release.invalidate('mapping');
    }else if(release?.state.session&&release.state.entries.mapping?.file!==value){
      if(attached.current)delete attached.current.mapping;
      release.invalidate('mapping');
    }
  };
  function attachSession(){
    const s=release?.current();if(!s?.session)return;
    const next=Object.fromEntries(['closure','gate','register','mapping'].map(k=>[k,s.entries[k]?.file||null]));
    epoch.current++;setRecoveryAck(null);attached.current={id:s.session.id,...next};setFiles(next);setGuide(null);setTemplate(null);setMappingText('');setReport(null);setError('');setNotice('Archivos de esta sesión seleccionados. Revisa el mapeo y prepara el expediente explícitamente.');
  }
  const sessionValid=useCallback(()=>{
    const link=attached.current,s=release?.current();
    return !link||!!s?.session&&s.session.id===link.id&&['closure','gate','register','mapping'].every(k=>!link[k]||link[k]===(s.entries[k]?.file||null));
  },[release]);
  useLayoutEffect(()=>{
    if(!sessionValid()){
      epoch.current++;setRecoveryAck(null);attached.current=null;setFiles({closure:null,gate:null,register:null,mapping:null});setGuide(null);setTemplate(null);setMappingText('');setReport(null);setError('');setNotice('La sesión o sus fuentes cambiaron. Selecciona de nuevo los archivos actuales.');
    }
  },[sessionValid]);
  async function keepMapping(file=files.mapping){
    if(!file||!release?.hasUpstream(files))return;
    const ticket=release.capture(),version=epoch.current;
    setBusy('mapping');setError('');
    try{
      if(attached.current)delete attached.current.mapping;
      await release.storeMapping(file,files,ticket);
      if(version!==epoch.current||!sessionValid())return;
      if(attached.current)attached.current.mapping=file;
      setFiles(f=>({...f,mapping:file}));setReport(null);setNotice('Mapeo exacto conservado en esta sesión; revisa antes de preparar el expediente.');
    }catch(e){if(version===epoch.current)setError(e.message);}finally{setBusy('');}
  }
  function useEditedMapping(){
    if(!mappingText.trim())return;
    setGuide(null);
    change('mapping',new File([mappingText],'vinculos-cambio-lamina.csv',{type:'text/csv;charset=utf-8'}));
  }

  async function loadGuide(){
    if(!files.closure||!files.gate||!files.register||!sessionValid())return;
    if(files.mapping)change('mapping',null);
    const version=epoch.current,ticket=release?.capture();setBusy('guide');setGuide(null);setRecoveryAck(null);setError('');
    const stillCurrent=()=>version===epoch.current&&sessionValid()&&(!release||(ticket?.id==null?release.capture()?.id==null:release.matches(ticket)));
    try{
      const proof=await sourceProof(files);if(!stillCurrent())return;
      const gate=parseReleaseJSON(await readFile(files.gate,true),8*1024*1024);if(!stillCurrent())return;
      async function post(path,key,file){const form=new FormData();form.append(key,file);const r=await fetch(path,{method:'POST',body:form});const body=await r.json();if(!r.ok)throw new Error(typeof body.detail==='string'?body.detail:'No se pudo leer el registro.');return body;}
      const template=await post('/api/v1/release-ledger/template','closure',files.closure);if(!stillCurrent())return;
      const register=await post('/api/v1/issue-gate/register','register',files.register);if(!stillCurrent())return;
      const data=validateGuide(template,register,gate,proof);
      await verifyClosureGuide(files.closure,data);if(!stillCurrent())return;
      setGuide({...data,sessionId:ticket?.id??null,serial:++guideSerial.current,files:{closure:files.closure,gate:files.gate,register:files.register}});
    }catch(e){if(version===epoch.current)setError(e.message);}finally{setBusy('');}
  }
  function editGuide(){if(files.mapping)change('mapping',null);}
  async function useGuide(csv){
    if(!guide||!sessionValid()||guide.sessionId!==(release?.capture()?.id??null)||!['closure','gate','register'].every(k=>guide.files[k]===files[k])){setGuide(null);setError('La sesión cambió. Prepara de nuevo el mapeo guiado.');return;}
    const version=epoch.current,ticket=release?.capture();setBusy('guide');setError('');
    try{
      if(!sameProof(guide.proof,await sourceProof(files)))throw new Error('Las huellas de las fuentes cambiaron. Prepara de nuevo el mapeo guiado.');
      if(version!==epoch.current||!sessionValid()||(release&&(ticket?.id==null?release.capture()?.id!=null:!release.matches(ticket))))return;
      const file=new File([csv],'vinculos-cambio-lamina.csv',{type:'text/csv;charset=utf-8'});
      if(release?.hasUpstream(files))await keepMapping(file);
      else change('mapping',file);
    }catch(e){if(version===epoch.current)setError(e.message);}finally{setBusy('');}
  }

  const sessionState=release?.current(),sessionTicket=release?.capture(),sessionEntries=sessionState?.entries||{};
  const mayRecover=!!sessionState?.session&&sessionState.session.kind==='project'&&!sessionEntries.closure&&!!files.closure&&
    !!sessionEntries.gate&&!!sessionEntries.register&&sessionEntries.gate.file===files.gate&&sessionEntries.register.file===files.register&&sessionValid();
  const recoveryProof=mayRecover&&guide&&guide.sessionId===sessionTicket?.id&&['closure','gate','register'].every(k=>guide.files[k]===files[k]);
  const recoveryConfirmed=!!recoveryProof&&recoveryAck?.serial===guide.serial&&recoveryAck?.ticket?.id===sessionTicket?.id&&recoveryAck?.ticket?.version===sessionTicket?.version;
  async function recoverDownloadedClosure(){
    if(busy||!recoveryConfirmed||!release?.matches(sessionTicket))return;
    const ticket=sessionTicket,version=epoch.current,selected=files,proof={...guide.proof,receiptSha:guide.receiptSha};
    setBusy('recover-closure');setError('');
    try{
      if(!sameProof(proof,await sourceProof(selected)))throw new Error('Las huellas de las fuentes cambiaron. Vuelve a releer el ZIP descargado.');
      if(version!==epoch.current||!release.matches(ticket)||!sessionValid())return;
      await release.recoverClosure(selected.closure,selected,proof,ticket);
      if(version!==epoch.current||release.current()?.session?.id!==ticket.id||release.current()?.entries.closure?.file!==selected.closure)return;
      if(attached.current)attached.current.closure=selected.closure;
      setRecoveryAck(null);setNotice('ZIP descargado releído y conservado explícitamente en esta sesión. Confirma o conserva el mapeo actual; no se verificó identidad profesional ni aprobación.');
    }catch(e){if(version===epoch.current)setError(e.message);}finally{setBusy('');}
  }

  const complete=Object.values(files).every(Boolean);
  async function run(action,retain=false){
    if(!sessionValid()||(retain&&!release?.hasLedgerFiles(files)))return;
    if(action==='build'&&release?.current().entries.ledger)release.invalidate('ledger');
    const version=epoch.current,ticket=release?.capture();setBusy(action);setError('');if(action==='build')setReport(null);
    try{
      const form=new FormData();
      if(action==='template')form.append('closure',files.closure);
      else Object.entries(files).forEach(([key,value])=>form.append(key,value));
      const res=await fetch('/api/v1/release-ledger/'+action,{method:'POST',body:form});
      const body=await res.json();
      if(version!==epoch.current||!sessionValid())return;
      if(!res.ok)throw new Error(typeof body.detail==='string'?body.detail:'No se pudo verificar la evidencia.');
      if(action==='template'){setTemplate(body);setMappingText(body.mapping_template_csv);}
      else{
        if(body.manifest?.gate_pdf_identity_policy===GATE_OUTLINE_POLICY)throw new Error('El expediente PDF v3 por contorno sólo se admite por API manual; no se convierte a v2.');
        setReport(body);
        if(retain){
          await release.storeLedger(body,files,ticket);
          if(version===epoch.current&&sessionValid())setNotice('Expediente original exacto conservado en sesión, sin aprobar contenido.');
        }
      }
    }catch(e){if(version===epoch.current)setError(e.message);}
    finally{setBusy('');}
  }
  async function retainLedger(){
    if(!report||!sessionValid()||!release?.hasLedgerFiles(files))return;
    const version=epoch.current,ticket=release.capture();setBusy('ledger');setError('');
    try{await release.storeLedger(report,files,ticket);if(version===epoch.current&&sessionValid())setNotice('Expediente original exacto conservado en sesión, sin aprobar contenido.');}
    catch(e){if(version===epoch.current)setError(e.message);}finally{setBusy('');}
  }
  async function downloadReviewPackage(){
    if(busy||!release||!sessionValid())return;
    const entries=exactReviewEntries(release.current()),ticket=release.capture(),version=epoch.current;
    if(!entries||!release.matches(ticket))return;
    const abort=new AbortController();reviewAbort.current?.abort();reviewAbort.current=abort;
    const isCurrent=()=>version===epoch.current&&release.matches(ticket)&&sessionValid()&&
      Object.entries(entries).every(([k,e])=>release.current().entries[k]===e);
    setBusy('review-package');setError('');setNotice('');
    try{
      const blob=await requestReviewPackage(entries,isCurrent,abort.signal);
      if(!isCurrent())throw new Error('La sesión o sus fuentes cambiaron. No se descargó el paquete de revisión.');
      download(blob,'paquete-revision-documental.zip','application/zip');
      setNotice('Paquete exacto descargado para revisión humana. No es una emisión ni una aprobación.');
    }catch(e){if(version===epoch.current&&!abort.signal.aborted)setError(e.message);}
    finally{if(reviewAbort.current===abort){reviewAbort.current=null;setBusy('');}}
  }
  const packageEntries=exactReviewEntries(release?.current());
  const m=report?.manifest,retained=release?.current().entries.ledger;
  const canRetain=!!release?.hasLedgerFiles(files);
  const retainedReport=!!retained&&retained.manifestSha256===m?.manifest_sha256;
  const retentionReason=sessionRetentionReason(sessionState,files,sessionValid(),canRetain);
  return <Stack spacing={2.5}>
    <Paper sx={{p:{xs:2,sm:3},color:'white',bgcolor:'#102b47',borderRadius:3}}>
      <Typography variant="overline">Expediente de cambio · entrega documental</Typography>
      <Typography variant="h4" gutterBottom sx={{fontSize:{xs:"1.65rem",sm:"2.125rem"}}}>Une el cambio con los planos que toca</Typography>
      <Typography sx={{color:'#c7d8e9'}}>Reconcilia el cierre de cuadros de especialidades con el control de entrega PDF/DXF. Deja una lista verificable de lo que falta revisar antes de emitir.</Typography>
      <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1} sx={{mt:{xs:1.5,sm:2}}}><Button color="inherit" variant="outlined" component={Link} to={paths.closure}>1. Cierre tabular</Button><Button color="inherit" variant="outlined" component={Link} to={paths.gate}>2. Control de entrega</Button></Stack>
    </Paper>
    <ReleaseSessionBanner primaryAction={<>
    {packageEntries&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
      <Typography fontWeight={700}>Paquete de revisión de esta sesión</Typography>
      <Typography variant="body2">Una descarga exacta reúne el ZIP de cierre original, control, registro, vínculos y expediente JSON, más la lista CSV de revisión humana sin completar. No incluye ni relee los planos originales del control de entrega; conserva el cierre anidado sin cambios. No es una emisión ni una aprobación.</Typography>
      {packageEntries.ledger.declaredStatus==='blocked'&&<Alert severity="warning">El expediente sigue bloqueado: el paquete conserva los pendientes.</Alert>}
      <Button variant="contained" disabled={!!busy||!sessionValid()} onClick={downloadReviewPackage}>Descargar paquete de revisión de esta sesión</Button>
    </Stack></Paper>}
    {release?.state.session&&<Button variant="contained" size="large" disabled={!!busy||!Object.values(release.state.entries).some(Boolean)} onClick={attachSession}>Usar archivos de esta sesión (reemplaza selección)</Button>}
    </>}/>
    <Paper component="details" variant="outlined" sx={{p:{xs:1.5,sm:2},'& > summary':{cursor:'pointer',fontWeight:600,color:'text.secondary',outlineOffset:4},'& > summary:focus-visible':{outline:'2px solid',outlineColor:'primary.main'}}}>
      <Box component="summary">Trabajar con un paquete de revisión archivado (opcional)</Box>
      <Stack spacing={2} sx={{mt:2}}>
        <Typography variant="body2" color="text.secondary">Flujo separado para un ZIP ya descargado: reproducir su expediente o registrar declaraciones humanas. No usa ni reemplaza los archivos de la sesión actual, no cambia el estado de un proyecto y no aprueba una entrega.</Typography>
        <ReviewArchiveReplay/>
        <DocumentReviewDeclarations/>
      </Stack>
    </Paper>
    <Alert severity="warning">El registro reúne evidencia, no aprueba una emisión. Relee las copias tabulares y los ATTRIB del DXF de cierre (original y copia) mediante adaptadores validados; comprueba hashes y consistencia del recibo PDF/DXF contra el registro actual, sin volver a abrir los planos vinculados por el control de entrega. Los hashes de recibos no autentican su origen. El contenido real de cada lámina afectada requiere revisión humana.</Alert>
    <Paper variant="outlined" sx={{p:{xs:1.5,sm:2}}}><Stack spacing={1.5}>
      <Typography variant="h6">1. Evidencias y alcance declarado</Typography>
      {notice&&<Alert severity="info">{notice}</Alert>}
      <FileInput label="ZIP de cierre de cambios" accept=".zip" value={files.closure} disabled={!!busy} description="Archivo exportado por Cierre de cambios, con recibo y copias CSV, XLSX, DOCX o DXF (original DXF incluido si aplica)." onChange={v=>change('closure',v)}/>
      <FileInput label="JSON de control de entrega" accept=".json" value={files.gate} disabled={!!busy} description="Reporte actual descargado de Control de entrega, con inventario y vínculos; repite el control si el recibo es anterior." onChange={v=>change('gate',v)}/>
      <FileInput label="Registro actual de láminas" accept=".csv" value={files.register} disabled={!!busy} description="Misma versión exacta del registro autorizado que se usó en el control. Si cambió, repite ese control." onChange={v=>change('register',v)}/>
      <Divider/>
      <Typography fontWeight={700}>2. Declara qué plano debe reflejar cada cambio</Typography>
      <Typography variant="body2" color="text.secondary">Completa el código y la revisión esperada por cambio. Repite una fila para vincular otra lámina. No se infieren vínculos automáticamente.</Typography>
      <Button variant="contained" disabled={!files.closure||!files.gate||!files.register||!!busy||!sessionValid()} onClick={loadGuide}>Elegir láminas del registro actual</Button>
      {mayRecover&&!recoveryProof&&<Alert severity="info">Tienes seleccionado un ZIP descargado y el control y registro exactos de esta sesión. Pulsa «Elegir láminas del registro actual» para releer el cierre antes de decidir si lo conservas en este proyecto.</Alert>}
      {guide&&<GuidedChangeSheet key={guide.serial} guide={guide} busy={!!busy} onEdited={editGuide} onUse={useGuide}/>}
      {recoveryProof&&<Paper component="section" aria-label="Recuperar cierre descargado" variant="outlined" sx={{p:1.5}}><Stack spacing={1}>
        <Typography fontWeight={700}>Recuperar ZIP de cierre descargado</Typography>
        <Typography variant="body2">El servidor releyó el recibo y las copias del ZIP seleccionado. La huella coincide con esta selección. Declara si pertenece al proyecto actual; no se autentica quién lo autorizó ni se releen aquí los originales tabulares.</Typography>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>ZIP SHA-256: {guide.proof.closure} · Recibo SHA-256: {guide.receiptSha}</Typography>
        <FormControlLabel label="Declaro que este ZIP descargado corresponde al proyecto y al alcance actual. Conservarlo no es aprobarlo."
          control={<Checkbox checked={recoveryConfirmed} disabled={!!busy} onChange={e=>setRecoveryAck(e.target.checked?{serial:guide.serial,ticket:sessionTicket}:null)}/>}/>
        <Button variant="outlined" disabled={!recoveryConfirmed||!!busy} onClick={recoverDownloadedClosure}>Conservar ZIP descargado en esta sesión</Button>
      </Stack></Paper>}
      <Button variant="outlined" disabled={!files.closure||!!busy} onClick={()=>run('template')}>Preparar plantilla de vínculos</Button>
      {template&&<Alert severity="info" action={<Button color="inherit" onClick={()=>download('\ufeff'+template.mapping_template_csv,'vinculos-cambio-lamina.csv','text/csv;charset=utf-8')}>Descargar CSV</Button>}>{template.changes} {template.changes===1?'cambio':'cambios'} en el recibo. Completa su alcance documental.</Alert>}
      {template&&<><TextField multiline minRows={3} maxRows={10} label="Editar CSV de vínculos en pantalla" value={mappingText} disabled={!!busy} onChange={e=>{setGuide(null);setMappingText(e.target.value);change('mapping',null);}}/><Button variant="outlined" disabled={!!busy||!mappingText.trim()} onClick={useEditedMapping}>Usar CSV editado como mapeo</Button></>}
      {release?.state.demoInputs&&<Button variant="outlined" disabled={!!busy||!release.hasUpstream(files)} onClick={()=>keepMapping(release.state.demoInputs['change-sheet-mapping.csv'])}>Usar y conservar mapeo sintético de esta sesión</Button>}
      <FileInput label="Vínculos cambio a lámina" accept=".csv" value={files.mapping} disabled={!!busy} description="CSV con canonical_id, field, sheet_id y sheet_revision." onChange={v=>{setGuide(null);change('mapping',v);}}/>
      {retentionReason&&<Alert severity="info" aria-live="polite"><Typography fontWeight={700}>Qué falta para conservar el expediente</Typography><Typography variant="body2">{retentionReason}</Typography></Alert>}
      {release?.state.session&&<Button variant="outlined" disabled={!!busy||!files.mapping||!release.hasUpstream(files)} onClick={()=>keepMapping()}>Conservar mapeo exacto en sesión</Button>}
      <Button variant={canRetain?'outlined':'contained'} size="large" disabled={!complete||!!busy||!sessionValid()} onClick={()=>run('build')}>Preparar expediente de cambio</Button>
      {release?.state.session&&<Button variant={canRetain?'contained':'outlined'} size="large" disabled={!complete||!!busy||!sessionValid()||!canRetain} onClick={()=>run('build',true)}>Preparar y conservar expediente exacto en sesión</Button>}
      {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    </Stack></Paper>
    {m&&<Stack spacing={2}>
      <Alert severity={m.status==='blocked'?'error':'warning'}>
        <Typography fontWeight={700}>{m.status==='blocked'?'Expediente bloqueado: faltan evidencias o hay discrepancias':'Evidencias conciliadas: falta revisar el contenido real de los planos'}</Typography>
        <Typography variant="body2">No existe aprobación automática. El expediente identifica exactamente qué tiene que comprobar el profesional.</Typography>
      </Alert>
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
        <Typography variant="h6">3. Estado de la revisión</Typography>
        <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
          <Chip label={m.counts.changes+(m.counts.changes===1?' cambio':' cambios')}/>
          <Chip color="info" label={m.counts.role_checks+(m.verification_boundaries?.native_dxf_source_output_bytes_rechecked?' dependencias documentales verificadas':' dependencias tabulares verificadas')}/>
          <Chip label={m.counts.metadata_matched_links+(m.counts.metadata_matched_links===1?' vínculo de metadatos coincide':' vínculos de metadatos coinciden')}/>
          <Chip color="warning" label={m.counts.drawing_content_reviewed+' planos revisados en contenido'}/>
          <Chip color={m.counts.blockers?'error':'default'} label={m.counts.blockers+' bloqueos'}/>
        </Stack>
        <Typography variant="body2">Aprobación tabular declarada: {m.approval.declared_by} · {m.approval.reference} (identidad no autenticada).</Typography>
        {m.blockers.map((b,i)=><Alert key={i} severity="error">{labels[b.reason]||b.reason}{b.canonical_id&&' '+b.canonical_id+' · '+b.field}{b.sheet_id&&' · '+b.sheet_id}{b.current_revision&&' · revisión actual '+b.current_revision}</Alert>)}
        {m.tabular_warnings?.length>0&&<Alert severity="warning">Los documentos conservan celdas originales que pueden interpretarse como fórmulas. Consulta advertencias detalladas en el expediente.</Alert>}
      </Stack></Paper>
      {m.cases.map(c=><Paper key={c.canonical_id+'-'+c.field} variant="outlined" sx={{p:2}}><Stack spacing={1.2}>
        <Typography fontWeight={700}>{c.canonical_id} · {c.field}</Typography>
        <Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{c.old} → <strong>{c.new}</strong> ({c.unit})</Typography>
        <Typography variant="overline" color="text.secondary">{c.native_dxf_attribute_status?'Dependencias documentales · relectura de copias y ATTRIB':'Dependencias tabulares · relectura de las copias'}</Typography>
        {c.native_dxf_attribute_status&&<Alert severity="info">Fuente y copia DXF de cierre verificadas byte por byte fuera de los textos ATTRIB autorizados. No equivale a revisión de contenido de las láminas vinculadas.</Alert>}
        {c.roles.map(r=><Typography key={r.role} variant="body2" sx={{overflowWrap:'anywhere'}}>{r.role} · {r.file} · {cellLocation(r)}: {r.observed} {r.observed_unit}</Typography>)}
        <Divider/>
        <Typography variant="overline" color="text.secondary">Láminas afectadas · revisión de contenido pendiente</Typography>
        {!c.sheet_links.length&&<Alert severity="error">Sin vínculo declarado.</Alert>}
        {c.sheet_links.map(l=><Paper key={l.sheet_id} variant="outlined" sx={{p:1.5,bgcolor:'#f8fafc'}}><Stack spacing={.5}>
          <Typography fontWeight={700}>{l.sheet_id} · REV {l.declared_revision}{l.discipline?' · '+l.discipline:''}</Typography>
          <Typography variant="body2">{labels[l.metadata_status]||l.metadata_status}</Typography>
          {l.evidence&&Object.entries(l.evidence).map(([fmt,e])=><Typography variant="body2" key={fmt} sx={{overflowWrap:'anywhere'}}>{fmt.toUpperCase()} · {e.filename||'archivo pendiente'} · {e.page?'página '+e.page:e.layout||''}</Typography>)}
          <Chip size="small" color="warning" label="Contenido del plano: no revisado" sx={{alignSelf:'flex-start'}}/>
          <Typography variant="body2" color="text.secondary">{l.next_action}</Typography>
        </Stack></Paper>)}
      </Stack></Paper>)}
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
        <Typography variant="h6">4. Expediente para revisión profesional</Typography>
        <Typography variant="body2">El JSON conserva las evidencias y hashes exactos. La lista CSV incluye una fila por vínculo, el archivo/página/layout y campos en blanco para responsable, decisión y referencia de evidencia. Completar la lista no equivale a firma ni aprobación.</Typography>
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
          <Button variant="contained" onClick={()=>download(report.manifest_json,'expediente-cambio.json','application/json')}>Descargar expediente JSON</Button>
          <Button variant="outlined" onClick={()=>download('\ufeff'+report.checklist_csv,'revision-planos.csv','text/csv;charset=utf-8')}>Descargar lista de revisión CSV</Button>
        </Stack>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Hash del expediente: {m.manifest_sha256}</Typography>
        {release?.state.session&&!retainedReport&&<><Button variant="outlined" disabled={!!busy||!release.hasLedgerFiles(files)||!sessionValid()} onClick={retainLedger}>Conservar este expediente original en sesión</Button>{retentionReason&&<Typography variant="body2" color="text.secondary">{retentionReason}</Typography>}</>}
        {retainedReport&&<Alert severity="info">Recibo original conservado solo en la memoria de esta sesión. SHA-256 del archivo: {retained.sha256}. No se adjuntó a ningún requisito.</Alert>}
        {retainedReport&&release.current().session?.kind==='project'&&<Button component={Link} to="/proyectos" variant="contained">Ir al proyecto y elegir requisito para adjuntar</Button>}
        {retainedReport&&release.current().session?.kind==='demo'&&<Typography variant="caption">Expediente sintético: no se puede adjuntar a un proyecto desde esta sesión de ejemplo.</Typography>}
      </Stack></Paper>
    </Stack>}
  </Stack>;
}
