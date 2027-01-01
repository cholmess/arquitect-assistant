import React,{useEffect,useState} from 'react';
import {Link,Navigate,Route,Routes,useParams} from 'react-router-dom';
import {Alert,Button,LinearProgress,Typography} from '@mui/material';
import {ask,saveFile} from './officeClient';
import {plural} from './officeWords';
import {Due,useAction,useOffice} from './SharedOffice';
import ClientView from './ClientView';
import BuilderView from './BuilderView';
import EngineerView from './EngineerView';

// What somebody from another company finds when they enter: the client's, or the one that builds.
const SIDES={client:{path:'/client',View:ClientView,between:'para'},builder:{path:'/builder',View:BuilderView,between:'y'},inspector:{path:'/builder',View:BuilderView,between:'y'},engineer:{path:'/engineer',View:EngineerView,between:'y',sent:'Revisión'}};
const sideOf=state=>SIDES[['builder','inspector','engineer'].find(k=>state[k])||'client'];
export default function ClientHome(){
  const {state}=useOffice();
  return <Routes>
    <Route index element={state.projects.length===1?<Navigate to={`/oficina/proyecto/${state.projects[0].id}`} replace/>:<List/>}/>
    <Route path="proyecto/:id" element={<Page/>}/>
    <Route path="*" element={<Navigate to="/oficina" replace/>}/>
  </Routes>;
}
function Leave(){
  const {leave}=useOffice();
  return <button type="button" onClick={()=>{if(window.confirm('¿Salir en este navegador? Para volver a entrar necesitarás un enlace nuevo.'))leave();}}>Salir</button>;
}
function List(){
  const {state}=useOffice(),{sent='Entrega'}=sideOf(state);
  return <div className="office"><header className="office-head"><div className="tool-head"><Typography component="h1" variant="h4">{state.me.company}</Typography><Typography color="text.secondary">{state.me.name}. Proyectos que te comparte {state.office}.</Typography></div><nav aria-label="Cuenta"><Leave/></nav></header>
    {state.projects.length?<table className="office-table"><thead><tr><th>Proyecto</th><th>Próxima entrega</th><th>Última {sent.toLowerCase()}</th><th>Espera tu respuesta</th></tr></thead><tbody>{state.projects.map(p=><tr key={p.id}>
      <td data-label=""><Link to={`/oficina/proyecto/${p.id}`}>{p.name}</Link><small>{p.stage}</small></td><td data-label="Próxima entrega"><Due project={p}/></td><td data-label={`Última ${sent.toLowerCase()}`}>{p.deliveries[0]?`${sent} ${p.deliveries[0].number}`:<span className="is-muted">Ninguna</span>}</td>
      <td data-label="Espera">{p.waiting.length?plural(p.waiting.length,'cosa','cosas'):<span className="is-muted">Nada</span>}</td></tr>)}</tbody></table>:<p>La oficina no te comparte ningún proyecto en este momento.</p>}</div>;
}
function Page(){
  const {id}=useParams(),{key,state}=useOffice(),{path,View,between}=sideOf(state),{busy,error,run}=useAction(),[view,setView]=useState(null),[failed,setFailed]=useState(''),[linked,setLinked]=useState('');
  useEffect(()=>{let here=true;ask(key,`${path}/projects/${id}`).then(r=>{if(here){setView(r);setFailed('');}},e=>{if(here)setFailed(e.message);});return()=>{here=false;};},[key,path,id,state.rev]);
  const another=()=>run(async()=>{const r=await ask(key,`/members/${state.me.id}/link`,{method:'POST'});setLinked(`${window.location.origin}/oficina#entrar=${r.invite}`);});
  // No longer shared: nothing of it stays on the screen.
  if(!state.projects.some(p=>p.id===id))return <Navigate to="/oficina" replace/>;
  if(failed&&!view)return <Alert severity="info">{failed}</Alert>;
  if(!view)return <LinearProgress/>;
  return <div className="office client">
    <header className="office-head"><div className="tool-head">{state.projects.length>1&&<Link className="office-back" to="/oficina">Todos los proyectos</Link>}<Typography component="h1" variant="h4">{view.name}</Typography>
      <p className="office-facts"><span>{state.office} {between} {view.company}</span>{state.inspector&&<span>Revisa {view.inspector.company}</span>}<span>{view.stage}</span><Due project={view}/></p></div>
      <nav aria-label="Proyecto"><button type="button" disabled={busy} onClick={()=>run(()=>saveFile(key,`${path}/projects/${id}/report.pdf`,`informe-${state.today}.pdf`))}>Informe PDF</button><button type="button" disabled={busy} onClick={another}>Otro equipo</button><Leave/></nav></header>
    {failed&&<Alert severity="warning">{failed}</Alert>}{error&&<Alert severity="error">{error}</Alert>}
    {linked&&<div className="office-link" role="status"><strong>Enlace para entrar desde otro equipo tuyo</strong><p>Entra con tu nombre: no lo compartas. Sirve una vez y vence en 7 días.</p><input readOnly aria-label="Enlace para tu otro equipo" value={linked} onFocus={e=>e.target.select()}/><div className="office-actions"><Button onClick={()=>setLinked('')}>Listo</Button></div></div>}
    <View view={view}/></div>;
}
