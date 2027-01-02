import React,{useState} from 'react';
import {Link} from 'react-router-dom';
import {Button,MenuItem,TextField,Typography} from '@mui/material';
import {written} from '../studio/siteOptions';
import {number} from './siteDesignState';
import {bare,planIn,same,unlike,used,withDetail,withPlan} from './officeStyle';
import PlanThumb from '../shared/PlanThumb';

const FIELD={size:'small',InputLabelProps:{shrink:true}};
const START='inicio',EDITED='editada';

/** The dwelling that repeats and its details: how this office designs, over the same engine. */
export default function TypicalPlan({brief,info,catalog,memory,asked,busy,Field,onChange,onSave,onDecline}){
  const [name,setName]=useState(null);
  const {kind,bedrooms=2}=brief.programme||{};
  if(!catalog||!kind)return null;
  const mine=(memory?.plans||[]).filter(p=>p.kind===kind&&p.bedrooms===bedrooms&&!p.problem),plan=planIn(brief),saved=mine.find(p=>same(p,plan));
  const start=catalog.plans.find(p=>p.kind===kind&&p.bedrooms===bedrooms),view=saved?.view||(info?.type?.rooms?info.type:null);
  const shown=plan?.drawing?null:plan||{...start,...info?.type?.plan},at=plan?saved?saved.id:EDITED:START,can=!!memory?.can;
  const choose=id=>{setName(null);onChange(withPlan(brief,mine.find(p=>p.id===id)||null));};
  const measure=(key,text,i)=>{
    const v=number(text),{low,high}=catalog.limits[key];
    if(v===null||Number.isNaN(v)||v<low||v>high)return false;
    onChange(withPlan(brief,{...bare(shown),name:plan?.name||'',[key]:i===undefined?v:shown.beds_m.map((b,n)=>n===i?v:b)}));return true;
  };
  const detail=(d,text)=>{const v=number(text);if(Number.isNaN(v)||v!==null&&(v<d.low||v>d.high))return false;onChange(withDetail(brief,d.key,v===null?memory?.details[d.key]?.value??null:v));return true;};
  const range=l=>`Entre ${written(l.low)} y ${written(l.high)}`;
  const differ=unlike(brief,catalog,memory).filter(d=>used(d,kind,plan?.drawing)),wanted=(name??plan?.name??'').trim(),old=mine.find(p=>p.name.toLocaleLowerCase()===wanted.toLocaleLowerCase());
  return <section className="design-type" aria-labelledby="design-type"><h2 id="design-type">Planta tipo y detalles</h2>
    {asked.map(s=><div className="design-ask" key={s.key+JSON.stringify(s.value)}><p>{s.kind==='planta'?'Una planta con estas medidas':s.text} ya se usó en {s.times} encargos. ¿Es la manera de la oficina?</p>
      {s.kind==='detalle'&&<Button size="small" variant="outlined" disabled={busy} onClick={()=>onSave([{kind:'detalle',key:s.key,value:s.value}])}>Recordar</Button>}<Button size="small" disabled={busy} onClick={()=>onDecline(s)}>No recordar</Button></div>)}
    <div className="design-type-body">
      <div>{view?<PlanThumb view={view} title={plan?.name||'Planta tipo'}/>:<p className="design-type-empty">Se dibuja al ver qué cabe.</p>}
        {view&&<Typography variant="body2" color="text.secondary">{written(view.length_m)} × {written(view.depth_m)} m, {written(view.area_m2)} m² interiores. La fachada va abajo.</Typography>}</div>
      <div className="design-type-side">
        <TextField {...FIELD} select label="Planta tipo" value={at} disabled={busy} onChange={e=>e.target.value!==EDITED&&choose(e.target.value)}>
          {mine.map(p=><MenuItem key={p.id} value={p.id}>{p.name}</MenuItem>)}{at===EDITED&&<MenuItem value={EDITED}>{plan.name?`${plan.name}, con cambios`:'Con tus medidas'}</MenuItem>}<MenuItem value={START}>De partida</MenuItem></TextField>
        {shown?<div className="design-fields">
          <Field label="Ancho del estar" unit="m" value={written(shown.living_m)} disabled={busy} helperText={range(catalog.limits.living_m)} onCommit={t=>measure('living_m',t)}/>
          {shown.beds_m.map((b,i)=><Field key={i} label={shown.beds_m.length>1?`Ancho del dormitorio ${i+1}`:'Ancho del dormitorio'} unit="m" value={written(b)} disabled={busy} helperText={range(catalog.limits.beds_m)} onCommit={t=>measure('beds_m',t,i)}/>)}
          <Field label="Fondo" unit="m" value={written(shown.depth_m)} disabled={busy} helperText={range(catalog.limits.depth_m)} onCommit={t=>measure('depth_m',t)}/>
        </div>:<Typography variant="body2" color="text.secondary">Es una planta dibujada por tu oficina. Para cambiarla, corrige su plano y guárdala de nuevo <Link to="/desde-plano">desde un plano 2D</Link>.</Typography>}
        {can&&plan&&!saved&&<form className="design-save" onSubmit={e=>{e.preventDefault();onSave([{kind:'planta',plan:{...bare(plan),name:wanted},...(old?{id:old.id}:{})}]);setName(null);}}>
          <TextField {...FIELD} required label="Nombre de esta planta" value={name??plan.name??''} inputProps={{maxLength:60}} disabled={busy} onChange={e=>setName(e.target.value)}/>
          <Button type="submit" variant="outlined" disabled={busy||!wanted}>{old?'Actualizar en la oficina':'Guardar en la oficina'}</Button></form>}
      </div>
    </div>
    <details className="design-data" open={differ.length>0||undefined}><summary>Detalles</summary>
      <div className="design-fields">{catalog.details.filter(d=>used(d,kind,plan?.drawing)).map(d=><Field key={d.key} label={d.label} unit={d.unit} value={written(brief.style?.details?.[d.key]??d.value)} disabled={busy} helperText={memory?.details[d.key]?`La oficina usa ${written(memory.details[d.key].value)}`:range(d)} onCommit={t=>detail(d,t)}/>)}</div>
      {can&&!!differ.length&&<Button variant="outlined" sx={{mt:2}} disabled={busy} onClick={()=>onSave(differ.map(d=>({kind:'detalle',key:d.key,value:brief.style.details[d.key]})))}>{differ.length===1?`Recordar para la oficina: ${differ[0].label.toLowerCase()}`:`Recordar ${differ.length} detalles para la oficina`}</Button>}</details>
    {memory?<Typography variant="body2" color="text.secondary">Estos valores parten de la <Link to="/oficina/memoria">memoria de tu oficina</Link>. Lo que cambies aquí vale para este encargo, salvo que lo guardes.</Typography>
      :<Typography variant="body2" color="text.secondary">Para que cada encargo parta con tus plantas y detalles, <Link to="/oficina">entra a tu oficina</Link>.</Typography>}
  </section>;
}
