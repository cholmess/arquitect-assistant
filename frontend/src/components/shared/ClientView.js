import React,{lazy,Suspense,useEffect,useState} from 'react';
import {Alert,Button,LinearProgress,TextField} from '@mui/material';
import {ask,saveFile} from './officeClient';
import {calendar,late,moment,plural} from './officeWords';
import {PAYMENT,STATUS,mark,money,onlyLooks,price,term} from './clientWords';
import {useAction,useOffice} from './SharedOffice';
import {Changes} from './OfficeProposal';
import {Observations} from './OfficeObservations';
import ContractChanges from './ContractChanges';
import './Client.css';

const ChangePlan=lazy(()=>import('./ChangePlan'));
const FIELD={InputLabelProps:{shrink:true},size:'small'};
export const slug=name=>name.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'proyecto';

// The project as its client reads it. The office opens the same page with readOnly.
export default function ClientView({view,readOnly}){
  const {key,state}=useOffice(),{busy,error,run}=useAction();
  const [last,...older]=view.deliveries;
  const acts={readOnly,office:state.office};
  return <>
    {!view.intact&&<Alert severity="error">El historial no coincide con su huella: alguien alteró la base de datos del servidor.</Alert>}
    {error&&<Alert severity="error">{error}</Alert>}
    <section aria-labelledby="client-waits"><h2 id="client-waits">{view.waiting.length?'Espera tu respuesta':'Nada espera tu respuesta'}</h2>
      {view.waiting.length?<ul className="office-list">{view.waiting.map(w=><Waiting key={w.kind+w.id} w={w}/>)}</ul>:<p className="is-muted">{last?'Cuando la oficina te presente algo nuevo, aparecerá aquí.':'La oficina todavía no te presenta nada. Cuando lo haga, aparecerá aquí.'}</p>}
      {!!view.alerts.length&&<div className="client-alerts"><h3>Conviene que lo sepas</h3><ul>{view.alerts.map(a=><li key={a}>{a}</li>)}</ul></div>}
    </section>

    <Totals view={view}/>

    {(!!view.new_plan||!!view.plan||!!view.payments?.length)&&<section aria-labelledby="client-money"><h2 id="client-money">Pagos</h2>
      {view.payments.filter(p=>p.status==='open').map(p=><Payment key={p.id} p={p} {...acts}/>)}
      {view.new_plan&&<Plan plan={view.new_plan} {...acts} project={view.id} agreed={view.plan}/>}
      {view.plan&&<Plan plan={view.plan} {...acts} project={view.id}/>}
      {view.payments.some(p=>p.status!=='open')&&<><h3 className="client-sub">Estados de pago anteriores</h3>{view.payments.filter(p=>p.status!=='open').map(p=><Payment key={p.id} p={p} {...acts}/>)}</>}
    </section>}

    {last&&<section aria-labelledby="client-last"><h2 id="client-last">Última entrega</h2><Delivery d={last} view={view} {...acts} open/></section>}
    {view.works&&<section aria-labelledby="client-works"><h2 id="client-works">Lo contratado con la constructora</h2>
      <p className="is-muted">Plano contratado: la entrega {view.works.delivery} a {view.works.company}. {view.works.decider} la aceptó como tal el {moment(view.works.decided_at)}. Las entregas que se nombran aquí son las que recibió esa empresa, con su propia numeración.</p>
      <ContractChanges c={view.works.comparison} path={`/client/projects/${view.id}/drawing`} company={view.works.company} open={false}/></section>}
    {!!older.length&&<section aria-labelledby="client-older"><h2 id="client-older">Entregas anteriores</h2>{older.map(d=><Delivery key={d.id} d={d} view={view} {...acts}/>)}</section>}

    <Questions view={view} readOnly={readOnly}/>

    <section aria-labelledby="client-people"><h2 id="client-people">Quiénes responden por {view.company}</h2>
      {view.people.length?<ul className="client-people">{view.people.map(p=><li key={p.id}><b>{p.name}</b> <span className="is-muted">{p.joined_at?`entró el ${calendar(p.joined_at.slice(0,10))}`:'todavía no entra'}</span></li>)}</ul>:<p className="is-muted">Todavía nadie.</p>}
      <p className="is-muted">Cualquiera de ellos puede dar el visto bueno. Si no reconoces a alguien, avisa a la oficina.</p></section>

    <details className="office-more"><summary>Historial del proyecto</summary><div className="client-history">
      {view.intact&&<p className="is-muted">Ni la oficina ni tú pueden editar o borrar estos registros desde la aplicación.</p>}
      <ol className="office-events">{view.events.map((e,i)=><li key={view.events.length-i}><time dateTime={e.at}>{moment(e.at)}</time><span>{e.text}</span></li>)}</ol>
      <div className="office-actions"><Button size="small" disabled={busy} onClick={()=>run(()=>saveFile(key,`/client/projects/${view.id}/history.csv`,'historial.csv'))}>Descargar en CSV</Button></div></div></details>
  </>;
}

const WAIT={change:['Dar tu visto bueno a','#cambio-'],plan:['Revisar el','#plan-'],payment:['Revisar el cobro','#pago-'],paper:['Confirmar que recibiste','#documento-']};
export function Waiting({w,wait=WAIT}){
  const [verb,to]=wait[w.kind];
  const note=w.kind==='payment'?w.missing?`${plural(w.missing,'punto','puntos')} por aclarar`:'Sin puntos pendientes':w.due?w.days_late>0?late(w.days_late,'Venció hace'):`Hasta el ${calendar(w.due)}`:'';
  return <li><a href={to+w.id} onClick={e=>{e.preventDefault();const el=document.getElementById(to.slice(1)+w.id);el?.closest('details')?.setAttribute('open','');el?.scrollIntoView({block:'center',behavior:'smooth'});el?.focus({preventScroll:true});}}>
    <strong>{verb} {w.kind==='plan'?'plan de pagos':w.title}</strong><span>{w.kind==='payment'?money(w.amount,w.currency):''}</span><span className={w.missing||w.days_late>0?'is-late':undefined}>{note}</span></a></li>;
}

function Totals({view}){
  const a=view.accepted,plan=view.plan;
  if(!a.changes&&!plan)return null;
  const silent=a.changes-a.priced;
  return <dl className="office-sum client-sum">
    <div><dt>Cambios con visto bueno</dt><dd>{a.changes}</dd>{!!view.pending.changes&&<small>{view.pending.changes} por responder</small>}</div>
    <div><dt>Costo que aprobaste</dt><dd>{a.priced?money(a.cost):a.changes?'No dice':'$0'}</dd>{!!silent&&!!a.priced&&<small>{plural(silent,'cambio no lo dice','cambios no lo dicen')}</small>}</div>
    <div><dt>Plazo que aprobaste</dt><dd>{a.delay?term(a.delay):'Sin cambio'}</dd></div>
    {plan&&<div><dt>Honorarios pagados</dt><dd>{money(plan.milestones.reduce((s,m)=>s+m.paid,0),plan.currency)}</dd><small>de {money(plan.total,plan.currency)}</small></div>}
  </dl>;
}

// Yes, or no with a reason. Both are final.
export function Decision({path,yes,no='Objetar',warn,extra,label='Qué objetas',note:said='Queda registrado con tu nombre y la fecha, y no se puede deshacer.',objection,field,sendNo='Enviar objeción',readOnly}){
  const {key}=useOffice(),{busy,error,run,setError}=useAction(),[mode,setMode]=useState(''),[note,setNote]=useState('');
  if(readOnly)return null;
  const send=ok=>run(()=>ask(key,path,{method:'POST',json:{ok,note,...(ok?extra:objection)}})),close=()=>{setMode('');setNote('');setError('');};
  return <div className="client-decision">
    {!mode&&<div className="office-actions"><Button variant={warn?'outlined':'contained'} disabled={busy} onClick={()=>setMode('yes')}>{yes}</Button>{no&&<Button variant={warn?'contained':'outlined'} disabled={busy} onClick={()=>setMode('no')}>{no}</Button>}</div>}
    {mode&&<form onSubmit={e=>{e.preventDefault();send(mode==='yes');}}>
      {mode==='yes'&&<p>{warn||said}</p>}
      <TextField {...FIELD} autoFocus required={mode==='no'} multiline minRows={2} label={mode==='no'?label:'Nota (opcional)'} value={note} disabled={busy} inputProps={{maxLength:600}} onChange={e=>setNote(e.target.value)}/>
      {mode==='no'&&field}
      <div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>{mode==='no'?sendNo:warn?'Aceptar con lo que falta':yes}</Button><Button disabled={busy} onClick={close}>Cancelar</Button></div>
    </form>}
    {error&&<Alert severity="error">{error}</Alert>}
  </div>;
}
export const Signed=({x,verbs})=>x.decided_at?<p className="client-signed"><b>{verbs[x.status==='objected'?1:0]} {x.decider}</b>, {moment(x.decided_at)}{x.note?`. ${x.note}`:''}</p>:null;

function Delivery({d,view,readOnly,office,open}){
  const {key}=useOffice(),{busy,error,run}=useAction(),name=`${slug(view.name)}-entrega-${d.number}`;
  const [seen,setSeen]=useState(!!open),live=d.changes.filter(c=>!c.replaced);
  const body=<>
    {d.message&&<p className="client-message">{d.message}</p>}
    {live.map((c,i)=><Change key={c.id} c={c} old={d.changes.filter(x=>x.replaced)} readOnly={readOnly} draw={seen&&i<DRAWN}/>)}
    {!d.first&&(live.length>1||!live.some(c=>c.drawn))&&<Together d={d}/>}
    <SheetsOf d={d}/>
    {d.diff&&<Changes changes={d.diff} empty="El modelo es igual al de la entrega anterior."/>}
    {error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress/>}
    <div className="office-actions"><Button variant="outlined" disabled={busy} onClick={()=>run(()=>saveFile(key,`/client/deliveries/${d.id}/plans.pdf`,name+'.pdf'))}>{busy?'Preparando':'Descargar los planos en PDF'}</Button>
      {view.model&&<Button disabled={busy} onClick={()=>run(()=>saveFile(key,`/client/deliveries/${d.id}/model`,name+'.ifc'))}>Descargar el modelo IFC</Button>}</div>
  </>;
  const head=<><b>Entrega {d.number}</b><span>{d.author}, {office}. {moment(d.created_at)}</span></>;
  return open?<article className="client-delivery"><p className="client-head">{head}</p>{body}</article>
    :<details className="client-delivery" onToggle={e=>{if(e.target===e.currentTarget&&e.currentTarget.open)setSeen(true);}}><summary className="client-head">{head}<span>{d.changes.filter(c=>!c.first&&!c.replaced).map(c=>c.title).join(', ')||'Primera entrega'}</span></summary>{body}</details>;
}
// Each change is drawn beside its question, one after another: the server draws few at a time.
const DRAWN=6;
let line=Promise.resolve();
const inLine=work=>{const done=line.then(work);line=done.catch(()=>{});return done;};
function Drawing({path,title,items}){
  const {key}=useOffice(),[plan,setPlan]=useState(null),[error,setError]=useState('');
  useEffect(()=>{let here=true;inLine(()=>here?ask(key,path):null).then(r=>{if(here)setPlan(r);},e=>{if(here)setError(e.message);});return()=>{here=false;};},[key,path]);
  const wait=<div className="office-plan-wait" role="status"><LinearProgress/><p className="is-muted">Dibujando lo que cambia.</p></div>;
  if(error)return <p className="is-muted">No se pudo dibujar lo que cambia. {error}</p>;
  return plan?<Suspense fallback={wait}><ChangePlan plan={plan} items={items||plan.items} title={title}/></Suspense>:wait;
}
function Together({d}){
  const [open,setOpen]=useState(false);
  return <details className="office-changes" onToggle={e=>{if(e.currentTarget.open)setOpen(true);}}><summary>Ver todos los cambios juntos</summary>{open&&<Drawing path={`/client/deliveries/${d.id}/drawing`} items={d.diff?.items} title={`Lo que cambia en la entrega ${d.number}`}/>}</details>;
}
export function SheetsOf({d}){
  if(d.sheets_error)return <p className="is-muted">No se pudieron dibujar las láminas de esta entrega. {d.sheets_error}</p>;
  if(!d.sheets)return <p className="is-muted">Las láminas se están dibujando.</p>;
  const own=d.sheets.filter(s=>!s.proposed),proposed=d.sheets.length-own.length,area=d.areas.now?.gross_m2,c=d.sheet_changes&&!d.sheet_changes.error?d.sheet_changes:null;
  return <div className="client-sheets"><p>{plural(own.length,'lámina','láminas')}{area?`, ${area.toLocaleString('es-CL',{maximumFractionDigits:1})} m² construidos`:''}.{c?` Cambian ${c.changed.length}${c.added.length?`, se agregan ${c.added.length}`:''}${c.gone.length?`, salen ${c.gone.length}`:''}.`:''}</p>
    {!!proposed&&<p className="is-muted">El PDF trae además {plural(proposed,'lámina','láminas')} de instalaciones que propone el programa. No son parte de lo que entregó la oficina.</p>}
    {Object.entries(d.sheets_failed||{}).map(([part,reason])=><p className="is-late" key={part}>No se pudieron dibujar las láminas de {part}, así que faltan en esta lista. {reason}</p>)}
    {c?.unknown?.length>0&&<p className="is-muted">No se pudo comparar con la entrega anterior: {c.unknown.map(u=>u.part).join(' y ')}.</p>}
    <details className="office-changes"><summary>Ver la lista de láminas</summary><ul>{own.map(s=><li key={s.code}><b>{s.code} {s.title}</b>{c?.changed.some(x=>x.code===s.code)&&<small>cambió</small>}</li>)}</ul></details></div>;
}
function Change({c,old,readOnly,draw}){
  const [asked,setAsked]=useState(false);
  const before=old.find(o=>o.id===c.replaces);
  return <article className="client-change" id={`cambio-${c.id}`} tabIndex={-1} data-status={c.status}>
    <header><h3>{c.title}</h3><span>{STATUS[c.status]}</span></header>
    {c.reason&&<p>{c.reason}</p>}
    {c.answer&&<div className="client-answer"><p><b>Objetaste antes:</b> {before?.note}</p><p><b>{c.author} respondió:</b> {c.answer}</p></div>}
    {!c.first&&<dl><div><dt>Lo pidió</dt><dd>{c.asked_by||'No dice'}</dd></div><div><dt>Costo</dt><dd>{price(c.cost)}</dd></div><div><dt>Plazo</dt><dd>{term(c.delay)}</dd></div></dl>}
    {c.drawn&&(draw||asked?<Drawing path={`/client/changes/${c.id}/drawing`} title={c.title}/>:<div className="office-actions"><Button onClick={()=>setAsked(true)}>Ver el dibujo</Button></div>)}
    <Signed x={c} verbs={['Visto bueno de','Objetado por']}/>
    {c.status==='open'&&<Decision path={`/client/changes/${c.id}/decide`} yes="Dar mi visto bueno" readOnly={readOnly}/>}
  </article>;
}

const LIMIT='La aplicación sólo mira si la última entrega trae láminas de cada tipo y si confirmaste que recibiste los documentos. No revisa si están completos ni bien hechos.';
const Checks=({checks})=><ul className="client-checks">{checks.map(c=><li key={c.text} data-ok={String(c.ok)}><span>{mark(c)}</span><p>{c.text}</p></li>)}</ul>;
function Payment({p,readOnly}){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),[on,setOn]=useState(state.today),[paying,setPaying]=useState(false);
  const missing=p.checks.filter(c=>c.ok!==true),open=p.status==='open';
  return <article className="client-payment" id={`pago-${p.id}`} tabIndex={-1} data-status={p.status}>
    <header><div><small>Estado de pago {p.number}{p.extra?', por un cambio':''}. {moment(p.created_at)}</small><h3>{p.title}</h3></div><strong>{money(p.amount,p.currency)}</strong></header>
    {p.message&&<p>{p.message}</p>}
    {open&&<p className={`client-verdict${missing.length?' is-late':''}`}>{missing.length?missing.some(c=>c.ok===false)?'Todavía falta algo de lo acordado para este pago.':'Hay algo por confirmar antes de pagar.':onlyLooks(p.checks)?'Está lo que pide el plan y el monto calza.':'El monto calza con lo acordado.'}</p>}
    {open&&onlyLooks(p.checks)&&<p className="is-muted">{LIMIT} Revísalos antes de dar tu conformidad.</p>}
    {open?<Checks checks={p.checks}/>:!!p.checks.length&&<details className="office-changes"><summary>Lo que se comparó ese día</summary><Checks checks={p.checks}/>{onlyLooks(p.checks)&&<p className="is-muted">{LIMIT}</p>}</details>}
    {['accepted','paid','withdrawn'].includes(p.status)&&<p className="client-signed"><b>{PAYMENT[p.status]}{p.paid_on?` el ${calendar(p.paid_on)}`:''}.</b></p>}
    <Signed x={p} verbs={['Conformidad de','Objetado por']}/>
    {open&&<Decision path={`/client/payments/${p.id}/decide`} yes="Dar mi conformidad" extra={{missing:missing.map(c=>c.text)}} readOnly={readOnly}
      warn={missing.length?`Aceptas este cobro aunque ${missing.length===1?'hay un punto pendiente':`hay ${missing.length} puntos pendientes`}. Queda registrado lo que faltaba.`:''}/>}
    {p.status==='accepted'&&!readOnly&&(paying?<form className="client-paid" onSubmit={e=>{e.preventDefault();run(()=>ask(key,`/client/payments/${p.id}/paid`,{method:'POST',json:{on}}));}}>
      <TextField {...FIELD} required type="date" label="Fecha del pago" value={on} inputProps={{max:state.today}} onChange={e=>setOn(e.target.value)}/><Button type="submit" variant="contained" disabled={busy}>Registrar</Button><Button disabled={busy} onClick={()=>setPaying(false)}>Cancelar</Button></form>
      :<div className="office-actions"><Button variant="outlined" onClick={()=>setPaying(true)}>Registrar que lo pagué</Button><span className="is-muted">Aquí no se paga: sólo queda anotado.</span></div>)}
    {error&&<Alert severity="error">{error}</Alert>}
  </article>;
}
function Plan({plan,agreed,project,readOnly}){
  const {key}=useOffice(),{busy,error,run}=useAction(),ruling=plan.status==='accepted';
  return <article className="client-plan" id={`plan-${plan.id}`} tabIndex={-1}>
    <header><h3>{ruling?'Plan de pagos acordado':plan.status==='objected'?'Plan de pagos objetado':agreed?'Cambio al plan de pagos':'Plan de pagos propuesto'}</h3><strong>{money(plan.total,plan.currency)}</strong></header>
    {!ruling&&plan.status==='open'&&<p>{agreed?`Reemplazaría al plan vigente, de ${money(agreed.total,agreed.currency)}. `:''}Cada cobro se comparará con lo que dice aquí. Rige sólo si lo aceptas.</p>}
    <table className="office-table client-table"><thead><tr><th>Pago</th><th>Monto</th>{ruling&&<th>Pagado</th>}<th>A cambio de</th></tr></thead><tbody>{plan.milestones.map(m=><tr key={m.id}>
      <td data-label="">{m.title}</td><td data-label="Monto">{money(m.amount,plan.currency)}</td>{ruling&&<td data-label="Pagado">{m.paid?money(m.paid,plan.currency):<span className="is-muted">Nada</span>}{m.asked>m.paid&&<small>{money(m.asked-m.paid,plan.currency)} cobrados sin pagar</small>}</td>}
      <td data-label="A cambio de">{m.needs.length?<ul className="client-needs">{m.needs.map(x=><li key={x.id||x.family} id={x.id&&ruling?`documento-${x.id}`:undefined} tabIndex={-1} data-ok={ruling?String(x.ok):undefined}>{x.title}{ruling&&<small title={x.text}>{mark(x)}</small>}
        {ruling&&x.kind==='paper'&&x.sent&&!x.received&&!readOnly&&<Button size="small" variant="outlined" disabled={busy} onClick={()=>run(()=>ask(key,`/client/projects/${project}/papers/received`,{method:'POST',json:{need:x.id}}))}>Confirmar que lo recibí</Button>}</li>)}</ul>:<span className="is-muted">Nada en particular</span>}</td></tr>)}</tbody></table>
    <Signed x={plan} verbs={['Aceptado por','Objetado por']}/>{error&&<Alert severity="error">{error}</Alert>}
    {plan.status==='open'&&<Decision path={`/client/plans/${plan.id}/decide`} yes="Aceptar el plan" readOnly={readOnly}/>}
  </article>;
}

function Questions({view,readOnly}){
  const {key}=useOffice(),{busy,error,run}=useAction(),[open,setOpen]=useState(false),[text,setText]=useState('');
  async function submit(e){e.preventDefault();if(await run(()=>ask(key,`/client/projects/${view.id}/questions`,{method:'POST',json:{text}}))){setText('');setOpen(false);}}
  return <section aria-labelledby="client-questions"><div className="office-bar"><h2 id="client-questions">Preguntas a la oficina</h2>{!readOnly&&!open&&<Button variant="outlined" onClick={()=>setOpen(true)}>Hacer una pregunta</Button>}</div>
    {open&&<form className="office-form is-wide" onSubmit={submit}><TextField {...FIELD} required autoFocus multiline minRows={2} label="Tu pregunta" value={text} helperText="La oficina tiene 7 días para responder. Si no lo hace, queda registrado." inputProps={{maxLength:1000}} onChange={e=>setText(e.target.value)}/>
      {error&&<Alert severity="error">{error}</Alert>}<div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Enviar pregunta</Button><Button disabled={busy} onClick={()=>setOpen(false)}>Cancelar</Button></div></form>}
    <Observations list={view.questions} project={{id:view.id,can:readOnly?[]:['comment']}} path="/client/questions/" empty="Pregunta lo que no te quede claro: la respuesta queda por escrito."/></section>;
}
