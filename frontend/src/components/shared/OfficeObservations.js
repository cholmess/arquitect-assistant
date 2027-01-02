import React,{useState} from 'react';
import {Alert,Button,MenuItem,TextField} from '@mui/material';
import {ask} from './officeClient';
import {calendar,late,moment,plural} from './officeWords';
import {useAction,useOffice} from './SharedOffice';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
// Who reads: each company answers, and closes, for its own.
export const sideOf=s=>s.client?'mandante':s.builder?'constructora':s.engineer?'calculista':s.inspector?'ito':'oficina';
const NAMED={oficina:'la oficina',mandante:'el mandante',constructora:'la constructora',calculista:'el calculista',ito:'el ITO'};
const KINDS={answered:'respondió',comment:'comentó',again:'pidió otra respuesta',closed:'la cerró'};

export function ObserveForm({project,proposal,onDone}){
  const {key,state}=useOffice(),{busy,error,run}=useAction();
  const author=proposal&&state.members.find(m=>m.name===proposal.author)?.id;
  const [text,setText]=useState(''),[owner,setOwner]=useState(author||project.lead||''),[days,setDays]=useState('7');
  async function submit(e){e.preventDefault();if(await run(()=>ask(key,`/projects/${project.id}/observations`,{method:'POST',json:{text,owner,days:Number(days),...(proposal?{proposal:proposal.id}:{})}})))onDone();}
  return <form className="office-form is-wide" onSubmit={submit}>
    <TextField {...FIELD} required autoFocus multiline minRows={2} label="Observación" value={text} inputProps={{maxLength:1000}} onChange={e=>setText(e.target.value)}/>
    <TextField {...FIELD} required select label="Debe responder" value={owner} onChange={e=>setOwner(e.target.value)}>{state.members.map(m=><MenuItem key={m.id} value={m.id}>{m.name}</MenuItem>)}</TextField>
    <TextField {...FIELD} required type="number" label="Plazo en días corridos" value={days} inputProps={{min:1,max:90}} helperText="Si vence sin respuesta, queda registrado." onChange={e=>setDays(e.target.value)}/>
    {error&&<Alert severity="error">{error}</Alert>}
    <div className="office-actions"><Button type="submit" variant="contained" disabled={busy||!owner}>Enviar observación</Button><Button disabled={busy} onClick={onDone}>Cancelar</Button></div>
  </form>;
}

export function Observations({list,project,empty,path}){
  if(!list.length)return empty?<p className="is-muted">{empty}</p>:null;
  return <div className="office-notes">{list.map(o=><Observation key={o.id} o={o} project={project} path={path}/>)}</div>;
}
function Observation({o,project,path='/observations/'}){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),[kind,setKind]=useState(''),[text,setText]=useState('');
  const side=sideOf(state),own=o.by===side||!o.by,between=o.client||o.builder||o.engineer,shared=o.builder||o.engineer;
  const mine=o.owner_id===state.me.id||between&&o.owes===side,judge=o.author_id===state.me.id||!o.client&&own&&(side!=='oficina'||project.can.includes('approve')),closed=o.status==='closed';
  const inside=side==='oficina'&&own&&!between&&project.can.includes('propose'),kept=state.memory?.lessons.some(l=>l.text===o.text);
  const send=async k=>{if(await run(()=>ask(key,path+o.id,{method:'POST',json:{kind:k,text}}))){setKind('');setText('');}};
  const missed=o.replies.filter(r=>r.kind==='answered').at(-1)?.days_late||0;
  const status=closed?'Cerrada':o.status==='answered'?missed?`Respondida con ${plural(missed,'día','días')} de atraso`:'Respondida':o.days_late>0?late(o.days_late,'Sin respuesta. Venció hace'):`Responde ${o.owner} hasta el ${calendar(o.due)}`;
  return <article id={`obs-${o.number}`} className={closed?'is-closed':undefined}>
    <header><h4>{o.text}</h4><span className={o.status==='open'&&o.days_late>0||o.status==='answered'&&missed?'is-late':'is-muted'}>{status}</span></header>
    <p className="is-muted">{o.client?'Pregunta de ':shared?`Consulta ${o.number} de `:`Observación ${o.number} de `}{o.author}{o.client&&!state.client?', por el mandante, que verá cada respuesta':''}{shared&&!own?`, por ${NAMED[o.by]}`:''}{shared&&o.owes!==side?`, a ${NAMED[o.owes]}`.replace(' a el ',' al '):''}{shared&&!own&&side==='oficina'?', que verá cada respuesta':''}, {moment(o.created_at)}{o.proposal_title?`, sobre «${o.proposal_title}»`:o.delivery?`, sobre la entrega ${o.delivery}`:o.review?`, sobre la revisión ${o.review}`:o.version?`, sobre la versión ${o.version}`:''}.{o.status==='open'&&o.days_late>0?` Debía responder ${o.owner}.`:''}</p>
    {o.replies.map(r=><p key={r.at+r.kind+r.author}><b>{r.author}</b> {KINDS[r.kind]}{r.text?`: ${r.text}`:'.'} <small>{moment(r.at)}</small></p>)}
    {!closed&&!kind&&project.can.includes('comment')&&<div className="office-actions"><Button size="small" variant={mine&&o.status==='open'?'contained':'text'} onClick={()=>setKind('reply')}>{mine&&o.status==='open'?'Responder':'Comentar'}</Button>
      {judge&&o.status==='answered'&&<Button size="small" disabled={busy} onClick={()=>setKind('again')}>Pedir otra respuesta</Button>}
      {inside&&!kept&&<Button size="small" disabled={busy} onClick={()=>run(()=>ask(key,'/memory',{method:'POST',json:{kind:'correccion',text:o.text}}))}>Recordar en la oficina</Button>}
      {judge&&<Button size="small" disabled={busy} onClick={()=>send('close')}>{o.status==='answered'?'Dar por resuelta':'Cerrar sin respuesta'}</Button>}</div>}
    {kind&&<form onSubmit={e=>{e.preventDefault();send(kind);}}><TextField {...FIELD} required autoFocus multiline minRows={2} label={kind==='again'?'Qué falta':'Tu respuesta'} value={text} inputProps={{maxLength:1000}} onChange={e=>setText(e.target.value)}/>
      <div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Enviar</Button><Button disabled={busy} onClick={()=>{setKind('');setText('');}}>Cancelar</Button></div></form>}
    {error&&<Alert severity="error">{error}</Alert>}
  </article>;
}
