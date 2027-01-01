// Pure operations on the floors under review. Metres, y upwards, as in the engine.
export const HEIGHTS={clear:'2,40',slab:'0,15',door_head:'2,10',sill:'0,90',window_head:'2,10'};
export const KINDS={door:'Puerta',window:'Ventana',void:'Paso sin puerta'};
const WIDTHS={door:.8,window:1.2,void:.9};
const round=v=>Math.round(v*1e4)/1e4;
export const distance=(p,q)=>Math.hypot(q[0]-p[0],q[1]-p[1]);
export const number=text=>{const s=String(text).trim().replace(',','.');return s===''?NaN:Number(s);};
export const metres=v=>v.toLocaleString('es-CL',{minimumFractionDigits:2,maximumFractionDigits:2});

export function axis(wall){
  const size=distance(wall.a,wall.b)||1e-9,u=[(wall.b[0]-wall.a[0])/size,(wall.b[1]-wall.a[1])/size];
  return {size,u,n:[-u[1],u[0]]};
}
export function along(wall,p){
  const {u,n}=axis(wall),d=[p[0]-wall.a[0],p[1]-wall.a[1]];
  return {s:d[0]*u[0]+d[1]*u[1],off:d[0]*n[0]+d[1]*n[1]};
}
export const pointAt=(wall,s,off=0)=>{const {u,n}=axis(wall);return [round(wall.a[0]+u[0]*s+n[0]*off),round(wall.a[1]+u[1]*s+n[1]*off)];};

export function floorsFrom(reading){
  return reading.floors.map((f,i)=>({id:'p'+i,name:f.name,use:f.use,title:f.title,walls:f.walls,openings:f.openings,gaps:f.gaps,stairs:f.stairs,stairsKnown:f.stairs_known,labels:f.labels,
    background:f.background,backgroundCut:f.background_cut,fit:f.fit,image:null}));
}
export const emptyFloor=(id,name,image)=>({id,name,use:true,title:'',walls:[],openings:[],gaps:[],stairs:[],stairsKnown:true,labels:[],background:[],fit:1,image});

export function bounds(floor){
  const xs=[],ys=[],add=p=>{xs.push(p[0]);ys.push(p[1]);};
  floor.walls.forEach(w=>{add(w.a);add(w.b);});
  if(floor.image){const {x,y,w,h,scale}=floor.image;add([x,y]);add([x+w*scale,y+h*scale]);}
  if(!xs.length)return [0,0,10,10];
  return [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
}
export function extent(floor){
  const {walls}=floor;if(!walls.length)return null;
  let box=[Infinity,Infinity,-Infinity,-Infinity];
  walls.forEach(w=>{const {u,n}=axis(w),h=w.t/2;[[w.a,-1],[w.b,1]].forEach(([p])=>[-1,1].forEach(side=>{
    const x=p[0]+n[0]*h*side,y=p[1]+n[1]*h*side;
    box=[Math.min(box[0],x),Math.min(box[1],y),Math.max(box[2],x),Math.max(box[3],y)];}));void u;});
  return [box[2]-box[0],box[3]-box[1]];
}

// Ends of new walls: onto an existing end, then an axis, then square to the start.
export function snap(floor,p,start,reach){
  let best=null;
  for(const w of floor.walls)for(const q of [w.a,w.b]){const d=distance(p,q);if(d<reach&&(!best||d<best.d))best={d,p:q};}
  if(best)return best.p;
  let point=p;
  if(start){
    const dx=p[0]-start[0],dy=p[1]-start[1],size=Math.hypot(dx,dy);
    const directions=[[1,0],[0,1],...floor.walls.map(w=>axis(w).u)];
    for(const u of directions)for(const v of [u,[-u[1],u[0]]]){
      const s=dx*v[0]+dy*v[1],off=Math.abs(-dx*v[1]+dy*v[0]);
      if(size>0&&off<Math.max(.1*size,reach*.5)&&(!best||off<best.off))best={off,v,p:[start[0]+v[0]*s,start[1]+v[1]*s]};
    }
    if(best)point=best.p;
  }
  let hit=null;
  for(const w of floor.walls){
    const {s,off}=along(w,point),{size,u}=axis(w);
    if(s<-reach||s>size+reach||Math.abs(off)>reach||(hit&&Math.abs(off)>=hit.off))continue;
    let q=pointAt(w,Math.max(0,Math.min(size,s)));
    if(start&&best?.v){ // keep the direction and stop on the axis that was met
      const cross=best.v[0]*u[1]-best.v[1]*u[0];
      if(Math.abs(cross)<.1)continue;
      const k=((w.a[0]-start[0])*u[1]-(w.a[1]-start[1])*u[0])/cross;q=[start[0]+best.v[0]*k,start[1]+best.v[1]*k];
    }
    hit={off:Math.abs(off),p:q};
  }
  return (hit?.p||point).map(round);
}

export function nearestWall(floor,p,reach){
  let best=null;
  floor.walls.forEach((w,i)=>{const {s,off}=along(w,p),{size}=axis(w);
    if(s>=-.05&&s<=size+.05&&Math.abs(off)<w.t/2+reach&&(!best||Math.abs(off)<best.off))best={i,s,off:Math.abs(off)};});
  return best;
}
const fits=(floor,index,s,width,except=-1)=>{
  const {size}=axis(floor.walls[index]);
  return s-width/2>=-1e-6&&s+width/2<=size+1e-6&&!floor.openings.some((o,i)=>i!==except&&o.wall===index&&Math.abs(along(floor.walls[index],o.p).s-s)<(o.width+width)/2-1e-6);
};
export function addOpening(floor,kind,p,reach){
  const hit=nearestWall(floor,p,reach);
  if(!hit)return {error:'Toca un muro para ubicarlo.'};
  const wall=floor.walls[hit.i],{size}=axis(wall),width=Math.min(WIDTHS[kind],size);
  const s=Math.max(width/2,Math.min(size-width/2,hit.s));
  if(width<.3||!fits(floor,hit.i,s,width))return {error:'Ahí no cabe otro vano.'};
  const opening={kind,p:pointAt(wall,s),width:round(width),wall:hit.i,...(kind==='door'?{swing:'single',hinge:'a',side:1}:{})};
  return {floor:{...floor,openings:[...floor.openings,opening]},index:floor.openings.length};
}
export function changeOpening(floor,index,change){
  const now=floor.openings[index],wall=floor.walls[now.wall],next={...now,...change},{size}=axis(wall);
  if(!(next.width>=.3)||next.width>size+1e-6)return null;
  const s=Math.max(next.width/2,Math.min(size-next.width/2,along(wall,next.p).s));
  if(!fits(floor,now.wall,s,next.width,index))return null;
  next.p=pointAt(wall,s);
  if(next.kind!=='door'){delete next.swing;delete next.hinge;delete next.side;}
  else if(now.kind!=='door')Object.assign(next,{swing:'single',hinge:'a',side:1});
  if(change.kind&&change.kind!==now.kind){delete next.sill;delete next.head;}
  return {...floor,openings:floor.openings.map((o,i)=>i===index?next:o)};
}
export function removeItem(floor,{type,index}){
  const without=list=>list.filter((_,i)=>i!==index);
  if(type==='wall')return {...floor,walls:without(floor.walls),openings:floor.openings.filter(o=>o.wall!==index).map(o=>o.wall>index?{...o,wall:o.wall-1}:o)};
  const key={opening:'openings',stair:'stairs',label:'labels',gap:'gaps'}[type];
  return {...floor,[key]:without(floor[key])};
}
// A gap becomes a piece of wall that the opening takes whole: only the lintel is left.
export function fillGap(floor,index,kind){
  const gap=floor.gaps[index],wall={a:gap.a,b:gap.b,t:gap.t};
  const next={...floor,gaps:floor.gaps.filter((_,i)=>i!==index),walls:[...floor.walls,wall]};
  if(kind==='wall')return next;
  return {...next,openings:[...floor.openings,{kind,p:pointAt(wall,distance(gap.a,gap.b)/2),width:round(distance(gap.a,gap.b)),wall:floor.walls.length,...(kind==='door'?{swing:'single',hinge:'a',side:1}:{})}]};
}
function mapPoints(floor,move){
  return {...floor,walls:floor.walls.map(w=>({...w,a:move(w.a),b:move(w.b)})),openings:floor.openings.map(o=>({...o,p:move(o.p)})),gaps:floor.gaps.map(g=>({...g,a:move(g.a),b:move(g.b)})),
    stairs:floor.stairs.map(s=>({...s,a:move(s.a),b:move(s.b)})),labels:floor.labels.map(l=>({...l,at:move(l.at)}))};
}
export function moveFloor(floor,dx,dy){
  const next=mapPoints(floor,p=>[round(p[0]+dx),round(p[1]+dy)]);
  if(floor.background.length)next.background=floor.background.map((v,i)=>v+Math.round((i%2?dy:dx)*1000));
  if(floor.image)next.image={...floor.image,x:floor.image.x+dx,y:floor.image.y+dy};
  return next;
}
// The picture and what was traced over it grow together; wall thickness is a real measure and stays.
export function calibrate(floor,p,q,known){
  const factor=known/distance(p,q),{x,y}=floor.image,move=v=>[round(x+(v[0]-x)*factor),round(y+(v[1]-y)*factor)];
  const next=mapPoints(floor,move);
  return {...next,openings:next.openings.map(o=>({...o,width:round(o.width*factor)})),stairs:next.stairs.map(s=>({...s,width:round(s.width*factor)})),image:{...floor.image,scale:floor.image.scale*factor,known}};
}
export const addStair=(floor,a,b)=>({...floor,stairs:[...floor.stairs,{a,b,width:1,risers:Math.max(3,Math.round(distance(a,b)/.27)+1)}]});

export function draftOf({floors,kind,file,sha256,unit,project,heights,roof,confirmed,scaleConfirmed,north}){
  const used=floors.filter(f=>f.use),many=used.length>1,has=(key,test=()=>true)=>used.some(f=>f[key].some(test));
  const applies={heights:true,openings:has('openings'),roof:true,stairs:used.slice(0,-1).some(f=>f.stairs.length),alignment:many,thickness:kind==='croquis'};
  return {schema:'plan-draft/v1',project,source:{kind,file,...(sha256?{sha256}:{}),...(unit?{unit}:{})},scale_confirmed:scaleConfirmed,
    confirmed:Object.keys(applies).filter(k=>applies[k]&&confirmed[k]),heights:Object.fromEntries(Object.entries(heights).map(([k,v])=>[k,number(v)])),
    roof:roof.kind==='flat'?{kind:'flat'}:{kind:'gable',axis:roof.axis,slope:number(roof.slope),eave:number(roof.eave)},...(Number.isFinite(north)?{north_deg:north}:{}),
    levels:used.map(f=>({name:f.name,walls:f.walls.map(({a,b,t})=>({a,b,t})),openings:f.openings,gaps:f.gaps.length,stairs:f.stairs.map(({a,b,width,risers})=>({a,b,width,risers})),stairs_known:f.stairsKnown||!!confirmed.stairs,labels:f.labels}))};
}

const PLURAL=(n,one,many)=>`${n} ${n===1?one:many}`;
export function noteText(note){
  const d=note.detail;
  switch(note.code){
    case 'muros_curvos':return 'Hay muros curvos: no se leyeron. Dibújalos por tramos rectos.';
    case 'muros_sueltos':return `${PLURAL(d,'muro suelto quedó','muros sueltos quedaron')} fuera por no formar parte de una planta.`;
    case 'demasiadas_plantas':return `El archivo tiene ${d} dibujos; se muestran los primeros ocho.`;
    case 'sin_muros':return 'Ninguna capa se reconoció como muros. Elígela en Capas y vuelve a leer.';
    case 'elementos_no_leidos':return `No se leyeron: ${d.map(x=>x.replace('XREF','referencia externa')).join(', ')}.`;
    case 'tipos_no_leidos':return `No se leyeron algunos elementos del DWG: ${Object.entries(d).map(([k,n])=>`${n} ${k}`).join(', ')}.`;
    default:return '';
  }
}
