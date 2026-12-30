import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Chip,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {sha256Bytes} from './dossierModel';
import {readTransitResponse,transitRequest} from './plusTransitModel';

const km=new Intl.NumberFormat('es-CL',{minimumFractionDigits:1,maximumFractionDigits:1});
const linkProps={target:'_blank',rel:'noopener noreferrer'};
function TransitResult({result}){
 const r=result.reference,s=r.source,outside=r.status==='outside_sample_bbox';
 return <Stack spacing={1.25} component="section" aria-label="Referencia territorial verificada contra la muestra">
  <Chip size="small" color={outside?'warning':'info'} sx={{alignSelf:'flex-start'}} label={outside?'Fuera de la muestra · sin referencias':'Muestra parcial · referencia cartográfica'}/>
  <Typography variant="body2">{r.scope}</Typography>
  {!outside&&<Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',md:'repeat(3,minmax(0,1fr))'},gap:1}}>
   {r.references.map(p=><Paper key={p.osm_node_id} variant="outlined" sx={{p:1.25,minWidth:0,overflowWrap:'anywhere',bgcolor:'#f5f9f8'}}><Stack spacing={.5}>
    <Typography component="h4" variant="subtitle1" fontWeight={700}>{p.name}</Typography>
    <Typography variant="h6" fontWeight={700}>{km.format(p.approx_distance_km)} km</Typography>
    <Typography variant="caption" color="text.secondary">Aproximados, en línea recta, respecto del punto de esta muestra; no distancia caminable.</Typography>
    <Typography variant="caption">Nodo {p.osm_node_id} · versión {p.osm_version} · edición {p.osm_edit_timestamp.slice(0,10)}</Typography>
    <Typography component="a" href={p.source_url} {...linkProps} variant="body2">Historial del nodo en OpenStreetMap</Typography>
   </Stack></Paper>)}
  </Box>}
  <Alert severity="warning">No es el transporte más cercano real, una ruta, tiempo de viaje, accesibilidad, afluencia ni recomendación de sitio. No se comprobó servicio actual ni entradas a estaciones.</Alert>
  <Box sx={{overflowWrap:'anywhere'}}>
   <Typography variant="body2">© {s.publisher} · muestra fija de {s.sample_count} nodos, captura {s.snapshot_utc.replace('T',' ').replace('Z',' UTC')}.</Typography>
   <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1}>
    <Typography component="a" href={s.attribution_url} {...linkProps} variant="body2">Derechos y atribución de OpenStreetMap</Typography>
    <Typography component="a" href={s.license_url} {...linkProps} variant="body2">Licencia ODbL 1.0</Typography>
   </Stack>
   <details><summary>Alcance, huellas y límites de esta muestra</summary>
    <Typography display="block" variant="caption">Rectángulo de muestra (sur, oeste, norte, este): {s.query_bbox_south_west_north_east.join(', ')} · {s.coordinate_crs}</Typography>
    <Typography display="block" variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 de la muestra fijada: {s.sample_sha256}</Typography>
    <Typography display="block" variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 del informe recibido: {result.rawSha}</Typography>
    <ul>{r.limitations.map(v=><li key={v}>{v}</li>)}</ul>
   </details>
  </Box>
 </Stack>;
}
export default function PlusTransitReference({latitude,longitude,sourceStatus}){
 const request=transitRequest(latitude,longitude,sourceStatus),key=JSON.stringify([sourceStatus,latitude,longitude]);
 const [busyKey,setBusyKey]=useState(null),[result,setResult]=useState(null),[error,setError]=useState(null);
 const currentKey=useRef(key),epoch=useRef(0),abort=useRef(null),mounted=useRef(true),running=useRef(null);currentKey.current=key;
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;abort.current?.abort();running.current=null;};},[]);
 useEffect(()=>{epoch.current++;abort.current?.abort();abort.current=null;running.current=null;setBusyKey(null);setResult(null);setError(null);},[key]);
 async function lookup(){
  if(!request||running.current===key)return;
  const v=++epoch.current,c=new AbortController();abort.current?.abort();abort.current=c;running.current=key;
  const isCurrent=()=>mounted.current&&currentKey.current===key&&epoch.current===v&&!c.signal.aborted;
  setBusyKey(key);setResult(null);setError(null);
  try{
   const body=JSON.stringify(request),requestSha=await sha256Bytes(new TextEncoder().encode(body));if(!isCurrent())return;
   const response=await fetch('/api/v1/plus-feasibility/transit',{method:'POST',headers:{'Content-Type':'application/json'},body,signal:c.signal,credentials:'omit',cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
   if(!isCurrent())return;
   if(response.status===404)throw new Error('La referencia territorial experimental no está habilitada en este entorno.');
   if(!response.ok)throw new Error('No se pudo consultar la referencia territorial local.');
   const checked=await readTransitResponse(response,request,requestSha);
   if(isCurrent())setResult({key,...checked});
  }catch(e){if(isCurrent()&&e.name!=='AbortError')setError({key,message:e.message});}
  finally{if(isCurrent()){running.current=null;abort.current=null;setBusyKey(null);}}
 }
 const busy=busyKey===key;
 return <Paper component="section" aria-label="Referencia de Metro experimental" variant="outlined" sx={{p:{xs:1.5,sm:2},borderRadius:2,overflowWrap:'anywhere'}}><Stack spacing={1.5}>
  <Box><Typography component="h2" variant="h6" fontWeight={700}>Referencia de Metro · muestra fija</Typography><Typography variant="body2" color="text.secondary">Consulta opcional de puntos cartográficos en una parte de Santiago. No busca ubicaciones, usa geolocalización ni consulta mapas externos.</Typography></Box>
  <Alert severity="info">Sólo si declaraste coordenadas propias, puedes consultar explícitamente esta muestra pública local. Esta consulta no envía coordenadas del ejemplo ficticio ni al editar campos.</Alert>
  {!request&&<Typography variant="body2" color="text.secondary">{sourceStatus==='synthetic'?'Ejemplo ficticio: consulta territorial deshabilitada.':'Declara datos propios y latitud/longitud numéricas válidas para habilitar la consulta.'}</Typography>}
  <Button variant="outlined" size="medium" sx={{alignSelf:'flex-start',maxWidth:'100%'}} disabled={!request||busy} onClick={lookup}>Consultar referencia de Metro</Button>
  {busy&&<LinearProgress aria-label="Consultando muestra territorial local"/>}
  {error?.key===key&&<Alert severity="error">{error.message}</Alert>}
  {result?.key===key&&<TransitResult result={result}/>}
 </Stack></Paper>;
}
