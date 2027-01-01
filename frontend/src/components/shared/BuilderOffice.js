import React,{useEffect,useState} from 'react';
import {Link,useParams} from 'react-router-dom';
import {Alert,Button,LinearProgress,MenuItem,TextField,Typography} from '@mui/material';
import {ask} from './officeClient';
import {moment,plural} from './officeWords';
import {useAction,useOffice} from './SharedOffice';
import {People,Share} from './ClientOffice';
import BuilderView,{Questions,ownersOf} from './BuilderView';
import './Client.css';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
const WORDS={path:'/builder',label:'Nombre de la constructora',share:'Sumar a la constructora',does:'Recibe los planos, los acepta u objeta y hace consultas a nombre de la constructora.'};

const ITO={path:'/inspector',label:'Nombre de la empresa o del ITO',share:'Sumar al ITO',does:'Revisa cada entrega y consulta a la oficina o a la constructora.'};

// What the office sends to whoever builds a project, and the page that both read.
export default function BuilderOffice(){
  const {id}=useParams(),{key,state}=useOffice(),[view,setView]=useState(null),[failed,setFailed]=useState(''),[tab,setTab]=useState('office');
  useEffect(()=>{let here=true;ask(key,`/builder/projects/${id}`).then(r=>{if(here){setView(r);setFailed('');}},e=>{if(here)setFailed(e.message);});return()=>{here=false;};},[key,id,state.rev]);
  const project=state.projects.find(p=>p.id===id);
  if(!project||failed&&!view)return <Alert severity="info" action={<Button component={Link} to="/oficina">Volver</Button>}>{failed||'Este proyecto no existe o no tienes acceso.'}</Alert>;
  if(!view)return <LinearProgress/>;
  const can=a=>view.office.can.includes(a),shared=view.company&&view.active;
  return <div className="office client">
    <div className="tool-head"><Link className="office-back" to={`/oficina/proyecto/${id}`}>{project.name}</Link><Typography component="h1" variant="h4">{shared?view.company:'La constructora'}</Typography>
      <Typography color="text.secondary">{shared?'Ve sólo lo que le entregas. Las propuestas, las observaciones internas, los pagos y los costos que declaraste quedan en la oficina. De lo que respondió el mandante, ve sólo si dio su visto bueno a un cambio.':'Dale a quien construye los planos vigentes y un lugar para consultar. Queda escrito qué versión recibió, qué cambió desde el contrato y quién respondió a tiempo.'}</Typography></div>
    {!shared?can('people')?<Share view={view} words={WORDS}/>:<p>Un socio o el gerente general puede sumar a la constructora de este proyecto.</p>:<>
      <div className="client-tabs" role="group" aria-label="Vista"><button type="button" aria-pressed={tab==='office'} onClick={()=>setTab('office')}>Lo que preparas</button><button type="button" aria-pressed={tab==='builder'} onClick={()=>setTab('builder')}>Lo que ven todos</button></div>
      {tab==='builder'?<BuilderView view={view} readOnly/>:<>
        <Deliver view={view} can={can}/>
        {!!view.deliveries.length&&<Contract view={view} can={can}/>}
        <Questions view={view} office={view.office} path="/observations/" can={project.can} owners={ownersOf(view)} ask={view.inspector?.active?'Hacer una consulta':undefined}/>
        <People view={view} can={can} words={WORDS}/>
        <Inspector view={view} can={can}/>
      </>}
    </>}
  </div>;
}

// Whoever inspects the works reads the builder's page, and reviews each delivery.
function Inspector({view,can}){
  const {inspector}=view,mine={...view,...inspector,office:{...view.office,companies:view.office.inspectors}};
  if(inspector?.active)return <People view={mine} can={can} words={ITO}/>;
  return <section aria-labelledby="builder-ito"><h2 id="builder-ito">Inspección técnica de la obra</h2>
    <p>Suma al ITO para que revise cada entrega. Lee la misma página que ustedes y la constructora, con los mismos plazos, y no ve propuestas, costos ni pagos.</p>
    {can('people')?<Share view={{...mine,company:inspector?.company||''}} words={ITO}/>:<p className="is-muted">Lo suma un socio o el gerente general.</p>}</section>;
}

function Deliver({view,can}){
  const {unsent,version}=view.office,last=view.deliveries[0];
  const answer=last&&{accepted:`${last.decider} la aceptó el ${moment(last.decided_at||last.created_at)}.`,objected:`${last.decider} la objetó: ${last.note}`,open:last.days_late>0?`No la ha respondido, y el plazo venció hace ${plural(last.days_late,'día','días')}.`:last.receipts.length?'La abrió y todavía no responde.':'Todavía no la abre.'}[last.status];
  return <section aria-labelledby="builder-deliver"><h2 id="builder-deliver">{unsent.length?last?plural(unsent.length,'cambio sin entregar','cambios sin entregar'):'Falta la primera entrega':last?'La constructora tiene los planos vigentes':'Todavía no hay qué entregar'}</h2>
    {last&&<p className={last.status==='objected'||last.days_late>0?'office-note':'is-muted'}>Entrega {last.number}, del {moment(last.created_at)}. {answer}</p>}
    {unsent.length?can('deliver')?<DeliverForm key={version} view={view}/>:<p>Los entrega un socio, el gerente general o el arquitecto a cargo.</p>:!last&&<p className="is-muted">Cuando el proyecto tenga su primera versión aprobada, podrás entregarla.</p>}</section>;
}
function DeliverForm({view}){
  const {key}=useOffice(),{busy,error,run}=useAction(),{unsent,version}=view.office,first=!view.deliveries.length,next=(view.deliveries[0]?.number||0)+1;
  const [open,setOpen]=useState(false),[message,setMessage]=useState(''),[items,setItems]=useState(()=>unsent.map(({title,reason,asked_by})=>({title,reason,asked_by})));
  const put=(i,k)=>e=>setItems(x=>x.map((o,n)=>n===i?{...o,[k]:e.target.value}:o)),silent=items.filter(i=>!i.asked_by.trim()).length;
  async function submit(e){e.preventDefault();if(await run(()=>ask(key,`/builder/projects/${view.id}/deliveries`,{method:'POST',json:{version,message,changes:items.map((d,i)=>({version:unsent[i].version,...d}))}})))setOpen(false);}
  if(!open)return <div className="office-actions builder-open"><Button variant="contained" onClick={()=>setOpen(true)}>Preparar la entrega {next}</Button><span className="is-muted">{first?`Con la versión ${version}, la vigente.`:unsent.map(u=>u.title).join(', ')}</span></div>;
  return <form className="office-form is-wide" onSubmit={submit}>
    <TextField {...FIELD} fullWidth multiline minRows={2} label="Mensaje (opcional)" value={message} inputProps={{maxLength:1000}} onChange={e=>setMessage(e.target.value)}/>
    {!first&&items.map((d,i)=><fieldset className="client-item" key={unsent[i].version}><legend>Versión {unsent[i].version}</legend>
      <TextField {...FIELD} required fullWidth label="Qué cambia, en palabras simples" value={d.title} inputProps={{maxLength:80}} onChange={put(i,'title')}/>
      <TextField {...FIELD} fullWidth multiline minRows={2} label="Por qué (opcional)" value={d.reason} inputProps={{maxLength:600}} onChange={put(i,'reason')}/>
      <TextField {...FIELD} fullWidth label="Quién lo pidió" value={d.asked_by} inputProps={{maxLength:80}} onChange={put(i,'asked_by')}/></fieldset>)}
    <p className="is-muted">{first?'':`El motivo viene de la propuesta interna: revísalo antes de enviarlo. El costo que declaraste no se muestra.${silent?` ${plural(silent,'cambio no dice','cambios no dicen')} quién lo pidió, y así quedará escrito.`:''} `}Tendrá {plural(view.days,'día','días')} para responder.</p>
    {error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress/>}
    <div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Enviar la entrega {next}</Button><Button disabled={busy} onClick={()=>setOpen(false)}>Cancelar</Button></div></form>;
}

function Contract({view,can}){
  const {key}=useOffice(),{busy,error,run}=useAction(),{contract,new_contract:next,comparison:c}=view;
  const [open,setOpen]=useState(false),[delivery,setDelivery]=useState(contract?.delivery_id||view.deliveries[0].id),[days,setDays]=useState(String(view.days)),[note,setNote]=useState('');
  async function submit(e){e.preventDefault();if(await run(()=>ask(key,`/builder/projects/${view.id}/contract`,{method:'POST',json:{delivery,days:Number(days),note}})))setOpen(false);}
  return <section aria-labelledby="builder-agreed"><h2 id="builder-agreed">Plano contratado</h2>
    <p>{contract?`Entrega ${contract.delivery}, con ${plural(contract.days,'día','días')} para responder. ${contract.decider} lo aceptó el ${moment(contract.decided_at)}.`:'Define con qué entrega se firmó el contrato. Desde que la constructora lo acepte, cada cambio se mide contra ella. El mandante también verá esa comparación.'}{next?.status==='open'?` Propusiste la entrega ${next.delivery}, con ${plural(next.days,'día','días')}, y espera respuesta.`:''}{next?.status==='objected'?` ${next.decider} objetó tu última propuesta: ${next.note}`:''}</p>
    {c&&<p>{c.verdict}</p>}
    {!open&&can('contract')&&<div className="office-actions"><Button variant={contract||next?'outlined':'contained'} onClick={()=>setOpen(true)}>{contract||next?'Proponer otro acuerdo':'Proponer el plano contratado'}</Button></div>}
    {open&&<form className="office-form is-wide" onSubmit={submit}>
      <TextField {...FIELD} required select label="Con qué entrega se contrató" value={delivery} onChange={e=>setDelivery(e.target.value)}>{view.deliveries.map(d=><MenuItem key={d.id} value={d.id}>Entrega {d.number}, del {moment(d.created_at)}</MenuItem>)}</TextField>
      <TextField {...FIELD} required type="number" label="Días que tiene cada parte para responder" value={days} inputProps={{min:1,max:90}} helperText="Rige igual para la oficina y la constructora." onChange={e=>setDays(e.target.value)}/>
      <TextField {...FIELD} fullWidth label="Nota (opcional)" value={note} inputProps={{maxLength:400}} onChange={e=>setNote(e.target.value)}/>
      {error&&<Alert severity="error">{error}</Alert>}<div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Proponer a la constructora</Button><Button disabled={busy} onClick={()=>setOpen(false)}>Cancelar</Button></div></form>}
  </section>;
}
