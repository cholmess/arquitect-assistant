import StudioProjectRow from './StudioProjectRow';
import StudioWorkspaceHeader from './StudioWorkspaceHeader';
import Fold from './studio/Fold';
import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Chip,Dialog,DialogActions,DialogContent,DialogTitle,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import {createFromPlus} from './plusProjectDraft';
import PlusProjectDraftBanner from './PlusProjectDraftBanner';
import {useReleaseSession} from './ReleaseSession';
import {CopiesInOffice,CopyBanner,CopyNotice} from './OfficeCopies';
import DossierDashboard,{saveJSON} from './DossierDashboard';
import DossierDependencies from './DossierDependencies';
import ContractMilestones from './ContractMilestones';
import WorkspaceV2RestoreDialog from './WorkspaceV2RestoreDialog';
import WorkspaceV2Readiness from './WorkspaceV2Readiness';
import ProjectDeliveryPlan from './ProjectDeliveryPlan';
import ExampleProjectOnboarding from './ExampleProjectOnboarding';
import WorkspaceImportButton from './WorkspaceImportButton';
import ServerWorkspaceV2Sync from './ServerWorkspaceV2Sync';
import {saveRemoteFromLocal,assertLocalRemoteBasis} from './workspaceV2RemoteModel';
import {localCivilDate} from './dossierReportModel';
import {LOCAL_KEY,SCHEMA,editProject,setProjectArchived,saveProject,selectProject,exportWorkspace,importEnvelope,readFile} from './dossierModel';
import {V2_LOCAL_KEY,appendWorkspaceExtension,updateWorkspaceV2Base,deleteWorkspaceV2Project,assertWorkspaceV2Forward,importWorkspaceVersioned,exportWorkspaceV2,MAX_V2_BYTES} from './workspaceExtensionsModel';
import {readLocalV2,saveLocalV2,hasWorkspaceLock,rawRecoveryBackup} from './workspaceV2Storage';

function download(raw,name){
 const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
const key=d=>d.project.id+'|'+d.project.createdAt;
export default function WorkspaceV2Local({initialSnapshot=null,ProjectDialog,LifeDialog,ProjectReporting=null,PortfolioReporting=null,plusDraft=null,onDismissPlus,office,openFirst=null}){
 const release=useReleaseSession();
 const [snapshot,setSnapshot]=useState(initialSnapshot),[loading,setLoading]=useState(!initialSnapshot),[error,setError]=useState(''),[conflict,setConflict]=useState(false),[legacyChanged,setLegacyChanged]=useState(false),[busy,setBusy]=useState(false),[tab,setTab]=useState('checklist'),[actor,setActor]=useState(''),[editing,setEditing]=useState(null),[life,setLife]=useState(null),[candidate,setCandidate]=useState(null),[rollback,setRollback]=useState(false),[generation,setGeneration]=useState(0),[archived,setArchived]=useState(false),[viewOverride,setViewOverride]=useState(undefined),[restoreDialog,setRestoreDialog]=useState(null),[focusAction,setFocusAction]=useState(null);
 const mounted=useRef(true),running=useRef(false),source=useRef(snapshot),conflictRef=useRef(false);source.current=snapshot;
 const lockAvailable=hasWorkspaceLock(),blocked=busy||conflict||!lockAvailable;
 const scopeSelected=snapshot&&viewOverride===undefined?snapshot.body.workspace.projects.find(d=>d.project.id===snapshot.body.workspace.selectedId)||null:null;
 // Initial asynchronous read is not an actual project deselection. The
 // provider independently rejects any changed raw key while off-route.
 useEffect(()=>{if(loading)return;release?.projectSelection(scopeSelected,{mode:'v2',raw:snapshot?.raw,persisted:!!snapshot,conflict:conflict||!lockAvailable||viewOverride!==undefined});},[release,scopeSelected,snapshot,loading,conflict,lockAvailable,viewOverride]);
 useEffect(()=>{
  mounted.current=true;
  const changed=e=>{
   if((e.key===V2_LOCAL_KEY||e.key===null)&&globalThis.localStorage.getItem(V2_LOCAL_KEY)!==source.current?.raw){conflictRef.current=true;setConflict(true);setError('Otra pestaña cambió la cartera v2. No se sobrescribe; recarga la copia guardada.');}
   if(e.key===LOCAL_KEY||e.key===null)setLegacyChanged(true);
  };
  window.addEventListener('storage',changed);
  return()=>{mounted.current=false;window.removeEventListener('storage',changed);};
 },[]);
 async function reload(){
  if(running.current)return;running.current=true;setLoading(true);setError('');
  try{
   const saved=await readLocalV2();if(!mounted.current)return;
   if(globalThis.localStorage.getItem(V2_LOCAL_KEY)!==saved.raw)throw new Error('La cartera cambió durante la lectura; vuelve a intentar.');
   source.current=saved;setSnapshot(saved);conflictRef.current=false;setConflict(false);setGeneration(v=>v+1);setViewOverride(undefined);setTab('checklist');
  }catch(e){if(mounted.current){setSnapshot(null);source.current=null;setError(e.message);}}
  finally{running.current=false;if(mounted.current)setLoading(false);}
 }
 useEffect(()=>{if(!initialSnapshot)reload();else if(globalThis.localStorage.getItem(V2_LOCAL_KEY)!==initialSnapshot.raw){conflictRef.current=true;setConflict(true);setError('La cartera v2 cambió antes de abrirse; recarga la copia guardada.');}
 },[]);
 async function transact(build,{deletedProject=null,expectedDossier=null,beforeCommit=null,beforeLockedWrite=null,signal}={}){
  if(running.current||conflictRef.current||!hasWorkspaceLock()||!mounted.current||!source.current)throw new Error('La cartera v2 está ocupada, sin bloqueo seguro o desactualizada.');
  const expected=source.current,d=expectedDossier;
  if(d&&expected.body.workspace.projects.find(p=>key(p)===key(d))!==d)throw new Error('El expediente cambió durante la operación.');
  if(d&&expected.body.workspace.selectedId!==d.project.id)throw new Error('Ya no estás en este proyecto; no se aplicó el cambio.');
  running.current=true;setBusy(true);setError('');
  try{
   const body=await build(expected.body);
   const saved=await saveLocalV2(body,expected.raw,{deletedProject,beforeLockedWrite,signal,beforeWrite:()=>{
    if(!mounted.current||source.current!==expected||conflictRef.current)throw new Error('La cartera cambió durante el guardado; no se escribió.');
    if(beforeCommit)beforeCommit();
   }});
   if(!mounted.current)return saved;
   source.current=saved;
   // Only a validated same-tab CAS result may renew the exact V2 raw scope.
   // A changed project, archive/restore or divergent history clears it.
   try{release?.projectSelection(saved.body.workspace.projects.find(p=>p.project.id===saved.body.workspace.selectedId)||null,{mode:'v2',raw:saved.raw,persisted:true,conflict:false});}catch{release?.clear();}
   setSnapshot(saved);return saved;
  }catch(e){
   if(mounted.current){
    if(globalThis.localStorage.getItem(V2_LOCAL_KEY)!==expected.raw){conflictRef.current=true;setConflict(true);}
    setError(e.message);
   }
   throw e;
  }finally{running.current=false;if(mounted.current)setBusy(false);}
 }
 const run=fn=>Promise.resolve().then(fn).catch(e=>{if(mounted.current)setError(e.message);});
 async function applyBase(fn,expectedDossier=null,beforeCommit=null){return transact(body=>updateWorkspaceV2Base(body,fn(body.workspace)),{expectedDossier,beforeCommit});}
 async function open(id,targetTab='checklist',focus=null){if(conflictRef.current||!hasWorkspaceLock()){setViewOverride(id);setFocusAction(focus);setTab(targetTab);return;}if(source.current.body.workspace.selectedId!==id)await applyBase(w=>selectProject(w,id));setViewOverride(undefined);setFocusAction(focus);setTab(targetTab);}
 useEffect(()=>{if(openFirst&&!loading&&source.current?.body.workspace.projects.some(d=>d.project.id===openFirst))run(()=>open(openFirst));},[openFirst,loading]);
 function openApplicability(id,createdAt){return run(async()=>{
   const d=source.current?.body.workspace.projects.find(p=>p.project.id===id&&p.project.createdAt===createdAt&&!p.project.archivedAt);
   if(!d)throw new Error('El proyecto de estas decisiones cambió; vuelve a consultar coordinación.');
   await open(id,'checklist',{kind:'applicability',projectKey:key(d)});
 });}
 function navigateReadiness(action){return run(async()=>{const d=source.current?.body.workspace.projects.find(p=>p.project.id===action.projectId&&p.project.createdAt===action.projectCreatedAt&&!p.project.archivedAt);if(!d)throw new Error('El proyecto de esta acción cambió; vuelve a consultar coordinación.');await open(d.project.id,action.tab,action.targetId);});}
 async function editDossier(next,expected,beforeCommit=null){
  const saved=await applyBase(w=>saveProject(w,next,{select:w.selectedId===next.project.id}),expected,beforeCommit);
  return saved.body.workspace.projects.find(d=>d.project.id===next.project.id);
 }
 async function extension(expected,journal,type){
  if(!journal)throw new Error('Falta una decisión de extensión explícita.');
  const saved=await transact(body=>appendWorkspaceExtension(body,expected.project.id,journal),{expectedDossier:expected});
  const result=saved.derived.find(x=>x.project.id===expected.project.id&&x.project.createdAt===expected.project.createdAt);
  if(!result?.[type])throw new Error('No se obtuvo estado derivado de la extensión. Recarga.');
  return result[type];
 }
 // Opt-in server V2 is manual, separate from V1, and never changes local
 // storage during a remote PUT. Hold the existing local lock until that exact
 // request settles; no unrelated same-tab V2 transaction can start.
 async function remoteSave(expected,remote,put,alive,signal){
  if(running.current||conflictRef.current||!mounted.current||!hasWorkspaceLock()||source.current!==expected)throw new Error('La cartera v2 cambió.');
  running.current=true;setBusy(true);
  try{return await saveRemoteFromLocal(expected,remote,{current:()=>source.current,allowed:()=>mounted.current&&!conflictRef.current&&alive(),put,signal});}
  finally{running.current=false;if(mounted.current)setBusy(false);}
 }
 async function remoteLoad(remote,expected,recheck,alive,signal){
  const check=()=>assertLocalRemoteBasis(expected,{current:()=>source.current,allowed:()=>mounted.current&&!conflictRef.current&&alive()});
  check();
  const saved=await transact(async body=>assertWorkspaceV2Forward(body,remote.snapshot),{beforeCommit:check,beforeLockedWrite:recheck,signal});
  if(mounted.current){setGeneration(v=>v+1);setViewOverride(undefined);setTab('checklist');}
  return saved;
 }
 async function exportV2(){
  const current=source.current;if(!current)return;
  try{download(await exportWorkspaceV2(current.body),'cartera-proyectos-v2.json');}catch(e){setError(e.message);}
 }
 async function exportV1(){
  const current=source.current;if(!current)return;
  try{saveJSON(await exportWorkspace(current.body.workspace),'cartera-base-v1-sin-extensiones.json');setRollback(false);}catch(e){setError(e.message);}
 }
 async function intake(file){
  if(!file||blocked||running.current)return;
  const expected=source.current;running.current=true;setBusy(true);setError('');
  try{
   if(file.size>MAX_V2_BYTES)throw new Error('Archivo supera 8 MB.');
   const raw=await readFile(file,true),header=JSON.parse(raw);
   const incoming=header.schema===SCHEMA?{version:'dossier',dossier:await importEnvelope(raw)}:await importWorkspaceVersioned(raw,{enableV2:true});
   if(!mounted.current||source.current!==expected||conflictRef.current)throw new Error('La cartera cambió durante la lectura.');
   setCandidate({expected,incoming});
  }catch(e){setError(e.message);}finally{running.current=false;if(mounted.current)setBusy(false);}
 }
 async function confirmImport(){
  const c=candidate;if(!c)return;
  if(source.current!==c.expected){setError('La cartera cambió; vuelve a revisar la importación.');setCandidate(null);return;}
  try{
   await transact(body=>{
    if(c.incoming.version===2)return assertWorkspaceV2Forward(body,c.incoming.body);
    if(c.incoming.version===1)return updateWorkspaceV2Base(body,c.incoming.workspace);
    return updateWorkspaceV2Base(body,saveProject(body.workspace,c.incoming.dossier));
   });
   setGeneration(v=>v+1);setTab('checklist');setCandidate(null);
  }catch{setCandidate(null);}
 }
 if(loading)return <Stack spacing={2}><Typography variant="h5">Abriendo cartera v2 local</Typography><LinearProgress/></Stack>;
 if(!snapshot)return <Stack spacing={2}><Typography variant="h5">Cartera v2 bloqueada</Typography><Alert severity="error">{error||'No se pudo validar la cartera local v2.'} No se abrió v1 automáticamente y no se modificó ninguna copia.</Alert>
  <Alert severity="warning">El respaldo bruto incluye ambas claves locales v1/v2, incluso copias históricas o dañadas y metadatos de proyectos eliminados de la cartera activa. Consérvalo solo en una ubicación autorizada.</Alert>
  <Button variant="outlined" onClick={()=>{try{saveJSON(rawRecoveryBackup(globalThis.localStorage.getItem(LOCAL_KEY),globalThis.localStorage.getItem(V2_LOCAL_KEY)),'respaldo-claves-locales-raw.json');}catch(e){setError(e.message);}}}>Descargar respaldo de ambas copias v1/v2 sin validar</Button>
  <Button variant="contained" disabled={!lockAvailable} onClick={()=>{try{setRestoreDialog({expectedV1Raw:globalThis.localStorage.getItem(LOCAL_KEY),expectedV2Raw:globalThis.localStorage.getItem(V2_LOCAL_KEY)});}catch(e){setError(e.message);}}}>Restaurar respaldo v2 validado</Button><Button onClick={reload}>Reintentar lectura</Button>
  {restoreDialog&&<WorkspaceV2RestoreDialog {...restoreDialog} onClose={()=>setRestoreDialog(null)} beforeWrite={()=>{if(!mounted.current||source.current!==null)throw new Error('La vista cambió durante la recuperación.');}} onRestore={saved=>{source.current=saved;setSnapshot(saved);setRestoreDialog(null);setError('');conflictRef.current=false;setConflict(false);setGeneration(v=>v+1);setViewOverride(undefined);setTab('checklist');}}/>}
 </Stack>;
 const w=snapshot.body.workspace,selected=w.projects.find(d=>d.project.id===(viewOverride===undefined?w.selectedId:viewOverride)),derived=selected?snapshot.derived.find(x=>x.project.id===selected.project.id&&x.project.createdAt===selected.project.createdAt):null;
 const find=d=>office.find(d,snapshot.body.extensions),copy=find(selected),moved=!!copy?.same,inOffice=w.projects.map(d=>({d,copy:find(d)})).filter(r=>r.copy?.same),here=w.projects.filter(d=>!find(d)?.same),active=here.filter(d=>!d.project.archivedAt),inactive=here.filter(d=>d.project.archivedAt);
 function projectCard(d){
  const ext=snapshot.derived.find(x=>x.project.id===d.project.id);
  return <StudioProjectRow key={key(d)} d={d} openDisabled={busy} mutationDisabled={blocked} onOpen={()=>run(()=>open(d.project.id))} onEdit={()=>setEditing(d.project)} onLife={kind=>setLife({kind,d})} extra={ext?'Con dependencias o hitos guardados':null}/>;
 }
 async function lifeAction(typed,declared){
  const target=life.d;
  if(life.kind==='delete')await transact(body=>deleteWorkspaceV2Project(body,target.project.id,typed),{deletedProject:{id:target.project.id,typedName:typed}});
  else await applyBase(base=>saveProject(base,setProjectArchived(base.projects.find(d=>key(d)===key(target)),life.kind==='archive',declared,typed),{select:false}));
  setActor(declared);setTab('checklist');
 }
 return <Stack spacing={selected?2.5:{xs:w.projects.length?1.5:.75,sm:2.5}}>
  <StudioWorkspaceHeader selected={selected} back={<Button variant="text" className="studio-back" disabled={busy} onClick={()=>run(()=>open(null))}>Volver a cartera</Button>}>
   {selected&&!selected.project.archivedAt&&!moved&&release&&<Button variant="contained" disabled={blocked||viewOverride!==undefined} onClick={()=>{try{const current=source.current;if(!current||current.body.workspace.projects.find(p=>p.project.id===current.body.workspace.selectedId)!==selected)throw new Error('El proyecto activo cambió.');release.startProject(selected,{mode:'v2',raw:current.raw,persisted:true,conflict:conflictRef.current});}catch(e){setError(e.message);}}}>{release.state.session?'Reiniciar sesión de entrega (borra archivos anteriores)':'Iniciar sesión de entrega de este proyecto'}</Button>}
   {!selected&&<><Button variant="contained" disabled={blocked} onClick={()=>setEditing({})}>{w.projects.length?'Nuevo proyecto':'Crear primer proyecto'}</Button><WorkspaceImportButton label="Importar cartera o proyecto JSON" disabled={blocked} onFile={intake}/></>}{selected&&<Button component={Link} to="/caso-entrega" variant="outlined">Flujo de entrega</Button>}
  </StudioWorkspaceHeader>
  {selected?<CopyNotice copy={copy}/>:<CopyBanner member={office.member}/>}
  <PlusProjectDraftBanner draft={plusDraft} disabled={blocked} onPrepare={()=>{setEditing({plusDraft});onDismissPlus();}} onDismiss={onDismissPlus}/>
  <Stack spacing={1} component="section" aria-label="Estado de guardado">
   <Stack className="studio-save-strip" direction="row" flexWrap="wrap" useFlexGap alignItems="center" spacing={0}>
    <Chip size="small" color={conflict?'error':'info'} label={conflict?'Conflicto: sólo lectura':'Guardado local v2 · no servidor'}/>
    <Typography variant="caption" color="text.secondary">Se guarda sólo en este navegador, sin tus archivos.</Typography>
    <Button size="small" component="a" href="#configuracion-cartera">Configuración y copias locales</Button>
   </Stack>
   {!lockAvailable&&<Alert severity="warning">Web Locks no disponible: puedes consultar y exportar, pero no guardar.</Alert>}
   {legacyChanged&&<Alert severity="warning">Otra pestaña cambió la copia histórica v1. No se incorporó a v2 ni se sobrescribió; compara o exporta por separado.</Alert>}
   {busy&&<LinearProgress aria-label="Guardando cartera v2"/>}{error&&<Alert severity="error">{error}</Alert>}
  </Stack>
  {!selected?<Stack spacing={w.projects.length?2:{xs:.5,sm:1}}>
   {!w.projects.length&&<Typography className="studio-empty">Aún no hay proyectos</Typography>}
   {!!active.length&&<Box className="studio-project-list">{active.map(projectCard)}</Box>}
   {w.projects.length>0&&<WorkspaceV2Readiness snapshot={snapshot} onNavigate={navigateReadiness} busy={busy} conflict={conflict}/>}
   {!!inactive.length&&<><Button onClick={()=>setArchived(!archived)}>{archived?'Ocultar':'Mostrar'} proyectos archivados</Button>{archived&&<Box className="studio-project-list">{inactive.map(projectCard)}</Box>}</>}
   <CopiesInOffice rows={inOffice} onOpen={id=>run(()=>open(id))}/>
   {PortfolioReporting&&w.projects.length>0&&<Fold title="Informe de la cartera" hint="Avance, vencimientos y descarga imprimible"><PortfolioReporting dossiers={w.projects} onSelectProject={id=>run(()=>open(id))} onSelectApplicability={openApplicability}/></Fold>}
   <ExampleProjectOnboarding workspace={w} today={localCivilDate()} compact={!!w.projects.length} disabled={blocked} onCommit={async(next,expected)=>{if(source.current?.body.workspace!==expected)throw new Error('La cartera cambió.');await applyBase(()=>next);setTab('checklist');}}/>
  </Stack>:<Stack spacing={2}>
   <Stack className="studio-aperture" direction="row" flexWrap="wrap" useFlexGap spacing={1}>{!selected.project.archivedAt&&<Button size="small" disabled={blocked||moved} onClick={()=>setEditing(selected.project)}>Editar proyecto</Button>}<Button size="small" disabled={blocked||moved} onClick={()=>setLife({kind:selected.project.archivedAt?'restore':'archive',d:selected})}>{selected.project.archivedAt?'Restaurar':'Archivar'}</Button><Button size="small" className="studio-quiet-delete" disabled={blocked} onClick={()=>setLife({kind:'delete',d:selected})}>Eliminar</Button></Stack>
   <ProjectDeliveryPlan dossier={selected} readOnly={moved||blocked||viewOverride!==undefined} onFocusItem={id=>{
    if(source.current?.body.workspace.projects.find(d=>key(d)===key(selected))!==selected||source.current.body.workspace.selectedId!==selected.project.id||viewOverride!==undefined)return;
    setFocusAction({kind:'workplan',key:key(selected),id});setTab('checklist');
   }}/>
   <Stack className="studio-workspace-tabs" direction="row" flexWrap="wrap" useFlexGap spacing={0}>{[['checklist','Checklist y evidencias'],...(ProjectReporting?[['report','Tablero, calendario e informes']]:[]),['dependencies','Dependencias'],['milestones','Hitos contractuales']].map(([id,label])=><Button key={id} disabled={busy} variant={tab===id?'contained':'outlined'} onClick={()=>{setFocusAction(null);setTab(id);}}>{label}</Button>)}</Stack>
   {tab==='checklist'&&<DossierDashboard key={key(selected)+'|'+generation} dossier={selected} initialApplicabilityFilter={focusAction?.kind==='applicability'&&focusAction.projectKey===key(selected)} initialWorkPlanFocus={focusAction?.kind==='workplan'&&focusAction.key===key(selected)?focusAction:null} onChange={editDossier} actor={actor} onActorChange={setActor} readOnly={moved||blocked||!!selected.project.archivedAt} scopeReadOnly={conflict||!lockAvailable||viewOverride!==undefined||!!selected.project.archivedAt}/>}
   {tab==='report'&&<><WorkspaceV2Readiness snapshot={snapshot} scopeProjectId={selected.project.id} onNavigate={navigateReadiness} busy={busy} conflict={conflict}/>{ProjectReporting&&<ProjectReporting dossier={selected} onOpenApplicability={()=>openApplicability(selected.project.id,selected.project.createdAt)}/>}</>}
   {tab==='dependencies'&&<DossierDependencies key={key(selected)+'|'+generation} dossier={selected} initialGraph={derived?.graph||null} durable externalBusy={blocked||moved} focusItemId={focusAction} onGraphChange={(_graph,journal)=>extension(selected,journal,'graph')}/>}
   {tab==='milestones'&&<ContractMilestones key={key(selected)+'|'+generation} dossier={selected} initialRegister={derived?.milestones||null} durable externalBusy={blocked||moved} focusMilestoneId={focusAction} cursorFreshness={derived?.milestoneFreshness||[]} onRegisterChange={(_register,journal)=>extension(selected,journal,'milestones')}/>}
  </Stack>}
  <Paper id="configuracion-cartera" tabIndex={-1} component="section" aria-label="Configuración y copias locales" variant="outlined" className="studio-storage-settings"><Stack spacing={1}>
   <Typography component="h2" variant="h6">Configuración y copias locales</Typography>
   {!selected&&<Box className="studio-settings-row"><TextField size="small" label="Tu nombre declarado" value={actor} onChange={e=>setActor(e.target.value)} helperText="Queda en el historial al archivar, restaurar o revisar. No se autentica."/></Box>}
   <Typography className="studio-project-meta">Exporta con regularidad y conserva tus archivos aparte. Evita equipos compartidos.</Typography>
   <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
    <Button size="small" disabled={busy} onClick={exportV2}>Exportar cartera v2 JSON</Button>{selected&&<WorkspaceImportButton variant="text" size="small" label="Importar cartera o proyecto JSON" disabled={blocked} onFile={intake}/>}
    <Button size="small" disabled={busy} onClick={()=>setRollback(true)}>Exportar base v1 (rollback)</Button><Button size="small" disabled={busy} onClick={reload}>Recargar copia v2</Button>
   </Stack>
   <Fold title="Qué se guarda y qué no"><Typography variant="body2" color="text.secondary">Hasta 4 MB de metadatos, nunca los bytes de tus archivos. La v1 permanece como copia histórica independiente y no se escribe en ella. No hay sincronización automática ni trabajo colaborativo. Si habilitaste guardado manual remoto, esa copia es independiente; eliminar aquí no la elimina.</Typography></Fold>
   {process.env.REACT_APP_ENABLE_SERVER_WORKSPACE_V2==='true'&&<ServerWorkspaceV2Sync snapshot={snapshot} blocked={blocked||viewOverride!==undefined} onSave={remoteSave} onLoad={remoteLoad}/>}
  </Stack></Paper>
  {editing&&<ProjectDialog key={editing.id||'new'} project={editing.id?editing:null} initialDraft={editing.plusDraft} actor={actor} onClose={()=>setEditing(null)} onSave={async(draft,reason,creationActor)=>{await applyBase(base=>editing.id?saveProject(base,editProject(base.projects.find(d=>d.project.id===editing.id),{name:draft.name,code:draft.code,owner:draft.owner,dueDate:draft.dueDate},actor,reason)):saveProject(base,createFromPlus(draft,creationActor,editing.plusDraft)));setTab('checklist');}}/>}
  {life&&<LifeDialog durable key={life.kind+'-'+life.d.project.id} kind={life.kind} project={life.d.project} actor={actor} onClose={()=>setLife(null)} onConfirm={lifeAction}/>}
  {candidate&&<Dialog open onClose={busy?undefined:()=>setCandidate(null)}><DialogTitle>Importar historial validado</DialogTitle><DialogContent><Alert severity="warning">Sólo se admite un historial igual o que extienda el actual. No se eliminan proyectos ni extensiones por importación, ni se sobrescribe historia divergente. Un archivo v1 sólo aporta la base; sus extensiones actuales permanecen.</Alert></DialogContent><DialogActions><Button disabled={busy} onClick={()=>setCandidate(null)}>Cancelar</Button><Button variant="contained" disabled={busy} onClick={confirmImport}>Confirmar importación</Button></DialogActions></Dialog>}
  {rollback&&<Dialog open onClose={()=>setRollback(false)}><DialogTitle>Exportar base v1 para rollback</DialogTitle><DialogContent><Alert severity="warning">El JSON v1 contiene los expedientes e historial base exactos, pero NO contiene dependencias ni hitos v2. No se elimina ni modifica ninguna clave local. Conserva primero un respaldo v2 completo; para volver a v1, importa la base en otra instalación o perfil de navegador.</Alert></DialogContent><DialogActions><Button onClick={()=>setRollback(false)}>Cancelar</Button><Button onClick={exportV2}>Exportar respaldo v2</Button><Button variant="contained" onClick={exportV1}>Descargar base v1 sin extensiones</Button></DialogActions></Dialog>}
 </Stack>;
}
