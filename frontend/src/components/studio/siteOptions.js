// Turns what is written in the site form into the options of the drawing engine.
export const KINDS=[['vecino','Vecino'],['calle','Calle'],['calle_abierta','Calle sin línea oficial al frente'],['area_verde','Área verde pública'],['adosado','Adosado o pareado']];
export const REGIONS=[['Arica y Parinacota',80],['Tarapacá',80],['Antofagasta',80],['Atacama',80],['Coquimbo',70],['Valparaíso',70],['Metropolitana',70],["O'Higgins",70],['Maule',70],['Ñuble',70],['Biobío',70],['La Araucanía',70],['Los Ríos',60],['Los Lagos',60],['Aysén',60],['Magallanes',60]];
export const side=(i,n)=>`${i+1}-${(i+1)%n+1}`;
export const written=n=>String(n).replace('.',',');
export const BLANK={shape:'rectangle',width:'',depth:'',left:'',below:'',points:'',ground:'',fromModel:false,region:'',angle:'',height_m:'',far:'',occupancy_pct:'',single:false,source:''};
export const newSide=kind=>({kind,width:'',setback:'',walk:'',car:''});

const number=text=>/^[+-]?\d+(?:[.,]\d+)?$/.test(text.trim())?Number(text.trim().replace(',','.')):null;
export function turned([x,y],degrees){
  const a=degrees*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
  return [x*c-y*s,x*s+y*c];
}
const round=n=>Math.round(n*1e4)/1e4;

// Corners in model coordinates, or null while they are being written.
export function corners(form,context){
  if(form.shape==='rectangle'){
    const [w,d,left,below]=[form.width,form.depth,form.left,form.below].map(number),box=context.walls_box;
    if(!box||[w,d,left,below].some(v=>v===null)||w<=0||d<=0)return null;
    const x=box[0]-left,y=box[1]-below;
    return [[x,y],[x+w,y],[x+w,y+d],[x,y+d]].map(p=>turned(p,context.angle_deg).map(round));
  }
  const rows=form.points.split('\n').map(r=>r.trim()).filter(Boolean);
  // Semicolon, tab or space between columns; the comma stays decimal.
  const points=rows.map(r=>r.split(/[;\t ]+/).filter(Boolean).map(number));
  if(points.length<3||points.length>40||points.some(p=>p.length<2||p.length>3||p.some(v=>v===null)||p.length!==points[0].length))return null;
  return points;
}

export function siteOptions(form,sides,context){
  const lot=corners(form,context),fail=error=>({site:null,error,lot});
  if(!lot)return fail(form.shape==='rectangle'&&!context.walls_box?'El modelo no tiene muros desde donde medir. Escribe el terreno por vértices.':form.shape==='rectangle'?'Completa las medidas del terreno.':'Escribe al menos tres vértices, uno por línea.');
  const levels=lot[0].length===3,ground=form.fromModel?'model':levels?'vertices':number(form.ground);
  if(ground===null)return fail('Falta el nivel de suelo natural.');
  let wrong='';
  const optional=(text,label,low=0)=>{
    if(!text.trim())return undefined;
    const v=number(text);
    if(v===null||v<low)wrong=wrong||`Revisa ${label}.`;
    return v;
  };
  const edges=[],accesses=[];
  lot.forEach((_,i)=>{
    const s=sides[i]||newSide('vecino'),name=side(i,lot.length),street=s.kind.startsWith('calle');
    const width=s.kind==='calle'?optional(s.width,`el ancho de la calle del lado ${name}`,.5):undefined,setback=optional(s.setback,`el retiro del lado ${name}`);
    edges.push({kind:s.kind,...(width!==undefined?{width_m:width}:{}),...(setback!==undefined?{setback_m:setback}:{})});
    if(street)[['walk','peatonal'],['car','vehicular']].forEach(([key,kind])=>{
      const at=optional(s[key],`el acceso ${kind} del lado ${name}`);
      if(at!==undefined)accesses.push({edge:i,at_m:at,kind});
    });
  });
  const angle=optional(form.angle,'la rasante',1);
  if(angle>89)wrong=wrong||'Revisa la rasante.';
  const limits=Object.fromEntries([['height_m','la altura máxima'],['far','el coeficiente de constructibilidad'],['occupancy_pct','la ocupación de suelo']].map(([k,label])=>[k,optional(form[k],label)]).filter(([,v])=>v!==undefined));
  if(limits.occupancy_pct>100)wrong=wrong||'Revisa la ocupación de suelo.';
  if(wrong)return fail(wrong);
  return {error:'',lot,site:{lot,edges,ground,single_family:form.single,...(form.region?{region:form.region}:{}),...(angle!==undefined?{angle_deg:angle}:{}),
    ...(Object.keys(limits).length?{limits}:{}),...(accesses.length?{accesses}:{}),...(form.source.trim()?{source:form.source.trim()}:{})}};
}
