import React,{useState} from 'react';
import {Alert,Button,MenuItem,Stack,TextField,Typography} from '@mui/material';
import PermitProposal from './PermitProposal';
import {Mark,SheetLinks} from './PermitReview';

export const ACTIONS=[['corregir','Corregir en los planos'],['aclarar','Aclarar'],['adjuntar','Adjuntar un documento'],['pendiente','Dejar pendiente']];
const STATES={corregida:['sin_diferencias','Corregida'],aclarada:['sin_diferencias','Aclarada'],antecedente:['sin_diferencias','Con documento'],pendiente:['falta','Pendiente']};
const day=iso=>{const [y,m,d]=iso.split('-');return `${d}-${m}-${y}`;};
export const firstAction=item=>({corregible:'corregir',manual:'corregir',aclarar:'aclarar',antecedente:'adjuntar'})[item.state]||'pendiente';

export function ActaInput({busy,onRead,onExample,replacing}){
  const [text,setText]=useState('');
  return <Stack spacing={2} className="permit-acta-input">
    <Typography>{replacing?'Sube el acta nueva. La respuesta anterior se reemplaza.':'Sube el acta de observaciones. Cada observación se relaciona con sus láminas y con la corrección que la resuelve.'}</Typography>
    <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}>
      <Button component="label" variant="contained" disabled={busy}>Subir el acta<input aria-label="Acta de observaciones" type="file" hidden accept=".pdf,.docx,.txt,.jpg,.jpeg,.png" onChange={e=>{const f=e.target.files[0];e.target.value='';if(f)onRead({file:f});}}/></Button>
      <Button disabled={busy} onClick={onExample}>Usar un acta ficticia</Button>
    </Stack>
    <Typography variant="body2" color="text.secondary">PDF, Word, imagen o texto, de hasta 10 MB.</Typography>
    <details className="set-details"><summary>Pegar el texto</summary><Stack spacing={1.5} alignItems="flex-start">
      <TextField fullWidth multiline minRows={6} maxRows={16} size="small" label="Texto del acta" value={text} disabled={busy} InputLabelProps={{shrink:true}} placeholder={'1. Acotar la planta del primer piso.\n2. Indicar el antejardín.'} onChange={e=>setText(e.target.value)}/>
      <Button variant="outlined" disabled={busy||!text.trim()} onClick={()=>onRead({text})}>Leer el texto</Button>
    </Stack></details>
  </Stack>;
}

export default function PermitActa({acta,items,rows,deadline,changed,busy,onActa,onItem,onSheet,onReplace,...choice}){
  const answers=Object.fromEntries((rows||[]).map(r=>[r.id,r])),pending=(rows||[]).filter(r=>r.state==='pendiente').length;
  const head=(key,label,more)=><TextField size="small" label={label} value={acta[key]||''} disabled={busy} InputLabelProps={{shrink:true}} inputProps={{maxLength:60}} onChange={e=>onActa({...acta,[key]:e.target.value})} {...more}/>;
  return <div className="permit-list">
    {acta.scanned&&<Alert severity="warning">El acta es una imagen. Compara cada observación con el original: la lectura puede tener errores.</Alert>}
    <div className="permit-head">{head('number','Acta N°')}{head('record','Expediente N°')}{head('date','Fecha de comunicación',{type:'date'})}{head('comuna','Comuna')}</div>
    <p className="permit-sum">{items.length===1?'1 observación':`${items.length} observaciones`}{rows?<>, <strong>{items.length-pending}</strong> con respuesta y <strong>{pending}</strong> {pending===1?'pendiente':'pendientes'}</>:''}.{deadline&&<> El plazo de 60 días vence el <strong>{day(deadline)}</strong>, contado en días corridos (OGUC 1.4.9). Confírmalo con la municipalidad.</>}</p>
    {items.map(o=>{
      const answer=answers[o.id],[state,name]=answer?STATES[answer.state]:[{corregible:'corregir',manual:'revisar',aclarar:'sin_diferencias',antecedente:'falta'}[o.state]||'revisar',{corregible:'Se puede corregir',manual:'Requiere tu modelo',aclarar:'Se puede aclarar',antecedente:'Falta un documento',sin_medir:'Revísala tú'}[o.state]||'Por interpretar'];
      const done=answer&&answer.state!=='pendiente'&&o.action==='corregir';
      return <article key={o.id} className="permit-row permit-observation" aria-label={`Observación ${o.number}`}>
        <header><h4>{o.number}. {o.topic_name}</h4><Mark state={state}>{name}</Mark></header>
        <blockquote>{o.text}</blockquote>
        {!answer&&<p>{o.summary}</p>}
        {answer?.state==='pendiente'&&<p>{answer.reason}</p>}
        {done?<p className="permit-answer">{answer.answer}</p>:<div className="permit-do">
          <TextField select size="small" label="Qué hacer" value={o.action} disabled={busy} onChange={e=>onItem(o.id,{action:e.target.value,...(e.target.value==='aclarar'&&!o.reply?{reply:o.draft||''}:{})})}>{ACTIONS.filter(([k])=>k!=='corregir'||o.checks.length>0).map(([k,t])=><MenuItem key={k} value={k}>{t}</MenuItem>)}</TextField>
          {o.action==='corregir'&&<PermitProposal proposals={o.proposals} busy={busy} {...choice}/>}
          {(o.action==='aclarar'||o.action==='adjuntar')&&<TextField fullWidth multiline minRows={2} size="small" label="Respuesta" value={o.reply} disabled={busy} InputLabelProps={{shrink:true}} inputProps={{maxLength:4000}} onChange={e=>onItem(o.id,{reply:e.target.value})}/>}
          {o.action==='adjuntar'&&!o.reply&&<Button size="small" disabled={busy} onClick={()=>onItem(o.id,{reply:`Se adjunta: ${o.topic_name.toLowerCase()}.`})}>Ya lo tengo, lo adjunto</Button>}
        </div>}
        <p className="permit-law">{o.articles.length?'OGUC '+o.articles.join(', '):'Sin artículo citado'}<SheetLinks codes={o.sheets} onSheet={onSheet}/></p>
      </article>;
    })}
    {!!changed?.length&&<section><h3>Láminas que se reemplazan</h3><p>{changed.map(s=>`${s.code} ${s.title}`).join(', ')}.</p></section>}
    <details className="set-details"><summary>Cambiar el acta</summary>{onReplace}</details>
  </div>;
}
