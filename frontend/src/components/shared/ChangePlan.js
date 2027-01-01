import React,{useMemo,useState} from 'react';
import {clouds,cloudPath,linePath,ringsPath} from './changePlanGeometry';
import {element,what} from './officeWords';
import './ChangePlan.css';

const VIEWS=[['antes','Antes'],['cambio','Qué cambia'],['despues','Después']];
const area=v=>v.toLocaleString('es-CL',{minimumFractionDigits:1,maximumFractionDigits:1})+' m²';

// What changed between two versions, on the plan, as an office marks it by hand: yellow is
// taken down, red is built, and a cloud points at each place. `items` names the elements.
export default function ChangePlan({plan,items=[],title='Plano del cambio',start}){
  const notes=useMemo(()=>plan.levels.map(l=>clouds(l.marks)),[plan]);
  const first=Math.max(0,start??notes.findIndex(n=>n.length));
  const [level,setLevel]=useState(first),[view,setView]=useState('cambio'),[focus,setFocus]=useState(-1);
  const names=useMemo(()=>new Map(items.map(i=>[i.guid,i])),[items]);
  const l=plan.levels[level],list=notes[level],drawn=useMemo(()=>paths(l),[l]);
  const [x0,y0,x1,y1]=l.extent,margin=Math.max(.9,(x1-x0)*.05),w=x1-x0+2*margin,h=y1-y0+2*margin,text=Math.min(.34,Math.max(.2,w*.019)),dot=text*1.05;
  const fronts=plan.elevations||[],told=new Set([...notes.flat().flatMap(n=>n.guids),...fronts.map(f=>f.guid)]),rest=items.filter(i=>!told.has(i.guid)&&!/^IfcOpening/.test(i.ifc_class));
  // A room is told by its size; its new outline is already in the drawing.
  const sizes=new Map(l.rooms.filter(r=>r.was_m2).map(r=>[r.guid,`de ${area(r.was_m2)} a ${area(r.area_m2)}`]));
  const named=n=>{const found=n.guids.map(g=>names.get(g)).filter(Boolean);return found.length?found:null;};
  const pick=n=>{setLevel(n);setFocus(-1);};
  return <figure className="change-plan" data-view={view}>
    <div className="change-bar">
      {plan.levels.length>1&&<div role="group" aria-label="Piso">{plan.levels.map((p,i)=><button key={p.name+p.z} type="button" aria-pressed={i===level} onClick={()=>pick(i)}>{p.name}{!!notes[i].length&&<i aria-label={notes[i].length===1?'un cambio':`${notes[i].length} cambios`}>{notes[i].length}</i>}</button>)}</div>}
      <div role="group" aria-label="Estado del plano" className="change-views">{VIEWS.map(([id,name])=><button key={id} type="button" aria-pressed={view===id} onClick={()=>setView(id)}>{name}</button>)}</div>
    </div>
    <svg role="img" aria-label={`${title}, ${l.name}. ${list.length?`${list.length} ${list.length===1?'lugar cambia':'lugares cambian'}`:'Sin cambios en este piso'}.`} viewBox={`${x0-margin} ${-y1-margin} ${w} ${h}`}>
      <g className="cp-same"><path d={drawn.things} className="cp-thing"/><path d={drawn.openings} className="cp-opening"/><path d={drawn.swings} className="cp-swing"/><path d={drawn.walls} className="cp-wall"/></g>
      <g className="cp-gone"><path d={drawn.wallsGone} className="cp-wall" fillRule="evenodd"/>{l.gone.map((e,i)=><path key={i} d={ringsPath(e.rings)} className={e.kind==='vano'?'cp-opening':'cp-thing'}/>)}<path d={drawn.swingsGone} className="cp-swing"/></g>
      <g className="cp-new"><path d={drawn.wallsNew} className="cp-wall" fillRule="evenodd"/>{l.new.map((e,i)=><path key={i} d={ringsPath(e.rings)} className={e.kind==='vano'?'cp-opening':'cp-thing'}/>)}<path d={drawn.swingsNew} className="cp-swing"/></g>
      {l.rooms.map(r=><g key={r.guid} className="cp-room" transform={`translate(${r.at[0]} ${-r.at[1]})`} textAnchor="middle">
        <text fontSize={text}>{view==='antes'&&r.was||r.text}</text>
        <text fontSize={text*.8} y={text*1.25} className="cp-area">{area(view==='antes'&&r.was_m2||r.area_m2)}</text></g>)}
      {list.map((n,i)=>{const left=n.box[0]+n.box[2]<x0+x1,cx=left?n.box[0]-.28:n.box[2]+.28,cy=-n.box[3]-.28;return <g key={i} className="cp-cloud" data-focus={focus===i||undefined} onMouseEnter={()=>setFocus(i)} onMouseLeave={()=>setFocus(-1)}>
        <path d={cloudPath(n.box,.28,.42)}/><circle cx={cx} cy={cy} r={dot}/><text x={cx} y={cy} fontSize={text*1.05} textAnchor="middle" dominantBaseline="central">{i+1}</text></g>;})}
    </svg>
    <figcaption>
      <p className="change-key"><span><i className="is-gone"/>Se saca</span><span><i className="is-new"/>Se construye</span><span><i/>Se mantiene</span></p>
      {list.length?<ol>{list.map((n,i)=><li key={i} data-focus={focus===i||undefined} onMouseEnter={()=>setFocus(i)} onMouseLeave={()=>setFocus(-1)}>
        {(named(n)||[]).map(e=><span key={e.guid}><b>{element(e)}</b> {[e.details.some(d=>d.what!=='forma')||!sizes.has(e.guid)?what(e):'',sizes.get(e.guid)].filter(Boolean).join('; ')}</span>)}{!named(n)&&<span>Cambia la forma.</span>}</li>)}</ol>
        :<p>En este piso no cambia nada.</p>}
      {!!rest.length&&<p className="is-muted">Además {rest.length===1?'cambia un elemento que no se ve':`cambian ${rest.length} elementos que no se ven`} en planta: {rest.slice(0,4).map(element).join(', ')}{rest.length>4?' y otros':''}.</p>}
    </figcaption>
    {fronts.map(f=><Front key={f.guid} f={f} item={names.get(f.guid)} view={view}/>)}
  </figure>;
}
const metres=v=>v.toLocaleString('es-CL',{minimumFractionDigits:2,maximumFractionDigits:2})+' m';
// A height does not show in a plan: the element from the front, measured from the floor.
// What it was is written on the left and what it will be on the right.
function Front({f,item,view}){
  const [x0,y0,x1,y1]=f.extent,w0=x1-x0,text=Math.min(.3,Math.max(.13,w0*.024)),side=text*6.8,w=w0+2*side,h=y1-y0+text*1.6,name=item?element(item):'Elemento';
  const near=(list,v)=>list?.some(o=>Math.abs(o-v)<.005);
  const heights=[...(f.before||[]).filter(v=>!near(f.after,v)).map(v=>({v,was:true})),...(f.after||[]).filter(v=>!near(f.before,v)).map(v=>({v}))].filter(m=>Math.abs(m.v)>.005);
  return <div className="change-front"><p><b>{name}</b>, visto de frente{f.level?`. ${f.level}`:''}{item?<span>{what(item).replace(/^./,c=>c.toUpperCase())}.</span>:null}</p>
    <svg role="img" aria-label={`${name}, visto de frente. ${item?what(item):''}`} viewBox={`${x0-side} ${-y1} ${w} ${h}`}>
      <g className="cp-same">{f.same.map((e,i)=><path key={i} d={ringsPath(e.rings)} className={e.kind==='vano'?'cf-glass':'cf-wall'} fillRule="evenodd"/>)}<path d={ringsPath(f.kept)} className="cf-self" fillRule="evenodd"/></g>
      <g className="cp-gone"><path d={ringsPath(f.gone)} className="cf-part" fillRule="evenodd"/></g>
      <g className="cp-new"><path d={ringsPath(f.new)} className="cf-part" fillRule="evenodd"/></g>
      <path className="cf-floor" d={`M${x0-side*.3} 0H${x1+side*.3}`}/>
      {heights.filter(m=>view==='cambio'||(view==='antes')===!!m.was).map(m=><g key={m.v+String(m.was)} className={m.was?'cf-was':'cf-now'}>
        <path d={m.was?`M${x0} ${-m.v}H${f.span[1]}`:`M${f.span[0]} ${-m.v}H${x1}`}/><text x={m.was?x0-text*.4:x1+text*.4} y={-m.v} style={{'--size':text+'px'}} dominantBaseline="central" textAnchor={m.was?'end':'start'}>{metres(m.v)}</text></g>)}
    </svg></div>;
}
function paths(l){
  const all=(list,kind)=>list.filter(e=>(e.kind==='vano')===kind).map(e=>ringsPath(e.rings)).join(''),swings=s=>l.swings.filter(x=>x.state===s).map(x=>linePath(x.path)).join('');
  return {walls:ringsPath(l.walls),wallsGone:ringsPath(l.walls_gone),wallsNew:ringsPath(l.walls_new),things:all(l.same,false),openings:all(l.same,true),swings:swings('same'),swingsGone:swings('gone'),swingsNew:swings('new')};
}
