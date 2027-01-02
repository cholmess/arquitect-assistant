import React,{useRef,useState} from 'react';
import {side} from '../studio/siteOptions';

const path=points=>points.map(([x,y])=>`${x},${-y}`).join(' ');
const middle=ring=>[ring.reduce((s,p)=>s+p[0],0)/ring.length,ring.reduce((s,p)=>s+p[1],0)/ring.length];

// The lot from above, in metres. Sides can be selected and buildings moved by hand or with the arrow keys.
export default function LotPlan({lot,edges=[],option,picked=[],onPick,building=null,onBuilding,onMove,busy,contours=[]}){
  const svg=useRef(null),drag=useRef(null),[offset,setOffset]=useState([0,0]);
  const xs=lot.map(p=>p[0]),ys=lot.map(p=>p[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y,u=Math.max(w,h)/100,m=u*(edges.some(e=>e.kind.startsWith('calle'))&&lot.length<=8?13:9);
  const turn=Math.sign(lot.reduce((s,p,i)=>{const q=lot[(i+1)%lot.length];return s+p[0]*q[1]-q[0]*p[1];},0))||1,small=lot.length>8;
  // Each main line says its level once, on its longest stretch.
  const long=c=>c.line.reduce((s,p,i)=>i?s+Math.hypot(p[0]-c.line[i-1][0],p[1]-c.line[i-1][1]):0,0),named=contours.some(c=>c.main)?contours.filter(c=>c.main):contours;
  const marks=Object.values(named.reduce((all,c)=>({...all,[c.z]:all[c.z]&&long(all[c.z])>=long(c)?all[c.z]:c}),{})).filter(c=>long(c)>u*12);
  const at=e=>{const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.current.getScreenCTM().inverse());return [p.x,-p.y];};
  const moving=onMove&&!busy;
  function down(e,i){
    onBuilding?.(i);
    if(!moving||!svg.current.getScreenCTM)return;
    drag.current={i,from:at(e)};e.currentTarget.setPointerCapture?.(e.pointerId);
  }
  function move(e){if(drag.current){const p=at(e);setOffset([p[0]-drag.current.from[0],p[1]-drag.current.from[1]]);}}
  function up(){
    const d=drag.current;drag.current=null;
    if(d&&Math.hypot(...offset)>.2)onMove(d.i,{dx:offset[0],dy:offset[1]});
    setOffset([0,0]);
  }
  function key(e,i){
    const step={ArrowLeft:[-.5,0],ArrowRight:[.5,0],ArrowUp:[0,.5],ArrowDown:[0,-.5]}[e.key];
    if(e.key==='Enter'||e.key===' '){e.preventDefault();onBuilding?.(i);}
    else if(step&&moving){e.preventDefault();onBuilding?.(i);onMove(i,{dx:step[0],dy:step[1]});}
  }
  return <svg ref={svg} className="lot-plan" viewBox={`${x-m} ${-(y+h)-m} ${w+2*m} ${h+2*m}`} role="group" aria-label="El terreno visto desde arriba">
    <polygon points={path(lot)} className="lot-ground"/>
    {contours.length>0&&<g aria-hidden="true">{contours.map((c,i)=><polyline key={i} points={path(c.line)} className={c.main?'lot-contour is-main':'lot-contour'} strokeWidth={u*(c.main?.22:.12)}/>)}</g>}
    {option&&<g aria-hidden="true">
      {option.parking.lanes.map((r,i)=><polygon key={i} points={path(r)} className="lot-lane"/>)}
      {option.parking.strips.map((r,i)=><polygon key={i} points={path(r)} className="lot-strip" strokeWidth={u*.12}/>)}
      {option.parking.stalls.map((s,i)=><polygon key={i} points={path(s.ring)} className={s.accessible?'lot-stall is-accessible':'lot-stall'} strokeWidth={u*.14}/>)}
    </g>}
    {marks.map(c=>{const p=c.line[Math.floor(c.line.length*.5)];return <text key={`${c.z}-${p[0]}`} x={p[0]} y={-p[1]} fontSize={u*2} textAnchor="middle" dominantBaseline="central" className="lot-level" strokeWidth={u*.9} aria-hidden="true">{c.z.toLocaleString('es-CL',{maximumFractionDigits:2})}</text>;})}
    {lot.map((p,i)=>{
      const q=lot[(i+1)%lot.length],street=edges[i]?.kind.startsWith('calle'),on=picked.includes(i),mx=(p[0]+q[0])/2,my=(p[1]+q[1])/2,size=Math.hypot(p[0]-q[0],p[1]-q[1])||1,ox=turn*(q[1]-p[1])/size,oy=-turn*(q[0]-p[0])/size;
      const label=`Lado ${side(i,lot.length)}, ${size.toLocaleString('es-CL',{maximumFractionDigits:1})} m, ${street?'calle':'vecino'}`;
      return <g key={i} className={`lot-side${street?' is-street':''}${on?' is-picked':''}`}>
        <line x1={p[0]} y1={-p[1]} x2={q[0]} y2={-q[1]} strokeWidth={u*(on?1.3:.7)}/>
        {(!small||on)&&<text x={mx+ox*u*(street&&Math.abs(ox)>=.7?1.6:4.8)} y={-(my+oy*u*3.6)} fontSize={u*2.9} textAnchor={!street||Math.abs(ox)<.7?'middle':ox>0?'start':'end'} dominantBaseline="central">{size.toLocaleString('es-CL',{maximumFractionDigits:1})}{street&&!small?' calle':''}</text>}
        {onPick&&<line x1={p[0]} y1={-p[1]} x2={q[0]} y2={-q[1]} strokeWidth={u*6} className="lot-hit" role="button" tabIndex={0} aria-pressed={on} aria-label={label} onClick={()=>onPick(i)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onPick(i);}}}/>}
      </g>;
    })}
    {option?.buildings.map((b,i)=>{
      const [bx,by]=middle(b.ring),shift=drag.current?.i===i?offset:[0,0];
      return <g key={b.name} transform={`translate(${shift[0]} ${-shift[1]})`} className={`lot-building${b.issues.length?' is-wrong':''}${building===i?' is-on':''}${moving?' can-move':''}`} role="button" tabIndex={0} aria-pressed={building===i}
        aria-label={`Edificio ${b.name}, ${b.units} viviendas, ${b.floors} ${b.floors===1?'piso':'pisos'}${b.issues.length?'. '+b.issues[0]:''}`} onPointerDown={e=>down(e,i)} onPointerMove={move} onPointerUp={up} onPointerCancel={()=>{drag.current=null;setOffset([0,0]);}} onKeyDown={e=>key(e,i)}>
        <polygon points={path(b.ring)} strokeWidth={u*(building===i?.6:.35)}/>
        <text x={bx} y={-by-u*1.5} fontSize={u*3.6} textAnchor="middle" dominantBaseline="central" className="lot-name">{b.name}</text>
        <text x={bx} y={-by+u*2} fontSize={u*2.5} textAnchor="middle" dominantBaseline="central">{b.floors} {b.floors===1?'piso':'pisos'}</text>
      </g>;
    })}
  </svg>;
}
