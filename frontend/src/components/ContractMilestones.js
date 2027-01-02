import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,Chip,Divider,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,TextField,Typography} from '@mui/material';
import {itemState,localCivilDate,civilDay,DEADLINE_LABELS} from './dossierReportModel';
import DeclaredName,{useSigned} from './DeclaredName';
import {readFile} from './dossierModel';
import {resolveMilestoneWitnesses} from './workspaceV2Storage';
import {createMilestoneRegister,addMilestone,deriveMilestones,applyMilestoneCursorFreshness,deriveMilestonesWithSessionAnchors,milestoneSessionAnchor,appendMilestoneEvent,exportMilestoneRegister,importMilestoneRegister,declaredReceipt,receiptFromFile,
  MAX_MILESTONES,MAX_SELECTED,MAX_RECEIPT_BYTES,MAX_REGISTER_BYTES,milestoneReportHTML} from './contractMilestoneModel';

const STATUS={accepted_declared:'Aceptación externa declarada vigente',external_decision_not_accepted:'Decisión externa sin aceptación plena',submission_declared:'Presentación del hito declarada',review_ready:'Preparado documentalmente',not_ready:'No preparado'};
const TYPES={readiness:'Registro de preparación documental',submission:'Presentación del hito',decision:'Decisión externa declarada'};
const DECISIONS={accepted:'Aceptado según recibo declarado',conditional:'Condicional / parcial (no aceptación plena)',not_accepted:'No aceptado'};
const emptyDef=(actor='')=>({name:'',dueDate:'',contractRef:'',itemIds:[],actor,note:''});
const emptyEvent=(actor='')=>({kind:'readiness',actor,note:'',declaredDate:'',externalParty:'',reference:'',decision:'',receiptHash:'',receipt:null,confirm:false});
const stamp=()=>new Date().toISOString();
const newId=()=>globalThis.crypto?.randomUUID?.()||'milestone-'+Date.now()+'-'+Math.random().toString(36).slice(2,10);
function Hash({label,value}){return <Typography variant="caption" sx={{overflowWrap:'anywhere'}} display="block">{label}: {value}</Typography>;}
function saveJSON(envelope){
  const url=URL.createObjectURL(new Blob([JSON.stringify(envelope)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='hitos-contractuales.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function MilestoneSummary({row}){
  const c=row.counts;
  return <Stack spacing={1}>
    <Chip label={STATUS[row.status]} color={row.externallyAcceptedDeclaredCurrent?'success':row.readyNow?'info':'warning'} variant="outlined" sx={{alignSelf:'flex-start'}}/>
    <Typography variant="caption">Fecha declarada: {row.dueDate} · {DEADLINE_LABELS[row.deadline.state]} · ref. {row.contractRef}</Typography>
    <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr 1fr',sm:'repeat(4,1fr)'},gap:1}}>
      {[['Ítems seleccionados',c.total],['Evidencia vigente',c.present],['Revisión documental vigente',c.reviewReady],['Presentados en checklist',c.submitted]].map(([label,n])=><Box key={label} sx={{border:'1px solid',borderColor:'divider',borderRadius:1,p:1}}>
        <Typography fontWeight={700}>{n}/{c.total}</Typography><Typography variant="caption">{label}</Typography>
      </Box>)}
    </Box>
    <Typography variant="body2">Preparación registrada vigente: {row.readinessRecordedCurrent?'sí':'no'} · Presentación declarada vigente: {row.submissionDeclaredCurrent?'sí':'no'} · Aceptación externa declarada vigente: {row.externallyAcceptedDeclaredCurrent?'sí':'no'}</Typography>
    {row.initialSnapshotChanged&&<Typography variant="caption" color="text.secondary">La instantánea inicial de alcance/versiones difiere del expediente actual; se conservó sin reescribir.</Typography>}
    {(row.staleReadiness||row.staleSubmission||row.staleExternalDecision)&&<Alert severity="warning">Referencias anteriores desactualizadas: {[
      row.staleReadiness?'preparación':null,row.staleSubmission?'presentación':null,row.staleExternalDecision?'decisión externa':null].filter(Boolean).join(', ')}. El registro histórico se conserva; se necesita declarar nuevamente el hito sobre las versiones vigentes.</Alert>}
    {c.unavailable>0&&<Alert severity="warning">{c.unavailable} ítems seleccionados dejaron de ser requeridos activos. No se reduce automáticamente el alcance contractual.</Alert>}
    {row.latestDecision&&<Typography variant="caption">Última decisión histórica: {DECISIONS[row.latestDecision]} · {row.decisionCurrent?'referencia vigente':'referencia desactualizada'}.</Typography>}
  </Stack>;
}
function RegisterHistory({row}){
  if(!row.history.length)return <Typography variant="body2" color="text.secondary">Sin declaraciones registradas.</Typography>;
  return <Stack spacing={1}>{row.history.map(e=><Paper key={e.eventSha256} variant="outlined" sx={{p:1}}>
    <Typography variant="subtitle2">#{e.seq} · {TYPES[e.kind]} · {e.stageMatches?'versión/etapa coincide':'referencia de versión desactualizada'} · {e.latestForStage?'última declaración de etapa':'declaración histórica anterior'}</Typography>
    <Typography variant="body2">{e.actor} · {e.recordedAt} · {e.note}</Typography>
    {e.declaredDate&&<Typography variant="caption" display="block">Fecha declarada {e.declaredDate} · {e.externalParty} · ref. {e.reference}</Typography>}
    {e.decision&&<Typography variant="caption" display="block">{DECISIONS[e.decision]}</Typography>}
    {e.receipt&&<><Typography variant="caption" display="block">Recibo: {e.receipt.source==='file_hashed_in_browser'?e.receipt.name+' · bytes leídos localmente':'SHA aportado; bytes no leídos'}</Typography><Hash label="SHA recibo" value={e.receipt.sha256}/></>}
    <Hash label="SHA instantánea histórica" value={e.snapshotSha256}/><Hash label="SHA evento" value={e.eventSha256}/>
  </Paper>)}</Stack>;
}
export default function ContractMilestones({dossier,asOf,initialRegister=null,initialAnchors={},onRegisterChange=null,durable=false,externalBusy=false,cursorFreshness=[],focusMilestoneId=null}){
  const cutoff=asOf||localCivilDate(),signed=useSigned();
  const [register,setRegister]=useState(()=>initialRegister?.project?.id===dossier.project.id&&initialRegister?.project?.createdAt===dossier.project.createdAt?initialRegister:createMilestoneRegister(dossier)),[derived,setDerived]=useState([]),[selected,setSelected]=useState(null),
    [form,setForm]=useState(()=>emptyDef(signed)),[entry,setEntry]=useState(()=>emptyEvent(signed)),[search,setSearch]=useState(''),[busy,setBusy]=useState(false),
    [anchors,setAnchors]=useState(initialAnchors),[calculating,setCalculating]=useState(false),[hashing,setHashing]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[migrationActor,setMigrationActor]=useState(signed),[migrationNote,setMigrationNote]=useState('');
  const source=useRef(dossier),registerRef=useRef(register),anchorsRef=useRef(anchors),receiptGeneration=useRef(0),mounted=useRef(true);
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;receiptGeneration.current++;};},[]);
  source.current=dossier;registerRef.current=register;anchorsRef.current=anchors;
  const belongs=register.project.id===dossier.project.id&&register.project.createdAt===dossier.project.createdAt;
  useEffect(()=>{
    if(!belongs){receiptGeneration.current++;setHashing(false);setRegister(createMilestoneRegister(dossier));setAnchors({});setSelected(null);setForm(emptyDef(signed));setEntry(emptyEvent(signed));setDerived([]);setNotice('');setError('');}
  },[belongs,dossier]);
  useEffect(()=>{
    let active=true;setDerived([]);setCalculating(true);
    if(!belongs||civilDay(cutoff)===null){setCalculating(false);return()=>{active=false;};}
    (durable?deriveMilestones(register,dossier,cutoff):deriveMilestonesWithSessionAnchors(register,dossier,cutoff,anchors)).then(rows=>{if(active){setDerived(rows);setCalculating(false);}}).catch(e=>{if(active){setError(e.message);setCalculating(false);}});
    return()=>{active=false;};
  },[register,dossier,cutoff,belongs,anchors,durable]);
  const visibleDerived=durable?derived.map(r=>applyMilestoneCursorFreshness(r,cursorFreshness.find(f=>f.id===r.id))):derived;
  const row=visibleDerived.find(r=>r.id===selected);
  const focusHandled=useRef(null);
  useEffect(()=>{if(focusMilestoneId&&focusHandled.current!==focusMilestoneId&&visibleDerived.some(r=>r.id===focusMilestoneId)){focusHandled.current=focusMilestoneId;setSelected(focusMilestoneId);setEntry(emptyEvent(signed));}},[focusMilestoneId,visibleDerived]);
  useEffect(()=>{if(selected&&selected===focusMilestoneId){const target=document.getElementById('milestone-detail-'+selected);target?.focus();target?.scrollIntoView?.({block:'nearest'});}},[selected,focusMilestoneId]);
  const candidates=dossier.items.filter(i=>itemState(i,civilDay(cutoff)===null?'2000-01-01':cutoff).counted);
  const filtered=candidates.filter(i=>[i.title,i.id,i.discipline,i.owner].join(' ').toLocaleLowerCase().includes(search.toLocaleLowerCase()));
  const projectArchived=Boolean(dossier.project.archivedAt);
  function resetError(){setError('');setNotice('');}
  function changeForm(patch){setForm(v=>({...v,...patch}));resetError();}
  function changeEntry(patch){setEntry(v=>({...v,...patch,confirm:patch.confirm===true}));resetError();}
  function select(id){setSelected(id);setEntry(emptyEvent(signed));receiptGeneration.current++;setHashing(false);resetError();}
  async function operation(fn,message,journal=null,newEventId=null,newInitialId=null){
    if(externalBusy)return null;resetError();setBusy(true);
    const currentDossier=source.current,currentRegister=registerRef.current,currentAnchors=anchorsRef.current;
    try{
      const next=await fn(currentRegister,currentDossier);
      let nextAnchors=currentAnchors;
      if(!durable&&newEventId){const m=next.milestones.find(x=>x.id===newEventId),a=await milestoneSessionAnchor(currentDossier,newEventId,m.events.at(-1));nextAnchors={...currentAnchors,[a.key]:{seq:a.seq,historySha256:a.historySha256}};}
      if(!durable&&newInitialId){const m=next.milestones.find(x=>x.id===newInitialId),a=await milestoneSessionAnchor(currentDossier,newInitialId,{eventSha256:m.initialSnapshot.snapshotSha256,snapshot:m.initialSnapshot});nextAnchors={...currentAnchors,[newInitialId+'|initial']:{seq:a.seq,historySha256:a.historySha256}};}
      if(!mounted.current||source.current!==currentDossier||registerRef.current!==currentRegister||anchorsRef.current!==currentAnchors)throw new Error('El expediente o registro cambió durante la operación. Vuelve a revisar el hito.');
      const result=onRegisterChange?.(next,journal?await journal(next,currentDossier):null,nextAnchors),committed=result&&typeof result.then==='function'?await result:result;
      const saved=durable?committed:next;if(!saved)throw new Error('No se guardó el registro.');if(!mounted.current)return null;setRegister(saved);setAnchors(nextAnchors);setNotice(message);return saved;
    }catch(e){setError(e.message);return null;}finally{setBusy(false);}
  }
  async function create(){
    const id=newId(),definition={...form,id,recordedAt:stamp()};
    const {actor,recordedAt,note,...payload}=definition;
    const next=await operation((r,d)=>addMilestone(r,d,definition),signed?'Hito guardado en la oficina.':durable?'Hito guardado en cartera v2.':'Hito creado con instantánea inicial. Exporta el registro para conservarlo.',()=>({kind:'milestone_add',actor,at:recordedAt,note,payload}),null,id);
    if(next){setForm(emptyDef(signed));setSelected(id);setEntry(emptyEvent(signed));}
  }
  async function fileReceipt(file){
    if(!file)return;
    const generation=++receiptGeneration.current;setHashing(true);changeEntry({receipt:null,receiptHash:''});
    try{const receipt=await receiptFromFile(file);if(generation===receiptGeneration.current)setEntry(v=>({...v,receipt,receiptHash:'',confirm:false}));}
    catch(e){if(generation===receiptGeneration.current)setError(e.message);}
    finally{if(generation===receiptGeneration.current)setHashing(false);}
  }
  function setKind(kind){receiptGeneration.current++;setHashing(false);setEntry({...emptyEvent(signed),kind,actor:entry.actor});resetError();}
  async function record(){
    let receipt=null;
    try{receipt=entry.receipt||(entry.receiptHash.trim()?declaredReceipt(entry.receiptHash.trim()):null);}catch(e){setError(e.message);return;}
    const stage=entry.kind==='readiness';
    const input={kind:entry.kind,recordedAt:stamp(),actor:entry.actor,note:entry.note,declaredDate:stage?null:entry.declaredDate,
      externalParty:stage?null:entry.externalParty,reference:stage?null:entry.reference,receipt:stage?null:receipt,decision:entry.kind==='decision'?entry.decision:null};
    const {actor,recordedAt,note,...payload}=input;
    const next=await operation((r,d)=>appendMilestoneEvent(r,d,selected,input),signed?'Declaración guardada en la oficina.':durable?'Declaración guardada en el historial v2.':'Declaración agregada sin reescribir el historial. Exporta el registro.',()=>({kind:'milestone_append',actor,at:recordedAt,note,payload:{id:selected,...payload}}),selected);
    if(next)setEntry({...emptyEvent(signed),actor:entry.actor});
  }
  async function exportFile(){
    resetError();setBusy(true);const d=source.current;try{const envelope=await exportMilestoneRegister(register);if(source.current!==d)throw new Error('El expediente cambió durante la exportación.');saveJSON(envelope);setNotice('Registro portable descargado. No contiene bytes de archivos.');}catch(e){setError(e.message);}finally{setBusy(false);}
  }
  function exportReport(){
    try{
      const html=milestoneReportHTML(register,visibleDerived,cutoff,dossier.project.name);
      const url=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}));
      const a=document.createElement('a');a.href=url;a.download='informe-hitos-contractuales.html';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(e){setError(e.message);}
  }
  async function importFile(file){
    if(!file)return;
    if(durable&&(!migrationActor.trim()||!migrationNote.trim()||register.milestones.length)){setError('Para traer un registro, parte de un registro vacío e identifica responsable/justificación.');return;}
    if(file.size>MAX_REGISTER_BYTES){setError('Registro supera 4 MB.');return;}
    const next=await operation(async(r,d)=>importMilestoneRegister(await readFile(file,true),d,r),durable?'Registro migrado con testigos históricos exactos.':'Registro de hitos importado. Declaraciones sin testigo de esta sesión permanecen históricas.',durable?async(r,d)=>({kind:'milestones_migrate',actor:migrationActor.trim(),note:migrationNote.trim(),at:stamp(),payload:{legacyRegister:r,witnesses:await resolveMilestoneWitnesses(r,d)}}):null);
    if(next){setSelected(next.milestones[0]?.id||null);setEntry(emptyEvent(signed));}
  }
  const invalidSelected=form.itemIds.filter(id=>!candidates.some(i=>i.id===id));
  const canCreate=invalidSelected.length===0&&belongs&&!projectArchived&&!busy&&!externalBusy&&form.name.trim()&&civilDay(form.dueDate)!==null&&form.contractRef.trim()&&form.actor.trim()&&form.note.trim()&&form.itemIds.length>0&&register.milestones.length<MAX_MILESTONES;
  const allowed=entry.kind==='readiness'?row?.readyNow:entry.kind==='submission'?row?.itemsSubmittedNow&&row?.readinessRecordedCurrent:row?.submissionDeclaredCurrent;
  const receiptOK=Boolean(entry.receipt)||/^[a-f0-9]{64}$/.test(entry.receiptHash.trim());
  const canRecord=belongs&&!projectArchived&&!busy&&!externalBusy&&!calculating&&!hashing&&allowed&&entry.actor.trim()&&entry.note.trim()&&entry.confirm&&
    (entry.kind==='readiness'||(civilDay(entry.declaredDate)!==null&&entry.externalParty.trim()&&entry.reference.trim()))&&
    (!entry.receiptHash.trim()||receiptOK)&&(entry.kind!=='decision'||(entry.decision&&receiptOK));
  if(!belongs)return <Alert severity="info">Abriendo registro del expediente actual.</Alert>;
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Hitos contractuales por entregable</Typography>
    <Typography color="text.secondary" variant="body2">Define los paquetes exigidos por tu contrato, con fecha y requisitos explícitos. Distingue evidencia recibida, preparación documental, presentación y respuesta externa declarada.</Typography>
    <Alert severity="warning">No calcula avance físico, valor ganado, pago, factura ni aceptación autenticada. Sólo conserva declaraciones y hashes. {signed?'Se guarda en el proyecto de la oficina. La vigencia exige que los documentos no hayan cambiado desde la declaración.':durable?'Registro guardado en la cartera local v2. La vigencia requiere tanto coincidencia de instantánea como historial documental vigente. Exporta la cartera completa para respaldo.':'Declaraciones importadas sin testigo histórico son antecedentes, no vigencia actual. Registro portable separado del expediente: sólo memoria de esta sesión. Exporta antes de recargar, cerrar o navegar fuera del workspace.'}</Alert>
    {projectArchived&&<Alert severity="info">Expediente archivado: consulta/exporta sin crear nuevas declaraciones.</Alert>}
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
      <Button disabled={busy||!register.milestones.length} variant="outlined" onClick={exportFile}>Exportar registro de hitos JSON</Button>
      <Button disabled={busy||calculating||!visibleDerived.length} variant="outlined" onClick={exportReport}>Descargar informe de hitos HTML imprimible</Button>
      <Button disabled={busy||externalBusy||projectArchived||durable&&(!migrationActor.trim()||!migrationNote.trim()||register.milestones.length>0)} component="label" variant="outlined">Importar registro de hitos<input hidden disabled={busy||externalBusy||projectArchived||durable&&(!migrationActor.trim()||!migrationNote.trim()||register.milestones.length>0)} type="file" accept=".json" aria-label="Importar registro de hitos" onChange={e=>{const f=e.target.files[0];e.target.value='';importFile(f);}}/></Button>
    </Stack>
    {durable&&!register.milestones.length&&<Stack spacing={1}><DeclaredName label="Responsable de migración de hitos" value={migrationActor} onChange={e=>setMigrationActor(e.target.value)} disabled={externalBusy||busy||projectArchived}/><TextField label="Justificación de migración de hitos" value={migrationNote} onChange={e=>setMigrationNote(e.target.value)} disabled={externalBusy||busy||projectArchived}/><Typography variant="caption">Si el registro no tiene testigos históricos únicos, no se migra; conserva su JSON original por separado.</Typography></Stack>}
    {error&&<Alert severity="error">{error}</Alert>}{notice&&<Alert severity="info">{notice}</Alert>}{(busy||calculating)&&<LinearProgress/>}
    <Typography variant="subtitle2">Hitos definidos ({register.milestones.length}/{MAX_MILESTONES}) · corte {cutoff}</Typography>
    {!register.milestones.length&&<Typography variant="body2" color="text.secondary">No hay hitos declarados. No se presume calendario ni esquema de pagos universal.</Typography>}
    <Stack spacing={1}>
      {visibleDerived.map(r=><Paper key={r.id} variant="outlined" sx={{p:1.5}}>
        <Stack spacing={1}><Stack direction="row" alignItems="center" justifyContent="space-between"><Typography fontWeight={700}>{r.name}</Typography><Button size="small" aria-pressed={selected===r.id} onClick={()=>select(r.id)}>Ver hito</Button></Stack><MilestoneSummary row={r}/></Stack>
      </Paper>)}
    </Stack>
    {row&&<Paper variant="outlined" id={'milestone-detail-'+row.id} tabIndex={-1} sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{row.name} · detalle</Typography><Hash label="SHA instantánea vigente" value={row.currentSnapshotSha256}/>
      <TableContainer component={Paper} variant="outlined"><Table size="small"><TableHead><TableRow>{['Documento','Vigente','Revisión','Presentación','Pendiente'].map(h=><TableCell key={h}>{h}</TableCell>)}</TableRow></TableHead>
        <TableBody>{row.counts.rows.map(i=><TableRow key={i.id}><TableCell>{i.title}</TableCell><TableCell>{i.present?'Sí':'No'}</TableCell><TableCell>{i.ready?'Sí':'No'}</TableCell><TableCell>{i.submitted?'Sí':'No'}</TableCell><TableCell>{i.reason||'—'}</TableCell></TableRow>)}</TableBody>
      </Table></TableContainer>
      <Divider/><Typography variant="subtitle2">Agregar declaración (no modifica checklist)</Typography>
      <TextField select label="Etapa del hito" value={entry.kind} disabled={busy||projectArchived} onChange={e=>setKind(e.target.value)}>
        {Object.entries(TYPES).map(([k,v])=><MenuItem key={k} value={k}>{v}</MenuItem>)}
      </TextField>
      {!allowed&&<Alert severity="warning">{entry.kind==='readiness'?'Todos los ítems deben tener revisión documental vigente y aplicabilidad definida.':entry.kind==='submission'?'Todos los ítems deben estar presentados en el checklist y existir una preparación registrada vigente.':'Primero registra una presentación vigente del hito.'}</Alert>}
      <DeclaredName label="Responsable que declara" value={entry.actor} disabled={busy||projectArchived} onChange={e=>changeEntry({actor:e.target.value})} inputProps={{maxLength:120}}/>
      <TextField label="Nota de declaración del hito" value={entry.note} disabled={busy||projectArchived} onChange={e=>changeEntry({note:e.target.value})} inputProps={{maxLength:1000}} multiline/>
      {entry.kind!=='readiness'&&<Stack spacing={1}>
        <TextField label="Fecha declarada de presentación o respuesta" type="date" InputLabelProps={{shrink:true}} value={entry.declaredDate} disabled={busy||projectArchived} onChange={e=>changeEntry({declaredDate:e.target.value})}/>
        <TextField label="Mandante / destinatario declarado" value={entry.externalParty} disabled={busy||projectArchived} onChange={e=>changeEntry({externalParty:e.target.value})} inputProps={{maxLength:160}}/>
        <TextField label="Referencia de transmittal o acta" value={entry.reference} disabled={busy||projectArchived} onChange={e=>changeEntry({reference:e.target.value})} inputProps={{maxLength:250}}/>
        {entry.kind==='decision'&&<TextField select label="Resultado externo declarado" value={entry.decision} disabled={busy||projectArchived} onChange={e=>changeEntry({decision:e.target.value})}>{Object.entries(DECISIONS).map(([k,v])=><MenuItem key={k} value={k}>{v}</MenuItem>)}</TextField>}
        <Button component="label" variant="outlined" disabled={busy||projectArchived||hashing}>Leer hash de recibo{entry.kind==='decision'?' (requerido, o SHA aportado)':' (opcional)'}<input hidden type="file" aria-label="Archivo de recibo de hito" onChange={e=>{const f=e.target.files[0];e.target.value='';fileReceipt(f);}}/></Button>
        {hashing&&<LinearProgress/>}{entry.receipt&&<><Typography variant="caption">Archivo leído localmente: {entry.receipt.name} · {entry.receipt.bytes} bytes</Typography><Hash label="SHA recibo" value={entry.receipt.sha256}/></>}
        <TextField label="O SHA-256 de recibo declarado" value={entry.receiptHash} disabled={busy||projectArchived||hashing} onChange={e=>{receiptGeneration.current++;changeEntry({receiptHash:e.target.value,receipt:null});}} inputProps={{maxLength:64}} helperText={'Máximo archivo '+MAX_RECEIPT_BYTES/1024**2+' MB. No se guarda ni se interpreta el recibo; un SHA aportado no prueba sus bytes.'}/>
      </Stack>}
      <FormControlLabel control={<Checkbox checked={entry.confirm} disabled={busy||projectArchived} onChange={e=>changeEntry({confirm:e.target.checked})}/>} label="Declaro esta etapa y su referencia sobre los entregables/versiones vigentes; no es verificación de aceptación por el mandante."/>
      <Button variant="contained" disabled={!canRecord} onClick={record}>Registrar declaración del hito</Button>
      <Divider/><Typography variant="subtitle2">Historial inmutable de declaraciones</Typography><RegisterHistory row={row}/>
    </Stack></Paper>}
    <Divider/><Typography variant="subtitle2">Definir nuevo hito contractual</Typography>
    <Typography variant="caption">Si cambia contrato, fecha o conjunto de entregables, crea un nuevo hito identificado; el anterior permanece en el historial.</Typography>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
      <TextField fullWidth label="Nombre del hito" value={form.name} disabled={busy||projectArchived} onChange={e=>changeForm({name:e.target.value})} inputProps={{maxLength:180}}/>
      <TextField label="Fecha contractual declarada" type="date" InputLabelProps={{shrink:true}} value={form.dueDate} disabled={busy||projectArchived} onChange={e=>changeForm({dueDate:e.target.value})}/>
    </Stack>
    <TextField label="Referencia contractual explícita" value={form.contractRef} disabled={busy||projectArchived} onChange={e=>changeForm({contractRef:e.target.value})} inputProps={{maxLength:250}}/>
    <DeclaredName label="Responsable que define el hito" value={form.actor} disabled={busy||projectArchived} onChange={e=>changeForm({actor:e.target.value})} inputProps={{maxLength:120}}/>
    <TextField label="Justificación del alcance del hito" value={form.note} disabled={busy||projectArchived} onChange={e=>changeForm({note:e.target.value})} inputProps={{maxLength:1000}} multiline/>
    <TextField label="Buscar requisitos del expediente" value={search} disabled={busy||projectArchived} onChange={e=>setSearch(e.target.value)}/>
    <Typography variant="caption">{form.itemIds.length}/{MAX_SELECTED} requeridos seleccionados explícitamente. No se incluyen opcionales/N/A/archivados automáticamente.</Typography>
    <Box sx={{maxHeight:280,overflowY:'auto',border:'1px solid',borderColor:'divider',p:1}}>
      {!filtered.length&&<Typography variant="body2">Sin requisitos en esta búsqueda.</Typography>}
      {filtered.map(i=><FormControlLabel key={i.id} sx={{display:'block'}} control={<Checkbox checked={form.itemIds.includes(i.id)} disabled={busy||projectArchived||(!form.itemIds.includes(i.id)&&form.itemIds.length>=MAX_SELECTED)} onChange={e=>changeForm({itemIds:e.target.checked?[...form.itemIds,i.id]:form.itemIds.filter(id=>id!==i.id)})}/>} label={i.title+' · '+(i.revision||'Sin revisión')+' · '+(i.owner||'Sin responsable')}/>)}
    </Box>
    {invalidSelected.length>0&&<Alert severity="warning">Ítems seleccionados ya no requeridos activos: {invalidSelected.join(', ')}. Revisa el alcance antes de crear. <Button size="small" onClick={()=>changeForm({itemIds:form.itemIds.filter(id=>!invalidSelected.includes(id))})}>Quitar selección inválida</Button></Alert>}
    <Button variant="contained" disabled={!canCreate} onClick={create}>Crear hito con alcance y versiones</Button>
  </Stack></Paper>;
}
