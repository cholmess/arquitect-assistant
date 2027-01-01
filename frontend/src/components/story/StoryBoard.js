import React,{useEffect,useRef,useState} from 'react';
import ChangePlan from '../shared/ChangePlan';
import {cost,delay} from '../shared/officeWords';
import {changesOf} from './useStory';
import './Story.css';

const day=at=>new Date(at).toLocaleDateString('es-CL',{day:'numeric',month:'short',timeZone:'America/Santiago'}).replace('.','');

// The changes of a project beside the plan that each one drew.
export default function StoryBoard({story,start=0,selected,onSelect}){
  const list=changesOf(story),[own,setOwn]=useState(list[start].id),id=selected||own,c=list.find(x=>x.id===id)||list[0];
  const pick=x=>{setOwn(x);onSelect?.(x);};
  const rail=useRef(null);
  // On a phone the list runs sideways: the chosen change stays in view.
  useEffect(()=>{const r=rail.current,el=r?.querySelector('[aria-pressed=true]')?.parentElement;if(el&&r.scrollWidth>r.clientWidth)r.scrollLeft=el.offsetLeft-r.offsetLeft-(r.clientWidth-el.offsetWidth)/2;},[id]);
  return <div className="story-board">
    <ol ref={rail} className="story-rail" aria-label="Cambios del proyecto">{list.map(x=><li key={x.id}>
      <button type="button" aria-pressed={x.id===c.id} onClick={()=>pick(x.id)}>
        <span className="story-state">{x.open?<b>{x.state}</b>:x.state}<time dateTime={x.created_at}>{day(x.created_at)}</time></span>
        <strong>{x.title}</strong>
        <span className="story-told"><span>{x.asked_by}</span><span>{cost(x)}</span>{!!delay(x)&&<span>{delay(x)}</span>}</span>
      </button></li>)}</ol>
    <div className="story-plan"><ChangePlan key={c.id} plan={c.plan} items={c.changes.items} title={c.title}/></div>
  </div>;
}
