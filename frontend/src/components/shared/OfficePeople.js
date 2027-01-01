import React,{useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Button,MenuItem,TextField,Typography} from '@mui/material';
import {ask} from './officeClient';
import {ROLES,roleName} from './officeWords';
import {useAction,useOffice} from './SharedOffice';

const FIELD={InputLabelProps:{shrink:true},size:'small'};

export function InviteLink({link,onDone}){
  const [copied,setCopied]=useState(''),url=`${window.location.origin}/oficina#entrar=${link.invite}`;
  return <div className="office-link" role="status"><strong>Enlace para {link.person}</strong><p>Envíaselo sólo a esa persona. Sirve una vez y vence en 7 días.</p>
    <input readOnly aria-label={`Enlace para ${link.person}`} value={url} onFocus={e=>e.target.select()}/>
    <div className="office-actions"><Button variant="contained" onClick={async()=>{try{await navigator.clipboard.writeText(url);setCopied(url);}catch{/* the field can be copied by hand */}}}>{copied===url?'Copiado':'Copiar enlace'}</Button><Button onClick={onDone}>Listo</Button></div></div>;
}

export default function OfficePeople(){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),manages=state.me.can.includes('people');
  const [name,setName]=useState(''),[role,setRole]=useState('arquitecto'),[link,setLink]=useState(null);
  const show=(person,found)=>{if(found)setLink({person,invite:found.invite});};
  async function invite(e){e.preventDefault();const r=await run(()=>ask(key,'/members',{method:'POST',json:{name,role}}));if(r){show(name,r);setName('');}}
  const change=(m,json)=>run(()=>ask(key,`/members/${m.id}`,{method:'PATCH',json}));
  return <div className="office">
    <div className="tool-head"><Link className="office-back" to="/oficina">Volver a la oficina</Link><Typography component="h1" variant="h4">Personas</Typography><Typography color="text.secondary">Cada persona entra con su propio enlace, así el historial dice quién hizo cada cosa.</Typography></div>
    {error&&<Alert severity="error">{error}</Alert>}
    {link&&<InviteLink link={link} onDone={()=>setLink(null)}/>}
    <table className="office-table"><thead><tr><th>Nombre</th><th>Rol</th><th>Acceso</th><th><span className="visually-hidden">Acciones</span></th></tr></thead><tbody>{state.members.map(m=><tr key={m.id}>
      <td data-label="">{m.name}{m.id===state.me.id&&<small>Tú</small>}</td>
      <td data-label="Rol">{manages&&m.id!==state.me.id?<select aria-label={`Rol de ${m.name}`} value={m.role} disabled={busy} onChange={e=>change(m,{role:e.target.value})}>{ROLES.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select>:roleName(m.role)}</td>
      <td data-label="Acceso">{m.joined?'Activo':m.invited?'Aún no usa su enlace':'Su enlace venció'}</td>
      <td data-label="">{(manages||m.id===state.me.id)&&<div className="office-actions"><Button size="small" disabled={busy} onClick={async()=>show(m.name,await run(()=>ask(key,`/members/${m.id}/link`,{method:'POST'})))}>{m.id===state.me.id?'Entrar desde otro equipo':'Nuevo enlace'}</Button>
        {manages&&m.id!==state.me.id&&<Button size="small" disabled={busy} onClick={()=>{if(window.confirm(`¿Quitar el acceso a ${m.name}? Lo que hizo queda en el historial.`))change(m,{active:false});}}>Quitar acceso</Button>}</div>}</td>
    </tr>)}</tbody></table>
    {[['clients','Mandantes'],['builders','Constructoras'],['engineers','Calculistas'],['inspectors','ITO']].map(([side,title])=>!!state[side]?.length&&<section key={side} aria-labelledby={`people-${side}`}><h2 id={`people-${side}`}>{title}</h2><table className="office-table"><thead><tr><th>Nombre</th><th>Empresa</th><th>Acceso</th><th><span className="visually-hidden">Acciones</span></th></tr></thead><tbody>{state[side].map(m=><tr key={m.id}><td data-label="">{m.name}</td><td data-label="Empresa">{m.company}</td><td data-label="Acceso">{m.joined?'Activo':'Aún no entra'}</td>
      <td data-label="">{manages&&<Button size="small" disabled={busy} onClick={()=>{if(window.confirm(`¿Quitar el acceso a ${m.name}? Lo que respondió queda en el historial.`))change(m,{active:false});}}>Quitar acceso</Button>}</td></tr>)}</tbody></table></section>)}
    {manages&&<form className="office-form" onSubmit={invite}><h2>Invitar a alguien</h2>
      <TextField {...FIELD} required label="Nombre" value={name} inputProps={{maxLength:80}} onChange={e=>setName(e.target.value)}/>
      <TextField {...FIELD} select label="Rol" value={role} helperText={ROLES.find(r=>r[0]===role)[2]} onChange={e=>setRole(e.target.value)}>{ROLES.map(([id,label])=><MenuItem key={id} value={id}>{label}</MenuItem>)}</TextField>
      <Button type="submit" variant="contained" disabled={busy}>Crear enlace</Button></form>}
  </div>;
}
