import React,{useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Button,MenuItem,TextField,Typography} from '@mui/material';
import {ask} from './officeClient';
import {ROLES,roleName} from './officeWords';
import {useAction,useOffice} from './SharedOffice';

const FIELD={InputLabelProps:{shrink:true},size:'small'};

export default function OfficePeople(){
  const {key,state}=useOffice(),{busy,error,run}=useAction(),manages=state.me.can.includes('people');
  const [name,setName]=useState(''),[role,setRole]=useState('arquitecto'),[link,setLink]=useState(null),[copied,setCopied]=useState(false);
  const show=(person,found)=>{if(found){setCopied(false);setLink({person,url:`${window.location.origin}/oficina#entrar=${found.invite}`});}};
  async function invite(e){e.preventDefault();const r=await run(()=>ask(key,'/members',{method:'POST',json:{name,role}}));if(r){show(name,r);setName('');}}
  const change=(m,json)=>run(()=>ask(key,`/members/${m.id}`,{method:'PATCH',json}));
  return <div className="office">
    <div className="tool-head"><Link className="office-back" to="/oficina">Volver a la oficina</Link><Typography component="h1" variant="h4">Personas</Typography><Typography color="text.secondary">Cada persona entra con su propio enlace, así el historial dice quién hizo cada cosa.</Typography></div>
    {error&&<Alert severity="error">{error}</Alert>}
    {link&&<div className="office-link" role="status"><strong>Enlace para {link.person}</strong><p>Envíaselo sólo a esa persona. Sirve una vez y vence en 7 días.</p>
      <input readOnly aria-label={`Enlace para ${link.person}`} value={link.url} onFocus={e=>e.target.select()}/>
      <div className="office-actions"><Button variant="contained" onClick={async()=>{try{await navigator.clipboard.writeText(link.url);setCopied(true);}catch{/* the field can be copied by hand */}}}>{copied?'Copiado':'Copiar enlace'}</Button><Button onClick={()=>setLink(null)}>Listo</Button></div></div>}
    <table className="office-table"><thead><tr><th>Nombre</th><th>Rol</th><th>Acceso</th><th><span className="visually-hidden">Acciones</span></th></tr></thead><tbody>{state.members.map(m=><tr key={m.id}>
      <td data-label="">{m.name}{m.id===state.me.id&&<small>Tú</small>}</td>
      <td data-label="Rol">{manages&&m.id!==state.me.id?<select aria-label={`Rol de ${m.name}`} value={m.role} disabled={busy} onChange={e=>change(m,{role:e.target.value})}>{ROLES.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select>:roleName(m.role)}</td>
      <td data-label="Acceso">{m.joined?'Activo':m.invited?'Aún no usa su enlace':'Su enlace venció'}</td>
      <td data-label="">{(manages||m.id===state.me.id)&&<div className="office-actions"><Button size="small" disabled={busy} onClick={async()=>show(m.name,await run(()=>ask(key,`/members/${m.id}/link`,{method:'POST'})))}>{m.id===state.me.id?'Entrar desde otro equipo':'Nuevo enlace'}</Button>
        {manages&&m.id!==state.me.id&&<Button size="small" disabled={busy} onClick={()=>{if(window.confirm(`¿Quitar el acceso a ${m.name}? Lo que hizo queda en el historial.`))change(m,{active:false});}}>Quitar acceso</Button>}</div>}</td>
    </tr>)}</tbody></table>
    {manages&&<form className="office-form" onSubmit={invite}><h2>Invitar a alguien</h2>
      <TextField {...FIELD} required label="Nombre" value={name} inputProps={{maxLength:80}} onChange={e=>setName(e.target.value)}/>
      <TextField {...FIELD} select label="Rol" value={role} helperText={ROLES.find(r=>r[0]===role)[2]} onChange={e=>setRole(e.target.value)}>{ROLES.map(([id,label])=><MenuItem key={id} value={id}>{label}</MenuItem>)}</TextField>
      <Button type="submit" variant="contained" disabled={busy}>Crear enlace</Button></form>}
  </div>;
}
