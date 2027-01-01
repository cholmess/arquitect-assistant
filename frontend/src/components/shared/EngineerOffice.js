import React,{useEffect,useState} from 'react';
import {Link,useParams} from 'react-router-dom';
import {Alert,Button,LinearProgress,TextField,Typography} from '@mui/material';
import {ask} from './officeClient';
import {moment,plural} from './officeWords';
import {useAction,useOffice} from './SharedOffice';
import {People,Share} from './ClientOffice';
import {Questions} from './BuilderView';
import EngineerView,{touches} from './EngineerView';
import './Client.css';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
const WORDS={path:'/engineer',label:'Nombre del calculista o de su oficina',share:'Sumar al calculista',does:'Revisa lo que toca la estructura y consulta a la oficina.'};

// What the office sends to the structural engineer of a project, and the page that both read.
export default function EngineerOffice(){
  const {id}=useParams(),{key,state}=useOffice(),[view,setView]=useState(null),[failed,setFailed]=useState(''),[tab,setTab]=useState('office');
  useEffect(()=>{let here=true;ask(key,`/engineer/projects/${id}`).then(r=>{if(here){setView(r);setFailed('');}},e=>{if(here)setFailed(e.message);});return()=>{here=false;};},[key,id,state.rev]);
  const project=state.projects.find(p=>p.id===id);
  if(!project||failed&&!view)return <Alert severity="info" action={<Button component={Link} to="/oficina">Volver</Button>}>{failed||'Este proyecto no existe o no tienes acceso.'}</Alert>;
  if(!view)return <LinearProgress/>;
  const can=a=>view.office.can.includes(a),shared=view.company&&view.active;
  return <div className="office client">
    <div className="tool-head"><Link className="office-back" to={`/oficina/proyecto/${id}`}>{project.name}</Link><Typography component="h1" variant="h4">{shared?view.company:'El calculista'}</Typography>
      <Typography color="text.secondary">{shared?'Ve sólo las versiones que le envías, con lo que toca la estructura por delante. No ve propuestas, observaciones internas, costos ni pagos.':'Dale a quien calcula la estructura cada versión con lo que le afecta ya separado. Queda escrito qué revisó, cuándo y qué observó.'}</Typography></div>
    {!shared?can('people')?<Share view={view} words={WORDS}/>:<p>Un socio o el gerente general puede sumar al calculista de este proyecto.</p>:<>
      <div className="client-tabs" role="group" aria-label="Vista"><button type="button" aria-pressed={tab==='office'} onClick={()=>setTab('office')}>Lo que preparas</button><button type="button" aria-pressed={tab==='engineer'} onClick={()=>setTab('engineer')}>Lo que ven ambos</button></div>
      {tab==='engineer'?<EngineerView view={view} readOnly/>:<>
        <Send view={view} can={can}/>
        <Questions view={view} office={view.office} base="/engineer" path="/observations/" can={project.can} owners={view.people.map(p=>({...p,company:view.company}))} ask="Consultar al calculista"/>
        <People view={view} can={can} words={WORDS}/>
      </>}
    </>}
  </div>;
}

function Send({view,can}){
  const {unsent,version}=view.office,last=view.deliveries[0],touching=unsent.filter(u=>u.elements).length;
  const answer=last&&{accepted:`${last.decider} la revisó sin observaciones el ${moment(last.decided_at||last.created_at)}.`,objected:`${last.decider} la observó: ${last.note}`,open:last.days_late>0?`No la ha respondido, y el plazo venció hace ${plural(last.days_late,'día','días')}.`:last.receipts.length?'La abrió y todavía no responde.':'Todavía no la abre.'}[last.status];
  return <section aria-labelledby="engineer-send"><h2 id="engineer-send">{!unsent.length?last?'El calculista tiene la versión vigente':'Todavía no hay qué enviar':!last?'Falta el primer envío':touching?plural(touching,'cambio toca o puede tocar la estructura','cambios tocan o pueden tocar la estructura'):'Ningún cambio pendiente toca la estructura'}</h2>
    {last&&<p className={last.status==='objected'||last.days_late>0?'office-note':'is-muted'}>Revisión {last.number}, del {moment(last.created_at)}. {answer}</p>}
    {unsent.length?can('deliver')?<SendForm key={version} view={view} urgent={!last||!!touching}/>:<p>Lo envía un socio, el gerente general o el arquitecto a cargo.</p>:!last&&<p className="is-muted">Cuando el proyecto tenga su primera versión aprobada, podrás enviarla.</p>}</section>;
}
function SendForm({view,urgent}){
  const {key}=useOffice(),{busy,error,run}=useAction(),{unsent,version}=view.office,first=!view.deliveries.length,next=(view.deliveries[0]?.number||0)+1;
  const [open,setOpen]=useState(false),[message,setMessage]=useState(''),[days,setDays]=useState(String(view.days)),[items,setItems]=useState(()=>unsent.map(({title,reason})=>({title,reason})));
  const put=(i,k)=>e=>setItems(x=>x.map((o,n)=>n===i?{...o,[k]:e.target.value}:o));
  async function submit(e){e.preventDefault();if(await run(()=>ask(key,`/engineer/projects/${view.id}/reviews`,{method:'POST',json:{version,message,days:Number(days),changes:items.map((d,i)=>({version:unsent[i].version,...d}))}})))setOpen(false);}
  if(!open)return <>{!first&&<ul className="builder-told">{unsent.map(u=><li key={u.version}><b>{u.title}</b><small>{touches(u)}</small></li>)}</ul>}
    <div className="office-actions builder-open"><Button variant={urgent?'contained':'outlined'} onClick={()=>setOpen(true)}>Preparar la revisión {next}</Button>{first&&<span className="is-muted">Con la versión {version}, la vigente.</span>}</div></>;
  return <form className="office-form is-wide" onSubmit={submit}>
    <TextField {...FIELD} fullWidth multiline minRows={2} label="Mensaje (opcional)" value={message} inputProps={{maxLength:1000}} onChange={e=>setMessage(e.target.value)}/>
    {!first&&items.map((d,i)=><fieldset className="client-item" key={unsent[i].version}><legend>Versión {unsent[i].version}. {touches(unsent[i])}</legend>
      <TextField {...FIELD} required fullWidth label="Qué cambia, en palabras simples" value={d.title} inputProps={{maxLength:80}} onChange={put(i,'title')}/>
      <TextField {...FIELD} fullWidth multiline minRows={2} label="Por qué (opcional)" value={d.reason} inputProps={{maxLength:600}} onChange={put(i,'reason')}/></fieldset>)}
    <TextField {...FIELD} required type="number" label="Plazo en días corridos" value={days} inputProps={{min:view.days,max:90}} helperText={`El mínimo es ${plural(view.days,'día','días')} para ambas partes.`} onChange={e=>setDays(e.target.value)}/>
    {!first&&<p className="is-muted">El motivo viene de la propuesta interna: revísalo antes de enviarlo. Lo que toca la estructura lo dice el modelo, no quien envía.</p>}
    {error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress/>}
    <div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Enviar la revisión {next}</Button><Button disabled={busy} onClick={()=>setOpen(false)}>Cancelar</Button></div></form>;
}
