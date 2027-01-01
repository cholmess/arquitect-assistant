import React,{useState} from 'react';
import {Alert,Button,LinearProgress,MenuItem,TextField} from '@mui/material';
import {ask,saveFile} from './officeClient';
import {calendar,join,late,moment,plural} from './officeWords';
import {useAction,useOffice} from './SharedOffice';
import {Changes} from './OfficeProposal';
import {Observations} from './OfficeObservations';
import {Decision,SheetsOf,Signed,Waiting,slug} from './ClientView';
import ChangeOnPlan from './ChangeOnPlan';
import './Client.css';
import './Builder.css';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
const WAIT={delivery:['Responder la','#entrega-'],contract:['Acordar el','#contrato-'],question:['Responder:','#obs-']};
const STATUS={open:'Sin respuesta',accepted:'Aceptada',objected:'Objetada'};
const RECEIPT={vista:'la abrió',planos:'descargó los planos',modelo:'descargó el modelo'};

// The project as its builder reads it. The office opens the same page with readOnly.
export default function BuilderView({view,readOnly}){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),[last,...older]=view.deliveries;
  return <>
    {!view.intact&&<Alert severity="error">El historial no coincide con su huella: alguien alteró la base de datos del servidor.</Alert>}
    {error&&<Alert severity="error">{error}</Alert>}
    <section aria-labelledby="builder-waits"><h2 id="builder-waits">{readOnly?view.waiting.length?`Espera respuesta de ${view.company}`:`Nada espera respuesta de ${view.company}`:view.waiting.length?'Espera tu respuesta':'Nada espera tu respuesta'}</h2>
      {view.waiting.length?<ul className="office-list">{view.waiting.map(w=><Waiting key={w.kind+w.id} w={w} wait={WAIT}/>)}</ul>:<p className="is-muted">{last?'Cuando la oficina entregue otra versión o pregunte algo, aparecerá aquí.':'La oficina todavía no entrega planos. Cuando lo haga, aparecerán aquí.'}</p>}</section>

    {last&&<Comparison view={view} readOnly={readOnly}/>}
    {last&&<section aria-labelledby="builder-last"><h2 id="builder-last">Planos vigentes</h2><Delivery d={last} view={view} readOnly={readOnly} open/></section>}
    <Questions view={view} readOnly={readOnly}/>
    <Punctuality view={view}/>
    {!!older.length&&<section aria-labelledby="builder-older"><h2 id="builder-older">Entregas anteriores</h2>{older.map(d=><Delivery key={d.id} d={d} view={view} readOnly={readOnly}/>)}</section>}

    <section aria-labelledby="builder-people"><h2 id="builder-people">Quiénes responden por {view.company}</h2>
      {view.people.length?<ul className="client-people">{view.people.map(p=><li key={p.id}><b>{p.name}</b> <span className="is-muted">{p.joined_at?`entró el ${calendar(p.joined_at.slice(0,10))}`:'todavía no entra'}</span></li>)}</ul>:<p className="is-muted">Todavía nadie.</p>}
      <p className="is-muted">Cualquiera de ellos puede responder por la empresa. Si no reconoces a alguien, avisa a {state.office}.</p></section>
    <details className="office-more"><summary>Historial del proyecto</summary><div className="client-history">
      {view.intact&&<p className="is-muted">Ninguna de las dos empresas puede editar o borrar estos registros desde la aplicación.</p>}
      <ol className="office-events">{view.events.map((e,i)=><li key={view.events.length-i}><time dateTime={e.at}>{moment(e.at)}</time><span>{e.text}</span></li>)}</ol>
      <div className="office-actions"><Button size="small" disabled={busy} onClick={()=>run(()=>saveFile(key,`/builder/projects/${view.id}/history.csv`,'historial.csv'))}>Descargar en CSV</Button></div></div></details>
  </>;
}

const figure=(v,unit,sign)=>`${v<0?'-':sign&&v?'+':''}${Math.abs(v).toLocaleString('es-CL',{maximumFractionDigits:2})} ${unit}`;

// What was contracted against what is delivered today: only what can be measured.
function Comparison({view,readOnly}){
  const {contract,new_contract:next,comparison:c}=view,ready=c?.state==='ready';
  const rows=ready?[...(c.gross?[{kind:'Superficie edificada',unit:'m²',...c.gross,diff:c.gross.after-c.gross.before}]:[]),...c.quantities]:[];
  return <section aria-labelledby="builder-contract"><h2 id="builder-contract">Lo contratado y lo actual</h2>
    {next&&<Agreement c={next} ruling={contract} readOnly={readOnly}/>}
    {contract?<p className="is-muted">Plano contratado: entrega {contract.delivery}. {contract.decider} lo aceptó el {moment(contract.decided_at)}. Cada parte tiene {plural(contract.days,'día','días')} para responder.</p>
      :next?.status!=='open'&&<p>Todavía no hay un plano contratado. Cuando la oficina lo proponga y la constructora lo acepte, aquí se verá qué cambió desde entonces.</p>}
    {c&&<div className="builder-verdict"><p>{c.verdict}</p>{c.state==='pending'&&<LinearProgress/>}{c.reason&&<p className="is-muted">{c.reason}</p>}</div>}
    {ready&&<>
      {!c.identity&&<Alert severity="warning">El programa de dibujo cambió la identidad de la mayoría de los elementos al exportar. El detalle por elemento no es confiable; las cantidades sí.</Alert>}
      {c.unmeasured&&<Alert severity="info">No se pudieron medir las cantidades. {c.unmeasured}</Alert>}
      {rows.length?<table className="office-table builder-sums"><thead><tr><th>Cuánto varía</th><th>Contratado</th><th>Actual</th><th>Diferencia</th></tr></thead><tbody>{rows.map(r=><tr key={r.kind+r.unit}><td data-label="">{r.kind}</td><td data-label="Contratado">{figure(r.before,r.unit)}</td><td data-label="Actual">{figure(r.after,r.unit)}</td><td data-label="Diferencia"><b>{Math.abs(r.diff)<.005?'Igual':figure(r.diff,r.unit,true)}</b></td></tr>)}</tbody></table>
        :!c.unmeasured&&<p>Las cantidades medidas son las mismas.</p>}
      <ChangeOnPlan key={`${c.contract}-${c.now}`} open path={`/builder/projects/${view.id}/drawing`} items={c.items} title={`Del plano contratado a la entrega ${c.now}`}/>
      <Changes changes={{counts:c.counts,items:c.items}}/>{!!c.more&&<p className="is-muted">La lista muestra los primeros {c.items.length} elementos; hay {c.more} más.</p>}
      {!!c.changes.length&&<><h3 className="client-sub">{plural(c.changes.length,'cambio desde el contrato','cambios desde el contrato')}</h3>
        {c.changes.map(x=><article className="client-change" key={x.version}><header><h3>{x.title}</h3><span>{x.undone?'Se deshizo':`Versión ${x.version}`}</span></header>{x.reason&&<p>{x.reason}</p>}
          <dl className="builder-facts">{x.facts.map(f=><div key={f.what}><dt>{f.what}</dt><dd>{f.text}</dd></div>)}</dl></article>)}</>}
      <p className="is-muted">Mide diferencias y plazos. No dice de quién es la responsabilidad ni cuánto corresponde pagar: eso lo deciden las partes.</p>
    </>}
  </section>;
}
function Agreement({c,ruling,readOnly}){
  return <article className="client-plan builder-agreement" id={`contrato-${c.id}`} tabIndex={-1}>
    <header><h3>{c.status==='objected'?'Propuesta objetada':'Propuesta de la oficina'}: la entrega {c.delivery} como plano contratado</h3></header>
    <p>Cada parte tendría {plural(c.days,'día','días')} para responder. {ruling?`Reemplazaría al acuerdo vigente, sobre la entrega ${ruling.delivery}.`:'Los cambios de las entregas siguientes se compararán con ella.'}{c.text?` ${c.text}`:''}</p>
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
  </>;
  return open?<article className="client-delivery" id={`entrega-${d.id}`} tabIndex={-1}><p className="client-head">{head}</p>{body}</article>
    :<details className="client-delivery"><summary className="client-head">{head}</summary>{body}</details>;
}

// Either side asks; the other one has the same days to answer.
export function Questions({view,readOnly,office,path='/builder/questions/',can}){
  const {key}=useOffice(),{busy,error,run}=useAction(),[open,setOpen]=useState(false),[text,setText]=useState(''),[days,setDays]=useState(String(view.days)),[owner,setOwner]=useState(view.people[0]?.id||'');
  const asks=!readOnly&&(!office||office.can.includes('deliver')&&!!view.people.length);
  async function submit(e){e.preventDefault();if(await run(()=>ask(key,`/builder/projects/${view.id}/questions`,{method:'POST',json:{text,days:Number(days),...(office?{owner}:{})}}))){setText('');setOpen(false);}}
  return <section aria-labelledby="builder-questions"><div className="office-bar"><h2 id="builder-questions">Consultas y observaciones</h2>{asks&&!open&&<Button variant="outlined" onClick={()=>{setDays(String(view.days));setOpen(true);}}>{office?'Consultar a la constructora':'Consultar a la oficina'}</Button>}</div>
    {open&&<form className="office-form is-wide" onSubmit={submit}><TextField {...FIELD} required autoFocus multiline minRows={2} label="Tu consulta u observación" value={text} inputProps={{maxLength:1000}} onChange={e=>setText(e.target.value)}/>
      {office&&<TextField {...FIELD} required select label="Debe responder" value={owner} onChange={e=>setOwner(e.target.value)}>{view.people.map(p=><MenuItem key={p.id} value={p.id}>{p.name}</MenuItem>)}</TextField>}
      <TextField {...FIELD} required type="number" label="Plazo en días corridos" value={days} inputProps={{min:view.days,max:90}} helperText={`El mínimo es ${plural(view.days,'día','días')} para ambas partes. Si vence sin respuesta, queda registrado.`} onChange={e=>setDays(e.target.value)}/>
      {error&&<Alert severity="error">{error}</Alert>}<div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Enviar</Button><Button disabled={busy} onClick={()=>setOpen(false)}>Cancelar</Button></div></form>}
    <Observations list={view.questions} project={{id:view.id,can:readOnly?[]:can||['comment']}} path={path} empty="Lo que se pregunta y se responde queda por escrito, con fecha y responsable."/></section>;
}

const COLUMNS=[['asked','Debía responder'],['on_time','A tiempo'],['late','Con atraso'],['missed','Vencidas sin respuesta'],['waiting','Aún en plazo']];
function Punctuality({view}){
  const {state}=useOffice(),sides=[[state.office,view.punctuality.oficina],[view.company,view.punctuality.constructora]];
  if(!sides.some(([,s])=>s.asked))return null;
  return <section aria-labelledby="builder-time"><h2 id="builder-time">Quién respondió a tiempo</h2>
    <table className="office-table"><thead><tr><th>Empresa</th>{COLUMNS.map(([k,label])=><th key={k}>{label}</th>)}</tr></thead><tbody>{sides.map(([name,s])=><tr key={name}><td data-label="">{name}{s.worst>0&&<small>Mayor atraso: {plural(s.worst,'día','días')}</small>}</td>{COLUMNS.map(([k,label])=><td key={k} data-label={label} className={s[k]&&(k==='late'||k==='missed')?'is-late':undefined}>{s[k]}</td>)}</tr>)}</tbody></table>
    <p className="is-muted builder-note">Cuenta consultas, entregas y acuerdos con la misma regla para ambas. El silencio no vale como aceptación.</p></section>;
}
