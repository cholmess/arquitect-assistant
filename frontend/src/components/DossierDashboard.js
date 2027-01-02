import React,{useEffect,useRef,useState} from 'react';
import {Accordion,AccordionDetails,AccordionSummary,Alert,Box,Button,Checkbox,Dialog,DialogActions,DialogContent,DialogTitle,Divider,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import {finishMutation} from './awaitMutation';
import DeclaredName,{useSigned} from './DeclaredName';
import ReceiptAttachmentDialog from './ReceiptAttachmentDialog';
import Fold from './studio/Fold';
import {readableDate} from './StudioProjectRow';
import NativeProjectHandoffGuide from './NativeProjectHandoffGuide';
import ProjectWorkflowDispatcher from './ProjectWorkflowDispatcher';
import {useReleaseSession} from './ReleaseSession';
import RegisterIntake from './RegisterIntake';
import {approvedRegister} from './registerIntakeModel';
import {PHASES,DISCIPLINES,STATUS,TEMPLATES,editable,stats,groupStats,currentEvidence,addItem,editItem,addDiscipline,archiveItem,evidenceMetadata,attachEvidence,transition,exportEnvelope} from './dossierModel';

const pendingApplicability=i=>i.applicability==='conditional'&&!i.applicabilityDecision&&i.status!=='not_applicable'&&!i.archived;
const initialFilters=()=>({phase:'',discipline:'',status:'',required:'',search:'',applicability:''});
export function saveJSON(value,name){
 const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function SelectField({label,value,onChange,options,disabled=false,all}){
 return <TextField select fullWidth label={label} value={value} onChange={e=>onChange(e.target.value)} disabled={disabled} SelectProps={{native:true}} InputLabelProps={{shrink:true}}>
  {all&&<option value="">{all}</option>}{Object.entries(options).map(([k,v])=><option key={k} value={k}>{v}</option>)}
 </TextField>;
}
const blank={title:'',description:'',phase:'design',discipline:'other',required:true,owner:'',role:'',revision:'',dueDate:''};
function ItemDialog({item,open,onClose,onSave}){
 const [draft,setDraft]=useState(item?Object.fromEntries(editable.map(k=>[k,item[k]])):blank),[reason,setReason]=useState(''),[error,setError]=useState(''),[pending,setPending]=useState(false);
 const field=(k,v)=>setDraft(d=>({...d,[k]:v}));
 return <Dialog open={open} onClose={pending?undefined:onClose} fullWidth maxWidth="sm"><DialogTitle>{item?'Editar requisito':'Agregar requisito personalizado'}</DialogTitle><DialogContent><Stack spacing={2} sx={{pt:1}}>
  <TextField label="Nombre del requisito" value={draft.title} onChange={e=>field('title',e.target.value)} fullWidth/>
  <TextField label="Descripción / evidencia esperada" value={draft.description} onChange={e=>field('description',e.target.value)} multiline minRows={2}/>
  <Stack direction={{xs:'column',sm:'row'}} spacing={1}><SelectField label="Fase" value={draft.phase} onChange={v=>field('phase',v)} options={PHASES}/><SelectField label="Especialidad" value={draft.discipline} onChange={v=>field('discipline',v)} options={DISCIPLINES}/></Stack>
  <FormControlLabel control={<Checkbox checked={draft.required} onChange={e=>field('required',e.target.checked)}/>} label="Requerido en este expediente (declarado)"/>
  <TextField label="Responsable del requisito" value={draft.owner} onChange={e=>field('owner',e.target.value)}/>
  <TextField label="Rol / función" value={draft.role} onChange={e=>field('role',e.target.value)} placeholder="Arquitecto, especialista, coordinador…"/>
  <Stack direction={{xs:'column',sm:'row'}} spacing={1}><TextField fullWidth label="Revisión esperada" value={draft.revision} onChange={e=>field('revision',e.target.value)}/><TextField fullWidth type="date" label="Fecha objetivo del requisito" value={draft.dueDate} onChange={e=>field('dueDate',e.target.value)} InputLabelProps={{shrink:true}}/></Stack>
  {item&&<><Alert severity="info">Editar el requisito invalida su revisión/presentación registrada. Las evidencias previas y el historial se conservan.</Alert><TextField label="Motivo de edición" value={reason} onChange={e=>setReason(e.target.value)} multiline/></>}
  {error&&<Alert severity="error">{error}</Alert>}
 </Stack></DialogContent><DialogActions><Button onClick={onClose} disabled={pending}>Cancelar</Button><Button variant="contained" disabled={pending||!draft.title.trim()||(!!item&&!reason.trim())} onClick={()=>finishMutation(()=>onSave(draft,reason),onClose,e=>setError(e.message),setPending)}>Guardar requisito</Button></DialogActions></Dialog>;
}
const ACTIONS={applicable:'Confirmar aplicabilidad (condicional)',review_required:'Marcar corrección / revisión pendiente',reviewed:'Registrar revisión documental',submitted:'Registrar presentación',not_applicable:'Declarar que no aplica',reopen:'Reabrir requisito'};
function StatusDialog({item,actor,onClose,onSave,archive=false,applicabilityOnly=false,readOnly=false}){
 const pending=pendingApplicability(item);
 const [target,setTarget]=useState(archive?'archive':applicabilityOnly||pending?'':item.status==='not_applicable'?'reopen':item.status==='reviewed'?'submitted':item.status==='received'?'reviewed':'review_required'),[note,setNote]=useState(''),[declaredActor,setDeclaredActor]=useState(actor),[error,setError]=useState(''),[pendingCommit,setPendingCommit]=useState(false);
 const actions=applicabilityOnly?{applicable:'Aplica a este expediente',not_applicable:'No aplica a este expediente'}:item.applicability==='conditional'?ACTIONS:Object.fromEntries(Object.entries(ACTIONS).filter(([k])=>k!=='applicable'));
 return <Dialog open onClose={pendingCommit?undefined:onClose} fullWidth maxWidth="sm"><DialogTitle>{applicabilityOnly?'Decidir aplicabilidad':archive?'Archivar requisito personalizado':'Registrar estado documental'}</DialogTitle><DialogContent><Stack spacing={2} sx={{pt:1}}>
  <Typography fontWeight={600}>{item.title}</Typography>
  {applicabilityOnly&&<><Typography variant="body2">Estado actual: {STATUS[item.status]} · revisión {item.revision||'sin declarar'} · responsable {item.owner||'sin asignar'}.</Typography><Alert severity="info">Decide únicamente si este requisito corresponde al alcance declarado. La evidencia y el historial se conservan; no se registra revisión, presentación ni aprobación. Si necesitas editar responsable, revisión o alcance, hazlo antes de confirmar: una edición posterior vuelve a dejar la aplicabilidad pendiente.</Alert></>}
  <DeclaredName label="Nombre declarado para esta decisión" value={declaredActor} disabled={pendingCommit||readOnly} onChange={e=>setDeclaredActor(e.target.value)} helperText="Identidad no autenticada."/>
  {!archive&&<SelectField label={applicabilityOnly?'Decisión de aplicabilidad':'Acción documental'} value={target} disabled={pendingCommit||readOnly} onChange={v=>{setTarget(v);if(applicabilityOnly||pending)setNote('');}} options={actions} all={applicabilityOnly||pending?'Selecciona explícitamente':undefined}/>}
  <TextField label={target==='submitted'?'Referencia/comprobante de presentación':target==='not_applicable'?'Justificación de no aplicabilidad':target==='applicable'?'Justificación de aplicabilidad':'Nota o justificación'} multiline minRows={3} value={note} disabled={pendingCommit||readOnly} onChange={e=>setNote(e.target.value)}/>
  <Alert severity="warning">{target==='submitted'?'Presentado es una declaración local, no aceptación de la autoridad.':target==='reviewed'?'La revisión queda vinculada a la revisión y hashes actuales; no certifica geometría, normativa ni ingeniería.':target==='not_applicable'?'No aplica se excluye del denominador requerido sólo con esta razón explícita y nombre declarado. Se conservan las evidencias históricas.':target==='applicable'?'Confirmar aplicabilidad no revisa ni aprueba el documento; si ya se recibió evidencia, sigue recibida sin revisar.':applicabilityOnly?'Selecciona Aplica o No aplica y justifica tu decisión.':'Se conserva la evidencia y el historial previo.'}</Alert>

  {readOnly&&!pendingCommit&&<Alert severity="warning">La copia actual no admite cambios. Cancela y vuelve a abrir la decisión en una cartera vigente.</Alert>}{error&&<Alert severity="error">{error}</Alert>}
 </Stack></DialogContent><DialogActions><Button onClick={onClose} disabled={pendingCommit}>Cancelar</Button><Button variant="contained" disabled={pendingCommit||readOnly||!target||!declaredActor.trim()||!note.trim()} onClick={()=>finishMutation(()=>onSave(target,note,declaredActor.trim()),onClose,e=>setError(e.message),setPendingCommit)}>Confirmar registro</Button></DialogActions></Dialog>;
}
function Summary({items,onPending}){
 const s=stats(items),receivedPending=items.filter(i=>pendingApplicability(i)&&currentEvidence(i).length>0).length;
 return <Box className="studio-summary">
  <Box className="studio-summary-steps">{[['Recibidos','con evidencia vigente',s.received],['Revisados','según declaración',s.reviewed],['Presentados','según declaración',s.submitted]].map(([label,detail,n])=><Box key={label}>
   <Typography className="studio-summary-value">{n} <span>de {s.required}</span></Typography>
   <LinearProgress aria-label={label+' '+detail} variant="determinate" value={s.required?100*n/s.required:0}/>
   <Typography className="studio-project-meta"><strong>{label}</strong> {detail}</Typography>
  </Box>)}</Box>
  <Typography className="studio-project-meta">{[s.blocked+' con bloqueo o faltantes',s.pendingReview&&s.pendingReview+' recibidos por revisar',s.optional&&s.optional+' opcionales aparte',s.notApplicable&&s.notApplicable+' no aplican, con justificación'].filter(Boolean).join(' · ')}</Typography>
  {s.pendingApplicability>0&&<Box className="studio-applicability">
    <Typography variant="body2">Falta decidir si {s.pendingApplicability} {s.pendingApplicability===1?'requisito aplica':'requisitos aplican'}{receivedPending?'; '+receivedPending+' ya con evidencia vigente':''}. Recibir evidencia no decide el alcance.</Typography>
    <Button variant="outlined" size="small" onClick={onPending}>Ver decisiones de aplicabilidad pendientes ({s.pendingApplicability})</Button>
  </Box>}
 </Box>;
}
function GroupRows({title,items,field}){
 return <Paper variant="outlined" className="studio-group-rows"><Typography fontWeight={600}>{title}</Typography>{groupStats(items,field).map(s=><Box key={s.id} sx={{mt:1}}>
  <Stack direction="row" justifyContent="space-between" spacing={1}><Typography variant="body2">{s.label}</Typography><Typography variant="caption">{s.reviewed}/{s.required} revisados · {s.blocked} bloqueos</Typography></Stack>
  <LinearProgress variant="determinate" value={s.required?100*s.reviewed/s.required:0}/><Typography variant="caption" color="text.secondary">{s.received} recibidos · {s.submitted} presentados · {s.notApplicable} no aplican</Typography>
 </Box>)}</Paper>;
}
function ItemCard({item,actor,readOnly,busy,onEdit,onAttach,onReceipt,onStatus,onApplicability,onArchive,lastEvent,nativeReceived=false}){
 const current=currentEvidence(item),attachable=!!item.revision&&item.status!=='not_applicable';
 return <Paper component="section" id={'dossier-requirement-'+item.id} tabIndex={-1} aria-label={item.title} variant="outlined" className="studio-requirement" data-state={item.status} sx={{scrollMarginTop:12}}>
  <Stack spacing={1}>
   <Box className="studio-requirement-head">
    <Box sx={{minWidth:0}}><Typography component="h3" variant="subtitle1">{item.title}</Typography>{item.description&&<Typography variant="body2">{item.description}</Typography>}</Box>
    <Box className="studio-requirement-facts"><Typography variant="body2"><strong>{STATUS[item.status]}</strong>{!item.required&&' · Opcional'}{item.archived&&' · Archivado'}</Typography>
     {item.applicability==='conditional'&&item.status!=='not_applicable'&&<Typography variant="body2" className={item.applicabilityDecision?undefined:'studio-attention'}>{item.applicabilityDecision?'Aplicabilidad declarada':'Aplicabilidad por confirmar'}</Typography>}
     <Typography variant="body2" color="text.secondary">{item.dueDate?readableDate(item.dueDate):'Sin fecha'}</Typography></Box>
   </Box>
   {nativeReceived&&<Alert severity="info" role="status"><Typography fontWeight={700} variant="body2">{nativeReceived==='large_selected_native_draft'?'Recibo IFC parcial recibido · revisión humana pendiente':nativeReceived==='imported_order_native_delta'?'Recibo de delta nativo recibido · revisión humana pendiente':nativeReceived==='mixed_historical_current_review'?'Recibo de revisión histórica/actual recibido · revisión humana pendiente':'Recibo de borrador nativo recibido · revisión humana pendiente'}</Typography><Typography variant="body2">{nativeReceived==='mixed_historical_current_review'&&'Paquete seleccionado, no emisión actual: contrasta ambos originales, ZIP nativos y recibos de origen, comparación y plan de revisión exactos. Los miembros HISTORICAL no representan bytes actuales. '}{nativeReceived==='imported_order_native_delta'&&'Sólo láminas modificadas, no emisión completa; no se verificaron bytes de láminas anteriores. Conserva contrato base, orden, vista previa, ZIP delta y recibo exactos. '}{nativeReceived==='large_selected_native_draft'&&'Selección parcial de ocurrencias, no planta ni sistema completo; verifica por separado selección y omisiones en el plan y prueba geométrica. '}Comprueba en CAD/PDF los borradores y contrástalos con los originales, {nativeReceived==='imported_order_native_delta'?'la vista previa exacta':'el plan'} y el encargo: identidad/revisión, alcance, omisiones, geometría, etiquetas, viñeta e impresión. Al adjuntar el recibo no se releyeron esos archivos ni se comprobó su correspondencia con este requisito. {pendingApplicability(item)?(!item.owner?'Asigna el responsable en «Editar requisito» y después usa «Decidir aplicabilidad».':'Primero usa «Decidir aplicabilidad».'):!item.owner?'Asigna el responsable en «Editar requisito» antes de registrar la revisión.':'Después de comprobarlos, usa «Registrar estado» para declarar la revisión documental manual o dejar correcciones pendientes.'} No se ha registrado aprobación ni presentación.</Typography></Alert>}
   <Typography variant="body2" color="text.secondary">{[PHASES[item.phase],DISCIPLINES[item.discipline],item.sourceRef,(item.owner||'Sin responsable')+(item.role?', '+item.role:''),item.revision?'Revisión: '+item.revision:'Sin revisión'].filter(Boolean).join(' · ')}</Typography>
   {pendingApplicability(item)&&<Box className="studio-applicability">
    <Typography variant="body2"><strong>¿Aplica este requisito?</strong> {current.length?'Hay evidencia vigente, pero falta decidirlo. ':''}Decidirlo no revisa el contenido.{!item.owner?' Si ya conoces al responsable, asígnalo antes: editar el requisito reinicia esta decisión.':''}</Typography>
    <Button variant="outlined" size="small" disabled={readOnly||busy} onClick={onApplicability}>Decidir aplicabilidad</Button>
   </Box>}
   {item.applicabilityDecision&&<Typography variant="body2" color="info.main">Aplica: {item.applicabilityDecision.reason} · {item.applicabilityDecision.actor}</Typography>}
   {item.na&&<Alert severity="info">No aplica: {item.na.reason} · {item.na.actor}</Alert>}
   {item.review&&<Typography variant="body2" color="info.main">Revisión documental declarada: {item.review.actor} · {item.review.note}</Typography>}
   {item.submission&&<Typography variant="body2" color="info.main">Presentación declarada: {item.submission.reference} · {item.submission.actor}</Typography>}
   {item.status==='review_required'&&lastEvent&&<Alert severity="error">{lastEvent.details.summary}</Alert>}
   <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5} alignItems="center" className="studio-requirement-actions">
    <Button size="small" variant="text" disabled={readOnly||busy||!!item.archived} onClick={onEdit}>Editar requisito</Button>
    {attachable&&<><Button size="small" variant="text" component="label" disabled={readOnly||busy||!!item.archived||!item.revision||item.status==='not_applicable'}>Adjuntar evidencia<input hidden disabled={readOnly||busy||!!item.archived||!item.revision||item.status==='not_applicable'} type="file" aria-label={'Adjuntar evidencia '+item.title} onChange={e=>{const f=e.target.files[0];e.target.value='';if(f)onAttach(f);}}/></Button>
    <Button size="small" variant="text" disabled={readOnly||busy||!!item.archived||!item.revision||item.status==='not_applicable'} onClick={onReceipt}>Inspeccionar recibo JSON</Button></>}
    <Button size="small" variant="text" disabled={readOnly||busy||!!item.archived} onClick={onStatus}>Registrar estado</Button>
    {item.custom&&!item.archived&&<Button size="small" color="inherit" disabled={readOnly||busy} onClick={onArchive}>Archivar requisito</Button>}
    {!attachable&&!readOnly&&!item.archived&&<Typography variant="body2" color="text.secondary">{item.status==='not_applicable'?'Reabre el requisito para adjuntar evidencia.':'Declara su revisión en «Editar requisito» para adjuntar archivos.'}</Typography>}
   </Stack>
   {item.evidence.length>0&&<Accordion disableGutters><AccordionSummary expandIcon={<span aria-hidden="true">⌄</span>}><Typography variant="body2">{current.length} evidencia(s) vigente(s) · {item.evidence.length} registradas</Typography></AccordionSummary>
    <AccordionDetails><Stack spacing={1}>{item.evidence.map(e=><Paper key={e.revision+'-'+e.sha256} variant="outlined" sx={{p:1,minWidth:0}}>
     <Typography fontWeight={600} variant="body2" sx={{overflowWrap:'anywhere'}}>{e.name}</Typography><Typography variant="caption" display="block">{e.revision===item.revision?'Revisión actual':'Revisión anterior'} · {e.revision} · {e.bytes.toLocaleString()} bytes</Typography>
     <Typography variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>SHA-256: {e.sha256}</Typography>
    </Paper>)}</Stack></AccordionDetails></Accordion>}
  </Stack>
 </Paper>;
}
export default function DossierDashboard({dossier,onChange,actor='',onActorChange,readOnly=false,scopeReadOnly=readOnly,initialApplicabilityFilter=false,initialWorkPlanFocus=null}){
 const release=useReleaseSession(),signed=useSigned();
 const [filters,setFilters]=useState(()=>({...initialFilters(),applicability:initialApplicabilityFilter?'pending':''})),[edit,setEdit]=useState(null),[status,setStatus]=useState(null),[receipt,setReceipt]=useState(null),[intake,setIntake]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[discipline,setDiscipline]=useState(''),[historyCount,setHistoryCount]=useState(20),[pendingWorkFocus,setPendingWorkFocus]=useState(null),[nativeReceived,setNativeReceived]=useState(null);
 const ref=useRef(dossier),mounted=useRef(true),readOnlyRef=useRef(readOnly);ref.current=dossier;readOnlyRef.current=readOnly;
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 // Somebody else may have changed the same document while this form was open.
 const unchanged=(d,item)=>{if(JSON.stringify(d.items.find(i=>i.id===item.id))!==JSON.stringify(item))throw new Error('Este documento cambió mientras lo editabas. Cierra, revisa lo último y repite tu cambio.');return d;};
 const update=(f,expected=ref.current,beforeCommit=null)=>{
  if(!mounted.current||readOnlyRef.current||ref.current!==expected||expected.project.archivedAt)throw new Error('El expediente cambió o saliste de la vista. No se guardó el cambio.');
  const next=f(expected),result=onChange(next,expected,beforeCommit);
  const done=committed=>{if(mounted.current){ref.current=committed||next;setError('');}};
  if(result&&typeof result.then==='function')return result.then(done);done();
 };
 useEffect(()=>{if(receipt?.candidate&&!receipt.candidate.scopeCurrent()){setReceipt(null);setError('La sesión de entrega cambió. No se conservó el recibo anterior en este requisito.');}},[release,receipt]);
 const projectKey=d=>d.project.id+'|'+d.project.createdAt;
 function sessionLedger(d){
  const s=release?.current();
  return !d.project.archivedAt&&s?.session?.kind==='project'&&s.session.key===projectKey(d)?s.entries.ledger:null;
 }
 function openReceipt(item){
  const basis=ref.current,entry=sessionLedger(basis),ticket=release?.capture();
  let candidate=null;
  if(entry&&ticket?.id!=null){
   const scopeCurrent=()=>!!release.matches(ticket)&&sessionLedger(basis)?.file===entry.file;
   const isCurrent=()=>scopeCurrent()&&mounted.current&&!readOnlyRef.current&&ref.current===basis&&
    basis.items.some(i=>i===item&&!i.archived&&i.revision&&i.status!=='not_applicable');
   candidate=Object.freeze({file:entry.file,sha256:entry.sha256,manifestSha256:entry.manifestSha256,declaredStatus:entry.declaredStatus,
    scopeCurrent,isCurrent});
  }
  setReceipt({item,basis,candidate});
 }
 function receiptProjectCurrent(){return !!receipt&&mounted.current&&ref.current===receipt.basis&&!receipt.basis.project.archivedAt&&receipt.basis.items.some(i=>i===receipt.item&&!i.archived&&i.revision&&i.status!=='not_applicable');}
 function showNativeReceived(meta,kind){
  const d=ref.current;
  if(!mounted.current||!receipt||d.project.archivedAt||projectKey(d)!==projectKey(receipt.basis))return;
  const i=d.items.find(x=>x.id===receipt.item.id&&!x.archived&&x.status==='received'&&x.revision===receipt.item.revision&&x.revision===meta.revision&&currentEvidence(x).some(e=>e.sha256===meta.sha256&&e.bytes===meta.bytes));
  if(!i)return;
  setNativeReceived({project:projectKey(d),id:i.id,revision:i.revision,sha256:meta.sha256,bytes:meta.bytes,kind});
  setFilters(initialFilters());setPendingWorkFocus({id:i.id});
 }
 function attachReceipt(meta,candidate,agentGuard=null){
  if(!candidate){
   if(agentGuard&&(!receiptProjectCurrent()||!agentGuard()))throw new Error('El expediente o la selección del agente cambió; no se adjuntó.');
   return update(d=>attachEvidence(d,receipt.item.id,meta,actor),receipt.basis,agentGuard?()=>{if(!receiptProjectCurrent()||!agentGuard())throw new Error('El expediente o la selección del agente cambió antes del guardado; no se adjuntó.');}:null);
  }
  if(candidate!==receipt.candidate||!candidate.isCurrent()||meta.sha256!==candidate.sha256||meta.bytes!==candidate.file.size||meta.revision!==receipt.item.revision)
   throw new Error('La sesión, proyecto o revisión del requisito cambió. No se adjuntó.');
  // V2 rechecks the selected dossier and session immediately before the
  // Web Locks CAS write, not merely before its asynchronous validation.
  return update(d=>attachEvidence(d,receipt.item.id,meta,actor),receipt.basis,()=>{
   if(!candidate.scopeCurrent())throw new Error('La sesión del recibo cambió antes del guardado; no se adjuntó.');
  });
 }
 const active=dossier.items.filter(i=>!i.archived),readonly=readOnly||!!dossier.project.archivedAt,requirementsHeading=useRef(null),priorInitialFilter=useRef(initialApplicabilityFilter);
 function focusRequirements(){const node=requirementsHeading.current;node?.focus({preventScroll:true});node?.scrollIntoView?.({block:'start'});}
 function showPending(){setFilters({...initialFilters(),applicability:'pending'});focusRequirements();}
 useEffect(()=>{
  // A drill-down navigation prop changes while this same dashboard remains
  // mounted when the normal Checklist tab is pressed. Reset that route
  // filter, but do not overwrite the operator's own local filter on rerender.
  if(priorInitialFilter.current!==initialApplicabilityFilter){
   priorInitialFilter.current=initialApplicabilityFilter;
   setFilters({...initialFilters(),applicability:initialApplicabilityFilter?'pending':''});
  }
  if(initialApplicabilityFilter)focusRequirements();
 },[initialApplicabilityFilter]);
 const filtered=dossier.items.filter(i=>!i.archived&&(!filters.applicability||pendingApplicability(i))&&(!filters.phase||i.phase===filters.phase)&&(!filters.discipline||i.discipline===filters.discipline)&&(!filters.status||i.status===filters.status)&&(!filters.required||i.required===(filters.required==='required'))&&(!filters.search||[i.title,i.description,i.owner,i.role,i.revision].join(' ').toLowerCase().includes(filters.search.toLowerCase())));
 useEffect(()=>{
  if(initialWorkPlanFocus?.id&&ref.current.items.some(i=>i.id===initialWorkPlanFocus.id&&!i.archived)){
   setFilters(initialFilters());setPendingWorkFocus(initialWorkPlanFocus);
  }
 },[initialWorkPlanFocus]);
 useEffect(()=>{
  if(!pendingWorkFocus)return;
  const target=document.getElementById('dossier-requirement-'+pendingWorkFocus.id);
  if(target){target.focus({preventScroll:true});target.scrollIntoView?.({block:'start'});setPendingWorkFocus(null);}
 },[pendingWorkFocus,filtered]);
 // Prioritize the operator's actual next decision after received evidence;
 // preserve the source checklist sequence within each group.
 if(filters.applicability)filtered.sort((a,b)=>Number(currentEvidence(b).length>0)-Number(currentEvidence(a).length>0));
 const changeFilter=(k,v)=>setFilters(f=>({...f,[k]:v}));
 async function attach(id,file){
  setBusy(true);setError('');
  const expected=ref.current;
  try{const i=expected.items.find(x=>x.id===id);const e=await evidenceMetadata(file,i.revision);await update(d=>attachEvidence(d,id,e,actor),expected);}catch(e){if(mounted.current)setError(e.message);}
  finally{if(mounted.current)setBusy(false);}
 }
 async function exportFile(){setBusy(true);try{saveJSON(await exportEnvelope(ref.current),'dossier-'+dossier.project.id+'.json');}catch(e){setError(e.message);}finally{setBusy(false);}}
 const namedActor=typeof actor==='string'&&actor.trim()&&actor.trim().length<=120&&!/[\u0000-\u001f\u007f]/.test(actor);
 function importRegister(values,provenance,operations){
  if(readonly||busy||!namedActor||ref.current.project.archivedAt||ref.current.project.id!==dossier.project.id)throw new Error('El proyecto no admite importación o falta responsable declarado.');
  // Revalidate against the CURRENT dossier, not only the preview captured in
  // the child. Reduce into a temporary state and publish once; a failed row
  // cannot leave a partially imported checklist.
  return update(d=>{
   const checked=approvedRegister(provenance,provenance.approvedRecords,true,d.items,d.history);
   if(JSON.stringify(checked.values)!==JSON.stringify(values)||JSON.stringify(checked.operations)!==JSON.stringify(operations))throw new Error('La propuesta cambió; vuelve a revisar el registro.');
   return checked.operations.reduce((state,op)=>op.action==='add'?addItem(state,op.values,actor.trim()):editItem(state,op.id,op.values,actor.trim(),op.reason),d);
  });
 }
 const template=TEMPLATES[dossier.project.template];
 return <Stack spacing={2}>
  <Box component="section" className="studio-dossier-section" aria-label="Avance del proyecto"><Stack spacing={2}>
   <Typography component="h2" variant="h6" className="visually-hidden">Avance del proyecto</Typography>
   {readonly&&<Alert severity="info">{dossier.project.archivedAt?signed?'No se pueden registrar cambios ahora.':'Proyecto archivado. Restaura desde la cartera para editar.':signed?'Ahora sólo puedes leer esta lista.':'Cartera de sólo lectura o con operación pendiente. No se pueden registrar cambios en esta copia.'}</Alert>}
   <Summary items={dossier.items} onPending={showPending}/>
   {dossier.history[0]?.details?.data?.routeConfirmation&&<Alert severity="info">Alcance/ruta declarada al crear: {dossier.history[0].details.data.routeConfirmation.professional} · {dossier.history[0].details.data.routeConfirmation.reference} · Registrado por {dossier.history[0].actor} para {dossier.history[0].details.data.name}{dossier.history[0].details.data.code?' · código '+dossier.history[0].details.data.code:''} al {dossier.history[0].at.slice(0,10)}. No autentica ni certifica cumplimiento; si cambia el alcance, revisa el trámite. {(dossier.project.name!==dossier.history[0].details.data.name||dossier.project.code!==dossier.history[0].details.data.code)?'El nombre/código cambió desde la declaración inicial; confirma que sigue correspondiendo al mismo proyecto.':''}</Alert>}
   <Box>
    <Fold title="Avance por fase y especialidad"><Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',md:'minmax(0,1fr) minmax(0,1fr)'},gap:{xs:3,md:6}}}><GroupRows title="Por fase" items={dossier.items} field="phase"/><GroupRows title="Por especialidad" items={dossier.items} field="discipline"/></Box></Fold>
    <section aria-label="Elegir trabajo para este proyecto" className="fold-section"><Fold title="Herramientas para este proyecto" hint="Actualizar registros o producir desde IFC"><Stack spacing={2}><ProjectWorkflowDispatcher key={projectKey(dossier)} project={dossier.project} readOnly={readonly||busy} onReturn={focusRequirements}/><NativeProjectHandoffGuide/></Stack></Fold></section>
    <Fold title="Alcance y fuentes" hint={template.label}><Stack spacing={1.5}>
     <Typography variant="body2">{template.scope}</Typography>
     {!!template.sources.length&&<Stack direction="row" flexWrap="wrap" useFlexGap spacing={1}>{template.sources.map(([n,u])=><Button key={u} component="a" href={u} target="_blank" rel="noopener noreferrer" size="small" sx={{textTransform:'none'}}>{n}</Button>)}</Stack>}
     <Typography variant="body2" color="text.secondary">El avance cuenta los requeridos activos, incluidos los condicionales por confirmar; excluye opcionales y los que no aplican con justificación. Adjuntar un archivo sólo registra su SHA-256, nombre, revisión y tamaño: el contenido no se interpreta, no se almacena ni se envía.</Typography>
    </Stack></Fold>
   </Box>
   <Typography className="studio-project-meta">Son estados documentales declarados, no aprobación técnica ni legal.</Typography>
  </Stack></Box>
  <Box className="studio-dossier-section"><Stack spacing={2}>
   <Box className="studio-requirements-head"><Typography component="h2" variant="h6" ref={requirementsHeading} tabIndex={-1} sx={{scrollMarginTop:16}}>Requisitos y evidencias</Typography>
    <Button variant="contained" disabled={readonly||busy} onClick={()=>setEdit({item:null})}>Agregar requisito</Button></Box>
   <DeclaredName size="small" label="Tu nombre declarado" value={actor} onChange={e=>onActorChange?.(e.target.value)} disabled={busy} helperText="Se registra con cada decisión. No se autentica." sx={{maxWidth:380}}/>
   {filters.applicability&&<Alert severity="info" action={<Button color="inherit" size="small" onClick={()=>changeFilter('applicability','')}>Quitar filtro</Button>}>Mostrando requisitos con aplicabilidad pendiente, primero los que tienen evidencia vigente. Sólo es un filtro de consulta.</Alert>}
   {!readonly&&sessionLedger(dossier)&&<Alert severity="info">Expediente exacto disponible en la sesión de este proyecto. Elige el requisito y su revisión, indica tu nombre declarado, e inspecciona el recibo antes de adjuntarlo como recibido. No se ha asignado automáticamente.</Alert>}
   <Box className="studio-filters">
    <TextField label="Buscar requisito o responsable" value={filters.search} onChange={e=>changeFilter('search',e.target.value)} fullWidth/>
    <SelectField label="Filtrar fase" value={filters.phase} onChange={v=>changeFilter('phase',v)} options={PHASES} all="Todas"/>
    <SelectField label="Filtrar especialidad" value={filters.discipline} onChange={v=>changeFilter('discipline',v)} options={DISCIPLINES} all="Todas"/>
    <SelectField label="Filtrar estado" value={filters.status} onChange={v=>changeFilter('status',v)} options={STATUS} all="Todos"/>
    <SelectField label="Obligatoriedad" value={filters.required} onChange={v=>changeFilter('required',v)} options={{required:'Requeridos',optional:'Opcionales'}} all="Todos"/>
   </Box>
   <Typography variant="body2" color="text.secondary">{filtered.length===active.length?active.length+' requisitos':filtered.length+' de '+active.length+' requisitos'}{dossier.items.length>active.length?' · '+(dossier.items.length-active.length)+' archivados':''}</Typography>
   {busy&&<LinearProgress aria-label="Procesando evidencia"/>}{error&&<Alert severity="error">{error}</Alert>}
   {!filtered.length&&<Typography color="text.secondary">No hay requisitos con estos filtros.</Typography>}
   {filtered.map(i=><ItemCard key={i.id} item={i} actor={actor} busy={busy} readOnly={readonly} nativeReceived={!readonly&&nativeReceived?.project===projectKey(dossier)&&nativeReceived.id===i.id&&nativeReceived.revision===i.revision&&i.status==='received'&&currentEvidence(i).some(e=>e.sha256===nativeReceived.sha256&&e.bytes===nativeReceived.bytes)?(nativeReceived.kind||true):false} lastEvent={[...dossier.history].reverse().find(e=>e.itemId===i.id&&e.type==='status_changed')}
    onEdit={()=>setEdit({item:i})} onAttach={f=>attach(i.id,f)} onReceipt={()=>openReceipt(i)} onStatus={()=>setStatus({item:i,archive:false,basis:ref.current})} onApplicability={()=>setStatus({item:i,applicabilityOnly:true,basis:ref.current})} onArchive={()=>setStatus({item:i,archive:true,basis:ref.current})}/>)}
   <Box>
    <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1} alignItems="center" sx={{mb:2}}><Button variant="outlined" disabled={readonly||busy||!namedActor} onClick={()=>setIntake(true)}>Importar requisitos desde registro CSV</Button><Button variant="outlined" disabled={busy} onClick={exportFile}>Exportar proyecto JSON</Button>{!namedActor&&!readonly&&<Typography className="studio-project-meta">Para importar, escribe antes tu nombre declarado.</Typography>}</Stack>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1} sx={{maxWidth:620}}><SelectField label="Añadir especialidad al alcance" value={discipline} onChange={setDiscipline} options={Object.fromEntries(Object.entries(DISCIPLINES).filter(([id])=>!dossier.activeDisciplines.includes(id)))} all="Seleccionar especialidad" disabled={readonly||busy}/><Button variant="outlined" disabled={!discipline||readonly||busy} onClick={()=>finishMutation(()=>update(d=>addDiscipline(d,discipline,actor)),()=>setDiscipline(''),e=>setError(e.message),setBusy)}>Añadir especialidad</Button></Stack>
   </Box>
  </Stack></Box>
  <Fold title={(signed?'Historial de la lista (':'Historial local (')+dossier.history.length+' eventos)'}><Stack spacing={1}>
   {[...dossier.history].reverse().slice(0,historyCount).map(e=><Box key={e.seq} sx={{p:1,borderBottom:'1px solid',borderColor:'divider'}}><Typography variant="body2" fontWeight={600}>{e.details.summary}</Typography><Typography variant="caption" color="text.secondary">#{e.seq} · {new Date(e.at).toLocaleString()} · {e.actor}{e.itemId?' · '+e.itemId:''}</Typography><Typography component="pre" variant="caption" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',m:0}}>{JSON.stringify(e.details.data)}</Typography></Box>)}
   {dossier.history.length>historyCount&&<Button onClick={()=>setHistoryCount(n=>n+50)}>Ver más eventos</Button>}
   <Typography variant="caption">{signed?'Lo anterior a la oficina conserva los nombres que se escribieron en el navegador. Todo va incluido en la exportación.':'Historial local no autenticado, incluido completo en la exportación.'}</Typography>
  </Stack></Fold>
  {edit&&<ItemDialog key={edit.item?.id||'new'} item={edit.item} open onClose={()=>setEdit(null)} onSave={(values,reason)=>update(d=>edit.item?editItem(unchanged(d,edit.item),edit.item.id,values,actor,reason):addItem(d,values,actor))}/>}
  {intake&&<Dialog open onClose={()=>setIntake(false)} fullWidth maxWidth="lg"><DialogTitle>Registro documental externo</DialogTitle><DialogContent><RegisterIntake existingItems={dossier.items} existingHistory={dossier.history} onImport={importRegister}/></DialogContent><DialogActions><Button onClick={()=>setIntake(false)}>Cerrar importación</Button></DialogActions></Dialog>}
  {receipt&&<ReceiptAttachmentDialog key={receipt.basis.project.createdAt+'-'+receipt.item.id+'-'+receipt.item.revision} item={receipt.item} project={receipt.basis.project} sessionReceipt={receipt.candidate} projectScopeCurrent={receiptProjectCurrent} projectReadOnly={readonly} projectScopeReadOnly={scopeReadOnly||!!dossier.project.archivedAt} onClose={()=>setReceipt(null)} onAttach={attachReceipt} onNativeReceived={showNativeReceived}/>}
  {status&&<StatusDialog key={status.item.id+'-'+status.archive+'-'+status.applicabilityOnly} item={status.item} actor={actor} archive={status.archive} applicabilityOnly={status.applicabilityOnly} readOnly={readonly||status.basis!==ref.current} onClose={()=>setStatus(null)} onSave={(target,note,declared)=>{const result=update(d=>target==='archive'?archiveItem(d,status.item.id,declared,note):transition(d,status.item.id,target,declared,note),status.basis,()=>{
    if(!mounted.current||ref.current!==status.basis)throw new Error('El expediente cambió antes del guardado. No se registró la decisión.');
   });if(result&&typeof result.then==='function')return result.then(()=>{if(mounted.current)onActorChange?.(declared);});onActorChange?.(declared);}}/>}
 </Stack>;
}
