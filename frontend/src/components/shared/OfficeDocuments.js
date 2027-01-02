import React,{useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {Link,useParams} from 'react-router-dom';
import {Alert,Button,LinearProgress,MenuItem,TextField,Typography} from '@mui/material';
import {SignedAs} from '../DeclaredName';
import RouteConfirmation,{noRoute,routeReady,routeValue} from '../RouteConfirmation';
import DossierDashboard from '../DossierDashboard';
import DossierDependencies from '../DossierDependencies';
import ContractMilestones from '../ContractMilestones';
import ProjectDeliveryPlan from '../ProjectDeliveryPlan';
import {ProjectReporting} from '../DossierReporting';
import {useReleaseSession} from '../ReleaseSession';
import {TEMPLATES,createDossier,editProject,requiresRouteConfirmation,saveProject,setProjectArchived} from '../dossierModel';
import {appendWorkspaceExtension,updateWorkspaceV2Base,validateWorkspaceV2} from '../workspaceExtensionsModel';
import {alone} from '../localPortfolio';
import {ask} from './officeClient';
import {Due} from './SharedOffice';
import {useOffice} from './OfficeContext';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
const TABS=[['checklist','Documentos'],['report','Avance e informes'],['dependencies','Qué depende de qué'],['milestones','Hitos del contrato']];
const only=body=>body?.workspace.projects[0]||null;
// The office decides the name and the date of a project; its list follows.
const named=(d,project)=>({...d.project,name:project.name,dueDate:project.due_date||''});
function follow(d,project,me){
  const next=named(d,project);
  if(next.name===d.project.name&&next.dueDate===d.project.dueDate)return d;
  try{return editProject(d,next,me,'Datos del proyecto en la oficina');}catch{return d;/* a name that the list does not admit stays as it was */}
}

export default function OfficeDocuments(){
  const {id}=useParams(),{key,state,refresh}=useOffice(),project=state.projects.find(p=>p.id===id);
  if(!project)return <Alert severity="info" action={<Button component={Link} to="/oficina">Volver</Button>}>Este proyecto no existe o no tienes acceso.</Alert>;
  return <List key={id} project={project} officeKey={key} me={state.me.name} refresh={refresh}/>;
}

function List({project,officeKey,me,refresh}){
  const {id}=project,release=useReleaseSession(),kept=project.documents?.rev||0;
  const [saved,setSaved]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[tab,setTab]=useState('checklist'),[focus,setFocus]=useState(null),[round,setRound]=useState(0);
  const now=useRef(null),running=useRef(false),here=useRef(true);
  const show=useCallback(next=>{now.current=next;setSaved(next);},[]);
  const load=useCallback(async()=>{
    const found=await ask(officeKey,`/projects/${id}/documents`),{derived}=found.body?await validateWorkspaceV2(found.body):{derived:[]};
    if(!here.current||running.current||now.current&&found.rev<=now.current.rev)return;
    // Dependencies and milestones start again only when somebody else touched them.
    if(now.current&&found.body?.extensions[0]?.headSha256!==now.current.body?.extensions[0]?.headSha256)setRound(n=>n+1);
    show({rev:found.rev,body:found.body,derived:derived[0]||null});
  },[officeKey,id,show]);
  useEffect(()=>{here.current=true;return()=>{here.current=false;};},[]);
  useEffect(()=>{if(!busy&&(!now.current||kept>now.current.rev))load().then(()=>{if(here.current)setError('');},e=>{if(here.current)setError(e.message);});},[kept,busy,load]);

  const dossier=only(saved?.body),closed=project.archived||!project.can.includes('documents'),locked=closed||busy||!!dossier?.project.archivedAt;
  useEffect(()=>{if(dossier)release?.projectSelection(dossier,{mode:'office',raw:officeKey});},[release,dossier,officeKey]);

  // Everything is checked here first, and saved only over the version that this screen shows.
  async function commit(build,expected=null,beforeCommit=null){
    const base=now.current;
    if(running.current||!base||closed)throw new Error('Ahora no se puede guardar. Vuelve a intentar.');
    if(expected&&only(base.body)!==expected)throw new Error('Los documentos cambiaron durante la operación. Revisa lo último y repite tu cambio.');
    running.current=true;setBusy(true);
    try{
      const body=await build(base.body),{derived}=await validateWorkspaceV2(body);
      beforeCommit?.();
      const {rev}=await ask(officeKey,`/projects/${id}/documents`,{method:'PUT',json:{rev:base.rev,body}}),next={rev,body,derived:derived[0]||null};
      if(here.current)show(next);
      refresh();return next;
    }catch(e){
      running.current=false;
      if(e.status===409)await load().catch(()=>{});
      throw e;
    }finally{running.current=false;if(here.current)setBusy(false);}
  }
  const change=(next,expected,beforeCommit)=>commit(body=>updateWorkspaceV2Base(body,saveProject(body.workspace,follow(next,project,me),{select:false})),expected,beforeCommit).then(v=>only(v.body));
  const extend=(expected,journal,kind)=>commit(body=>{
    // Two computers never agree on the time: what is saved later is never dated earlier.
    const last=body.extensions[0]?.events.at(-1)?.at||'';
    return appendWorkspaceExtension(body,expected.project.id,{...journal,at:journal.at<last?last:journal.at});
  },expected).then(v=>v.derived[kind]);
  const tell=work=>{setError('');Promise.resolve().then(work).catch(e=>{if(here.current)setError(e.message);});};
  const shown=useMemo(()=>dossier&&{...dossier,project:named(dossier,project)},[dossier,project]);

  return <SignedAs value={me}><div className="office office-documents">
    <header className="office-head">
      <div className="tool-head"><Link className="office-back" to={`/oficina/proyecto/${id}`}>{project.name}</Link><Typography component="h1" variant="h4">Documentos</Typography>
        <p className="office-facts"><span>{dossier?TEMPLATES[dossier.project.template].label:'Qué falta, quién responde y para cuándo'}</span><Due project={project}/></p></div>
      {dossier&&!locked&&release&&<Button variant="outlined" onClick={()=>tell(()=>release.startProject(dossier,{mode:'office',raw:officeKey,home:`/oficina/proyecto/${id}/documentos`}))}>{release.state.session?'Reiniciar sesión de entrega':'Iniciar sesión de entrega'}</Button>}
    </header>
    {error&&<Alert severity="error">{error}</Alert>}
    {!saved?!error&&<LinearProgress aria-label="Abriendo los documentos"/>:!dossier?
      closed?<p>Este proyecto no tiene lista de documentos.</p>:<Start project={project} me={me} busy={busy} onCreate={d=>tell(()=>commit(()=>alone(d)))}/>:
    <>
      {project.archived?<p className="office-note">El proyecto está archivado en la oficina. La lista sólo se lee.</p>:
        !!dossier.project.archivedAt&&<p className="office-note">La lista está archivada y sólo se lee. {!closed&&<Button size="small" disabled={busy} onClick={()=>tell(()=>change(setProjectArchived(dossier,false,me,'Reabierta en la oficina'),dossier))}>Reabrir la lista</Button>}</p>}
      <div>
        <ProjectDeliveryPlan dossier={dossier} readOnly={locked} onFocusItem={item=>{setFocus({id:item});setTab('checklist');}}/>
        <div className="studio-workspace-tabs office-tabs">{TABS.map(([name,label])=><Button key={name} variant={tab===name?'contained':'outlined'} aria-pressed={tab===name} onClick={()=>{setFocus(null);setTab(name);}}>{label}</Button>)}</div>
      </div>
      {tab==='checklist'&&<DossierDashboard key={focus?.pending?'pending':'all'} dossier={dossier} initialApplicabilityFilter={!!focus?.pending} initialWorkPlanFocus={focus?.id?focus:null} actor={me} readOnly={locked} scopeReadOnly={closed||!!dossier.project.archivedAt} onChange={change}/>}
      {tab==='report'&&<ProjectReporting dossier={shown} onOpenApplicability={()=>{setFocus({pending:true});setTab('checklist');}}/>}
      {tab==='dependencies'&&<DossierDependencies key={round} dossier={dossier} initialGraph={saved.derived?.graph||null} durable externalBusy={locked} onGraphChange={(_graph,journal)=>extend(dossier,journal,'graph')}/>}
      {tab==='milestones'&&<ContractMilestones key={round} dossier={dossier} initialRegister={saved.derived?.milestones||null} durable externalBusy={locked} cursorFreshness={saved.derived?.milestoneFreshness||[]} onRegisterChange={(_register,journal)=>extend(dossier,journal,'milestones')}/>}
    </>}
  </div></SignedAs>;
}

// A project that never had a list starts from a template, like in the browser portfolio.
function Start({project,me,busy,onCreate}){
  const [template,setTemplate]=useState('technical_delivery'),[route,setRoute]=useState(noRoute),[error,setError]=useState('');
  const confirm=requiresRouteConfirmation(template);
  const submit=e=>{
    e.preventDefault();setError('');
    try{onCreate(createDossier({template,name:project.name,owner:project.lead_name||'',dueDate:project.due_date||'',...(confirm?{routeConfirmation:routeValue(route)}:{})},me));}catch(x){setError(x.message);}
  };
  return <form className="office-form" onSubmit={submit}>
    <h2>Este proyecto todavía no tiene su lista</h2>
    <p>Elige con qué documentos parte. Después puedes agregar, quitar y asignar responsables.</p>
    <TextField {...FIELD} select label="Plantilla" value={template} helperText={TEMPLATES[template].scope} onChange={e=>{setTemplate(e.target.value);setRoute(noRoute());}}>{Object.entries(TEMPLATES).map(([k,t])=><MenuItem key={k} value={k}>{t.label}</MenuItem>)}</TextField>
    {confirm&&<RouteConfirmation route={route} onRoute={setRoute} actor={me} onActor={()=>{}}/>}
    {error&&<Alert severity="error">{error}</Alert>}
    <Button type="submit" variant="contained" disabled={busy||confirm&&!routeReady(route,me)}>Crear la lista</Button>
  </form>;
}
