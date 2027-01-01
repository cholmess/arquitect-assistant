// Turns the shapes of a change into SVG paths. Metres in; y grows upwards in the plan and
// downwards in SVG, so it is mirrored here once.
export const ringsPath=rings=>rings.map(r=>{let d='';for(let i=0;i<r.length;i+=2)d+=(i?'L':'M')+r[i]+' '+-r[i+1];return d+'Z';}).join('');
export const linePath=p=>{let d='';for(let i=0;i<p.length;i+=2)d+=(i?'L':'M')+p[i]+' '+-p[i+1];return d;};

const touch=(a,b,gap)=>a[0]-gap<=b[2]&&b[0]-gap<=a[2]&&a[1]-gap<=b[3]&&b[1]-gap<=a[3];
// Neighbouring changes share one cloud: a window and the wall it is cut in are one change to a reader.
export function clouds(marks,gap=.6){
  const found=[];
  for(const m of marks){
    let next={box:[...m.box],guids:[m.guid]};
    for(let i=0;i<found.length;){
      if(touch(found[i].box,next.box,gap)){
        const o=found.splice(i,1)[0];
        next={box:[Math.min(o.box[0],next.box[0]),Math.min(o.box[1],next.box[1]),Math.max(o.box[2],next.box[2]),Math.max(o.box[3],next.box[3])],guids:[...o.guids,...next.guids]};i=0;
      }else i++;
    }
    found.push(next);
  }
  // Read like text: from the top of the sheet down, and from left to right.
  return found.sort((a,b)=>Math.round((b.box[3]-a.box[3])/2)||a.box[0]-b.box[0]);
}
// The revision cloud of a drawing: a chain of arcs around what changed.
export function cloudPath([x0,y0,x1,y1],pad,size){
  const l=x0-pad,r=x1+pad,t=-y1-pad,b=-y0+pad,corners=[[l,t],[r,t],[r,b],[l,b],[l,t]];
  let d=`M${l} ${t}`;
  for(let i=0;i<4;i++){
    const [ax,ay]=corners[i],[bx,by]=corners[i+1],n=Math.max(2,Math.round(Math.hypot(bx-ax,by-ay)/size));
    const step=Math.hypot(bx-ax,by-ay)/n,radius=(step*.56).toFixed(3);
    for(let k=1;k<=n;k++)d+=`A${radius} ${radius} 0 0 1 ${(ax+(bx-ax)*k/n).toFixed(3)} ${(ay+(by-ay)*k/n).toFixed(3)}`;
  }
  return d+'Z';
}
