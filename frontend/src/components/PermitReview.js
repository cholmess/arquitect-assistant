import React,{useState} from 'react';
import {Button,Typography} from '@mui/material';
import PermitProposal from './PermitProposal';
import {GROUPS,STATUS,remembered} from './studio/permitFile';

export const Mark=({state,children})=><span className={`permit-mark is-${state}`}>{children}</span>;
export const SheetLinks=({codes,onSheet})=>codes.length>0&&codes.length<7?<span className="permit-sheets">{codes.map(c=><button type="button" key={c} onClick={()=>onSheet(c)}>{c}</button>)}</span>:null;

export default function PermitReview({review,comuna,log,onSheet,...choice}){
  const [all,setAll]=useState(false);
  const open=review.checks.filter(c=>c.status!=='sin_diferencias'),clear=review.checks.length-open.length,before=remembered(comuna);
  const count=s=>review.count[s];
  return <div className="permit-list">
    <p className="permit-sum">{open.length?<><strong>{count('corregir')}</strong> por corregir, <strong>{count('falta')}</strong> {count('falta')===1?'dato que falta':'datos que faltan'} y <strong>{count('revisar')}</strong> por revisar a ojo.</>:'La revisión no encontró diferencias en lo que mide.'}</p>
    {!!before.length&&<p className="permit-note">En {comuna} ya te observaron: {before.map(([name,n])=>`${name.toLowerCase()} (${n})`).join(', ')}.</p>}
    {GROUPS.map(([key,title])=>{
      const rows=(all?review.checks:open).filter(c=>c.group===key);
      return !!rows.length&&<section key={key} aria-label={title}><h3>{title}</h3>{rows.map(c=><article key={c.id} className="permit-row">
        <header><h4>{c.title}</h4><Mark state={c.status}>{STATUS[c.status]}</Mark></header>
        <p>{c.detail}</p>
        <p className="permit-law">{c.article}<SheetLinks codes={c.sheets} onSheet={onSheet}/></p>
        {!!c.proposals.length&&<PermitProposal proposals={c.proposals} {...choice}/>}
      </article>)}</section>;
    })}
    {!!clear&&<Button size="small" onClick={()=>setAll(v=>!v)}>{all?'Ver sólo lo pendiente':`Ver también ${clear} sin diferencias`}</Button>}
    {!!log.length&&<section><h3>Correcciones aplicadas</h3><ul className="set-assumed">{log.map((t,i)=><li key={i}>{t}</li>)}</ul></section>}
    <section><h3>Lo que esta revisión no mira</h3><ul className="set-assumed">{review.not_reviewed.map(t=><li key={t}>{t}</li>)}</ul>
      <Typography variant="body2" color="text.secondary" sx={{mt:1}}>«Sin diferencias» quiere decir que la medida alcanza el valor comparado. No acredita cumplimiento: eso lo resuelven el arquitecto y la municipalidad.</Typography></section>
  </div>;
}
