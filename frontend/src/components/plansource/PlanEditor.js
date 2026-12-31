import React,{useEffect,useLayoutEffect,useMemo,useRef,useState} from 'react';
import {addOpening,addStair,along,axis,bounds,changeOpening,distance,metres,moveFloor,pointAt,snap} from './planDraft';

const path=points=>points.map((p,i)=>`${i?'L':'M'}${p[0]} ${-p[1]}`).join('');
const TOOLS=[['select','Seleccionar'],['wall','Muro'],['door','Puerta'],['window','Ventana'],['void','Paso'],['stair','Escalera'],['label','Nombre'],['move','Mover piso']];
const HELP={select:'Toca un muro, un vano o un nombre para corregirlo. Arrastra el fondo para desplazarte.',wall:'Toca el inicio y cada quiebre, por el eje del muro. Termina con Escape o tocando de nuevo el último punto.',door:'Toca el muro donde va la puerta.',window:'Toca el muro donde va la ventana.',
  void:'Toca el muro donde hay un paso sin puerta.',stair:'Toca donde parte la escalera, abajo, y luego donde llega.',label:'Toca dentro del recinto.',move:'Arrastra el piso hasta que calce con el de abajo, en gris.',calibrate:'Toca los dos extremos de una medida que conozcas.'};

// Walls that share an end reach the outer corner; the engine cuts them exactly.
function wallRing(w,walls=[]){
  const {size,u}=axis(w),h=w.t/2,past=p=>Math.max(0,...walls.filter(o=>o!==w&&Math.min(distance(o.a,p),distance(o.b,p))<.02&&Math.abs(axis(o).u[0]*u[0]+axis(o).u[1]*u[1])<.3).map(o=>o.t/2));
  const s=-past(w.a),e=size+past(w.b);
  return path([pointAt(w,s,-h),pointAt(w,e,-h),pointAt(w,e,h),pointAt(w,s,h)])+'Z';
}
function Opening({wall,o,selected,...events}){
  const s=along(wall,o.p).s,a=s-o.width/2,b=s+o.width/2,h=wall.t/2,at=(x,y)=>pointAt(wall,x,y);
  const swing=(hinge,size)=>{const base=hinge==='a'?a:b,way=hinge==='a'?1:-1,side=o.side||1,arc=[];
    for(let i=0;i<=8;i++){const t=i*Math.PI/16;arc.push(at(base+way*size*Math.sin(t),side*size*Math.cos(t)));}
    return path([at(base,0),...arc]);};
  return <g className={'pe-opening'+(selected?' is-selected':'')} {...events}>
    <path className="pe-hole" d={path([at(a,-h),at(b,-h),at(b,h),at(a,h)])+'Z'}/>
    {o.kind==='window'&&<path className="pe-glass" d={path([at(a,-h),at(b,-h),at(b,h),at(a,h)])+'Z'+path([at(a,0),at(b,0)])}/>}
    {o.kind==='void'&&<path className="pe-void" d={path([at(a,-h),at(b,-h)])+path([at(a,h),at(b,h)])}/>}
    {o.kind==='door'&&<path className="pe-door" d={o.swing==='double'?swing('a',o.width/2)+swing('b',o.width/2):o.swing==='single'?swing(o.hinge||'a',o.width):path([at(a,0),at(b,0)])}/>}
  </g>;
}

export default function PlanEditor({floor,below,onChange,selected,onSelect,tool,onTool,onCalibrate,onMessage,onUndo}){
  const box=useRef(null),svg=useRef(null),drag=useRef(null);
  const [size,setSize]=useState([800,600]),[view,setView]=useState(null),[start,setStart]=useState(null),[cursor,setCursor]=useState(null),[ghost,setGhost]=useState(null);
  useLayoutEffect(()=>{
    const measure=()=>{const r=box.current?.getBoundingClientRect();if(r?.width)setSize([r.width,r.height]);};
    measure();
    if(typeof ResizeObserver==='undefined')return undefined;
    const o=new ResizeObserver(measure);o.observe(box.current);return()=>o.disconnect();
  },[]);
  const fit=()=>{const [x0,y0,x1,y1]=bounds(floor),pad=.08*Math.max(x1-x0,y1-y0)+.6,w=x1-x0+2*pad,h=y1-y0+2*pad,k=Math.max(w/size[0],h/size[1]);
    setView({x:(x0+x1)/2-size[0]*k/2,y:(y0+y1)/2+size[1]*k/2,k});};
  const scaleKey=floor.image?.scale;
  useEffect(()=>{fit();setStart(null);setCursor(null);setGhost(null);},[floor.id,size[0],size[1],scaleKey]);
  useEffect(()=>{setStart(null);setGhost(null);},[tool]);
  const zoom=(factor,centre)=>setView(v=>{const c=centre||[v.x+size[0]*v.k/2,v.y-size[1]*v.k/2],k=Math.min(.2,Math.max(.0008,v.k*factor)),r=k/v.k;return {x:c[0]-(c[0]-v.x)*r,y:c[1]+(v.y-c[1])*r,k};});
  const place=e=>{const r=svg.current.getBoundingClientRect();return [view.x+(e.clientX-r.left)*view.k,view.y-(e.clientY-r.top)*view.k];};
  useEffect(()=>{
    const el=svg.current;if(!el||!view)return undefined;
    const wheel=e=>{e.preventDefault();zoom(e.deltaY>0?1.15:1/1.15,place(e));};
    el.addEventListener('wheel',wheel,{passive:false});return()=>el.removeEventListener('wheel',wheel);
  });
  const reach=view?14*view.k:.2;

  function click(p){
    if(tool==='select'){onSelect(null);return;}
    if(tool==='wall'){
      const q=snap(floor,p,start,Math.min(.35,reach));
      if(!start){setStart(q);return;}
      if(distance(start,q)<Math.max(.08,reach*.6)){setStart(null);return;}
      onChange({...floor,walls:[...floor.walls,{a:start,b:q,t:floor.thickness||.15}]});setStart(q);return;
    }
    if(tool==='stair'){
      if(!start){setStart(p);return;}
      const dx=p[0]-start[0],dy=p[1]-start[1],q=Math.abs(dx)<.12*Math.abs(dy)?[start[0],p[1]]:Math.abs(dy)<.12*Math.abs(dx)?[p[0],start[1]]:p;
      if(distance(start,q)<.5){onMessage('La escalera necesita al menos 50 cm de largo.');return;}
      const next=addStair(floor,start,q);onChange(next);onSelect({type:'stair',index:next.stairs.length-1});setStart(null);onTool('select');return;
    }
    if(tool==='label'){const next={...floor,labels:[...floor.labels,{name:'',at:p}]};onChange(next);onSelect({type:'label',index:next.labels.length-1});onTool('select');return;}
    if(tool==='calibrate'){if(!start){setStart(p);return;}if(distance(start,p)>reach){onCalibrate(start,p);setStart(null);}return;}
    if(tool!=='move'){
      const made=addOpening(floor,tool,p,reach);
      if(made.error){onMessage(made.error);return;}
      onChange(made.floor);onSelect({type:'opening',index:made.index});onMessage('');
    }
  }
  function down(e){
    if(e.button>0||!view)return;
    svg.current.setPointerCapture?.(e.pointerId);
    drag.current={from:[e.clientX,e.clientY],at:place(e),view,moved:false,item:e.target.closest?.('[data-item]')?.dataset.item||null};
  }
  function move(e){
    if(!view)return;
    const p=place(e),d=drag.current;
    if(start)setCursor(p);
    if(!d)return;
    if(!d.moved&&Math.hypot(e.clientX-d.from[0],e.clientY-d.from[1])<5)return;
    d.moved=true;
    const [type,index]=(d.item||'').split(':');
    if(tool==='move')setGhost([p[0]-d.at[0],p[1]-d.at[1]]);
    else if(tool==='select'&&type==='opening')setGhost({index:Number(index),p});
    else setView({...d.view,x:d.view.x-(e.clientX-d.from[0])*d.view.k,y:d.view.y+(e.clientY-d.from[1])*d.view.k});
  }
  function up(e){
    const d=drag.current;drag.current=null;
    if(!d||!view)return;
    if(!d.moved){
      if(tool==='select'&&d.item){const [type,index]=d.item.split(':');onSelect({type,index:Number(index)});}
      else click(d.at);
      return;
    }
    if(tool==='move'&&Array.isArray(ghost))onChange(moveFloor(floor,...ghost));
    else if(ghost&&!Array.isArray(ghost)){const next=changeOpening(floor,ghost.index,{p:place(e)});if(next)onChange(next);else onMessage('Ahí no cabe el vano.');onSelect({type:'opening',index:ghost.index});}
    setGhost(null);
  }
  function key(e){
    if(e.key==='Escape'){setStart(null);if(!start)onTool('select');}
    if((e.key==='Delete'||e.key==='Backspace')&&selected){e.preventDefault();onSelect({...selected,remove:true});}
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();onUndo();}
  }
  const lines=useMemo(()=>{let d='';const b=floor.background;for(let i=0;i<b.length;i+=4)d+=`M${b[i]/1000} ${-b[i+1]/1000}L${b[i+2]/1000} ${-b[i+3]/1000}`;return d;},[floor.background]);
  const under=useMemo(()=>below?below.walls.map(w=>wallRing(w,below.walls)).join(''):'',[below]);
  const rings=useMemo(()=>floor.walls.map(w=>wallRing(w,floor.walls)),[floor.walls]);
  const is=(type,index)=>selected?.type===type&&selected.index===index;
  const item=(type,index)=>({'data-item':`${type}:${index}`});
  const k=view?.k||.01,shift=Array.isArray(ghost)?`translate(${ghost[0]} ${-ghost[1]})`:undefined;
  const end=start&&cursor?(tool==='wall'?snap(floor,cursor,start,Math.min(.35,reach)):cursor):null;
  return <div className="pe">
    <div className="pe-tools" role="toolbar" aria-label="Herramientas del plano">
      {TOOLS.filter(([id])=>id!=='move'||below).map(([id,name])=><button key={id} type="button" aria-pressed={tool===id} onClick={()=>onTool(id)}>{name}</button>)}
      <span className="pe-zoom"><button type="button" onClick={onUndo}>Deshacer</button><button type="button" aria-label="Alejar" onClick={()=>zoom(1.3)}>−</button><button type="button" aria-label="Acercar" onClick={()=>zoom(1/1.3)}>+</button><button type="button" onClick={fit}>Ajustar</button></span>
    </div>
    <div className={'pe-canvas pe-'+tool} ref={box} tabIndex={0} onKeyDown={key} role="application" aria-label={`Plano de ${floor.name||'este piso'}`}>
      <svg ref={svg} width={size[0]} height={size[1]} viewBox={view?`${view.x} ${-view.y} ${size[0]*view.k} ${size[1]*view.k}`:undefined} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={()=>{drag.current=null;setGhost(null);}}>
        {view&&<>
          {under&&<path className="pe-below" d={under}/>}
          <g transform={shift}>
            {floor.image&&<image href={floor.image.url} x={floor.image.x} y={-(floor.image.y+floor.image.h*floor.image.scale)} width={floor.image.w*floor.image.scale} height={floor.image.h*floor.image.scale} opacity=".55" preserveAspectRatio="none"/>}
            {lines&&<path className="pe-lines" d={lines}/>}
            <g opacity={floor.image?.7:1}>{rings.map((d,i)=><path key={i} className={'pe-wall'+(is('wall',i)?' is-selected':'')} d={d} {...item('wall',i)}/>)}</g>
            {floor.stairs.map((s,i)=>{const {u,n,size:length}=axis(s),h=s.width/2,at=(x,y)=>[s.a[0]+u[0]*x+n[0]*y,s.a[1]+u[1]*x+n[1]*y];
              return <g key={i} className={'pe-stair'+(is('stair',i)?' is-selected':'')} {...item('stair',i)}><path className="pe-hit" d={path([at(0,-h),at(length,-h),at(length,h),at(0,h)])+'Z'}/>
                <path d={Array.from({length:s.risers},(_,j)=>path([at(length*j/(s.risers-1),-h),at(length*j/(s.risers-1),h)])).join('')+path([at(0,0),at(length,0)])+path([at(length-.25,.12),at(length,0),at(length-.25,-.12)])}/></g>;})}
            {floor.openings.map((o,i)=>floor.walls[o.wall]&&<Opening key={i} wall={floor.walls[o.wall]} o={ghost?.index===i?{...o,p:ghost.p}:o} selected={is('opening',i)} {...item('opening',i)}/>)}
            {floor.gaps.map((g,i)=><path key={i} className={'pe-gap'+(is('gap',i)?' is-selected':'')} d={wallRing(g)} {...item('gap',i)}/>)}
            {floor.labels.map((l,i)=><text key={i} className={'pe-label'+(is('label',i)?' is-selected':'')} x={l.at[0]} y={-l.at[1]} fontSize={Math.min(.32,13*k)} {...item('label',i)}>{l.name||'Sin nombre'}</text>)}
          </g>
          {start&&<circle className="pe-start" cx={start[0]} cy={-start[1]} r={4*k}/>}
          {end&&<><path className="pe-draw" d={path([start,end])}/><text className="pe-measure" x={(start[0]+end[0])/2} y={-(start[1]+end[1])/2-8*k} fontSize={13*k}>{tool==='calibrate'?'':`${metres(distance(start,end))} m`}</text></>}
        </>}
      </svg>
    </div>
    <p className="pe-help">{HELP[tool]}</p>
  </div>;
}
