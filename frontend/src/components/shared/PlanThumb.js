import React from 'react';
import {written} from '../studio/siteOptions';
import './PlanThumb.css';

const SHORT=[[/^estar/i,'Estar'],[/^dormitorio/i,'D'],[/^ba[ñn]o/i,'Baño'],[/^cocina/i,'Cocina'],[/^pasillo/i,'']];
const label=name=>{const hit=SHORT.find(([test])=>test.test(name));return hit?hit[1]==='D'?name.replace(/^dormitorio\s*/i,'D '):hit[1]:name;};
// The point of a room farthest from its walls: an L keeps its name inside.
function spot(ring){
  const xs=ring.map(p=>p[0]),ys=ring.map(p=>p[1]),x0=Math.min(...xs),y0=Math.min(...ys),w=Math.max(...xs)-x0,h=Math.max(...ys)-y0;
  let best=null,room=0;
  for(let i=1;i<24;i++)for(let k=1;k<24;k++){
    const x=x0+w*i/24,y=y0+h*k/24;
    let odd=false,near=Infinity;
    ring.forEach(([ax,ay],n)=>{
      const [bx,by]=ring[(n+1)%ring.length],size=(bx-ax)**2+(by-ay)**2,t=size?Math.max(0,Math.min(1,((x-ax)*(bx-ax)+(y-ay)*(by-ay))/size)):0;
      if((ay>y)!==(by>y)&&x<(bx-ax)*(y-ay)/(by-ay)+ax)odd=!odd;
      near=Math.min(near,Math.hypot(x-ax-t*(bx-ax),y-ay-t*(by-ay)));
    });
    // Equally free spots: the one nearest to the middle.
    const score=near-.001*Math.hypot(x-x0-w/2,y-y0-h/2);
    if(odd&&score>room){room=score;best=[x,y];}
  }
  return best;
}

// A typical plan, small: its rooms at scale, with the facade below.
export default function PlanThumb({view,title}){
  const {length_m:w,depth_m:h,rooms}=view,about=`${title}: ${written(w)} por ${written(h)} m, ${written(view.area_m2)} m²`;
  return <svg className="plan-thumb" viewBox={`-.1 -.1 ${w+.2} ${h+.2}`} role="img" aria-label={about}>
    <rect width={w} height={h} className="plan-thumb-walls"/>
    {rooms.map((r,i)=>{const at=spot(r.ring),xs=r.ring.map(p=>p[0]),wide=Math.max(...xs)-Math.min(...xs),name=label(r.name);
      return <g key={i}><polygon points={r.ring.map(([x,y])=>`${x},${h-y}`).join(' ')}/>{at&&name&&wide>name.length*.24&&<text x={at[0]} y={h-at[1]+.12} fontSize=".36" textAnchor="middle">{name}</text>}</g>;})}
  </svg>;
}
