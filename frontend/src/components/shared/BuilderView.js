import React,{useState} from 'react';
import {Alert,Button,LinearProgress,MenuItem,TextField} from '@mui/material';
import {ask,saveFile} from './officeClient';
import {calendar,join,late,moment,plural} from './officeWords';
import {useAction,useOffice} from './SharedOffice';
import {Observations} from './OfficeObservations';
import {Decision,SheetsOf,Signed,Waiting,slug} from './ClientView';
import ChangeOnPlan from './ChangeOnPlan';
import ContractChanges from './ContractChanges';
import './Client.css';
import './Builder.css';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
const WAIT={review:['Revisar la','#entrega-'],delivery:['Responder la','#entrega-'],contract:['Acordar el','#contrato-'],question:['Responder:','#obs-']};
const STATUS={open:'Sin respuesta',accepted:'Aceptada',objected:'Objetada'};
const RECEIPT={vista:'la abrió',planos:'descargó los planos',modelo:'descargó el modelo'};

// The project as its builder reads it. The office opens the same page with readOnly.
// The inspector reads it too: decides only on their own reviews.
export default function BuilderView({view,readOnly:office}){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),[last,...older]=view.deliveries,{inspector}=view;
  const watches=!!state.inspector,readOnly=office||watches,waiting=watches?inspector.waiting:view.waiting;
  const byDelivery=w=>w.kind==='review'?{...w,id:view.deliveries.find(d=>d.review?.id===w.id)?.id||w.id}:w;
  return <>
    {!view.intact&&<Alert severity="error">El historial no coincide con su huella: alguien alteró la base de datos del servidor.</Alert>}
    {error&&<Alert severity="error">{error}</Alert>}
    <section aria-labelledby="builder-waits"><h2 id="builder-waits">{office?waiting.length?`Espera respuesta de ${view.company}`:`Nada espera respuesta de ${view.company}`:waiting.length?'Espera tu respuesta':'Nada espera tu respuesta'}</h2>
      {waiting.length?<ul className="office-list">{waiting.map(w=><Waiting key={w.kind+w.id} w={byDelivery(w)} wait={WAIT}/>)}</ul>:<p className="is-muted">{last?'Cuando la oficina entregue otra versión o pregunte algo, aparecerá aquí.':'La oficina todavía no entrega planos. Cuando lo haga, aparecerán aquí.'}</p>}</section>

    {last&&<Comparison view={view} readOnly={readOnly}/>}
    {last&&<section aria-labelledby="builder-last"><h2 id="builder-last">Planos vigentes</h2><Delivery d={last} view={view} readOnly={readOnly} open/></section>}
    <Questions view={view} readOnly={office} owners={ownersOf(view,watches?'inspector':'builder')}/>
    <Punctuality sides={[[state.office,view.punctuality.oficina],[view.company,view.punctuality.constructora],...(inspector?[[`${inspector.company}, ITO`,view.punctuality.ito]]:[])]}/>
    {!!older.length&&<section aria-labelledby="builder-older"><h2 id="builder-older">Entregas anteriores</h2>{older.map(d=><Delivery key={d.id} d={d} view={view} readOnly={readOnly}/>)}</section>}

    <section aria-labelledby="builder-people"><h2 id="builder-people">Quiénes responden por {view.company}</h2>
      {view.people.length?<ul className="client-people">{view.people.map(p=><li key={p.id}><b>{p.name}</b> <span className="is-muted">{p.joined_at?`entró el ${calendar(p.joined_at.slice(0,10))}`:'todavía no entra'}</span></li>)}</ul>:<p className="is-muted">Todavía nadie.</p>}
      <p className="is-muted">Cualquiera de ellos puede responder por la empresa. Si no reconoces a alguien, avisa a {state.office}.</p>{inspector?.active&&<p className="is-muted">{inspector.company} revisa como ITO{inspector.people.length?`: ${join(inspector.people.map(p=>p.name))}`:''}. Lee esta misma página.</p>}</section>
    <details className="office-more"><summary>Historial del proyecto</summary><div className="client-history">
      {view.intact&&<p className="is-muted">Ninguna de las empresas puede editar o borrar estos registros desde la aplicación.</p>}
      <ol className="office-events">{view.events.map((e,i)=><li key={view.events.length-i}><time dateTime={e.at}>{moment(e.at)}</time><span>{e.text}</span></li>)}</ol>
      <div className="office-actions"><Button size="small" disabled={busy} onClick={()=>run(()=>saveFile(key,`/builder/projects/${view.id}/history.csv`,'historial.csv'))}>Descargar en CSV</Button></div></div></details>
  </>;
}

// What was contracted against what is delivered today: only what can be measured.
function Comparison({view,readOnly}){
  const {contract,new_contract:next,comparison:c}=view;
  return <section aria-labelledby="builder-contract"><h2 id="builder-contract">Lo contratado y lo actual</h2>
    {next&&<Agreement c={next} ruling={contract} readOnly={readOnly}/>}
    {contract?<p className="is-muted">Plano contratado: entrega {contract.delivery}. {contract.decider} lo aceptó el {moment(contract.decided_at)}. Cada parte tiene {plural(contract.days,'día','días')} para responder.</p>
      :next?.status!=='open'&&<p>Todavía no hay un plano contratado. Cuando la oficina lo proponga y la constructora lo acepte, aquí se verá qué cambió desde entonces.</p>}
    <ContractChanges c={c} path={`/builder/projects/${view.id}/drawing`}/>
  </section>;
}
function Agreement({c,ruling,readOnly}){
  return <article className="client-plan builder-agreement" id={`contrato-${c.id}`} tabIndex={-1}>
    <header><h3>{c.status==='objected'?'Propuesta objetada':'Propuesta de la oficina'}: la entrega {c.delivery} como plano contratado</h3></header>
    <p>Cada parte tendría {plural(c.days,'día','días')} para responder. {ruling?`Reemplazaría al acuerdo vigente, sobre la entrega ${ruling.delivery}.`:'Los cambios de las entregas siguientes se compararán con ella.'} El mandante también puede ver esa comparación.{c.text?` ${c.text}`:''}</p>
    <Signed x={c} verbs={['Aceptado por','Objetado por']}/>
    {c.status==='open'&&<><p className={c.days_late>0?'is-late':'is-muted'}>{c.days_late>0?`${late(c.days_late,'Sin respuesta. Venció hace')}. No se da por aceptado.`:`Hasta el ${calendar(c.due)}.`}</p>
      <Decision path={`/builder/contracts/${c.id}/decide`} yes="Aceptar este plano como contratado" readOnly={readOnly}/></>}
  </article>;
}

function Delivery({d,view,readOnly,open}){
  const {key}=useOffice(),{busy,error,run}=useAction(),name=`${slug(view.name)}-entrega-${d.number}`;
  const state=d.status==='open'&&!d.current?'Reemplazada sin respuesta':STATUS[d.status];
  const head=<><b>Entrega {d.number}</b><span>{d.author}. {moment(d.created_at)}</span><span>{state}</span></>;
  const seen=Object.entries(d.receipts.reduce((o,r)=>({...o,[r.who]:[...(o[r.who]||[]),`${RECEIPT[r.what]} el ${moment(r.at)}`]}),{}));
  const body=<>
    {d.message&&<p className="client-message">{d.message}</p>}
    {!d.first&&<ul className="builder-told">{d.changes.map((c,i)=><li key={i}><b>{c.title}</b>{c.reason&&<span>{c.reason}</span>}<small>{c.asked_by?`Lo pidió ${c.asked_by}, según la oficina`:'La oficina no dice quién lo pidió'}</small></li>)}</ul>}
    {!d.first&&<ChangeOnPlan path={`/builder/deliveries/${d.id}/drawing`} title={`Lo que cambia en la entrega ${d.number}`}/>}
    <SheetsOf d={d}/>
    <p className={seen.length?'is-muted':'office-note'}>{seen.length?seen.map(([who,did])=>`${who} ${join(did)}`).join('. ')+'.':`Nadie de ${view.company} la ha abierto todavía.`}</p>
    <div className="office-actions"><Button variant="outlined" disabled={busy} onClick={()=>run(()=>saveFile(key,`/builder/deliveries/${d.id}/plans.pdf`,name+'.pdf'))}>{busy?'Preparando':'Descargar los planos en PDF'}</Button>
      {view.model&&<Button disabled={busy} onClick={()=>run(()=>saveFile(key,`/builder/deliveries/${d.id}/model`,name+'.ifc'))}>Descargar el modelo IFC</Button>}</div>
    {error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress/>}
    <Signed x={d} verbs={['Aceptada por','Objetada por']}/>
    {d.current&&d.status==='open'&&<p className={d.days_late>0?'is-late':'is-muted'}>{d.days_late>0?`${late(d.days_late,'Sin respuesta. Venció hace')}. No se da por aceptada.`:`Espera respuesta hasta el ${calendar(d.due)}.`}</p>}
    {d.current&&d.status!=='accepted'&&<Decision key={d.status} path={`/builder/deliveries/${d.id}/decide`} yes="Aceptar la entrega" no={d.status==='objected'?null:'Objetar'} label="Qué objetas" readOnly={readOnly} note="Queda registrado que recibiste esta entrega y que trabajas con ella. No dice nada sobre costos ni plazos de la obra."/>}
    {d.review&&<Review r={d.review} view={view}/>}
  </>;
  return open?<article className="client-delivery" id={`entrega-${d.id}`} tabIndex={-1}><p className="client-head">{head}</p>{body}</article>
    :<details className="client-delivery"><summary className="client-head">{head}</summary>{body}</details>;
}

// What the inspector says of a delivery. Everybody reads it; only they write it.
function Review({r,view}){
  const {state}=useOffice(),[owner,setOwner]=useState(''),people=view.people;
  return <div className="builder-review"><h3>Revisión del ITO</h3><Signed x={r} verbs={['Sin observaciones, por','Observada por']}/>
    {r.status==='open'&&<p className={r.days_late>0?'is-late':'is-muted'}>{!r.current?'No la revisó antes de que la reemplazara otra.':r.days_late>0?`${late(r.days_late,'Sin revisar. Venció hace')}. No se da por revisada.`:`${view.inspector.company} puede revisarla hasta el ${calendar(r.due)}.`}</p>}
    {r.current&&r.status!=='accepted'&&<Decision key={r.status} path={`/inspector/reviews/${r.id}/decide`} yes="Revisada sin observaciones" no={r.status==='objected'?null:'Observar'} label="Qué observas" sendNo="Enviar observación" readOnly={!state.inspector} objection={owner?{owner}:{}}
      field={<TextField {...FIELD} select label="Debe responder" value={owner} SelectProps={{displayEmpty:true}} onChange={e=>setOwner(e.target.value)}><MenuItem value="">La oficina</MenuItem>{people.map(p=><MenuItem key={p.id} value={p.id}>{p.name}, de {view.company}</MenuItem>)}</TextField>} note="Queda registrado que revisaste esta entrega. No recibe la obra ni reemplaza tus informes de inspección."/>}</div>;
}

// Whom each side may ask, besides the office.
export const ownersOf=(view,side)=>[...(side==='builder'?[]:view.people.map(p=>({...p,company:view.company}))),...(side==='inspector'||!view.inspector?.active?[]:view.inspector.people.map(p=>({...p,company:`${view.inspector.company}, ITO`})))];

// Either side asks; the other one has the same days to answer.
export function Questions({view,readOnly,office,path,can,base='/builder',owners=[],ask:words='Consultar a la constructora'}){
  const {key}=useOffice(),{busy,error,run}=useAction(),[open,setOpen]=useState(false),[text,setText]=useState(''),[days,setDays]=useState(String(view.days)),[owner,setOwner]=useState(office?owners[0]?.id||'':'');
  const asks=!readOnly&&(!office||office.can.includes('deliver')&&!!owners.length);
  async function submit(e){e.preventDefault();if(await run(()=>ask(key,`${base}/projects/${view.id}/questions`,{method:'POST',json:{text,days:Number(days),...(owner?{owner}:{})}}))){setText('');setOpen(false);}}
  return <section aria-labelledby="builder-questions"><div className="office-bar"><h2 id="builder-questions">Consultas y observaciones</h2>{asks&&!open&&<Button variant="outlined" onClick={()=>{setDays(String(view.days));if(office&&!owners.some(p=>p.id===owner))setOwner(owners[0].id);setOpen(true);}}>{office?words:owners.length?'Hacer una consulta':'Consultar a la oficina'}</Button>}</div>
    {open&&<form className="office-form is-wide" onSubmit={submit}><TextField {...FIELD} required autoFocus multiline minRows={2} label="Tu consulta u observación" value={text} inputProps={{maxLength:1000}} onChange={e=>setText(e.target.value)}/>
      {!!owners.length&&<TextField {...FIELD} select label="Debe responder" value={owner} SelectProps={{displayEmpty:true}} onChange={e=>setOwner(e.target.value)}>{!office&&<MenuItem value="">La oficina</MenuItem>}{owners.map(p=><MenuItem key={p.id} value={p.id}>{p.name}, de {p.company}</MenuItem>)}</TextField>}
      <TextField {...FIELD} required type="number" label="Plazo en días corridos" value={days} inputProps={{min:view.days,max:90}} helperText={`El mínimo es ${plural(view.days,'día','días')} para todas las partes. Si vence sin respuesta, queda registrado.`} onChange={e=>setDays(e.target.value)}/>
      {error&&<Alert severity="error">{error}</Alert>}<div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Enviar</Button><Button disabled={busy} onClick={()=>setOpen(false)}>Cancelar</Button></div></form>}
    <Observations list={view.questions} project={{id:view.id,can:readOnly?[]:can||['comment']}} path={path||`${base}/questions/`} empty="Lo que se pregunta y se responde queda por escrito, con fecha y responsable."/></section>;
}

const COLUMNS=[['asked','Debía responder'],['on_time','A tiempo'],['late','Con atraso'],['missed','Vencidas sin respuesta'],['waiting','Aún en plazo']];
export function Punctuality({sides}){
  if(!sides.some(([,s])=>s.asked))return null;
  return <section aria-labelledby="builder-time"><h2 id="builder-time">Quién respondió a tiempo</h2>
    <table className="office-table"><thead><tr><th>Empresa</th>{COLUMNS.map(([k,label])=><th key={k}>{label}</th>)}</tr></thead><tbody>{sides.map(([name,s])=><tr key={name}><td data-label="">{name}{s.worst>0&&<small>Mayor atraso: {plural(s.worst,'día','días')}</small>}</td>{COLUMNS.map(([k,label])=><td key={k} data-label={label} className={s[k]&&(k==='late'||k==='missed')?'is-late':undefined}>{s[k]}</td>)}</tr>)}</tbody></table>
    <p className="is-muted builder-note">Cuenta todo lo que cada una debía responder, con la misma regla para todas. El silencio no vale como aceptación.</p></section>;
}
