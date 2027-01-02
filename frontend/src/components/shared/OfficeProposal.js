import React,{useState} from 'react';
import {Alert,Button,LinearProgress,TextField} from '@mui/material';
import {ask,saveFile} from './officeClient';
import ChangeOnPlan from './ChangeOnPlan';
import {asked,cost,delay,element,join,moment,plural,side,summary,what} from './officeWords';
import {useAction,useOffice} from './SharedOffice';
import {Observations,ObserveForm} from './OfficeObservations';
import {Lessons} from './OfficeMemory';

const FIELD={InputLabelProps:{shrink:true},size:'small'};

export const Declared=({change:c})=><p className="office-declared"><span>{asked(c)}</span><span>{cost(c)}</span>{!!delay(c)&&<span>{delay(c)}</span>}</p>;

export function Changes({changes,empty}){
  if(!changes)return <p>{summary(null)}</p>;
  const {added,removed,modified}=changes.counts,total=added+removed+modified;
  if(!total)return <p>{empty||summary(changes)}</p>;
  return <details className="office-changes"><summary>{summary(changes)}</summary><ul>{changes.items.slice(0,200).map(i=><li key={i.guid}><b>{element(i)}</b>{i.storey&&<small>{i.storey}</small>}<span>{what(i)}</span></li>)}</ul>
    {total>200&&<p className="is-muted">Hay {total-200} más.</p>}</details>;
}
export function Sheets({sheets}){
  if(!sheets)return <p className="is-muted">Láminas afectadas: se están dibujando para compararlas.</p>;
  if(sheets.error)return <p className="is-muted">No se pudo saber qué láminas cambian. {sheets.error}</p>;
  const lost=(sheets.unknown||[]).map(u=><small key={u.part}>No se pudo saber si cambian las láminas de {u.part}. {u.reason}</small>);
  const names=list=>list.map(s=><span key={s.code} title={s.title}>{s.code}</span>);
  if(!sheets.changed.length&&!sheets.added.length&&!sheets.gone.length)return <p className={lost.length?'office-sheets':undefined}>{!lost.length?'No cambia ninguna lámina.':sheets.same?'No cambia ninguna de las láminas que se pudieron comparar.':null}{lost}</p>;
  return <p className="office-sheets">{!!sheets.changed.length&&<>Cambian las láminas {names(sheets.changed)}</>}{!!sheets.added.length&&<> Se agregan {names(sheets.added)}</>}{!!sheets.gone.length&&<> Dejan de salir {names(sheets.gone)}</>}
    {!!sheets.same&&<small>{plural(sheets.same,'lámina queda igual','láminas quedan iguales')}</small>}{lost}</p>;
}

export function Proposal({proposal:p,project,observations,drawn=false}){
  const {key}=useOffice(),{busy,error,run,setError}=useAction(),can=w=>project.can.includes(w);
  const [mode,setMode]=useState(''),[check,setCheck]=useState(null),[choices,setChoices]=useState({}),[note,setNote]=useState('');
  const open=observations.filter(o=>o.status==='open').length,stale=p.base!==project.version;
  const close=()=>{setMode('');setNote('');setError('');};
  async function review(){setMode('review');setCheck(null);setChoices({});const r=await run(()=>ask(key,`/proposals/${p.id}/preview`,{method:'POST'}));if(r)setCheck(r);else setMode('failed');}
  async function approve(e){
    e.preventDefault();
    await run(async()=>{
      try{await ask(key,`/proposals/${p.id}/approve`,{method:'POST',json:{version:check.version,choices,note}});}
      catch(x){if(x.status===409){if(x.conflicts)setCheck(c=>({...c,state:'conflict',conflicts:x.conflicts}));else setCheck(null);}throw x;}
    });
  }
  async function reject(e){e.preventDefault();await run(()=>ask(key,`/proposals/${p.id}/reject`,{method:'POST',json:{note}}));}
  const missing=check?.conflicts.filter(c=>!choices[c.guid]).length||0;
  return <article className="office-row">
    <header><h3>{p.title}</h3><time dateTime={p.created_at}>{moment(p.created_at)}</time></header>
    <p>De {p.author}. {p.reason}</p>{!!p.base&&<Declared change={p}/>}
    {!!p.base&&<ChangeOnPlan path={`/proposals/${p.id}/plan`} items={p.changes?.items} title={p.title} open={drawn}/>}
    <Changes changes={p.changes}/>{!!p.base&&<Sheets sheets={p.sheets}/>}
    {stale&&!!p.base&&<p className="is-muted">Partió de la versión {p.base}. Al aprobarla se une a los cambios de la {project.version}.</p>}
    {!!p.overlaps.length&&<p className="office-note">Toca elementos que también cambia {join(p.overlaps.map(o=>`la propuesta de ${o.author}`))}. Conviene que se pongan de acuerdo antes.</p>}
    <div className="office-actions">
      {can('approve')&&!mode&&<Button variant="contained" disabled={busy} onClick={review}>Revisar y decidir</Button>}
      {can('download')&&<Button size="small" disabled={busy} onClick={()=>run(()=>saveFile(key,`/proposals/${p.id}/file`,'propuesta.ifc'))}>Descargar propuesta</Button>}
      {p.mine&&stale&&!!p.base&&<Button size="small" disabled={busy} onClick={()=>run(()=>saveFile(key,`/proposals/${p.id}/file?updated=true`,'propuesta-al-dia.ifc'))}>Descargar con los cambios de la versión {project.version}</Button>}
      {can('comment')&&mode!=='observe'&&<Button size="small" disabled={busy} onClick={()=>{setError('');setMode('observe');}}>Hacer una observación</Button>}
      {p.mine&&<Button size="small" disabled={busy} onClick={()=>{if(window.confirm('¿Retirar tu propuesta? Queda en el historial.'))run(()=>ask(key,`/proposals/${p.id}/withdraw`,{method:'POST'}));}}>Retirar</Button>}
    </div>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error" action={mode&&!check?<Button onClick={review}>Revisar de nuevo</Button>:undefined}>{error}</Alert>}
    {mode==='observe'&&<ObserveForm project={project} proposal={p} onDone={close}/>}
    {mode==='review'&&check&&<form className="office-review" onSubmit={approve}>
      <Lessons/>
      {check.state==='blocked'&&<Alert severity="warning">No se puede unir a la versión {check.version}. {check.reason}</Alert>}
      {check.state==='joined'&&<p>No choca con lo que ya se aprobó. La versión {check.version+1} tendrá ambos cambios.</p>}
      {check.state==='direct'&&<p>Parte de la versión vigente. Al aprobarla será la versión {check.version+1}.</p>}
      {check.state==='conflict'&&<><p>{check.conflicts.length===1?'Un elemento cambió':`${check.conflicts.length} elementos cambiaron`} en la propuesta y también en la versión {check.version}. Elige con cuál te quedas; lo demás se une solo.</p>
        {check.conflicts.map(c=><fieldset key={c.guid}><legend>{element(c)}{c.storey&&<small>{c.storey}</small>}</legend>
          {[['current',`Versión ${check.version}`,c.current],['proposal',`Propuesta de ${p.author}`,c.proposal]].map(([id,label,did])=><label key={id}><input type="radio" name={p.id+c.guid} checked={choices[c.guid]===id} onChange={()=>setChoices(x=>({...x,[c.guid]:id}))}/><span><b>{label}</b> {did==='same'&&c.conflict==='removed_in_current'?'le agrega elementos':did==='same'?'le agregó elementos':side(did)}</span></label>)}</fieldset>)}</>}
      {!!open&&<p className="office-note">Tiene {plural(open,'observación','observaciones')} sin responder. Si la apruebas así, queda registrado.</p>}
      {check.state!=='blocked'&&<TextField {...FIELD} label="Nota (opcional)" value={note} inputProps={{maxLength:400}} onChange={e=>setNote(e.target.value)}/>}
      <div className="office-actions">{check.state!=='blocked'&&<Button type="submit" variant="contained" disabled={busy||!!missing}>{missing?`Falta elegir en ${plural(missing,'elemento','elementos')}`:`Aprobar versión ${check.version+1}`}</Button>}
        <Button variant="outlined" disabled={busy} onClick={()=>{setNote('');setMode('reject');}}>Rechazar</Button><Button disabled={busy} onClick={close}>Cerrar</Button></div>
    </form>}
    {mode==='reject'&&<form className="office-review" onSubmit={reject}><TextField {...FIELD} required autoFocus label={`Qué debe corregir ${p.author}`} value={note} inputProps={{maxLength:400}} onChange={e=>setNote(e.target.value)}/>
      <div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Rechazar propuesta</Button><Button disabled={busy} onClick={close}>Cancelar</Button></div></form>}
    {!!observations.length&&<Observations list={observations} project={project}/>}
  </article>;
}
