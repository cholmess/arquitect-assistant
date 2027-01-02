import React,{useEffect,useState} from 'react';
import {Link,useParams} from 'react-router-dom';
import {Alert,Button,LinearProgress,MenuItem,TextField,Typography} from '@mui/material';
import {ask} from './officeClient';
import {moment,plural} from './officeWords';
import {money,readMoney,writeMoney} from './clientWords';
import {useAction,useOffice} from './SharedOffice';
import {InviteLink} from './OfficePeople';
import ClientView from './ClientView';
import './Client.css';

// The words of each company that the office brings in.
const CLIENT={path:'/client',label:'Empresa o persona que encarga el proyecto',share:'Compartir con el mandante',does:'Da el visto bueno y revisa los cobros a nombre del mandante.'};
const FIELD={InputLabelProps:{shrink:true},size:'small'};
const whole=t=>/^-?\d{1,4}$/.test(t.trim())?Number(t):null;
const badMoney=t=>!!t.trim()&&readMoney(t)===null,badDays=t=>!!t.trim()&&whole(t)===null;
const draft=c=>({title:c.title,reason:c.reason,asked_by:c.asked_by,cost:writeMoney(c.cost),delay:c.delay===null?'':String(c.delay)});
const sent=d=>({title:d.title,reason:d.reason,asked_by:d.asked_by,cost:d.cost.trim()?readMoney(d.cost):null,delay:d.delay.trim()?whole(d.delay):null});

// What the office shares with the client of a project, and how the client sees it.
export default function ClientOffice(){
  const {id}=useParams(),{key,state}=useOffice(),[view,setView]=useState(null),[failed,setFailed]=useState(''),[tab,setTab]=useState('office');
  useEffect(()=>{let here=true;ask(key,`/client/projects/${id}`).then(r=>{if(here){setView(r);setFailed('');}},e=>{if(here)setFailed(e.message);});return()=>{here=false;};},[key,id,state.rev]);
  const project=state.projects.find(p=>p.id===id);
  if(!project||failed&&!view)return <Alert severity="info" action={<Button component={Link} to="/oficina">Volver</Button>}>{failed||'Este proyecto no existe o no tienes acceso.'}</Alert>;
  if(!view)return <LinearProgress/>;
  const can=a=>view.office.can.includes(a),shared=view.company&&view.active;
  return <div className="office client">
    <div className="tool-head"><Link className="office-back" to={`/oficina/proyecto/${id}`}>{project.name}</Link><Typography component="h1" variant="h4">{shared?view.company:'El mandante'}</Typography>
      <Typography color="text.secondary">{shared?'Ve sólo lo que le presentas. Las propuestas, las observaciones internas y las versiones sin presentar quedan en la oficina. Cuando hay un plano contratado, también ve qué recibió la constructora desde entonces.':'Dale a quien paga el proyecto una página donde vea qué cambió, quién lo pidió y qué está pagando. Tú decides qué le presentas.'}</Typography></div>
    {!shared?can('people')?<Share view={view}/>:<p>Un socio o el gerente general puede compartir este proyecto con su mandante.</p>:<>
      <div className="client-tabs" role="group" aria-label="Vista"><button type="button" aria-pressed={tab==='office'} onClick={()=>setTab('office')}>Lo que preparas</button><button type="button" aria-pressed={tab==='client'} onClick={()=>setTab('client')}>Como lo ve el mandante</button></div>
      {tab==='client'?<ClientView view={view} readOnly/>:<>
        <Deliver view={view} can={can}/>
        <Objected view={view} can={can}/>
        {can('bill')&&<Billing view={view}/>}
        <People view={view} can={can}/>
      </>}
    </>}
  </div>;
}

export function Share({view,words=CLIENT}){
  const {key}=useOffice(),{id}=useParams(),{busy,error,run}=useAction(),[name,setName]=useState(view.company||'');
  return <form className="office-form" onSubmit={e=>{e.preventDefault();run(()=>ask(key,`${words.path}/projects/${id}`,{method:'PATCH',json:{name}}));}}>
    <TextField {...FIELD} required label={words.label} value={name} inputProps={{maxLength:80,list:`companies-${words.path.slice(1)}`}} onChange={e=>setName(e.target.value)}/>
    <datalist id={`companies-${words.path.slice(1)}`}>{view.office.companies.map(c=><option key={c} value={c}/>)}</datalist>
    {error&&<Alert severity="error">{error}</Alert>}<Button type="submit" variant="contained" disabled={busy}>{words.share}</Button></form>;
}

export function People({view,can,words=CLIENT}){
  const {key}=useOffice(),{busy,error,run}=useAction(),[name,setName]=useState(''),[link,setLink]=useState(null);
  const link_=async(person,work)=>{const r=await run(work);if(r)setLink({person,invite:r.invite});return r;};
  return <section aria-labelledby={`access-${words.path.slice(1)}`}><h2 id={`access-${words.path.slice(1)}`}>Quién entra por {view.company}</h2>
    {error&&<Alert severity="error">{error}</Alert>}{link&&<InviteLink link={link} onDone={()=>setLink(null)}/>}
    {!!view.people.length&&<table className="office-table"><thead><tr><th>Nombre</th><th>Acceso</th><th><span className="visually-hidden">Acciones</span></th></tr></thead><tbody>{view.people.map(p=><tr key={p.id}><td data-label="">{p.name}</td><td data-label="Acceso">{p.joined_at?'Activo':'Aún no entra'}</td>
      <td data-label="">{can('people')&&<div className="office-actions">{!p.joined_at&&<Button size="small" disabled={busy} onClick={()=>link_(p.name,()=>ask(key,`/members/${p.id}/link`,{method:'POST'}))}>Nuevo enlace</Button>}<Button size="small" disabled={busy} onClick={()=>{if(window.confirm(`¿Quitar el acceso a ${p.name}? Lo que respondió queda en el historial.`))run(()=>ask(key,`/members/${p.id}`,{method:'PATCH',json:{active:false}}));}}>Quitar acceso</Button></div>}</td></tr>)}</tbody></table>}
    {can('people')&&<><form className="office-form client-invite" onSubmit={async e=>{e.preventDefault();if(await link_(name,()=>ask(key,`${words.path}/projects/${view.id}/people`,{method:'POST',json:{name}})))setName('');}}>
      <TextField {...FIELD} required label="Nombre de la persona" value={name} helperText={words.does} inputProps={{maxLength:80}} onChange={e=>setName(e.target.value)}/><Button type="submit" variant="outlined" disabled={busy}>Crear su enlace</Button></form>
      <div className="client-families"><label><input type="checkbox" checked={view.model} disabled={busy} onChange={e=>run(()=>ask(key,`${words.path}/projects/${view.id}`,{method:'PATCH',json:{model:e.target.checked}}))}/>También puede descargar el modelo IFC de cada entrega</label></div>
      <div className="office-actions"><Button size="small" disabled={busy} onClick={()=>{if(window.confirm(`¿Dejar de compartir el proyecto con ${view.company}? Dejará de verlo de inmediato. Lo registrado se conserva.`))run(()=>ask(key,`${words.path}/projects/${view.id}`,{method:'PATCH',json:{active:false}}));}}>Dejar de compartir el proyecto</Button></div></>}
  </section>;
}

function ChangeFields({d,set,first}){
  const put=k=>e=>set({...d,[k]:e.target.value});
  return <><TextField {...FIELD} required fullWidth label="Qué cambia, en palabras simples" value={d.title} inputProps={{maxLength:80}} onChange={put('title')}/>
    <TextField {...FIELD} fullWidth multiline minRows={2} label={first?'Qué incluye (opcional)':'Por qué (opcional)'} value={d.reason} inputProps={{maxLength:600}} onChange={put('reason')}/>
    {!first&&<div className="client-trio"><TextField {...FIELD} label="Quién lo pidió" value={d.asked_by} inputProps={{maxLength:80}} onChange={put('asked_by')}/>
      <TextField {...FIELD} label="Costo, en pesos" placeholder="0 si no cuesta" value={d.cost} error={badMoney(d.cost)} inputProps={{inputMode:'numeric',maxLength:18}} onChange={put('cost')}/>
      <TextField {...FIELD} label="Días de plazo" placeholder="0" value={d.delay} error={badDays(d.delay)} inputProps={{inputMode:'numeric',maxLength:5}} onChange={put('delay')}/></div>}</>;
}
const wrong=d=>badMoney(d.cost)||badDays(d.delay);

function Deliver({view,can}){
  const {unsent,version}=view.office,last=view.deliveries[0];
  return <section aria-labelledby="client-deliver"><h2 id="client-deliver">{unsent.length?last?plural(unsent.length,'cambio sin presentar','cambios sin presentar'):'Falta la primera entrega':last?'El mandante está al día':'Todavía no hay qué presentar'}</h2>
    {unsent.length?can('deliver')?<DeliverForm key={version} view={view}/>:<p>Los presenta un socio, el gerente general o el arquitecto a cargo.</p>
      :<p className="is-muted">{last?`Tiene la versión vigente desde la entrega ${last.number}, del ${moment(last.created_at)}.`:'Cuando el proyecto tenga su primera versión aprobada, podrás presentarla aquí.'}</p>}
    {!!view.pending.changes&&<p className="office-note">{plural(view.pending.changes,'cambio espera','cambios esperan')} respuesta del mandante{last?.days_late>0?`. El plazo venció hace ${plural(last.days_late,'día','días')}.`:'.'}</p>}
  </section>;
}
function DeliverForm({view}){
  const {key}=useOffice(),{busy,error,run}=useAction(),{unsent,version}=view.office,first=!view.deliveries.length,next=(view.deliveries[0]?.number||0)+1;
  const [open,setOpen]=useState(false),[items,setItems]=useState(()=>unsent.map(draft)),[message,setMessage]=useState(''),[days,setDays]=useState('7');
  const silent=items.filter(i=>!i.cost.trim()||!i.delay.trim()||!i.asked_by.trim()).length;
  async function submit(e){e.preventDefault();if(await run(()=>ask(key,`/client/projects/${view.id}/deliveries`,{method:'POST',json:{version,message,days:Number(days),changes:items.map((d,i)=>({version:unsent[i].version,...sent(d)}))}})))setOpen(false);}
  if(!open)return <><p>{first?`Presenta la versión ${version} como primera entrega. Desde ahí, cada cambio se compara con lo que el mandante ya recibió.`:`${unsent.map(u=>u.title).join(', ')}. El mandante todavía no lo sabe.`}</p><div className="office-actions"><Button variant="contained" onClick={()=>setOpen(true)}>Preparar la entrega {next}</Button></div></>;
  return <form className="office-form is-wide" onSubmit={submit}>
    <TextField {...FIELD} fullWidth multiline minRows={2} label="Mensaje (opcional)" value={message} inputProps={{maxLength:1000}} onChange={e=>setMessage(e.target.value)}/>
    {items.map((d,i)=><fieldset className="client-item" key={unsent[i].version}><legend>{first?'Lo que entregas':`Versión ${unsent[i].version}`}</legend><ChangeFields d={d} first={first} set={v=>setItems(x=>x.map((o,n)=>n===i?v:o))}/></fieldset>)}
    {!first&&<p className="is-muted">El motivo viene de la propuesta interna: revísalo antes de enviarlo. No se puede omitir un cambio, porque el modelo ya lo incluye.{silent?` ${plural(silent,'cambio no dice','cambios no dicen')} quién lo pidió, su costo o su plazo, y el mandante lo verá así.`:''}</p>}
    <TextField {...FIELD} required type="number" label="Días para responder" value={days} inputProps={{min:1,max:90}} onChange={e=>setDays(e.target.value)}/>
    {error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress/>}
    <div className="office-actions"><Button type="submit" variant="contained" disabled={busy||items.some(wrong)}>Presentar la entrega {next}</Button><Button disabled={busy} onClick={()=>setOpen(false)}>Cancelar</Button></div>
  </form>;
}

function Objected({view,can}){
  const list=view.deliveries.flatMap(d=>d.changes.filter(c=>c.status==='objected'&&!c.replaced).map(c=>({...c,number:d.number})));
  if(!list.length)return null;
  return <section aria-labelledby="client-objected"><h2 id="client-objected">{plural(list.length,'objeción sin resolver','objeciones sin resolver')}</h2>{list.map(c=><Objection key={c.id} c={c} can={can}/>)}</section>;
}
function Objection({c,can}){
  const {key}=useOffice(),{busy,error,run}=useAction(),[open,setOpen]=useState(false),[d,setD]=useState(()=>draft(c)),[answer,setAnswer]=useState('');
  return <article className="office-row"><header><h3>{c.title}</h3><time>{moment(c.decided_at)}</time></header><p>{c.decider} objetó: {c.note}</p>
    {!open&&can('deliver')&&<div className="office-actions"><Button variant="contained" onClick={()=>setOpen(true)}>Responder y volver a presentar</Button></div>}
    {open&&<form className="office-form is-wide" onSubmit={e=>{e.preventDefault();run(()=>ask(key,`/client/changes/${c.id}/again`,{method:'POST',json:{...sent(d),answer}}));}}>
      <TextField {...FIELD} required autoFocus fullWidth multiline minRows={2} label="Tu respuesta" value={answer} inputProps={{maxLength:600}} onChange={e=>setAnswer(e.target.value)}/><ChangeFields d={d} set={setD} first={c.first}/>
      <p className="is-muted">Si la solución cambia el modelo, apruébala como una versión nueva y preséntala en otra entrega.</p>
      {error&&<Alert severity="error">{error}</Alert>}<div className="office-actions"><Button type="submit" variant="contained" disabled={busy||wrong(d)}>Volver a presentar</Button><Button disabled={busy} onClick={()=>setOpen(false)}>Cancelar</Button></div></form>}
  </article>;
}

function Billing({view}){
  const {key}=useOffice(),{busy,error,run}=useAction(),[open,setOpen]=useState('');
  const {plan,new_plan:next,payments}=view,papers=plan?plan.milestones.flatMap(m=>m.needs).filter(x=>x.kind==='paper'&&!x.sent):[];
  const extras=view.deliveries.flatMap(d=>d.changes).filter(c=>!c.first&&!c.replaced&&c.status==='accepted'&&c.cost>0),waiting=payments.filter(p=>p.status==='open');
  return <section aria-labelledby="client-bill"><h2 id="client-bill">Pagos</h2>
    <p>{plan?`Plan acordado por ${money(plan.total,plan.currency)}.`:next?.status==='open'?'El plan de pagos espera respuesta del mandante.':'Acuerda con el mandante cuánto se paga y a cambio de qué. Cada cobro se comparará con ese plan.'}{plan&&next?.status==='open'?' Propusiste un cambio que espera respuesta.':''}{next?.status==='objected'?` ${next.decider} objetó tu última propuesta: ${next.note}`:''}</p>
    {error&&<Alert severity="error">{error}</Alert>}
    {waiting.map(p=><article className="office-row" key={p.id}><header><h3>Estado de pago {p.number}: {p.title}, {money(p.amount,p.currency)}</h3><time>{moment(p.created_at)}</time></header><p className={p.checks.some(c=>c.ok===false)?'is-late':'is-muted'}>{p.checks.filter(c=>c.ok!==true).map(c=>c.text).join(' ')||'Sin puntos pendientes. Espera la conformidad del mandante.'}</p>
      <div className="office-actions"><Button size="small" disabled={busy} onClick={()=>run(()=>ask(key,`/client/payments/${p.id}/withdraw`,{method:'POST'}))}>Retirar</Button></div></article>)}
    {!open&&<div className="office-actions">{(plan||!!extras.length)&&<Button variant="contained" onClick={()=>setOpen('charge')}>Presentar un estado de pago</Button>}<Button variant={plan?'outlined':'contained'} onClick={()=>setOpen('plan')}>{plan||next?'Cambiar el plan de pagos':'Proponer el plan de pagos'}</Button></div>}
    {open==='plan'&&<PlanForm view={view} onDone={()=>setOpen('')}/>}{open==='charge'&&<ChargeForm view={view} extras={extras} onDone={()=>setOpen('')}/>}
    {!!papers.length&&<div><h3 className="client-sub">Documentos que pide el plan</h3>{papers.map(x=><Paper key={x.id} x={x} project={view.id}/>)}</div>}
  </section>;
}
function Paper({x,project}){
  const {key}=useOffice(),{busy,error,run}=useAction(),[open,setOpen]=useState(false),[note,setNote]=useState('');
  return <article className="office-row"><h3>{x.title}</h3>{!open?<div className="office-actions"><Button size="small" variant="outlined" onClick={()=>setOpen(true)}>Ya lo entregué</Button></div>
    :<form className="office-form" onSubmit={e=>{e.preventDefault();run(()=>ask(key,`/client/projects/${project}/papers`,{method:'POST',json:{need:x.id,note}}));}}><TextField {...FIELD} autoFocus label="Cómo se lo entregaste (opcional)" value={note} inputProps={{maxLength:400}} onChange={e=>setNote(e.target.value)}/><p className="is-muted">Cuenta para el pago cuando el mandante confirme que lo recibió.</p>
      {error&&<Alert severity="error">{error}</Alert>}<div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Declararlo entregado</Button><Button onClick={()=>setOpen(false)}>Cancelar</Button></div></form>}</article>;
}

function ChargeForm({view,extras,onDone}){
  const {key}=useOffice(),{busy,error,run}=useAction(),{plan}=view;
  const options=[...(plan?.milestones||[]).map(m=>({id:m.id,kind:'milestone',title:m.title,left:Math.max(0,m.amount-m.asked),currency:plan.currency})),...extras.map(c=>({id:c.id,kind:'change',title:`Cambio: ${c.title}`,left:c.cost,currency:'CLP'}))];
  const start=options.find(o=>o.left)||options[0],[id,setId]=useState(start.id),[amount,setAmount]=useState(writeMoney(start.left,start.currency)),[message,setMessage]=useState('');
  const chosen=options.find(o=>o.id===id),value=readMoney(amount,chosen.currency),pick=e=>{const o=options.find(x=>x.id===e.target.value);setId(o.id);setAmount(writeMoney(o.left,o.currency));};
  return <form className="office-form is-wide" onSubmit={async e=>{e.preventDefault();if(await run(()=>ask(key,`/client/projects/${view.id}/payments`,{method:'POST',json:{[chosen.kind]:id,amount:value,message}})))onDone();}}>
    <TextField {...FIELD} select label="Qué cobras" value={id} onChange={pick}>{options.map(o=><MenuItem key={o.id} value={o.id}>{o.title}</MenuItem>)}</TextField>
    <TextField {...FIELD} required label={chosen.currency==='UF'?'Monto, en UF':'Monto, en pesos'} value={amount} error={!!amount&&!value} inputProps={{inputMode:'decimal',maxLength:18}} onChange={e=>setAmount(e.target.value)}/>
    <TextField {...FIELD} multiline minRows={2} label="Mensaje (opcional)" value={message} inputProps={{maxLength:600}} onChange={e=>setMessage(e.target.value)}/>
    <p className="is-muted">El mandante verá el cobro junto a lo que recibió y a lo que falta según el plan. La aplicación mira si hay láminas de cada tipo y si confirmó los documentos, no si están completos.</p>
    {error&&<Alert severity="error">{error}</Alert>}<div className="office-actions"><Button type="submit" variant="contained" disabled={busy||!(value>0)}>Presentar</Button><Button disabled={busy} onClick={onDone}>Cancelar</Button></div></form>;
}

const blank=()=>({key:Math.random(),title:'',amount:'',families:[],papers:[]});
function PlanForm({view,onDone}){
  const {key}=useOffice(),{busy,error,run}=useAction(),from=view.new_plan||view.plan,names=Object.entries(view.office.families);
  const [currency,setCurrency]=useState(from?.currency||'UF'),[rows,setRows]=useState(()=>from?from.milestones.map(m=>({key:m.id,id:m.id,title:m.title,amount:writeMoney(m.amount,from.currency),families:m.needs.filter(x=>x.kind==='sheets').map(x=>x.family),papers:m.needs.filter(x=>x.kind==='paper').map(x=>({id:x.id,title:x.title}))})):[blank()]);
  const put=(i,v)=>setRows(r=>r.map((o,n)=>n===i?{...o,...v}:o)),amounts=rows.map(r=>readMoney(r.amount,currency)),total=amounts.reduce((a,b)=>a+(b||0),0);
  async function submit(e){
    e.preventDefault();
    const milestones=rows.map((r,i)=>({id:r.id,title:r.title,amount:amounts[i],needs:[...r.families.map(family=>({kind:'sheets',family})),...r.papers.filter(p=>p.title.trim()).map(p=>({kind:'paper',...p}))]}));
    if(await run(()=>ask(key,`/client/projects/${view.id}/plan`,{method:'POST',json:{currency,milestones}})))onDone();
  }
  return <form className="office-form is-wide" onSubmit={submit}><div className="client-plan-form">
    <TextField {...FIELD} select label="Moneda" value={currency} onChange={e=>setCurrency(e.target.value)}><MenuItem value="UF">UF</MenuItem><MenuItem value="CLP">Pesos</MenuItem></TextField>
    {rows.map((r,i)=><fieldset className="client-item" key={r.key}><legend>Pago {i+1}</legend>
      <div className="client-stage"><TextField {...FIELD} required label="Nombre" placeholder="Anteproyecto" value={r.title} inputProps={{maxLength:80}} onChange={e=>put(i,{title:e.target.value})}/><TextField {...FIELD} required label={currency==='UF'?'Monto, en UF':'Monto, en pesos'} value={r.amount} error={!!r.amount&&!amounts[i]} inputProps={{inputMode:'decimal',maxLength:18}} onChange={e=>put(i,{amount:e.target.value})}/></div>
      <div><p className="is-muted">Láminas que debe incluir la entrega. Basta una de cada tipo para que figure: si acuerdan más, escríbelo como documento.</p><div className="client-families">{names.map(([id,label])=><label key={id}><input type="checkbox" checked={r.families.includes(id)} onChange={e=>put(i,{families:e.target.checked?[...r.families,id]:r.families.filter(f=>f!==id)})}/>{label}</label>)}</div></div>
      {r.papers.map((p,n)=><TextField key={n} {...FIELD} fullWidth label="Documento que debe recibir el mandante" placeholder="Resolución del permiso de edificación" value={p.title} inputProps={{maxLength:80}} onChange={e=>put(i,{papers:r.papers.map((o,m)=>m===n?{...o,title:e.target.value}:o)})}/>)}
      <div className="office-actions"><Button size="small" onClick={()=>put(i,{papers:[...r.papers,{title:''}]})}>Agregar un documento</Button>{rows.length>1&&<Button size="small" onClick={()=>setRows(x=>x.filter((_,n)=>n!==i))}>Quitar este pago</Button>}</div></fieldset>)}
    <div className="office-actions"><Button variant="outlined" disabled={rows.length>=30} onClick={()=>setRows(r=>[...r,blank()])}>Agregar otro pago</Button><span>Total: <b>{money(total,currency)}</b></span></div>
    {error&&<Alert severity="error">{error}</Alert>}<div className="office-actions"><Button type="submit" variant="contained" disabled={busy||amounts.some(a=>!a||a<0)}>Enviar el plan al mandante</Button><Button disabled={busy} onClick={onDone}>Cancelar</Button></div></div></form>;
}
