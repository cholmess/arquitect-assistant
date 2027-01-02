import React,{useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Button,LinearProgress,TextField,Typography} from '@mui/material';
import {ask,saveFile} from './officeClient';
import {moment,plural} from './officeWords';
import {useAction,useOffice} from './OfficeContext';
import {written} from '../studio/siteOptions';
import {number} from '../sitedesign/siteDesignState';
import {bare} from '../sitedesign/officeStyle';
import PlanThumb from './PlanThumb';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
const KIND={casas:'Casas',departamentos:'Departamentos'};
const names=list=>list.length>1?`${list.slice(0,-1).join(', ')} y ${list[list.length-1]}`:list[0];

/** What this office decided about how it designs. Anyone in it can see it; architects and partners change it. */
export default function OfficeMemory(){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),[memory,setMemory]=useState(null),[failed,setFailed]=useState('');
  useEffect(()=>{let here=true;ask(key,'/memory').then(r=>{if(here){setMemory(r);setFailed('');}},e=>{if(here)setFailed(e.message);});return()=>{here=false;};},[key,state.rev]);
  const save=json=>run(()=>ask(key,'/memory',{method:'POST',json}));
  const erase=(id,what)=>{if(window.confirm(`¿Borrar ${what} de la memoria de la oficina? Los proyectos que ya la usaron no cambian.`))run(()=>ask(key,`/memory/${id}`,{method:'DELETE'}));};
  if(!memory)return failed?<Alert severity="error">{failed}</Alert>:<LinearProgress/>;
  const {can,plans,details,lessons,suggestions,catalog}=memory;
  return <div className="office">
    <header className="office-head"><div className="tool-head"><Typography variant="body2"><Link to="/oficina">{state.office}</Link></Typography><Typography component="h1" variant="h4">Memoria de la oficina</Typography>
      <Typography color="text.secondary">Las plantas, los detalles y las correcciones con que parte cada encargo nuevo. Nada se guarda sin que alguien de la oficina lo confirme. Las demás oficinas no la ven.</Typography></div>
      <nav aria-label="Memoria"><button type="button" disabled={busy} onClick={()=>run(()=>saveFile(key,'/memory.json','memoria-de-la-oficina.json'))}>Descargar todo</button></nav></header>
    {(error||failed)&&<Alert severity="error">{error||failed}</Alert>}{busy&&<LinearProgress/>}

    {!!suggestions.length&&<section aria-labelledby="memory-ask"><h2 id="memory-ask">Se repite. ¿Lo recordamos?</h2>
      {suggestions.map(s=><Suggestion key={s.key+JSON.stringify(s.value)} s={s} can={can} busy={busy} save={save} decline={()=>run(()=>ask(key,'/memory/decline',{method:'POST',json:{key:s.key,value:s.value}}))}/>)}</section>}

    <section aria-labelledby="memory-plans"><h2 id="memory-plans">Plantas tipo</h2>
      {plans.length?<div className="memory-plans">{plans.map(p=><article key={p.id}>{p.view?<PlanThumb view={p.view} title={p.name}/>:<p className="office-note">{p.problem}</p>}
        <h3>{p.name}</h3><p className="is-muted">{KIND[p.kind]}, {plural(p.bedrooms,'dormitorio','dormitorios')}{p.view?`, ${written(p.view.area_m2)} m²`:''}{p.drawing?', dibujada por la oficina':''}. {p.who}, {moment(p.at)}.</p>
        {can&&<div className="office-actions"><Rename plan={p} busy={busy} save={save}/><Button size="small" disabled={busy} aria-label={`Borrar ${p.name}`} onClick={()=>erase(p.id,`la planta «${p.name}»`)}>Borrar</Button></div>}</article>)}</div>
        :<p>Todavía no hay. Guarda una <Link to="/desde-plano">desde un DWG o un croquis</Link>, o ajusta la de partida <Link to="/desde-terreno">al diseñar en un terreno</Link>.</p>}</section>

    <section aria-labelledby="memory-details"><h2 id="memory-details">Detalles</h2>
      <table className="office-table"><thead><tr><th>Detalle</th><th>La oficina usa</th><th>Valor de partida</th><th>Lo decidió</th></tr></thead><tbody>
        {catalog.details.map(d=><Detail key={d.key} d={d} kept={details[d.key]} can={can} busy={busy} save={save} erase={erase}/>)}</tbody></table></section>

    <section aria-labelledby="memory-lessons"><h2 id="memory-lessons">Lo que solemos corregir</h2>
      <p className="is-muted">Se muestra a quien envía una propuesta y a quien la revisa.</p>
      <div className="memory-lessons">{lessons.map(l=><Lesson key={l.id} l={l} can={can} busy={busy} save={save} erase={erase}/>)}</div>
      {can&&<NewLesson busy={busy} save={save}/>}</section>
  </div>;
}

function Suggestion({s,can,busy,save,decline}){
  const [text,setText]=useState(s.kind==='planta'?'':s.text);
  const json=s.kind==='detalle'?{kind:s.kind,key:s.key,value:s.value}:s.kind==='planta'?{kind:s.kind,plan:{...s.value,name:text}}:{kind:s.kind,text};
  return <article className="office-row memory-ask">{s.view&&<PlanThumb view={s.view} title={s.text}/>}<form onSubmit={e=>{e.preventDefault();save(json);}}>
    <h3>{s.text}</h3><p className="is-muted">{s.kind==='correccion'?`Se observó en ${s.times} propuestas o proyectos distintos`:`Se usó en ${s.times} encargos distintos`}. {names(s.who)}.{s.kind==='detalle'?` Hoy se parte de ${written(s.before)}.`:''}</p>
    {can&&<>{s.kind!=='detalle'&&<TextField {...FIELD} fullWidth required multiline={s.kind==='correccion'} label={s.kind==='planta'?'Nombre de la planta':'Cómo recordarlo'} value={text} disabled={busy} inputProps={{maxLength:s.kind==='planta'?60:1000}} onChange={e=>setText(e.target.value)}/>}
      <div className="office-actions"><Button type="submit" variant="contained" disabled={busy||!text.trim()}>Recordar</Button><Button disabled={busy} onClick={decline}>No recordar</Button></div></>}</form></article>;
}

function Rename({plan,busy,save}){
  const [name,setName]=useState(null);
  if(name===null)return <Button size="small" disabled={busy} aria-label={`Cambiar el nombre de ${plan.name}`} onClick={()=>setName(plan.name)}>Cambiar nombre</Button>;
  return <form className="memory-edit" onSubmit={async e=>{e.preventDefault();if(await save({kind:'planta',id:plan.id,plan:{...bare(plan),name}}))setName(null);}}>
    <TextField {...FIELD} required autoFocus label="Nombre de la planta" value={name} inputProps={{maxLength:60}} onChange={e=>setName(e.target.value)}/><Button type="submit" size="small" disabled={busy}>Guardar</Button></form>;
}

function Detail({d,kept,can,busy,save,erase}){
  const [text,setText]=useState(null),v=number(text??''),bad=text!==null&&!(v>=d.low&&v<=d.high);
  return <tr><td data-label="">{d.label}</td>
    <td data-label="La oficina usa">{text===null?<span>{kept?<strong>{written(kept.value)} {d.unit}</strong>:<span className="is-muted">Sin definir</span>}{can&&<span className="office-actions"><Button size="small" disabled={busy} aria-label={`${kept?'Cambiar':'Definir'} ${d.label}`} onClick={()=>setText(kept?written(kept.value):'')}>{kept?'Cambiar':'Definir'}</Button>{kept&&<Button size="small" disabled={busy} aria-label={`Borrar ${d.label}`} onClick={()=>erase(kept.id,`«${d.label}»`)}>Borrar</Button>}</span>}</span>
      :<form className="memory-edit" onSubmit={async e=>{e.preventDefault();if(!bad&&await save({kind:'detalle',key:d.key,value:v}))setText(null);}}><TextField {...FIELD} autoFocus label={`${d.label} (${d.unit})`} value={text} error={bad&&text!==''} helperText={`Entre ${written(d.low)} y ${written(d.high)}`} inputProps={{inputMode:'decimal',maxLength:8}} onChange={e=>setText(e.target.value)}/>
        <Button type="submit" size="small" disabled={busy||bad}>Guardar</Button><Button size="small" onClick={()=>setText(null)}>Cancelar</Button></form>}</td>
    <td data-label="Valor de partida"><span className="is-muted">{written(d.value)} {d.unit}</span></td><td data-label="Lo decidió">{kept?<span>{kept.who}<small>{moment(kept.at)}</small></span>:<span className="is-muted">Nadie</span>}</td></tr>;
}

function Lesson({l,can,busy,save,erase}){
  const [text,setText]=useState(null);
  return <article className="office-row">{text===null?<><h3>{l.text}</h3><p className="is-muted">{l.who}, {moment(l.at)}.</p>{can&&<div className="office-actions"><Button size="small" disabled={busy} onClick={()=>setText(l.text)}>Editar</Button><Button size="small" disabled={busy} onClick={()=>erase(l.id,'esta corrección')}>Borrar</Button></div>}</>
    :<form className="memory-edit" onSubmit={async e=>{e.preventDefault();if(await save({kind:'correccion',id:l.id,text}))setText(null);}}><TextField {...FIELD} required autoFocus multiline label="Corrección" value={text} inputProps={{maxLength:1000}} onChange={e=>setText(e.target.value)}/><Button type="submit" size="small" disabled={busy}>Guardar</Button><Button size="small" onClick={()=>setText(null)}>Cancelar</Button></form>}</article>;
}

function NewLesson({busy,save}){
  const [text,setText]=useState('');
  return <form className="memory-edit" onSubmit={async e=>{e.preventDefault();if(await save({kind:'correccion',text}))setText('');}}><TextField {...FIELD} required multiline label="Agregar una corrección" placeholder="Acotar los vanos desde el eje del muro" value={text} disabled={busy} inputProps={{maxLength:1000}} onChange={e=>setText(e.target.value)}/><Button type="submit" variant="outlined" disabled={busy||!text.trim()}>Agregar</Button></form>;
}

// Before sending or reviewing: what this office keeps correcting.
export function Lessons(){
  const {state}=useOffice(),list=state.memory?.lessons||[];
  return list.length?<details className="office-more" open={list.length<=6||undefined}><summary>Lo que tu oficina suele corregir</summary><ul>{list.map(l=><li key={l.id}>{l.text}</li>)}</ul></details>:null;
}
