import {useReleaseSession} from './ReleaseSession';
import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,Chip,Dialog,DialogActions,DialogContent,DialogTitle,FormControlLabel,LinearProgress,Paper,Stack,Switch,TextField,Typography} from '@mui/material';
import {Link,useLocation,useNavigate} from 'react-router-dom';
import {plusEnabled,validatePlusDraft,createFromPlus} from './plusProjectDraft';
import PlusProjectDraftBanner from './PlusProjectDraftBanner';
import {finishMutation} from './awaitMutation';
import WorkspaceV2Local from './WorkspaceV2Local';
import ProjectDeliveryPlan from './ProjectDeliveryPlan';
import WorkspaceImportButton from './WorkspaceImportButton';
import WorkspaceV2RestoreDialog from './WorkspaceV2RestoreDialog';
import {V2_LOCAL_KEY} from './workspaceExtensionsModel';
import {prepareLocalV2Migration,activateLocalV2,hasWorkspaceLock} from './workspaceV2Storage';
import DossierDashboard,{saveJSON} from './DossierDashboard';
import ExampleProjectOnboarding from './ExampleProjectOnboarding';
import ContractMilestones from './ContractMilestones';
import DossierDependencies from './DossierDependencies';
import ServerWorkspaceSync from './ServerWorkspaceSync';
import {commitRemoteWorkspace} from './workspaceLocalApply';
import {deriveProject,localCivilDate} from './dossierReportModel';
import {TEMPLATES,STATUS,requiresRouteConfirmation,emptyWorkspace,readLocalWorkspace,writeLocalWorkspace,LOCAL_KEY,MAX_IMPORT,WORKSPACE_SCHEMA,SCHEMA,editProject,setProjectArchived,saveProject,selectProject,deleteProject,exportWorkspace,importWorkspace,importEnvelope,readFile,validateWorkspace} from './dossierModel';

function ProjectDialog({project,actor,onClose,onSave,initialDraft=null}){
 const [draft,setDraft]=useState(project?{name:project.name,code:project.code,owner:project.owner,dueDate:project.dueDate,template:project.template}:{name:initialDraft?.name||'',code:'',owner:'',dueDate:'',template:initialDraft?'prospect_feasibility':'technical_delivery'}),[reason,setReason]=useState(''),[error,setError]=useState(''),[pending,setPending]=useState(false);
 const [route,setRoute]=useState({confirmed:false,professional:'',reference:''}),[declaredActor,setDeclaredActor]=useState(actor||'');
 const needsRoute=!project&&requiresRouteConfirmation(draft.template);
 const patch=(k,v)=>{if(k==='template')setRoute({confirmed:false,professional:'',reference:''});else if(!project)setRoute(r=>({...r,confirmed:false}));setDraft(d=>({...d,[k]:v}));};
 return <Dialog open onClose={pending?undefined:onClose} fullWidth maxWidth="sm"><DialogTitle>{project?'Editar proyecto':'Crear proyecto'}</DialogTitle><DialogContent><Stack spacing={2} sx={{pt:1}}>
  <TextField label="Nombre del proyecto" value={draft.name} onChange={e=>patch('name',e.target.value)} fullWidth/>
  <TextField label="Código del proyecto" value={draft.code} onChange={e=>patch('code',e.target.value)}/>
  <TextField label="Responsable del proyecto" value={draft.owner} onChange={e=>patch('owner',e.target.value)}/>
  <TextField type="date" label="Fecha objetivo del proyecto" value={draft.dueDate} onChange={e=>patch('dueDate',e.target.value)} InputLabelProps={{shrink:true}}/>
  <TextField select label="Plantilla documental inicial" value={draft.template} onChange={e=>patch('template',e.target.value)} SelectProps={{native:true}} InputLabelProps={{shrink:true}} disabled={!!project}>{Object.entries(TEMPLATES).map(([k,t])=><option key={k} value={k}>{t.label}</option>)}</TextField>
  <Alert severity="info">{TEMPLATES[draft.template].scope}</Alert>
  {needsRoute&&<>
   <Alert severity="warning">Esta es una plantilla documental orientativa; no determina el trámite ni acredita cumplimiento. Confirma el alcance o la ruta con un profesional competente antes de crearla.</Alert>
   <TextField label="Profesional que confirmó el alcance o trámite" value={route.professional} onChange={e=>setRoute(r=>({...r,professional:e.target.value,confirmed:false}))} inputProps={{maxLength:120}}/>
   <TextField label="Referencia y fundamento de confirmación" value={route.reference} onChange={e=>setRoute(r=>({...r,reference:e.target.value,confirmed:false}))} helperText="Fecha, informe, alcance y versión revisada; identidad y referencia declaradas, no verificadas." multiline inputProps={{maxLength:1000}}/>
   <TextField label="Nombre declarado de quien registra" value={declaredActor} onChange={e=>{setDeclaredActor(e.target.value);setRoute(r=>({...r,confirmed:false}));}} inputProps={{maxLength:120}}/>
   <FormControlLabel control={<Checkbox checked={route.confirmed} onChange={e=>setRoute(r=>({...r,confirmed:e.target.checked}))}/>} label="Confirmo que el profesional indicado determinó este alcance o trámite para este proyecto."/>
  </>}
  {project&&<TextField label="Motivo de edición del proyecto" value={reason} onChange={e=>setReason(e.target.value)} multiline/>}
  {error&&<Alert severity="error">{error}</Alert>}
 </Stack></DialogContent><DialogActions><Button onClick={onClose} disabled={pending}>Cancelar</Button><Button variant="contained" disabled={pending||!draft.name.trim()||(!!project&&!reason.trim())||(needsRoute&&(!route.confirmed||!route.professional.trim()||!route.reference.trim()||!declaredActor.trim()))} onClick={()=>finishMutation(()=>onSave(needsRoute?{...draft,routeConfirmation:{confirmed:true,professional:route.professional.trim(),reference:route.reference.trim()}}:draft,reason,needsRoute?declaredActor.trim():actor),onClose,e=>setError(e.message),setPending)}>{project?'Guardar proyecto':'Crear proyecto'}</Button></DialogActions></Dialog>;
}
function LifeDialog({kind,project,actor,onClose,onConfirm,durable=false,memoryOnly=false}){
 const [text,setText]=useState(''),[declaredActor,setDeclaredActor]=useState(actor),[error,setError]=useState(''),[pending,setPending]=useState(false);
 const del=kind==='delete',archive=kind==='archive';
 const deleteLabel=memoryOnly?'Eliminar solo de esta vista':durable?'Eliminar de cartera v2':'Eliminar de cartera local';
 const deleteScope=memoryOnly?'Elimina los metadatos, evidencias e historial del proyecto solo de esta vista en memoria; no modifica la copia guardada previa. Si existe, el proyecto podría reaparecer al recargar. También descarta sus registros de dependencias e hitos de esta sesión.':durable?'Elimina los metadatos, evidencias e historial del proyecto de la cartera v2 activa, incluidas dependencias e hitos. La copia histórica v1 permanece independiente.':'Elimina los metadatos, evidencias e historial del proyecto de la cartera local activa y descarta sus registros de dependencias e hitos de esta sesión. Si el guardado falla, el proyecto permanece visible.';
 return <Dialog open onClose={pending?undefined:onClose} fullWidth maxWidth="sm"><DialogTitle>{del?'Eliminar proyecto local':archive?'Archivar proyecto':'Restaurar proyecto'}</DialogTitle><DialogContent><Stack spacing={1.5} sx={{pt:1}}>
  <Typography fontWeight={700}>{project.name}</Typography>
  <Alert severity={del?'error':'warning'}>{del?deleteScope+' No elimina archivos fuente, respaldos exportados ni copias de otros perfiles o servidores. Exporta antes si necesitas conservarlos.':archive?'Archivar conserva checklist, evidencias e historial y deja el proyecto en modo lectura.':'Restaurar reactiva la edición del checklist y sus evidencias.'}</Alert>
  {!del&&<TextField label="Nombre declarado para esta decisión" value={declaredActor} onChange={e=>setDeclaredActor(e.target.value)} helperText="Identidad no autenticada."/>}
  <TextField label={del?'Escribe el nombre exacto para eliminar':'Motivo de '+(archive?'archivo':'restauración')} value={text} onChange={e=>setText(e.target.value)} multiline={!del}/>
  {error&&<Alert severity="error">{error}</Alert>}
 </Stack></DialogContent><DialogActions><Button onClick={onClose} disabled={pending}>Cancelar</Button><Button variant="contained" color={del?'error':'primary'} disabled={pending||(del?text!==project.name:!declaredActor.trim()||!text.trim())} onClick={()=>finishMutation(()=>onConfirm(text,declaredActor.trim()),onClose,e=>setError(e.message),setPending)}>{del?deleteLabel:archive?'Confirmar archivo':'Confirmar restauración'}</Button></DialogActions></Dialog>;
}
function ProjectCard({d,onOpen,onEdit,onLife}){
 const report=deriveProject(d,localCivilDate()),s=report.summary,date=report.nextMilestone,p=d.project;
 return <Paper component="section" aria-label={p.name} variant="outlined" sx={{p:2,minWidth:0}}><Stack spacing={1.2}>
  <Stack direction="row" justifyContent="space-between" alignItems="flex-start" spacing={1}><Box sx={{minWidth:0}}><Typography variant="h6" sx={{overflowWrap:'anywhere'}}>{p.name}</Typography><Typography variant="body2" color="text.secondary">{p.code||'Sin código'} · {TEMPLATES[p.template].label}</Typography></Box><Chip size="small" color={p.archivedAt?'default':'info'} label={p.archivedAt?'Archivado':'Activo'}/></Stack>
  <Typography variant="body2">{p.owner?'Responsable: '+p.owner:'Sin responsable asignado'}</Typography>
  <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}><Chip size="small" color={s.blockers?'error':'default'} label={s.blockers+' bloqueos / faltantes'}/><Chip size="small" label={s.requiredByStatus.received+' por revisar'}/><Chip size="small" label={s.notApplicable+' N/A'}/></Stack>
  <Stack direction="row" justifyContent="space-between"><Typography variant="body2">Revisados documentales</Typography><Typography variant="body2" fontWeight={700}>{s.reviewed}/{s.required}</Typography></Stack><LinearProgress variant="determinate" value={s.required?100*s.reviewed/s.required:0}/>
  <Typography variant="body2" color="text.secondary">{s.present} recibidos · {s.submitted} presentados</Typography>
  <Typography variant="body2">{date?'Próxima fecha: '+date.date+' · '+date.title:'Sin próximo hito fechado'}</Typography>
  <Typography variant="caption" color="text.secondary">{report.overdueMilestones.length} hitos vencidos · {s.openWithoutDate} requeridos pendientes sin fecha · {s.pendingRequiredApplicability} requeridos sin aplicabilidad confirmada</Typography>
  <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
   <Button variant="contained" size="small" onClick={onOpen}>Abrir proyecto</Button>
   {!p.archivedAt&&<Button size="small" onClick={onEdit}>Editar</Button>}
   <Button size="small" onClick={()=>onLife(p.archivedAt?'restore':'archive')}>{p.archivedAt?'Restaurar':'Archivar'}</Button>
   <Button size="small" color="error" onClick={()=>onLife('delete')}>Eliminar</Button>
  </Stack>
 </Stack></Paper>;
}
function initial(){
 try{const present=globalThis.localStorage.getItem(LOCAL_KEY)!==null;return {workspace:readLocalWorkspace(),saved:present,persist:true,error:''};}
 catch(e){return {workspace:emptyWorkspace(),saved:false,persist:false,error:'No se pudo leer la cartera local. No se sobrescribirá automáticamente. '+e.message};}
}
function LegacyProjectWorkspace({ProjectReporting=null,PortfolioReporting=null,onActivateV2,plusDraft=null,onDismissPlus}){
 const release=useReleaseSession();
 const [loaded]=useState(initial),[w,setW]=useState(loaded.workspace),[persist,setPersist]=useState(loaded.persist),[actor,setActor]=useState(''),[error,setError]=useState(loaded.error),[conflict,setConflict]=useState(!!loaded.error),[busy,setBusy]=useState(false),[editing,setEditing]=useState(null),[life,setLife]=useState(null),[confirm,setConfirm]=useState(null),[tab,setTab]=useState('checklist'),[checklistFocus,setChecklistFocus]=useState(null),[workPlanFocus,setWorkPlanFocus]=useState(null),[showArchive,setShowArchive]=useState(false),[migration,setMigration]=useState(null),[migrationActor,setMigrationActor]=useState(''),[migrationError,setMigrationError]=useState(''),[backupDownloaded,setBackupDownloaded]=useState(false),[acceptMigration,setAcceptMigration]=useState(false),[acceptUnmigrated,setAcceptUnmigrated]=useState(false),[v2External,setV2External]=useState(false),[restoreDialog,setRestoreDialog]=useState(null);
 const ref=useRef(w),savedRef=useRef(loaded.saved?loaded.workspace:null),mounted=useRef(true),flags=useRef({persist,conflict,busy}),externalV2=useRef(false),migrationLock=useRef(false);
 const milestoneSession=useRef(new Map()),milestoneAnchorSession=useRef(new Map()),milestoneVisited=useRef(new Set()),dependencySession=useRef(new Map()),dependencyVisited=useRef(new Set());
 const projectKey=d=>d.project.id+'|'+d.project.createdAt;
 ref.current=w;flags.current={persist,conflict,busy};
 useEffect(()=>{mounted.current=true;const listener=e=>{if((e.key===V2_LOCAL_KEY||e.key===null)&&globalThis.localStorage.getItem(V2_LOCAL_KEY)!==null){externalV2.current=true;setV2External(true);flags.current.conflict=true;setConflict(true);setError('Otra pestaña activó la cartera v2. Recarga para abrirla; la v1 no se modifica.');}else if(e.key===LOCAL_KEY||e.key===null){flags.current.conflict=true;setConflict(true);setError('Otra pestaña cambió la cartera local. No se sobrescribirá; exporta tu estado actual y recarga la copia guardada.');}};window.addEventListener('storage',listener);return()=>{mounted.current=false;window.removeEventListener('storage',listener);};},[]);
 function commit(next,{strict=false,context='ejemplo'}={}){
  const current=flags.current;
  let v2Present=false;try{v2Present=globalThis.localStorage.getItem(V2_LOCAL_KEY)!==null;}catch{}
  if(externalV2.current||v2Present)throw new Error('Ya existe cartera v2. Recarga; esta vista v1 no escribe cambios.');
  if(strict){
   if(!mounted.current||current.conflict||current.busy)throw new Error(context==='ejemplo'?'La cartera local cambió o está ocupada. No se creó el ejemplo.':'La cartera local cambió o está ocupada. No se guardó el cambio.');
   validateWorkspace(next);
  }
  // Keep a separate expected on-disk basis; never refresh it from storage
  // just before writing, because that would erase a stale tab's conflict.
  if(current.persist&&!current.conflict){
   try{writeLocalWorkspace(next,globalThis.localStorage,savedRef.current);savedRef.current=next;setError('');}
   catch(e){flags.current.conflict=true;setConflict(true);
    if(strict){setError((context==='ejemplo'?'No se guardó la nueva ficha':'No se guardó el cambio')+'; la cartera visible permanece intacta. '+e.message);throw new Error((context==='ejemplo'?'No se creó el ejemplo':'No se guardó el cambio')+': la copia local cambió o no pudo guardarse. '+e.message);}
    setError('Cambios sólo en memoria: no se pudo guardar localmente. '+e.message+' Exporta antes de cerrar.');
   }
  }else if(current.persist&&current.conflict)setError('Cambios sólo en memoria por conflicto de almacenamiento. Exporta o recarga la copia guardada.');
  const liveKeys=new Set(next.projects.map(projectKey));
  for(const key of milestoneSession.current.keys())if(!liveKeys.has(key))milestoneSession.current.delete(key);
  for(const key of milestoneAnchorSession.current.keys())if(!liveKeys.has(key))milestoneAnchorSession.current.delete(key);
  for(const key of milestoneVisited.current)if(!liveKeys.has(key))milestoneVisited.current.delete(key);
  for(const key of dependencySession.current.keys())if(!liveKeys.has(key))dependencySession.current.delete(key);
  for(const key of dependencyVisited.current)if(!liveKeys.has(key))dependencyVisited.current.delete(key);
  ref.current=next;setW(next);
 }
 function replaceFromRemote(next,expected){
  // Unlike normal local edits, a remote replacement must not even change
  // in-memory state if the saved snapshot has become stale or invalid.
  if(!mounted.current||flags.current.busy||ref.current.selectedId!==null||externalV2.current||globalThis.localStorage.getItem(V2_LOCAL_KEY)!==null)throw new Error('La cartera cambió o está ocupada; no se reemplazó.');
  try{commitRemoteWorkspace({current:ref.current,expected,next,storage:globalThis.localStorage,saved:savedRef.current,persist:flags.current.persist,conflict:flags.current.conflict});}
  catch(e){flags.current.conflict=true;setConflict(true);setError(e.message);throw e;}
  const liveKeys=new Set(next.projects.map(projectKey));
  for(const key of milestoneSession.current.keys())if(!liveKeys.has(key))milestoneSession.current.delete(key);
  for(const key of milestoneAnchorSession.current.keys())if(!liveKeys.has(key))milestoneAnchorSession.current.delete(key);
  for(const key of milestoneVisited.current)if(!liveKeys.has(key))milestoneVisited.current.delete(key);
  dependencySession.current.clear();dependencyVisited.current.clear();
  savedRef.current=next;ref.current=next;setW(next);setError('');setTab('checklist');return true;
 }
 const selected=w.projects.find(d=>d.project.id===w.selectedId),active=w.projects.filter(p=>!p.project.archivedAt),archived=w.projects.filter(p=>p.project.archivedAt);
 // v1 opt-out/conflict is a component-local session, not a persistent
 // project. Explicitly warn before workflow navigation or page unload.
 const hasUnsavedMemory=()=> (!flags.current.persist||flags.current.conflict)&&ref.current!==savedRef.current;
 useEffect(()=>{
  if(!hasUnsavedMemory())return;
  const unload=e=>{e.preventDefault();e.returnValue='';};
  const routeClick=e=>{
   if(!hasUnsavedMemory()||e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
   const link=e.target?.closest?.('a[href]');
   if(!link||link.hasAttribute('download')||link.target&&link.target!=='_self')return;
   let url;try{url=new URL(link.href,window.location.href);}catch{return;}
   if(url.origin!==window.location.origin||url.pathname===window.location.pathname)return;
   if(!window.confirm('Hay cambios sólo en memoria. Salir de Proyectos los descarta. Exporta el JSON o reactiva el guardado antes de salir. ¿Salir sin guardar estos cambios?')){
    e.preventDefault();e.stopPropagation();
   }
  };
  // Capture also the global navigation sidebar, not just local links.
  window.addEventListener('beforeunload',unload);document.addEventListener('click',routeClick,true);
  return()=>{window.removeEventListener('beforeunload',unload);document.removeEventListener('click',routeClick,true);};
 },[w,persist,conflict]);

 useEffect(()=>{release?.projectSelection(selected||null,{persisted:persist,conflict});},[release,selected,persist,conflict]);
 const open=id=>{setWorkPlanFocus(null);setChecklistFocus(null);setTab('checklist');commit(selectProject(ref.current,id));};
 const openApplicability=(id,createdAt)=>{
  const d=ref.current.projects.find(p=>p.project.id===id&&p.project.createdAt===createdAt&&!p.project.archivedAt);
  if(!d){setError('El proyecto de estas decisiones cambió. Vuelve a consultar la cartera.');return;}
  // Explicit navigation through existing project selection; no requirement
  // state is changed until the operator records a separate decision.
  try{if(ref.current.selectedId!==id)commit(selectProject(ref.current,id));}
  catch(e){setError(e.message);return;}
  setWorkPlanFocus(null);setChecklistFocus(projectKey(d));setTab('checklist');
 };
 const update=(d,expected=null)=>{
  if(!mounted.current)throw new Error('Saliste del expediente; no se guardó el cambio.');
  const current=ref.current.projects.find(p=>projectKey(p)===projectKey(d));
  if(expected&&(current!==expected||ref.current.selectedId!==expected.project.id))throw new Error('El expediente cambió durante la operación.');
  // Ordinary asynchronous checklist updates must never recreate a deleted
  // project or pull the user back to a different selected project.
  if(!current)throw new Error('El proyecto ya no está en la cartera; no se aplicó el cambio.');
  commit(saveProject(ref.current,d,{select:ref.current.selectedId===d.project.id}),{strict:!!expected,context:'cambio'});
 };
 const create=d=>commit(saveProject(ref.current,d,{select:true}));
 const createExample=(next,expected)=>{
  if(!mounted.current||ref.current!==expected||ref.current.selectedId!==null)
   throw new Error('La cartera cambió o saliste de la vista. No se creó el ejemplo; vuelve a intentar.');
  commit(next,{strict:true});setTab('checklist');
 };
 const requestClear=()=>{try{setConfirm({kind:'clear',expectedRaw:globalThis.localStorage.getItem(LOCAL_KEY)});}catch(e){setError(e.message);}};
 async function exportAll(){setBusy(true);try{saveJSON(await exportWorkspace(ref.current),'cartera-proyectos.json');}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function importFile(file){
  if(!file)return;setBusy(true);
  try{
   if(file.size>MAX_IMPORT)throw new Error('La importación no puede superar 8 MB.');
   const text=await readFile(file,true),head=JSON.parse(text);
   if(head.schema===WORKSPACE_SCHEMA)setConfirm({kind:'importWorkspace',candidate:await importWorkspace(text)});
   else if(head.schema===SCHEMA)setConfirm({kind:'importProject',candidate:await importEnvelope(text)});
   else throw new Error('Selecciona un JSON exportado de proyecto o cartera.');
  }catch(e){setError(e.message);}finally{setBusy(false);}
 }
 function finishConfirm(){
  const c=confirm;try{
   if(externalV2.current||globalThis.localStorage.getItem(V2_LOCAL_KEY)!==null)throw new Error('Ya existe cartera v2. Recarga para abrirla; la copia v1 no se modifica.');
   if(c.kind==='importWorkspace'){dependencySession.current.clear();dependencyVisited.current.clear();commit(c.candidate);setTab('checklist');}
   else if(c.kind==='importProject'){const next=saveProject(ref.current,c.candidate,{replaceExisting:true});for(const key of dependencySession.current.keys())if(key.startsWith(c.candidate.project.id+'|'))dependencySession.current.delete(key);for(const key of dependencyVisited.current)if(key.startsWith(c.candidate.project.id+'|'))dependencyVisited.current.delete(key);commit(next);setTab('checklist');}
   else if(c.kind==='reload'){
    const exists=globalThis.localStorage.getItem(LOCAL_KEY)!==null,next=readLocalWorkspace();
    dependencySession.current.clear();dependencyVisited.current.clear();
    savedRef.current=exists?next:null;ref.current=next;setW(next);flags.current={...flags.current,persist:true,conflict:false};setConflict(false);setError('');setPersist(true);setTab('checklist');
   }else if(c.kind==='disable'){
    // Stop writing without erasing another tab's stored records.
    flags.current.persist=false;setPersist(false);setError('Guardado local desactivado. El estado actual permanece en memoria; la copia previa guardada no se elimina.');
   }else if(c.kind==='clear'){
    if(globalThis.localStorage.getItem(LOCAL_KEY)!==c.expectedRaw)throw new Error('La copia local cambió desde que abriste esta confirmación. No se eliminó. Revisa y confirma de nuevo.');
    globalThis.localStorage.removeItem(LOCAL_KEY);savedRef.current=null;flags.current={...flags.current,persist:false,conflict:false};setPersist(false);setConflict(false);setError('Copia local eliminada. El estado en memoria se conserva; exporta si quieres conservarlo.');
   }else if(c.kind==='enable'){
    const raw=globalThis.localStorage.getItem(LOCAL_KEY);
    if(raw!==null&&conflict)throw new Error('Recarga o elimina la copia local explícitamente antes de volver a guardar.');
    writeLocalWorkspace(ref.current,globalThis.localStorage,savedRef.current);savedRef.current=ref.current;flags.current={...flags.current,persist:true,conflict:false};setPersist(true);setConflict(false);setError('');
   }
   setConfirm(null);
  }catch(e){setError(e.message);setConfirm(null);}
 }
 function lifeAction(kind,d){setLife({kind,d});}
 function confirmLife(text,declaredActor){
  const {kind,d}=life,current=ref.current.projects.find(p=>p.project.id===d.project.id);
  if(!current||projectKey(current)!==projectKey(d))throw new Error('El proyecto cambió desde que abriste esta confirmación. Vuelve a revisar.');
  if(kind==='delete')commit(deleteProject(ref.current,current.project.id,text),{strict:flags.current.persist,context:'cambio'});
  else {commit(saveProject(ref.current,setProjectArchived(current,kind==='archive',declaredActor,text),{select:false}));setActor(declaredActor);}
 }
 async function prepareMigration(){
  if(busy||conflict||!persist||v2External||!hasWorkspaceLock())return;
  const expected=ref.current,expectedRaw=globalThis.localStorage.getItem(LOCAL_KEY),graphBasis=new Map(dependencySession.current),milestoneBasis=new Map(milestoneSession.current),anchorBasis=new Map(milestoneAnchorSession.current);
  setBusy(true);setMigrationError('');
  try{
   const result=await prepareLocalV2Migration(expected,graphBasis,milestoneBasis,migrationActor.trim(),anchorBasis);
   if(!mounted.current||ref.current!==expected||flags.current.conflict||globalThis.localStorage.getItem(LOCAL_KEY)!==expectedRaw)throw new Error('La base de cartera cambió durante la preparación.');
   setMigration({expected,expectedRaw,graphBasis,milestoneBasis,anchorBasis,...result});setBackupDownloaded(false);setAcceptMigration(false);setAcceptUnmigrated(false);
  }catch(e){setMigrationError(e.message);}finally{setBusy(false);}
 }
 const sameSession=(live,basis)=>live.size===basis.size&&[...basis].every(([k,v])=>live.get(k)===v);
 function cancelMigration(){migrationLock.current=false;setMigration(null);}
 function startRestoreV2(){
  if(busy||conflict||!persist||!hasWorkspaceLock()||migrationLock.current)return;
  try{
   const expectedV1Raw=globalThis.localStorage.getItem(LOCAL_KEY),expectedV2Raw=globalThis.localStorage.getItem(V2_LOCAL_KEY),expected=ref.current;
   if(expectedV2Raw!==null)throw new Error('Ya existe una cartera v2. Recarga para abrirla.');
   if(dependencySession.current.size||milestoneSession.current.size)throw new Error('Hay registros de sesión sin migrar. Exporta y migra la cartera actual, o restaura el respaldo en otro perfil de navegador.');
   if(expectedV1Raw!==null&&savedRef.current!==expected||expectedV1Raw===null&&expected.projects.length)throw new Error('La cartera v1 no está guardada exactamente. Guarda o exporta antes de restaurar.');
   migrationLock.current=true;setRestoreDialog({expectedV1Raw,expectedV2Raw,expected});
  }catch(e){setError(e.message);}
 }
 function cancelRestoreV2(){migrationLock.current=false;setRestoreDialog(null);}
 async function activateMigration(){
  const m=migration;if(!m?.body||busy||!backupDownloaded||!acceptMigration||m.unmigrated.length&&!acceptUnmigrated)return;
  setBusy(true);setMigrationError('');
  try{
   const saved=await activateLocalV2(m.body,m.expectedRaw,{beforeWrite:()=>{if(!mounted.current||ref.current!==m.expected||flags.current.conflict||externalV2.current||!sameSession(dependencySession.current,m.graphBasis)||!sameSession(milestoneSession.current,m.milestoneBasis)||!sameSession(milestoneAnchorSession.current,m.anchorBasis))throw new Error('La cartera cambió; no se activó v2.');}});
   onActivateV2(saved);
  }catch(e){setMigrationError(e.message);}finally{if(mounted.current)setBusy(false);}
 }
 const confirmText={importWorkspace:'Reemplaza esta cartera local por la importada (hash y esquema comprobados). También descarta los grafos de dependencias de esta sesión. Exporta los registros antes si necesitas conservarlos.',importProject:'Importa el proyecto validado. Si su ID ya existe, reemplaza esa ficha, historial y su grafo de dependencias de sesión; exporta ambos antes si necesitas conservar la versión anterior.',reload:'Reemplaza la vista en memoria por la copia guardada en este navegador. Descarta los grafos de dependencias de sesión. Exporta cambios y grafos antes de continuar.',disable:'Deja de escribir la cartera en este navegador. No elimina la copia ya guardada ni los archivos originales.',clear:'Elimina la copia de metadatos persistida en este navegador (no los archivos originales). El estado visible permanece en memoria; exporta antes.',enable:'Guarda únicamente metadatos, nombres de archivo, hashes, decisiones declaradas e historial en este navegador. No se almacenan bytes fuente ni se sincroniza con terceros.'};
 return <Stack spacing={selected?2.5:{xs:w.projects.length?1.5:.75,sm:2.5}}>
  <Paper sx={{p:{xs:selected?2.5:w.projects.length?2:1.25,sm:3},bgcolor:'#102b47',color:'white',borderRadius:3}}>
   <Typography variant="overline" sx={{color:'#c7d8e9'}}>{selected?'Cartera local · espacio de trabajo':'Edivetra · Producción y control documental'}</Typography><Typography component="h1" variant="h4" gutterBottom sx={selected?undefined:{fontSize:{xs:"1.5rem",sm:"2.125rem"},lineHeight:{xs:1.25,sm:1.235}}}>{selected?selected.project.name:'Proyectos y expedientes'}</Typography>
   <Typography sx={{color:'#c7d8e9'}}>{selected?'Checklist, evidencias, responsables y avance documental de este proyecto.':'Prepara borradores, actualiza registros y verifica entregas con evidencia, responsables y pendientes claros. La revisión profesional sigue a cargo del equipo.'}</Typography>
   <Stack direction={{xs:'column',sm:'row'}} spacing={1} sx={{mt:{xs:!selected&&!w.projects.length ? .75:2,sm:2}}}>{selected&&<Button color="inherit" variant="outlined" onClick={()=>open(null)}>Volver a cartera</Button>}{selected&&!selected.project.archivedAt&&release&&<Button color="inherit" variant="outlined" disabled={!persist||conflict||busy} onClick={()=>{try{release.startProject(selected,{persisted:flags.current.persist,conflict:flags.current.conflict});}catch(e){setError(e.message);}}}>{release.state.session?'Reiniciar sesión de entrega (borra archivos anteriores)':'Iniciar sesión de entrega de este proyecto'}</Button>}<Button variant="contained" onClick={()=>setEditing({project:null})}>{w.projects.length?'Nuevo proyecto':'Crear primer proyecto'}</Button><WorkspaceImportButton label="Importar proyecto o cartera" disabled={busy} onFile={importFile}/>{selected&&<Button component={Link} to="/caso-entrega" color="inherit" variant="outlined">Flujo de entrega</Button>}</Stack>
  </Paper>
  <PlusProjectDraftBanner draft={plusDraft} disabled={busy||conflict} onPrepare={()=>{setEditing({project:null,plusDraft});onDismissPlus();}} onDismiss={onDismissPlus}/>
  <Stack spacing={1} component="section" aria-label="Estado de guardado">
   <Stack direction="row" useFlexGap flexWrap="wrap" alignItems="center" spacing={1}>
    <Chip size="small" color={conflict?'error':persist?'info':'default'} label={conflict?'Sin guardar: conflicto':persist?'Cartera local · sin sincronizar':'Sólo memoria'}/>
    <Typography variant="caption" color="text.secondary">Sólo metadatos locales, sin archivos fuente ni respaldo remoto. Evita equipos compartidos.</Typography>
    <Button size="small" component="a" href="#configuracion-cartera">Configuración y copias locales</Button>
   </Stack>
   {(!persist||conflict)&&<Alert severity="warning">Los cambios sólo en memoria se pierden al salir de Proyectos o recargar. Exporta el JSON o reactiva el guardado antes de ir al flujo de entrega. Una sesión de entrega de proyecto requiere copia guardada sin conflicto.</Alert>}
   {busy&&<LinearProgress/>}{error&&<Alert severity="warning">{error}</Alert>}
  </Stack>
  {!selected?<Stack spacing={w.projects.length?2:{xs:.5,sm:1}}>
   <Stack direction={{xs:'column',sm:'row'}} justifyContent="space-between" alignItems={{sm:'center'}}><Typography component="h2" variant={w.projects.length?'h5':'subtitle1'} fontWeight={700}>Cartera de proyectos</Typography>{!!w.projects.length&&<Stack direction="row" spacing={1}><Chip label={active.length+(active.length===1?' activo':' activos')}/><Chip label={archived.length+(archived.length===1?' archivado':' archivados')}/></Stack>}</Stack>
   {!w.projects.length&&<Typography color="text.secondary" variant="body2">Aún no hay proyectos</Typography>}
   {!!active.length&&<Box sx={{display:'grid',gridTemplateColumns:{xs:'minmax(0,1fr)',sm:'repeat(2,minmax(0,1fr))'},gap:1.5}}>{active.map(d=><ProjectCard key={d.project.id} d={d} onOpen={()=>open(d.project.id)} onEdit={()=>setEditing({project:d.project})} onLife={kind=>lifeAction(kind,d)}/>)}</Box>}
   <ExampleProjectOnboarding workspace={w} today={localCivilDate()} compact={!w.projects.length} disabled={busy||conflict} onCommit={createExample}/>
   <TextField size="small" label="Tu nombre declarado" value={actor} onChange={e=>setActor(e.target.value)} helperText="Para decisiones de archivo/restauración y revisión (no autenticado)." sx={{maxWidth:380}}/>
   {PortfolioReporting&&!!w.projects.length&&<PortfolioReporting dossiers={w.projects} onSelectProject={open} onSelectApplicability={openApplicability}/>}
   {!!archived.length&&<><FormControlLabel control={<Switch checked={showArchive} onChange={e=>setShowArchive(e.target.checked)}/>} label="Mostrar proyectos archivados"/>{showArchive&&<Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',sm:'repeat(2,minmax(0,1fr))'},gap:1.5}}>{archived.map(d=><ProjectCard key={d.project.id} d={d} onOpen={()=>open(d.project.id)} onEdit={()=>{}} onLife={kind=>lifeAction(kind,d)}/>)}</Box>}</>}
   {process.env.REACT_APP_ENABLE_SERVER_WORKSPACE==='true'&&!v2External&&!migration&&!restoreDialog&&<><ServerWorkspaceSync enabled workspace={w} onLoad={replaceFromRemote} canOperate={()=>!externalV2.current&&!migrationLock.current&&globalThis.localStorage.getItem(V2_LOCAL_KEY)===null}/>{dependencySession.current.size>0&&<Alert severity="warning">Cargar una instantánea remota descarta los grafos de dependencias de esta sesión; expórtalos desde sus proyectos primero.</Alert>}</>}
  </Stack>:<Stack spacing={2}>
   <Paper variant="outlined" sx={{p:1.5}}><Stack direction={{xs:'column',sm:'row'}} justifyContent="space-between" spacing={1}><Box><Typography fontWeight={700}>{selected.project.code||'Sin código'} · {selected.project.owner||'Sin responsable'}</Typography><Typography variant="body2" color="text.secondary">Fecha objetivo: {selected.project.dueDate||'sin declarar'} · {selected.project.archivedAt?'Archivado':'Activo'}</Typography></Box>
   <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1}>{!selected.project.archivedAt&&<Button size="small" onClick={()=>setEditing({project:selected.project})}>Editar proyecto</Button>}<Button size="small" onClick={()=>lifeAction(selected.project.archivedAt?'restore':'archive',selected)}>{selected.project.archivedAt?'Restaurar':'Archivar'}</Button><Button size="small" color="error" onClick={()=>lifeAction('delete',selected)}>Eliminar</Button></Stack></Stack></Paper>
   <ProjectDeliveryPlan dossier={selected} readOnly={conflict||busy||v2External} onFocusItem={id=>{
    if(ref.current.selectedId!==selected.project.id||ref.current.projects.find(d=>projectKey(d)===projectKey(selected))!==selected)return;
    setChecklistFocus(null);setWorkPlanFocus({key:projectKey(selected),id});setTab('checklist');
   }}/>
   <Stack direction={{xs:'column',sm:'row'}} flexWrap="wrap" useFlexGap spacing={1}><Button variant={tab==='checklist'?'contained':'outlined'} onClick={()=>{setWorkPlanFocus(null);setChecklistFocus(null);setTab('checklist');}}>Checklist y evidencias</Button>{ProjectReporting&&<Button variant={tab==='report'?'contained':'outlined'} onClick={()=>setTab('report')}>Tablero, calendario e informes</Button>}<Button variant={tab==='milestones'?'contained':'outlined'} onClick={()=>{milestoneVisited.current.add(projectKey(selected));setTab('milestones');}}>Hitos contractuales</Button><Button variant={tab==='dependencies'?'contained':'outlined'} onClick={()=>{dependencyVisited.current.add(projectKey(selected));setTab('dependencies');}}>Dependencias</Button></Stack>
   {tab==='report'&&ProjectReporting?<ProjectReporting dossier={selected} onOpenApplicability={()=>openApplicability(selected.project.id,selected.project.createdAt)}/>:tab==='checklist'&&<DossierDashboard key={projectKey(selected)} dossier={selected} initialApplicabilityFilter={checklistFocus===projectKey(selected)} initialWorkPlanFocus={workPlanFocus?.key===projectKey(selected)?workPlanFocus:null} onChange={update} actor={actor} onActorChange={setActor} readOnly={!!selected.project.archivedAt||conflict||busy||v2External}/>}
   {milestoneVisited.current.has(projectKey(selected))&&<Box sx={{display:tab==='milestones'?'block':'none',minWidth:0}}><ContractMilestones key={projectKey(selected)} dossier={selected} initialRegister={milestoneSession.current.get(projectKey(selected))||null} initialAnchors={milestoneAnchorSession.current.get(projectKey(selected))||{}}
     onRegisterChange={(register,_journal,anchors)=>{if(migrationLock.current)throw new Error('Hay una migración v2 en preparación; vuelve a intentarlo al cancelar.');if(!mounted.current||ref.current.selectedId!==selected.project.id||ref.current.projects.find(d=>projectKey(d)===projectKey(selected))!==selected)throw new Error('Proyecto o expediente cambió; no se registró el hito.');milestoneSession.current.set(projectKey(selected),register);milestoneAnchorSession.current.set(projectKey(selected),anchors);}}/></Box>}
   {dependencyVisited.current.has(projectKey(selected))&&<Box sx={{display:tab==='dependencies'?'block':'none',minWidth:0}}><DossierDependencies key={projectKey(selected)} dossier={selected} initialGraph={dependencySession.current.get(projectKey(selected))||null}
    onGraphChange={graph=>{
     if(migrationLock.current)throw new Error('Hay una migración v2 en preparación; vuelve a intentarlo al cancelar.');
     const current=ref.current.projects.find(d=>projectKey(d)===projectKey(selected));
     if(!mounted.current||current!==selected||ref.current.selectedId!==selected.project.id||!dependencyVisited.current.has(projectKey(selected)))throw new Error('El proyecto o expediente cambió; no se registró la dependencia.');
     dependencySession.current.set(projectKey(selected),graph);
    }}/></Box>}
  </Stack>}
  <Paper id="configuracion-cartera" tabIndex={-1} component="section" aria-label="Configuración y copias locales" variant="outlined" sx={{p:1.5,scrollMarginTop:12}}><Stack spacing={1}>
   <Typography component="h2" variant="h6">Configuración y copias locales</Typography>
   <Stack direction={{xs:'column',sm:'row'}} alignItems={{sm:'center'}} justifyContent="space-between" spacing={1}>
    <FormControlLabel control={<Switch checked={persist} onChange={e=>setConfirm({kind:e.target.checked?'enable':'disable'})}/>} label={persist?'Guardar metadatos en este navegador':'Guardado local desactivado'}/>
   </Stack>
   <Typography variant="caption" color="text.secondary">Cartera local de hasta 30 proyectos y 4 MB de metadatos. El navegador conserva nombres, hashes, fechas, estado e historial, nunca los bytes de archivos fuente. No es trabajo en equipo, cuenta autenticada ni respaldo remoto; evita equipos compartidos y exporta regularmente. Las dependencias se conservan sólo en esta sesión; exporta su JSON por separado antes de cerrar o reemplazar la cartera.</Typography>
   <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1}><Button size="small" disabled={busy} onClick={exportAll}>Exportar cartera JSON</Button><Button size="small" onClick={()=>setConfirm({kind:'reload'})}>Recargar copia local</Button><Button size="small" color="warning" onClick={requestClear}>Eliminar copia guardada</Button></Stack>
   <Button size="small" variant="outlined" disabled={busy||conflict||!persist||!hasWorkspaceLock()||v2External} onClick={()=>{migrationLock.current=true;setMigration({});setMigrationActor(actor);setMigrationError('');}}>Activar cartera v2 local</Button><Button size="small" variant="outlined" disabled={busy||conflict||!persist||!hasWorkspaceLock()||v2External||!!migration} onClick={startRestoreV2}>Restaurar respaldo v2</Button>
   {!hasWorkspaceLock()&&<Typography variant="caption">La activación v2 exige Web Locks; este navegador no los ofrece.</Typography>}{v2External&&<Button onClick={()=>window.location.reload()}>Recargar para abrir v2</Button>}
  </Stack></Paper>
  {restoreDialog&&<WorkspaceV2RestoreDialog expectedV1Raw={restoreDialog.expectedV1Raw} expectedV2Raw={restoreDialog.expectedV2Raw} onClose={cancelRestoreV2}
   beforeWrite={()=>{if(!mounted.current||ref.current!==restoreDialog.expected||flags.current.conflict||externalV2.current||!migrationLock.current||dependencySession.current.size||milestoneSession.current.size)throw new Error('La cartera o la sesión cambió; no se restauró el respaldo.');}}
   onRestore={onActivateV2}/>}
  {migration&&<Dialog open onClose={busy?undefined:cancelMigration} fullWidth maxWidth="sm"><DialogTitle>Activar cartera v2 local (opcional)</DialogTitle><DialogContent><Stack spacing={1.5} sx={{pt:1}}>
   <Alert severity="warning">La v2 conserva el expediente v1 exacto y un historial de dependencias/hitos en una clave distinta. La v1 queda como copia histórica; no se escribe, no se elimina ni se sincroniza. La v2 sólo guarda metadatos, no archivos fuente, y exige Web Locks. El respaldo se descarga antes de activar.</Alert>
   {!migration.body?<><TextField label="Nombre declarado para migración" value={migrationActor} onChange={e=>setMigrationActor(e.target.value)} disabled={busy}/><Button disabled={busy||!migrationActor.trim()} onClick={prepareMigration} variant="contained">Preparar migración y respaldo</Button></>:<>
    <Typography>{migration.body.workspace.projects.length} proyectos y {migration.body.extensions.length} registros de extensión preparados.</Typography>
    {migration.legacyConfirmations.map((x,i)=><Alert key={i} severity="info">{x.project}: {x.count} confirmaciones antiguas del grafo conservadas como historial, no vigentes. Vuelve a confirmarlas.</Alert>)}
    {migration.unmigrated.map((x,i)=><Alert key={i} severity="warning">{x.project} · {x.kind}: {x.reason} No se incorpora como declaración vigente; queda en el respaldo descargable.</Alert>)}
    <Button variant="outlined" disabled={busy} onClick={()=>{saveJSON(migration.backup,'respaldo-v1-y-registros-de-sesion.json');setBackupDownloaded(true);}}>Descargar respaldo completo v1 y sesión</Button>
    <FormControlLabel control={<Checkbox checked={acceptMigration} disabled={!backupDownloaded||busy} onChange={e=>setAcceptMigration(e.target.checked)}/>} label="Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1."/>
    {!!migration.unmigrated.length&&<FormControlLabel control={<Checkbox checked={acceptUnmigrated} disabled={!backupDownloaded||busy} onChange={e=>setAcceptUnmigrated(e.target.checked)}/>} label="Conservo los registros sin testigos únicos en el respaldo y acepto volver a declarar los hitos o dependencias no migrados."/>}
   </>}{busy&&<LinearProgress/>}{migrationError&&<Alert severity="error">{migrationError}</Alert>}
  </Stack></DialogContent><DialogActions><Button disabled={busy} onClick={cancelMigration}>Cancelar</Button>{migration.body&&<Button variant="contained" disabled={busy||!backupDownloaded||!acceptMigration||!!migration.unmigrated.length&&!acceptUnmigrated} onClick={activateMigration}>Activar v2 sin modificar v1</Button>}</DialogActions></Dialog>}
  {editing&&<ProjectDialog key={editing.project?.id||'new'} project={editing.project} initialDraft={editing.plusDraft} actor={actor} onClose={()=>setEditing(null)} onSave={(draft,reason,creationActor)=>{if(editing.project){const d=ref.current.projects.find(x=>x.project.id===editing.project.id);update(editProject(d,{name:draft.name,code:draft.code,owner:draft.owner,dueDate:draft.dueDate},actor,reason));}else{create(createFromPlus(draft,creationActor,editing.plusDraft));setTab('checklist');}}}/>}
  {life&&<LifeDialog memoryOnly={!persist} key={life.kind+'-'+life.d.project.id} kind={life.kind} project={life.d.project} actor={actor} onClose={()=>setLife(null)} onConfirm={confirmLife}/>}
  {confirm&&<Dialog open onClose={()=>setConfirm(null)} maxWidth="sm" fullWidth><DialogTitle>Confirmar acción local</DialogTitle><DialogContent><Alert severity="warning">{confirmText[confirm.kind]}</Alert></DialogContent><DialogActions><Button onClick={()=>setConfirm(null)}>Cancelar</Button><Button variant="contained" color={confirm.kind==='clear'?'error':'primary'} onClick={finishConfirm}>Confirmar</Button></DialogActions></Dialog>}
 </Stack>;
}

export default function ProjectWorkspace(props){
 const location=useLocation(),navigate=useNavigate();
 const [plusDraft,setPlusDraft]=useState(null);
 useEffect(()=>{
  if(!plusEnabled()||!location.state||!Object.hasOwn(location.state,'plusDraft'))return;
  setPlusDraft(validatePlusDraft(location.state.plusDraft));
  // Consume transient router state without carrying report inputs into the URL/history.
  navigate(location.pathname+location.search+location.hash,{replace:true,state:null});
 },[location,navigate]);
 const dismissPlus=()=>setPlusDraft(null);
 const [version,setVersion]=useState(()=>{try{return globalThis.localStorage.getItem(V2_LOCAL_KEY)!==null?2:1;}catch{return 1;}}),[initialV2,setInitialV2]=useState(null);
 if(version===2)return <WorkspaceV2Local {...props} plusDraft={plusDraft} onDismissPlus={dismissPlus} initialSnapshot={initialV2} ProjectDialog={ProjectDialog} LifeDialog={LifeDialog}/>;
 return <LegacyProjectWorkspace {...props} plusDraft={plusDraft} onDismissPlus={dismissPlus} onActivateV2={saved=>{setInitialV2(saved);setVersion(2);}}/>;
}
