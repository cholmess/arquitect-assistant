import React,{useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Button,MenuItem,TextField} from '@mui/material';
import {ask} from './officeClient';
import {plural} from './officeWords';
import {useAction,useOffice} from './OfficeContext';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
const KEYS=['arquitect-assistant:project-workspace:v2','arquitect-assistant:project-workspace:v1'];
const any=()=>{try{return KEYS.some(k=>localStorage.getItem(k)!==null);}catch{return false;}};
const plain=name=>name.normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase();
export const copyAt=row=>`/proyectos?abrir=${encodeURIComponent(row.id)}`;

// What this browser still keeps on its own, next to what the office already has.
export function useLocalProjects(projects){
  const [read,setRead]=useState({rows:[],failed:false});
  useEffect(()=>{
    let here=true;
    const load=()=>{if(!any()){if(here)setRead({rows:[],failed:false});return;}
      import('../localPortfolio').then(async m=>{const rows=await m.readPortfolio();if(here)setRead({rows:rows.map(r=>({...r,same:kept=>m.sameCopy(r.dossier,r.extensions,kept)})),failed:false});}).catch(()=>{if(here)setRead({rows:[],failed:true});});};
    const told=e=>{if(e.key===null||KEYS.includes(e.key))load();};
    load();window.addEventListener('storage',told);return()=>{here=false;window.removeEventListener('storage',told);};
  },[]);
  const kept=new Map(projects.filter(p=>p.documents).map(p=>[p.documents.origin,p]));
  const only=read.rows.filter(r=>!kept.has(r.origin));
  return {failed:read.failed,current:only.filter(r=>!r.archived),archived:only.filter(r=>r.archived),
    changed:read.rows.filter(r=>kept.has(r.origin)&&!r.same(kept.get(r.origin).documents)).map(r=>({...r,project:kept.get(r.origin)}))};
}
const twin=(row,projects)=>projects.find(p=>!p.archived&&!p.documents&&p.can.includes('documents')&&plain(p.name)===plain(row.name));

// Moves at once every project that cannot be confused with one of the office.
export function MoveAll({rows}){
  const {key,state}=useOffice(),{busy,error,run}=useAction();
  const ready=rows.filter(r=>!twin(r,state.projects));
  if(!state.me.can.includes('manage')||ready.length<2)return null;
  return <><Button variant="outlined" disabled={busy} onClick={()=>run(async()=>{for(const r of ready)await ask(key,'/documents',{method:'POST',json:{body:r.body}});})}>{busy?'Pasando…':`Pasar ${ready.length} proyectos a la oficina`}</Button>
    {error&&<Alert severity="error">{error}</Alert>}</>;
}

// One project of this browser joins the office, as a new one or as the list of one that has none.
export function MoveForm({row,onDone}){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),manage=state.me.can.includes('manage');
  const free=state.projects.filter(p=>!p.archived&&!p.documents&&p.can.includes('documents'));
  const [place,setPlace]=useState(twin(row,state.projects)?.id||''),[name,setName]=useState(row.name.slice(0,80));
  const submit=async e=>{e.preventDefault();if(await run(()=>ask(key,'/documents',{method:'POST',json:{body:row.body,...(place?{project:place}:{name})}})))onDone();};
  if(!manage&&!free.length)return <div className="office-form is-wide"><p>Para pasarlo, un socio o el gerente general debe crear antes el proyecto en la oficina. Cuando exista, podrás sumarle esta lista.</p><Button onClick={onDone}>Cerrar</Button></div>;
  return <form className="office-form is-wide" aria-label={'Pasar '+row.name+' a la oficina'} onSubmit={submit}>
    <p>Pasa {plural(row.required,'documento requerido','documentos requeridos')} y {plural(row.entries,'registro','registros')} de su historial. Tus archivos siguen en tu equipo, y la copia de este navegador no se borra.</p>
    {!!free.length&&<TextField {...FIELD} select label="Dónde queda" value={place} SelectProps={{displayEmpty:true}} helperText={place?'Se suma a ese proyecto, que todavía no tiene lista de documentos.':undefined} onChange={e=>setPlace(e.target.value)}>
      <MenuItem value="" disabled={!manage}>{manage?'Como proyecto nuevo':'Elige el proyecto'}</MenuItem>{free.map(p=><MenuItem key={p.id} value={p.id}>{p.name}</MenuItem>)}</TextField>}
    {!place&&manage&&<TextField {...FIELD} required label="Nombre en la oficina" value={name} inputProps={{maxLength:80}} onChange={e=>setName(e.target.value)}/>}
    {error&&<Alert severity="error">{error}</Alert>}
    <div className="office-actions"><Button type="submit" variant="contained" disabled={busy||!place&&!manage}>Pasar a la oficina</Button><Button disabled={busy} onClick={onDone}>Cancelar</Button></div>
  </form>;
}

export const LocalNotes=({local})=><>
  {local.failed&&<p className="office-note">Hay proyectos guardados en este navegador que no se pudieron leer. No se modificó nada. <Link to="/proyectos?copias=1">Revisar esa copia</Link></p>}
  {local.changed.map(r=><p className="office-note" key={r.origin}>«{r.name}» también está en este navegador, con un historial distinto al de la oficina. <Link to={copyAt(r)}>Ver esa copia</Link></p>)}
</>;
