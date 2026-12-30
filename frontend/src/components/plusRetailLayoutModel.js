import {sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';

export const RETAIL_REQUEST='edivetra-plus-retail-layout-request/v1';
const REPORT='edivetra-plus-retail-layout-report/v1';
const MAX_REPORT=32*1024;
const GEOMETRY=['width_m','depth_m','setback_left_m','setback_right_m','setback_front_m','setback_back_m','max_coverage_ratio','max_floor_area_ratio','floors','floor_height_m','max_height_m','target_gross_m2'];
const PROGRAM=['unit_count','unit_frontage_m','unit_depth_m','aisle_depth_m','parking_rectangle'];
const PARKING=['x_m','y_m','width_m','depth_m'];
const METRICS=['required_program_width_m','required_program_depth_m','unit_area_m2','total_unit_area_m2','aisle_area_m2','required_program_area_m2','ground_footprint_area_m2','unassigned_ground_footprint_area_m2','declared_parking_rectangle_area_m2'];
const LIMITATIONS=[
 'Opción conceptual de una sola fila de recintos comerciales idénticos en la huella de planta baja; no es una distribución arquitectónica ni superficie útil o vendible.',
 'La orientación está fijada al eje local X o frente declarado, sin giro, optimización, cambios de cantidad/dimensiones ni opciones en pisos superiores.',
 'Se reserva una banda peatonal rectangular delante de la fila, dentro de la huella; no se comprueba circulación, accesibilidad, evacuación ni accesos.',
 'La posición de la fila se aproxima al centro en una malla de 1 mm dentro de la huella; las dimensiones declaradas no se redondean ni se reducen.',
 'El rectángulo opcional de estacionamiento es sólo el espacio que el operador ha declarado en el terreno, fuera de la huella de edificio. No se infieren plazas, rampas, accesos, maniobras, distancias de seguridad ni usos permitidos.',
 'El contacto de bordes sin solapamiento de área es sólo una relación geométrica y no certifica separación, seguridad o posibilidad constructiva.',
 'No se validan terreno real, CIP, OGUC, normativa, retiros aplicables al estacionamiento, estructura, instalaciones o aprobaciones.'
];
const exact=(v,ks)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===ks.length&&ks.every(k=>Object.hasOwn(v,k));
const eq=(a,b)=>Object.is(a,b)||a!==null&&b!==null&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&eq(a[k],b[k]));
const validHash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const need=(v,m='El programa o sus rectángulos no reproducen exactamente la huella y las decisiones declaradas.')=>{if(!v)throw new Error(m);};
const finite=n=>typeof n==='number'&&Number.isFinite(n);
const rect=r=>exact(r,['x','y','width','depth'])&&['x','y','width','depth'].every(k=>finite(r[k])&&r[k]>=0)&&r.width>0&&r.depth>0&&r.x+r.width>r.x&&r.y+r.depth>r.y;
export const emptyRetailProgram=()=>({unit_count:'',unit_frontage_m:'',unit_depth_m:'',aisle_depth_m:'',parkingMode:'',parking:{x_m:'',y_m:'',width_m:'',depth_m:''}});
export const fictionalRetailProgram=()=>({unit_count:'4',unit_frontage_m:'6',unit_depth_m:'14',aisle_depth_m:'3',parkingMode:'declared',parking:{x_m:'0',y_m:'0',width_m:'10',depth_m:'10'}});

// Decimal rationals, using exact shortest decimal spelling of JSON numbers.
// Calculations involving program mm and returned conceptual footprint do
// not use a display tolerance or silently round a user-entered dimension.
const abs=x=>x<0n?-x:x;
function gcd(a,b){a=abs(a);b=abs(b);while(b){const t=a%b;a=b;b=t;}return a||1n;}
function rat(n,d=1n){need(d!==0n);if(d<0n){n=-n;d=-d;}const g=gcd(n,d);return [n/g,d/g];}
function decimal(text){
 const m=/^(-?)(?:(\d+)(?:\.(\d*))?|\.(\d+))(?:[eE]([+-]?\d+))?$/.exec(text);need(m&&text.length<=64);
 const fraction=m[3]??m[4]??'',whole=m[2]??'0',power=Number(m[5]||0)-fraction.length;need(Number.isSafeInteger(power)&&Math.abs(power)<=400);
 const n=BigInt(whole+fraction)*(m[1]?-1n:1n);
 return power>=0?rat(n*10n**BigInt(power)):rat(n,10n**BigInt(-power));
}
const add=(a,b)=>rat(a[0]*b[1]+b[0]*a[1],a[1]*b[1]);
const sub=(a,b)=>add(a,[-b[0],b[1]]);
const mul=(a,b)=>rat(a[0]*b[0],a[1]*b[1]);
const div=(a,b)=>rat(a[0]*b[1],a[1]*b[0]);
const cmp=(a,b)=>{const n=a[0]*b[1]-b[0]*a[1];return n===0n?0:n<0n?-1:1;};
const floor=a=>a[0]>=0n?a[0]/a[1]:(a[0]-a[1]+1n)/a[1];
const ceil=a=>-floor([-a[0],a[1]]);
function halfEven(a){
 const low=floor(a),fraction=sub(a,rat(low)),c=cmp(mul(fraction,rat(2n)),rat(1n));
 return c<0?low:c>0?low+1n:low%2n===0n?low:low+1n;
}
function num(a){
 const neg=a[0]<0n,n=abs(a[0]),d=a[1];let rem=n%d,tail='';
 // All exposed metrics and coordinates are finite decimal rationals.
 for(let i=0;rem&&i<1024;i++){rem*=10n;tail+=(rem/d).toString();rem%=d;}
 need(!rem,'Representación decimal de la métrica fuera de alcance.');
 return Number((neg?'-':'')+(n/d).toString()+(tail?'.'+tail:''));
}
const mmScale=rat(1000n),areaScale=rat(1000000n),fromM=n=>mul(decimal(String(n)),mmScale),meters=n=>num(div(rat(n),mmScale));
const area=(w,h)=>div(mul(w,h),areaScale);
const rr=(x,y,w,h)=>[rat(x),rat(y),rat(w),rat(h)];
const footprintMm=r=>['x','y','width','depth'].map(k=>fromM(r[k]));
function inside(a,b){return cmp(a[2],rat(0n))>0&&cmp(a[3],rat(0n))>0&&cmp(a[0],b[0])>=0&&cmp(a[1],b[1])>=0&&cmp(add(a[0],a[2]),add(b[0],b[2]))<=0&&cmp(add(a[1],a[3]),add(b[1],b[3]))<=0;}
function overlaps(a,b){return cmp(a[0],add(b[0],b[2]))<0&&cmp(b[0],add(a[0],a[2]))<0&&cmp(a[1],add(b[1],b[3]))<0&&cmp(b[1],add(a[1],a[3]))<0;}
function center(origin,span,required){
 const low=ceil(origin),high=floor(sub(add(origin,span),rat(required)));
 if(low>high)return null;
 const ideal=halfEven(add(origin,div(sub(span,rat(required)),rat(2n))));
 return ideal<low?low:ideal>high?high:ideal;
}
const outputRect=(x,y,w,d)=>({x:meters(x),y:meters(y),width:meters(w),depth:meters(d)});
function gridText(v,label,coordinate=false){
 need(typeof v==='string'&&v.length<=32&&v===v.trim()&&/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(v),'Completa '+label+' con un número decimal.');
 const mm=mul(decimal(v),mmScale);need(mm[1]===1n&&mm[0]>=(coordinate?0n:1n)&&mm[0]<=10000000n,'Revisa '+label+'; debe estar en la malla de 1 mm y dentro de 0–10.000 m'+(coordinate?'.':' (dimensión positiva).'));
 return mm[0];
}
function gridNumber(n,coordinate=false){
 need(finite(n));const v=fromM(n);need(v[1]===1n&&v[0]>=(coordinate?0n:1n)&&v[0]<=10000000n);return v[0];
}
export function validRetailParent(geometry,scenarioEnvelope,sourceStatus,scenarioKey){
 return ['synthetic','operator_declared'].includes(sourceStatus)&&validHash(scenarioKey)&&exact(geometry,GEOMETRY)&&geometry.floors>=1&&scenarioEnvelope?.status==='scenario_ready'&&eq(scenarioEnvelope.assumptions,geometry)&&rect(scenarioEnvelope.rectangles?.parcel)&&rect(scenarioEnvelope.rectangles?.footprint);
}
export function retailRequest(form,geometry,scenarioEnvelope,sourceStatus,scenarioKey){
 need(validRetailParent(geometry,scenarioEnvelope,sourceStatus,scenarioKey),'Primero evalúa un escenario Plus listo y vigente.');
 need(typeof form.unit_count==='string'&&/^\d{1,3}$/.test(form.unit_count)&&Number(form.unit_count)>=1&&Number(form.unit_count)<=100,'Declara entre 1 y 100 recintos iguales.');
 need(['none','declared'].includes(form.parkingMode),'Declara si incluyes un rectángulo de estacionamiento o ninguno.');
 const parking=form.parkingMode==='declared'?Object.fromEntries(PARKING.map(k=>[k,meters(gridText(form.parking[k],({x_m:'X del estacionamiento',y_m:'Y del estacionamiento',width_m:'ancho del estacionamiento',depth_m:'fondo del estacionamiento'})[k],k==='x_m'||k==='y_m'))])):null;
 const program={unit_count:Number(form.unit_count),unit_frontage_m:meters(gridText(form.unit_frontage_m,'frente de cada recinto')),unit_depth_m:meters(gridText(form.unit_depth_m,'fondo de cada recinto')),aisle_depth_m:meters(gridText(form.aisle_depth_m,'fondo de banda peatonal')),parking_rectangle:parking};
 return {schema:RETAIL_REQUEST,source_status:sourceStatus,parent_scenario_sha256:scenarioKey,geometry,program};
}

export function validateRetailLayout(report,request,requestSha,parentEnvelope){
 need(exact(report,['schema','request_sha256','source_status','parent_scenario_sha256','source_verified','parent_scenario_verified','layout'])&&report.schema===REPORT&&validHash(requestSha)&&report.request_sha256===requestSha&&report.source_status===request.source_status&&report.parent_scenario_sha256===request.parent_scenario_sha256&&report.source_verified===false&&report.parent_scenario_verified===false);
 const l=report.layout,p=request.program;
 need(exact(request,['schema','source_status','parent_scenario_sha256','geometry','program'])&&request.schema===RETAIL_REQUEST&&['synthetic','operator_declared'].includes(request.source_status)&&validHash(request.parent_scenario_sha256)&&exact(request.geometry,GEOMETRY)&&exact(p,PROGRAM)&&Number.isSafeInteger(p.unit_count)&&p.unit_count>=1&&p.unit_count<=100&&eq(parentEnvelope.assumptions,request.geometry)&&parentEnvelope.status==='scenario_ready'&&rect(parentEnvelope.rectangles?.parcel)&&rect(parentEnvelope.rectangles?.footprint));
 need(exact(l,['status','site_envelope','program','rectangles','metrics','reasons','limitations'])&&eq(l.site_envelope,parentEnvelope)&&eq(l.program,p)&&eq(l.limitations,LIMITATIONS)&&exact(l.rectangles,['units','aisle','parking'])&&exact(l.metrics,METRICS));
 const n=BigInt(p.unit_count),frontage=gridNumber(p.unit_frontage_m),depth=gridNumber(p.unit_depth_m),aisleDepth=gridNumber(p.aisle_depth_m);
 let parked=null;
 if(p.parking_rectangle!==null){need(exact(p.parking_rectangle,PARKING));parked=PARKING.map(k=>gridNumber(p.parking_rectangle[k],k==='x_m'||k==='y_m'));}
 const rowWidth=n*frontage,rowDepth=depth+aisleDepth,unitArea=area(rat(frontage),rat(depth)),unitsArea=mul(unitArea,rat(n)),aisleArea=area(rat(rowWidth),rat(aisleDepth)),required=add(unitsArea,aisleArea);
 const f=footprintMm(parentEnvelope.rectangles.footprint),parcel=footprintMm(parentEnvelope.rectangles.parcel),ground=area(f[2],f[3]);
 const reasons=[];let units=[],aisle=null,parking=null,unused=null;
 if(cmp(rat(rowWidth),f[2])>0)reasons.push('unit_row_exceeds_footprint_width');
 if(cmp(rat(rowDepth),f[3])>0)reasons.push('unit_depth_plus_aisle_exceeds_footprint_depth');
 if(cmp(required,ground)>0)reasons.push('program_exceeds_ground_footprint_area');
 if(parked){
  const pr=rr(...parked);
  if(!inside(pr,parcel))reasons.push('parking_rectangle_outside_parcel');
  if(overlaps(pr,f))reasons.push('parking_rectangle_overlaps_building_footprint');
 }
 if(!reasons.length){
  const x=center(f[0],f[2],rowWidth),y=center(f[1],f[3],rowDepth);
  if(x===null||y===null)reasons.push('program_has_no_millimetre_grid_placement');
  else{
   const unitGrid=Array.from({length:p.unit_count},(_,i)=>[x+BigInt(i)*frontage,y+aisleDepth,frontage,depth]),walk=[x,y,rowWidth,aisleDepth];
   const all=[...unitGrid.map(a=>rr(...a)),rr(...walk)];
   if(!all.every(a=>inside(a,f))||all.some((a,i)=>all.slice(i+1).some(b=>overlaps(a,b)))||parked&&all.some(a=>overlaps(a,rr(...parked))))reasons.push('layout_geometry_unverified');
   else{
    units=unitGrid.map((a,i)=>({unit_index:i+1,...outputRect(...a)}));aisle=outputRect(...walk);parking=parked?outputRect(...parked):null;unused=num(sub(ground,required));
   }
  }
 }
 const metrics={required_program_width_m:meters(rowWidth),required_program_depth_m:meters(rowDepth),unit_area_m2:num(unitArea),total_unit_area_m2:num(unitsArea),aisle_area_m2:num(aisleArea),required_program_area_m2:num(required),ground_footprint_area_m2:num(ground),unassigned_ground_footprint_area_m2:unused,declared_parking_rectangle_area_m2:parked?num(area(rat(parked[2]),rat(parked[3]))):null};
 need(l.status===(reasons.length?'blocked':'layout_ready')&&eq(l.reasons,reasons)&&eq(l.rectangles,{units,aisle,parking})&&eq(l.metrics,metrics));
 return l;
}
export async function readRetailResponse(response,request,requestSha,parentEnvelope,current=()=>true){
 const header=response.headers?.get?.('X-Plus-Report-SHA256'),length=response.headers?.get?.('content-length')??null;
 const declared=length===null?null:Number(length);
 if(!(validHash(header)&&response.headers?.get?.('content-type')?.split(';')[0]==='application/json'&&(declared===null||(/^\d+$/.test(length)&&Number.isSafeInteger(declared)&&declared>0&&declared<=MAX_REPORT)))){
  try{await response.body?.cancel?.();}catch{}throw new Error('Encuadre o huella del informe experimental incorrecto.');
 }
 const reader=response.body?.getReader();need(reader,'Lectura acotada del informe no disponible.');
 const chunks=[];let size=0;
 try{for(;;){need(current(),'Solicitud obsoleta.');const {done,value}=await reader.read();need(current(),'Solicitud obsoleta.');if(done)break;need(value instanceof Uint8Array,'Respuesta binaria inválida.');size+=value.byteLength;need(size<=MAX_REPORT&&(declared===null||size<=declared),'Informe fuera del límite.');chunks.push(value);}}
 finally{try{await reader.cancel();}catch{}reader.releaseLock();}
 need(size>0&&(declared===null||size===declared),'Longitud del informe incorrecta.');
 const bytes=new Uint8Array(size);let at=0;for(const chunk of chunks){bytes.set(chunk,at);at+=chunk.byteLength;}
 const rawSha=await sha256Bytes(bytes);need(rawSha===header&&current(),'La huella de los bytes del informe no coincide.');
 let report;try{report=parseReleaseJSON(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes),MAX_REPORT);}catch{throw new Error('Informe JSON inválido o ambiguo.');}
 const layout=validateRetailLayout(report,request,requestSha,parentEnvelope);
 return {layout,bytes,rawSha,sourceStatus:report.source_status,parentScenarioSha:report.parent_scenario_sha256};
}
