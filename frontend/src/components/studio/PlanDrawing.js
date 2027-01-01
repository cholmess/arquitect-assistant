import React,{useMemo} from 'react';
import {PAPERS,boundsOf,closedRings,layerParts,linePath,ringPath} from './planGeometry';
import {disciplineColor} from './disciplines';

const SOLID=/^IFC(WALL|COLUMN)/,FINE=/^IFC(WINDOW|DOOR|FURNISHING)/;

// The model group: metres in, SVG units out. Line weights are in screen pixels
// so that a plan stays legible on a phone and crisp on a large display.
function Model({layers,labels,hidden,textSize}){
  const drawn=useMemo(()=>Object.entries(layers).map(([name,segments])=>{
    const [discipline,type]=layerParts(name),solid=SOLID.test(type)&&(discipline==='arquitectura'||discipline==='estructura');
    return {name,discipline,type,lines:linePath(segments),fill:solid?ringPath(closedRings(segments)):''};
  }).sort((a,b)=>(a.discipline==='otra'?-1:0)-(b.discipline==='otra'?-1:0)),[layers]);
  return <>
    {drawn.map(l=><g key={l.name} className="plan-layer" data-hidden={hidden.includes(l.discipline)||undefined}>
      {l.fill&&<path d={l.fill} fill={disciplineColor(l.discipline)} fillRule="evenodd"/>}
      <path d={l.lines} fill="none" stroke={disciplineColor(l.discipline)} strokeWidth={l.discipline==='otra'?.8:FINE.test(l.type)?.9:1.25} strokeLinecap="round" vectorEffect="non-scaling-stroke"/>
    </g>)}
    {labels.map(([text,x,y],i)=><text key={i} className="plan-label" data-code={/^\d+$/.test(text)||undefined} transform={`translate(${x} ${y}) scale(1 -1)`} fontSize={textSize} textAnchor="middle" dominantBaseline="central">{text}</text>)}
  </>;
}

export function PlanDrawing({layers,labels=[],hidden=[],label,textSize=.26,margin=.12}){
  const b=useMemo(()=>boundsOf(layers),[layers]);
  if(!b)return null;
  return <svg className="plan-drawing" role="img" aria-label={label} viewBox={`${b[0]-margin} ${-b[3]-margin} ${b[2]-b[0]+2*margin} ${b[3]-b[1]+2*margin}`}>
    <g transform="scale(1 -1)"><Model layers={layers} labels={labels} hidden={hidden} textSize={textSize}/></g>
  </svg>;
}

// Same placement as the compiler: the plan is centred in the drawing area of the
// sheet (15 mm sides, 30 mm foot, 42 mm head) at the declared scale.
export function PlanSheet({paper,scale,sheet=null,heading='',label}){
  const [w,h]=PAPERS[paper],extent=sheet&&(sheet.extent||boundsOf(sheet.layers)),k=1000/scale;
  return <svg className="plan-sheet" role="img" aria-label={label} viewBox={`0 0 ${w} ${h}`}>
    <rect x=".5" y=".5" width={w-1} height={h-1} className="plan-paper"/>
    <rect x="5" y="5" width={w-10} height={h-10} className="plan-frame"/>
    <path d={`M5 37H${w-5}M5 ${h-24}H${w-5}`} className="plan-frame"/>
    <text x="15" y="23" fontSize="8" className="plan-heading">{heading}</text>
    <path d={`M15 ${h-15}h${k}m0 -1.5v3m${-k} 0v-3`} className="plan-bar"/>
    <text x={15+k+4} y={h-13} fontSize="5" className="plan-heading">1 m</text>
    {extent&&<g transform={`translate(${w/2} ${(42+h-30)/2}) scale(${k} ${-k}) translate(${-(extent[0]+extent[2])/2} ${-(extent[1]+extent[3])/2})`}>
      <Model layers={sheet.layers} labels={sheet.labels} hidden={[]} textSize={sheet.labels[0]?.[3]||.2}/>
    </g>}
  </svg>;
}
