import {sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {TRANSIT_SAMPLE_CSV} from './plusTransitSample';

export const TRANSIT_REQUEST='edivetra-plus-transit-request/v1';
const REPORT='edivetra-plus-transit-report/v1';
const REFERENCE='plus-transit-reference/v1';
const MAX_REPORT=32*1024;
const BBOX=[-33.455,-70.66,-33.410,-70.55];
const SOURCE={
 publisher:'OpenStreetMap contributors',license:'ODbL-1.0',
 license_url:'https://opendatacommons.org/licenses/odbl/1-0/',
 attribution_url:'https://www.openstreetmap.org/copyright',
 sample_sha256:'76a026f712841b099277b8fed0e38544b2ff10bcaa5804cb3eacbc105e99b94b',
 snapshot_utc:'2026-12-30T00:46:24Z',
 sample_count:36,query_bbox_south_west_north_east:BBOX,coordinate_crs:'EPSG:4326'
};
const LIMITATIONS=[
 'Nodos cartografiados de Metro dentro de un rectángulo; cobertura incompleta, sin entradas ni otros modos.',
 'No se verificó precisión, servicio actual, acceso caminable ni accesibilidad universal.',
 'No permite inferir afluencia, demanda, disponibilidad de predios ni recomendar sitios.'
];
const scopes={within_sample_bbox_reference_only:'Distancia aproximada en línea recta a puntos de esta muestra cartográfica; no transporte más cercano.',outside_sample_bbox:'Fuera del rectángulo de la muestra; no se calculan referencias.'};
const exact=(x,ks)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===ks.length&&ks.every(k=>Object.hasOwn(x,k));
const eq=(a,b)=>Object.is(a,b)||a!==null&&b!==null&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&eq(a[k],b[k]));
const validHash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const need=(condition,message='La referencia no coincide con la muestra pública exacta y las coordenadas declaradas.')=>{if(!condition)throw new Error(message);};
const inside=(lat,lon)=>lat>=BBOX[0]&&lat<=BBOX[2]&&lon>=BBOX[1]&&lon<=BBOX[3];

function coordinate(v,bound){
 if(typeof v==='string'){
  if(!/^-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(v))return null;
  const n=Number(v);if(n===0&&/[1-9]/.test(v.split(/[eE]/)[0]))return null;v=n;
 }
 return typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=bound?(v===0?0:v):null;
}
export function transitRequest(latitude,longitude,sourceStatus){
 if(sourceStatus!=='operator_declared')return null;
 const lat=coordinate(latitude,90),lon=coordinate(longitude,180);
 if(lat===null||lon===null)return null;
 return {schema:TRANSIT_REQUEST,latitude:lat,longitude:lon};
}

async function pinnedRows(){
 const bytes=new TextEncoder().encode(TRANSIT_SAMPLE_CSV);
 need(bytes.byteLength===3892&&await sha256Bytes(bytes)===SOURCE.sample_sha256,'La muestra territorial del navegador no coincide con su huella fijada.');
 // This exact pinned CSV has no quoted, comma-containing or multiline
 // fields. Reject different shape instead of guessing a CSV dialect.
 const lines=TRANSIT_SAMPLE_CSV.trimEnd().split(/\r?\n/),head=lines.shift();
 need(head==='osm_node_id,osm_version,osm_edit_timestamp,name,latitude_wgs84,longitude_wgs84,railway,station,network'&&lines.length===SOURCE.sample_count);
 const seen=new Set();
 return lines.map(line=>{
  const parts=line.split(',');need(parts.length===9);
  const [node,ver,stamp,name,latRaw,lonRaw,railway,station,network]=parts;
  const osm_node_id=Number(node),osm_version=Number(ver),latitude_wgs84=Number(latRaw),longitude_wgs84=Number(lonRaw);
  need(Number.isSafeInteger(osm_node_id)&&osm_node_id>0&&!seen.has(osm_node_id)&&Number.isSafeInteger(osm_version)&&osm_version>0&&name.length>0&&/^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$/.test(stamp)&&inside(latitude_wgs84,longitude_wgs84)&&railway==='station'&&station==='subway'&&network==='Metro de Santiago');
  seen.add(osm_node_id);
  return {osm_node_id,osm_version,osm_edit_timestamp:stamp,name,latitude_wgs84,longitude_wgs84,source_url:'https://www.openstreetmap.org/node/'+osm_node_id+'/history'};
 });
}
function haversine(lat,lon,point){
 const rad=x=>x*Math.PI/180,a=rad(lat),b=rad(point.latitude_wgs84),d=b-a,l=rad(point.longitude_wgs84-lon);
 const u=Math.sin(d/2)**2+Math.cos(a)*Math.cos(b)*Math.sin(l/2)**2;
 return 2*6371.0088*Math.asin(Math.sqrt(Math.min(1,Math.max(0,u))));
}
function roundedTenthMatches(distance,value){
 if(typeof value!=='number'||!Number.isFinite(value)||value<0||Math.abs(value*10-Math.round(value*10))>1e-8)return false;
 const scaled=distance*10,lower=Math.floor(scaled);
 // Browser/Python libm can differ at a floating-point half-tenth. Only
 // at that tie boundary accept either adjacent rounded tenth; never a
 // distance outside the rounding interval or a different station.
 if(Math.abs(scaled-lower-.5)<1e-9)return value===lower/10||value===(lower+1)/10;
 return value===Math.round(scaled)/10;
}
export async function validateTransitReport(report,request,requestSha){
 need(exact(request,['schema','latitude','longitude'])&&eq(request,transitRequest(request.latitude,request.longitude,'operator_declared')));
 need(exact(report,['schema','request_sha256','reference'])&&report.schema===REPORT&&validHash(requestSha)&&report.request_sha256===requestSha);
 const r=report.reference;
 need(exact(r,['schema','status','source','complete_transit_inventory','operational_status_verified','network_distance_or_travel_time','footfall_or_catchment_estimated','site_recommendation','scope','limitations','references'])&&r.schema===REFERENCE&&eq(r.source,SOURCE)&&eq(r.limitations,LIMITATIONS)&&r.site_recommendation===null&&['complete_transit_inventory','operational_status_verified','network_distance_or_travel_time','footfall_or_catchment_estimated'].every(k=>r[k]===false));
 const rows=await pinnedRows();
 const within=inside(request.latitude,request.longitude);
 const status=within?'within_sample_bbox_reference_only':'outside_sample_bbox';
 need(r.status===status&&r.scope===scopes[status]&&Array.isArray(r.references));
 if(!within){need(r.references.length===0);return r;}
 const expected=rows.map(row=>({row,distance:haversine(request.latitude,request.longitude,row)})).sort((a,b)=>a.distance-b.distance||a.row.osm_node_id-b.row.osm_node_id).slice(0,3);
 need(r.references.length===expected.length);
 for(const [i,reference] of r.references.entries()){
  const wanted=expected[i];
  need(exact(reference,[...Object.keys(wanted.row),'approx_distance_km']));
  const {approx_distance_km,...row}=reference;
  need(eq(row,wanted.row)&&roundedTenthMatches(wanted.distance,approx_distance_km),'Los puntos, su orden o la distancia redondeada no coinciden con la muestra fijada.');
 }
 return r;
}
export async function readTransitResponse(response,request,requestSha){
 const header=response.headers?.get?.('X-Plus-Report-SHA256');need(validHash(header),'Falta la huella de los bytes del informe territorial.');
 const declared=Number(response.headers?.get?.('content-length')||0);need(!Number.isFinite(declared)||declared<=MAX_REPORT,'Referencia fuera del límite.');
 let bytes;
 if(response.body?.getReader){
  const reader=response.body.getReader(),chunks=[];let size=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;need(size<=MAX_REPORT,'Referencia fuera del límite.');chunks.push(value);}
   bytes=new Uint8Array(size);let at=0;for(const chunk of chunks){bytes.set(chunk,at);at+=chunk.byteLength;}
  }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
 }else bytes=new Uint8Array(await response.arrayBuffer());
 need(bytes.byteLength>0&&bytes.byteLength<=MAX_REPORT,'Referencia fuera del límite.');
 const rawSha=await sha256Bytes(bytes);need(rawSha===header,'La huella de los bytes de la referencia no coincide.');
 const report=parseReleaseJSON(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes),MAX_REPORT);
 const reference=await validateTransitReport(report,request,requestSha);
 return {reference,rawSha};
}
