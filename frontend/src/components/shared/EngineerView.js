import React from 'react';
import {Alert,Button,LinearProgress} from '@mui/material';
import {saveFile} from './officeClient';
import {calendar,join,late,moment,plural} from './officeWords';
import {useAction,useOffice} from './SharedOffice';
import {Changes} from './OfficeProposal';
import {Decision,SheetsOf,Signed,Waiting,slug} from './ClientView';
import {Punctuality,Questions} from './BuilderView';
import ChangeOnPlan from './ChangeOnPlan';
import './Client.css';
import './Builder.css';

const WAIT={review:['Responder la','#revision-'],question:['Responder:','#obs-']};
const STATUS={open:'Sin respuesta',accepted:'Sin observaciones',objected:'Observada'};
const RECEIPT={vista:'la abrió',planos:'descargó los planos',modelo:'descargó el modelo'};

// The project as its structural engineer reads it. The office opens the same page with readOnly.
export default function EngineerView({view,readOnly}){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),[last,...older]=view.deliveries;
  return <>
    {!view.intact&&<Alert severity="error">El historial no coincide con su huella: alguien alteró la base de datos del servidor.</Alert>}
    {error&&<Alert severity="error">{error}</Alert>}
    <section aria-labelledby="engineer-waits"><h2 id="engineer-waits">{readOnly?view.waiting.length?`Espera respuesta de ${view.company}`:`Nada espera respuesta de ${view.company}`:view.waiting.length?'Espera tu respuesta':'Nada espera tu respuesta'}</h2>
      {view.waiting.length?<ul className="office-list">{view.waiting.map(w=><Waiting key={w.kind+w.id} w={w} wait={WAIT}/>)}</ul>:<p className="is-muted">{last?'Cuando la oficina envíe otra versión o pregunte algo, aparecerá aquí.':'La oficina todavía no envía una versión a revisar. Cuando lo haga, aparecerá aquí.'}</p>}</section>
    {last&&<section aria-labelledby="engineer-last"><h2 id="engineer-last">Última versión enviada</h2><Review r={last} view={view} readOnly={readOnly} open/></section>}
    <Questions view={view} readOnly={readOnly} base="/engineer"/>
    <Punctuality sides={[[state.office,view.punctuality.oficina],[view.company,view.punctuality.calculista]]}/>
    {!!older.length&&<section aria-labelledby="engineer-older"><h2 id="engineer-older">Revisiones anteriores</h2>{older.map(r=><Review key={r.id} r={r} view={view} readOnly={readOnly}/>)}</section>}
    <section aria-labelledby="engineer-people"><h2 id="engineer-people">Quiénes responden por {view.company}</h2>
      {view.people.length?<ul className="client-people">{view.people.map(p=><li key={p.id}><b>{p.name}</b> <span className="is-muted">{p.joined_at?`entró el ${calendar(p.joined_at.slice(0,10))}`:'todavía no entra'}</span></li>)}</ul>:<p className="is-muted">Todavía nadie.</p>}</section>
    <details className="office-more"><summary>Historial del proyecto</summary><div className="client-history">
      {view.intact&&<p className="is-muted">Ninguna de las empresas puede editar o borrar estos registros desde la aplicación.</p>}
      <ol className="office-events">{view.events.map((e,i)=><li key={view.events.length-i}><time dateTime={e.at}>{moment(e.at)}</time><span>{e.text}</span></li>)}</ol>
      <div className="office-actions"><Button size="small" disabled={busy} onClick={()=>run(()=>saveFile(key,`/engineer/projects/${view.id}/history.csv`,'historial.csv'))}>Descargar en CSV</Button></div></div></details>
  </>;
}

// What of a change touches the structure, by what the model declares.
export function touches({elements,unsure}){
  if(!elements)return 'No toca la estructura, según el modelo';
  const sure=elements-unsure;
  return [sure&&`Toca ${plural(sure,'elemento estructural','elementos estructurales')}`,unsure&&`${sure?'y ':''}${plural(unsure,'elemento','elementos')} sin declarar si ${unsure===1?'es estructural':'son estructurales'}`].filter(Boolean).join(' ').replace(/^\d/,d=>`Toca ${d}`);
}

function Review({r,view,readOnly,open}){
  const {key}=useOffice(),{busy,error,run}=useAction(),name=`${slug(view.name)}-revision-${r.number}`,{changes}=r;
  const head=<><b>Revisión {r.number}</b><span>{r.author}. {moment(r.created_at)}</span><span>{r.status==='open'&&!r.current?'Reemplazada sin respuesta':STATUS[r.status]}</span></>;
  const seen=Object.entries(r.receipts.reduce((o,x)=>({...o,[x.who]:[...(o[x.who]||[]),`${RECEIPT[x.what]} el ${moment(x.at)}`]}),{}));
  const total=changes?changes.counts.added+changes.counts.removed+changes.counts.modified:0;
  const body=<>
    {r.message&&<p className="client-message">{r.message}</p>}
    {!r.first&&<>
      <p className="engineer-verdict">{total?`Desde la revisión anterior ${total===1?'cambió':'cambiaron'} ${plural(total,'elemento que es o puede ser estructural','elementos que son o pueden ser estructurales')}.`:'Desde la revisión anterior no cambió ningún elemento estructural.'}</p>
      {!!changes?.unsure&&<p className="is-muted">El modelo no declara si {changes.unsure===1?'uno de ellos soporta carga':`${changes.unsure} de ellos soportan carga`}. Se listan igual, para que tú lo decidas.</p>}
      <ul className="builder-told">{r.told.map(c=><li key={c.version}><b>{c.title}</b>{c.reason&&<span>{c.reason}</span>}<small>{touches(c)}</small></li>)}</ul>
      <ChangeOnPlan path={`/engineer/reviews/${r.id}/drawing`} items={changes?.items} title={`Lo que cambia en la revisión ${r.number}`} open={!!open&&!!total}/>
      {!!total&&<Changes changes={changes}/>}{!!changes?.more&&<p className="is-muted">La lista muestra los primeros {changes.items.length} elementos; hay {changes.more} más.</p>}</>}
    <SheetsOf d={r}/>
    <p className={seen.length?'is-muted':'office-note'}>{seen.length?seen.map(([who,did])=>`${who} ${join(did)}`).join('. ')+'.':`Nadie de ${view.company} la ha abierto todavía.`}</p>
    <div className="office-actions"><Button variant="outlined" disabled={busy} onClick={()=>run(()=>saveFile(key,`/engineer/reviews/${r.id}/plans.pdf`,name+'.pdf'))}>{busy?'Preparando':'Descargar los planos en PDF'}</Button>
      {view.model&&<Button disabled={busy} onClick={()=>run(()=>saveFile(key,`/engineer/reviews/${r.id}/model`,name+'.ifc'))}>Descargar el modelo IFC</Button>}</div>
    {error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress/>}
    <Signed x={r} verbs={['Sin observaciones, por','Observada por']}/>
    {r.current&&r.status==='open'&&<p className={r.days_late>0?'is-late':'is-muted'}>{r.days_late>0?`${late(r.days_late,'Sin respuesta. Venció hace')}. No se da por revisada.`:`Espera respuesta hasta el ${calendar(r.due)}.`}</p>}
    {r.current&&r.status!=='accepted'&&<Decision key={r.status} path={`/engineer/reviews/${r.id}/decide`} yes="Revisada sin observaciones" no={r.status==='objected'?null:'Observar'} label="Qué observas" sendNo="Enviar observación" readOnly={readOnly} note="Queda registrado que revisaste esta versión. No reemplaza tu memoria de cálculo ni tus planos firmados."/>}
  </>;
  return open?<article className="client-delivery" id={`revision-${r.id}`} tabIndex={-1}><p className="client-head">{head}</p>{body}</article>
    :<details className="client-delivery"><summary className="client-head">{head}</summary>{body}</details>;
}
