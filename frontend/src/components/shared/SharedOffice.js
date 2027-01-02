import React,{Suspense,lazy,useCallback,useEffect,useRef,useState} from 'react';
import {Link,Route,Routes,useLocation,useNavigate} from 'react-router-dom';
import {Alert,Button,LinearProgress,MenuItem,Stack,TextField,Typography} from '@mui/material';
import {ask,keepClient,keepKey,saveFile,savedKey,sharedEnabled} from './officeClient';
import {ROLES,calendar,late,moment,plural,roleName} from './officeWords';
import {OfficeContext,useAction,useOffice} from './OfficeContext';
import {LocalNotes,MoveAll,MoveForm,copyAt,useLocalProjects} from './LocalProjects';
import OfficeProject from './OfficeProject';
import OfficePeople from './OfficePeople';
import OfficeMemory from './OfficeMemory';
import ClientHome from './ClientHome';
import ClientOffice from './ClientOffice';
import BuilderOffice from './BuilderOffice';
import EngineerOffice from './EngineerOffice';
import './Office.css';

// The lists of documents bring their own tools: they load when somebody opens one.
const OfficeDocuments=lazy(()=>import('./OfficeDocuments'));

const EVERY=8000;
// Somebody from another company: never sees the office's own pages.
const outside=s=>!!(s?.client||s?.builder||s?.engineer||s?.inspector);
export {useAction,useOffice};
const FIELD={InputLabelProps:{shrink:true},size:'small'};

export default function SharedOffice(){
  const [server,setServer]=useState(null),[key,setKey]=useState(savedKey),[state,setState]=useState(null),[error,setError]=useState(''),[ended,setEnded]=useState('');
  const {hash,pathname}=useLocation(),navigate=useNavigate(),rev=useRef(0);
  const invite=/^#entrar=([\w-]{43})$/.exec(hash)?.[1];
  useEffect(()=>{let here=true;sharedEnabled().then(r=>{if(here)setServer(r);});return()=>{here=false;};},[]);
  const enter=next=>{keepKey(next);rev.current=0;setState(null);setEnded('');setKey(next);navigate(pathname,{replace:true});};
  const refresh=useCallback(async()=>{
    if(!key)return;
    try{const next=await ask(key,`/state?rev=${rev.current}`);if(next){rev.current=next.rev;setState(next);}setError('');}
    catch(e){if(e.status===401){keepKey('');setKey('');setState(null);setEnded(e.message);}else setError(e.message);}
  },[key]);
  useEffect(()=>{
    if(!key||!server?.enabled)return;
    refresh();
    const tick=()=>{if(document.visibilityState!=='hidden')refresh();};
    const timer=setInterval(tick,EVERY);document.addEventListener('visibilitychange',tick);
    return()=>{clearInterval(timer);document.removeEventListener('visibilitychange',tick);};
  },[key,server,refresh]);
  // Without a key there is nobody here, and the menu is whole again.
  const client=outside(state),known=!!state||!key;
  useEffect(()=>{if(known)keepClient(client);},[client,known]);
  async function leave(){try{await ask(key,'/leave',{method:'POST'});}catch{/* the key is forgotten here anyway */}keepKey('');setKey('');setState(null);navigate('/oficina');}

  if(!server)return <LinearProgress/>;
  if(!server.enabled)return <div className="tool-head"><Typography component="h1" variant="h4">Proyectos de la oficina</Typography><Typography color="text.secondary">Este servidor no guarda proyectos compartidos. Quien lo administra puede activarlos; los pasos están en el archivo README.</Typography></div>;
  if(invite||!key)return <Entry invite={invite} setup={server.setup} onEnter={enter} ended={ended} member={!!key}/>;
  if(!state)return error?<Alert severity="error" action={<Button onClick={refresh}>Reintentar</Button>}>{error}</Alert>:<LinearProgress/>;
  return <OfficeContext.Provider value={{key,state,refresh,leave}}>
    {error&&<Alert severity="warning" sx={{mb:3}}>{error} Lo que ves puede no estar al día.</Alert>}
    {outside(state)?<ClientHome/>:<Routes>
      <Route index element={<Home/>}/>
      <Route path="proyecto/:id" element={<OfficeProject/>}/>
      <Route path="proyecto/:id/documentos" element={<Suspense fallback={<LinearProgress/>}><OfficeDocuments/></Suspense>}/>
      <Route path="proyecto/:id/mandante" element={<ClientOffice/>}/>
      <Route path="proyecto/:id/constructora" element={<BuilderOffice/>}/>
      <Route path="proyecto/:id/calculista" element={<EngineerOffice/>}/>
      <Route path="personas" element={<OfficePeople/>}/>
      <Route path="memoria" element={<OfficeMemory/>}/>
      <Route path="historial" element={<HistoryPage/>}/>
      <Route path="*" element={<Home/>}/>
    </Routes>}
  </OfficeContext.Provider>;
}

function Entry({invite,setup,onEnter,ended,member}){
  const [name,setName]=useState(''),[person,setPerson]=useState(''),[role,setRole]=useState('socio'),[secret,setSecret]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
  async function go(path,json){
    setBusy(true);setError('');
    try{onEnter((await ask('',path,{method:'POST',json})).key);}catch(e){setError(e.message);setBusy(false);}
  }
  if(invite)return <Stack spacing={3}>
    <div className="tool-head"><Typography component="h1" variant="h4">Te invitaron a un proyecto</Typography><Typography color="text.secondary">El enlace sirve una sola vez y deja tu acceso guardado en este navegador. Úsalo sólo en un equipo tuyo.{member?' Reemplaza el acceso que este navegador ya tenía.':''}</Typography></div>
    {error&&<Alert severity="error">{error}</Alert>}
    <Button variant="contained" size="large" disabled={busy} onClick={()=>go('/join',{invite})}>Entrar</Button>
  </Stack>;
  return <Stack spacing={4}>
    <div className="tool-head"><Typography component="h1" variant="h4">Un proyecto, todo el equipo</Typography><Typography color="text.secondary">Cada arquitecto propone sus cambios sobre el mismo modelo. Quien está a cargo los revisa y aprueba, y queda registrado quién hizo qué, cuándo y por qué.</Typography></div>
    {ended&&<Alert severity="info">{ended}</Alert>}
    <form className="office-form" onSubmit={e=>{e.preventDefault();go('/offices',{name,person,role,...(setup?{setup:secret}:{})});}}>
      <h2>Crear la oficina</h2>
      <TextField {...FIELD} required label="Nombre de la oficina" value={name} inputProps={{maxLength:80}} onChange={e=>setName(e.target.value)}/>
      <TextField {...FIELD} required label="Tu nombre" value={person} inputProps={{maxLength:80}} onChange={e=>setPerson(e.target.value)}/>
      <TextField {...FIELD} select label="Tu rol" value={role} onChange={e=>setRole(e.target.value)}>{ROLES.filter(r=>r[0]!=='arquitecto').map(([id,label])=><MenuItem key={id} value={id}>{label}</MenuItem>)}</TextField>
      {setup&&<TextField {...FIELD} required type="password" label="Clave del servidor" value={secret} autoComplete="off" onChange={e=>setSecret(e.target.value)}/>}
      {error&&<Alert severity="error">{error}</Alert>}
      <Button type="submit" variant="contained" size="large" disabled={busy}>Crear oficina</Button>
      <Typography variant="body2" color="text.secondary">¿Tu oficina ya existe? Pide un enlace a un socio o al gerente general.</Typography>
    </form>
  </Stack>;
}

export const Due=({project})=>project.due_date?<span className={project.days_late>0?'is-late':undefined}>{project.due_title||'Entrega'}, {calendar(project.due_date)}{project.days_late>0&&<> · {late(project.days_late)}</>}</span>:<span className="is-muted">Sin fecha</span>;

// Required documents of a project and how many somebody already reviewed.
const Documents=({to,required,reviewed})=><Link to={to}>{required?`${reviewed} de ${required} revisados`:'Sin requeridos'}</Link>;
const Owed=({overdue})=>overdue?<small className="is-late">{plural(overdue,'vencido','vencidos')}</small>:null;

function Home(){
  const {state,leave}=useOffice(),{me}=state,[creating,setCreating]=useState(false),[moving,setMoving]=useState(''),local=useLocalProjects(state.projects);
  const can=what=>me.can.includes(what),only=[...local.current,...local.archived],current=state.projects.filter(p=>!p.archived),archived=state.projects.filter(p=>p.archived);
  const decide=current.flatMap(p=>p.can.includes('approve')?p.waiting.map(w=>({...w,project:p})):[]);
  const answer=current.flatMap(p=>p.observations.filter(o=>o.owner_id===me.id).map(o=>({...o,project:p})));
  return <div className="office">
    <header className="office-head">
      <div className="tool-head"><Typography component="h1" variant="h4">{state.office}</Typography><Typography color="text.secondary">{me.name}, {roleName(me.role).toLowerCase()}</Typography></div>
      <nav aria-label="Oficina"><Link to="/oficina/memoria">Memoria{state.memory?.suggestions?` (${state.memory.suggestions})`:''}</Link><Link to="/oficina/personas">Personas</Link><Link to="/oficina/historial">Historial</Link><button type="button" onClick={()=>{if(window.confirm('¿Salir de la oficina en este navegador? Para volver a entrar necesitarás un enlace nuevo.'))leave();}}>Salir</button></nav>
    </header>

    {can('report')&&<Report/>}

    {(!!decide.length||!!answer.length)&&<section aria-labelledby="office-mine"><h2 id="office-mine">Espera tu respuesta</h2><ul className="office-list">
      {answer.map(o=><li key={o.id}><Link to={`/oficina/proyecto/${o.project.id}#obs-${o.number}`}><strong>Responder: {o.text}</strong><span>{o.project.name}, de {o.author}</span><span className={o.days_late>0?'is-late':undefined}>{o.days_late>0?late(o.days_late,'Venció hace'):`Hasta el ${calendar(o.due)}`}</span></Link></li>)}
      {decide.map(w=><li key={w.id}><Link to={`/oficina/proyecto/${w.project.id}`}><strong>Revisar: {w.title}</strong><span>{w.project.name}, de {w.author}</span><span>Desde el {moment(w.created_at)}</span></Link></li>)}
    </ul></section>}

    <section aria-labelledby="office-projects">
      <div className="office-bar"><h2 id="office-projects">Proyectos</h2><div className="office-tools"><MoveAll rows={only}/>{can('manage')&&!creating&&<Button variant="outlined" onClick={()=>setCreating(true)}>Nuevo proyecto</Button>}</div></div>
      {creating&&<ProjectForm onDone={()=>setCreating(false)}/>}
      <LocalNotes local={local}/>
      {current.length||local.current.length?<table className="office-table"><thead><tr><th>Proyecto</th><th>A cargo</th><th>Próxima entrega</th><th>Documentos</th><th>Versión vigente</th><th>Pendiente</th></tr></thead><tbody>
        {current.map(p=>{const missed=p.observations.filter(o=>o.days_late>0).length;return <tr key={p.id}>
          <td data-label=""><Link to={`/oficina/proyecto/${p.id}`}>{p.name}</Link><small>{p.stage}</small></td>
          <td data-label="A cargo">{p.lead_name||(p.documents?.owner?<>{p.documents.owner}<small>Según la lista de documentos</small></>:<span className="is-muted">Nadie</span>)}</td>
          <td data-label="Próxima entrega"><Due project={p}/></td>
          <td data-label="Documentos">{p.documents?<><Documents to={`/oficina/proyecto/${p.id}/documentos`} {...p.documents}/><Owed {...p.documents}/></>:<Link className="is-muted" to={`/oficina/proyecto/${p.id}/documentos`}>Sin lista</Link>}</td>
          <td data-label="Versión vigente">{p.version?<>{p.version}<small>{p.version_title}, {moment(p.version_at)}</small></>:<span className="is-muted">Sin modelo</span>}</td>
          <td data-label="Pendiente">{p.waiting.length?<span>{plural(p.waiting.length,'propuesta','propuestas')} por aprobar</span>:!p.observations.length&&<span className="is-muted">Nada</span>}
            {!!p.observations.length&&<small className={missed?'is-late':undefined}>{plural(p.observations.length,'observación','observaciones')} sin responder{missed?`, ${plural(missed,'vencida','vencidas')}`:''}</small>}</td>
        </tr>;})}
        {local.current.map(r=><React.Fragment key={r.origin}><tr className="is-local">
          <td data-label=""><Link to={copyAt(r)}>{r.name}</Link><small>Sólo en este navegador</small></td>
          <td data-label="A cargo">{r.owner||<span className="is-muted">Nadie</span>}</td>
          <td data-label="Próxima entrega">{r.due?calendar(r.due):<span className="is-muted">Sin fecha</span>}</td>
          <td data-label="Documentos"><Documents to={copyAt(r)} {...r}/></td>
          <td data-label="Versión vigente"><span className="is-muted">Sin modelo</span></td>
          <td data-label="Pendiente">{moving===r.origin?<span className="is-muted">Pasando a la oficina</span>:<Button size="small" variant="outlined" onClick={()=>setMoving(r.origin)} aria-label={'Pasar '+r.name+' a la oficina'}>Pasar a la oficina</Button>}</td>
        </tr>{moving===r.origin&&<tr className="is-form"><td colSpan={6} data-label=""><MoveForm row={r} onDone={()=>setMoving('')}/></td></tr>}</React.Fragment>)}
      </tbody></table>:!creating&&<p>{can('manage')?'Crea el primer proyecto para subir su modelo e invitar al equipo.':'Todavía no hay proyectos. Los crea un socio o el gerente general.'}</p>}
      {!!(archived.length+local.archived.length)&&<details className="office-more"><summary>{plural(archived.length+local.archived.length,'proyecto archivado','proyectos archivados')}</summary><ul>{archived.map(p=><li key={p.id}><Link to={`/oficina/proyecto/${p.id}`}>{p.name}</Link></li>)}{local.archived.map(r=><li key={r.origin}><Link to={copyAt(r)}>{r.name}</Link>, sólo en este navegador. {moving===r.origin?<MoveForm row={r} onDone={()=>setMoving('')}/>:<Button size="small" onClick={()=>setMoving(r.origin)}>Pasar a la oficina</Button>}</li>)}</ul></details>}
    </section>
  </div>;
}

// What a partner or manager needs to know without opening a project.
function Report(){
  const {key,state}=useOffice(),[days,setDays]=useState(7),[report,setReport]=useState(null),{busy,error,run}=useAction();
  useEffect(()=>{let here=true;ask(key,`/report?days=${days}`).then(r=>{if(here)setReport(r);},()=>{});return()=>{here=false;};},[key,days,state.rev]);
  if(!report)return <section className="office-report" aria-busy="true"/>;
  const missed=report.unanswered.filter(o=>o.days_late>0),events=report.events.filter(e=>e.project_id).slice(0,6);
  return <section className="office-report" aria-labelledby="office-now">
    <h2 id="office-now" className="visually-hidden">Resumen</h2>
    <dl>
      <div><dt>Entregas atrasadas</dt><dd className={report.late.length?'is-late':undefined}>{report.late.length}</dd></div>
      <div><dt>Propuestas por aprobar</dt><dd>{report.waiting.length}</dd></div>
      <div><dt>Observaciones vencidas sin respuesta</dt><dd className={missed.length?'is-late':undefined}>{missed.length}</dd></div>
      <div><dt>Versiones aprobadas en {days} días</dt><dd>{report.approved}</dd></div>
    </dl>
    {!!missed.length&&<div><h3>Nadie respondió a tiempo</h3><ul className="office-list">{missed.slice(0,8).map(o=><li key={o.id}><Link to={`/oficina/proyecto/${o.project_id}#obs-${o.number}`}><strong>{o.text}</strong><span>{o.project}. Debía responder {o.owner}</span><span className="is-late">{late(o.days_late,'Venció hace')}</span></Link></li>)}</ul></div>}
    <div><div className="office-bar"><h3>Últimos movimientos</h3><div className="office-tools">
      <label>Período <select value={days} onChange={e=>setDays(Number(e.target.value))}>{[7,30,90].map(n=><option key={n} value={n}>{n} días</option>)}</select></label>
      <Button variant="outlined" disabled={busy} onClick={()=>run(()=>saveFile(key,`/report.pdf?days=${days}`,`resumen-${report.today}.pdf`))}>Descargar informe PDF</Button></div></div>
      {error&&<Alert severity="error">{error}</Alert>}
      <Events events={events}/>{!events.length&&<p className="is-muted">Sin movimientos en este período.</p>}</div>
  </section>;
}

export const Events=({events,single})=><ol className="office-events">{events.map(e=><li key={e.seq}><time dateTime={e.at}>{moment(e.at)}</time><span>{!single&&e.project&&<b>{e.project}. </b>}{e.text}</span></li>)}</ol>;

export function History({project}){
  const {key,state}=useOffice(),[pages,setPages]=useState([]),{busy,error,run}=useAction();
  const query=project?`project=${project}`:'';
  useEffect(()=>{let here=true;ask(key,`/history?${query}`).then(r=>{if(here)setPages([r]);},()=>{});return()=>{here=false;};},[key,query,state.rev]);
  if(!pages.length)return <LinearProgress/>;
  const events=pages.flatMap(p=>p.events),last=pages[pages.length-1];
  return <Stack spacing={2}>
    {pages[0].intact?<Typography variant="body2" color="text.secondary">Nadie puede editar ni borrar estos registros desde la aplicación. Cada uno lleva la huella del anterior y todas coinciden.</Typography>
      :<Alert severity="error">El historial no coincide con su huella: alguien alteró la base de datos del servidor. Recupera una copia de seguridad.</Alert>}
    <Events events={events} single={!!project}/>
    {error&&<Alert severity="error">{error}</Alert>}
    <Stack direction="row" spacing={2}>{last.more&&<Button variant="outlined" disabled={busy} onClick={async()=>{const r=await run(()=>ask(key,`/history?${query}&before=${events[events.length-1].seq}`));if(r)setPages(p=>[...p,r]);}}>Ver anteriores</Button>}
      <Button disabled={busy} onClick={()=>run(()=>saveFile(key,`/history.csv?${query}`,'historial.csv'))}>Descargar en CSV</Button></Stack>
  </Stack>;
}
const HistoryPage=()=><div className="office"><div className="tool-head"><Link className="office-back" to="/oficina">Volver a la oficina</Link><Typography component="h1" variant="h4">Historial</Typography></div><History/></div>;

export function ProjectForm({project,onDone}){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),navigate=useNavigate();
  const [v,setV]=useState({name:project?.name||'',stage:project?.stage||state.stages[0],lead:project?.lead||'',due_title:project?.due_title||'',due_date:project?.due_date||''});
  const put=k=>e=>setV(x=>({...x,[k]:e.target.value})),eligible=state.members.filter(m=>m.role!=='gerencia');
  async function submit(e){
    e.preventDefault();
    const done=await run(()=>project?ask(key,`/projects/${project.id}`,{method:'PATCH',json:v}):ask(key,'/projects',{method:'POST',json:v}));
    if(done){onDone();if(done.id)navigate(`/oficina/proyecto/${done.id}`);}
  }
  return <form className="office-form is-wide" onSubmit={submit}>
    <TextField {...FIELD} required autoFocus label="Nombre del proyecto" value={v.name} inputProps={{maxLength:80}} onChange={put('name')}/>
    <TextField {...FIELD} select label="Etapa" value={v.stage} onChange={put('stage')}>{state.stages.map(s=><MenuItem key={s} value={s}>{s}</MenuItem>)}</TextField>
    <TextField {...FIELD} select label="A cargo" value={v.lead} SelectProps={{displayEmpty:true}} helperText="Aprueba los cambios de este proyecto, además de los socios." onChange={put('lead')}><MenuItem value="">Nadie todavía</MenuItem>{eligible.map(m=><MenuItem key={m.id} value={m.id}>{m.name}</MenuItem>)}</TextField>
    <TextField {...FIELD} label="Próxima entrega" placeholder="Ingreso a la DOM" value={v.due_title} inputProps={{maxLength:80}} onChange={put('due_title')}/>
    <TextField {...FIELD} type="date" label="Fecha de entrega" value={v.due_date} onChange={put('due_date')}/>
    {error&&<Alert severity="error">{error}</Alert>}
    <div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>{project?'Guardar':'Crear proyecto'}</Button><Button disabled={busy} onClick={onDone}>Cancelar</Button>
      {project&&<Button disabled={busy} onClick={async()=>{if(await run(()=>ask(key,`/projects/${project.id}`,{method:'PATCH',json:{archived:!project.archived}})))onDone();}}>{project.archived?'Reabrir proyecto':'Archivar proyecto'}</Button>}</div>
  </form>;
}
