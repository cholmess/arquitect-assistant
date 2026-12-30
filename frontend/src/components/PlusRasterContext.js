import React,{useEffect,useLayoutEffect,useMemo,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {decodeAuthorizedRaster,RASTER_MAX} from './plusRasterFile';
import {registerPlusContext,registerPlusPolygonContext,projectPlusRect} from './plusRasterRegistration';
import {verifyPolygonGeometry,polygonRasterControlNumber} from './plusPolygonScenarioModel';

const rect=r=>r&&['x','y','width','depth'].every(k=>typeof r[k]==='number'&&Number.isFinite(r[k]))&&r.width>0&&r.depth>0;
const blank=()=>Array.from({length:3},()=>({px:'',py:'',x:'',y:''}));
const numeric=s=>typeof s==='string'&&/^-?(?:\d+(?:\.\d*)?|\.\d+)$/.test(s)&&s.length<=32&&Number.isFinite(Number(s));
const reasonText={
 control_outside_bounds:'Hay controles fuera de la imagen o de la parcela supuesta.',
 local_baseline_too_short:'Los primeros controles locales están demasiado cerca.',
 image_baseline_too_short:'Los primeros píxeles están demasiado cerca.',
 local_third_near_collinear:'El tercer control local está casi alineado con los otros dos.',
 image_third_near_collinear:'El tercer píxel está casi alineado con los otros dos.',
 reflection_not_supported:'La orientación de los controles implicaría un reflejo; no se admite.',
 scale_out_of_range:'La escala de ajuste queda fuera del intervalo admitido.',
 nonfinite_transform:'No se pudo calcular una transformación finita.',
 tolerance_too_large_for_controls:'La tolerancia es demasiado amplia respecto a la separación de los controles.',
 third_control_residual_exceeds_tolerance:'El tercer control excede la tolerancia declarada.',
 parcel_outside_image:'La parcela completa quedaría parcialmente fuera de la imagen.',
 footprint_outside_image:'La huella completa quedaría parcialmente fuera de la imagen.'
};
function RasterView({raster,fit,onPixel,pick}){
 const canvas=useRef(null);
 useLayoutEffect(()=>{const c=canvas.current;if(!c)return;const ctx=c.getContext('2d');if(!ctx)return;ctx.clearRect(0,0,raster.width,raster.height);ctx.drawImage(raster.bitmap,0,0);return()=>{ctx.clearRect(0,0,c.width,c.height);};},[raster]);
 const poly=points=>points.map(p=>p.join(',')).join(' ');
 return <Box sx={{position:'relative',width:'100%',maxWidth:800,background:'#f0f0f0',overflow:'hidden',lineHeight:0}}>
  <canvas ref={canvas} width={raster.width} height={raster.height} role="img" aria-label="Imagen local autorizada, sin ubicación comprobada" style={{display:'block',width:'100%',height:'auto',cursor:pick===null?'default':'crosshair'}} onClick={e=>{if(pick===null)return;const b=e.currentTarget.getBoundingClientRect();if(b.width>0&&b.height>0)onPixel(Math.round(Math.min(raster.width,Math.max(0,(e.clientX-b.left)*raster.width/b.width))*1000)/1000,Math.round(Math.min(raster.height,Math.max(0,(e.clientY-b.top)*raster.height/b.height))*1000)/1000);}}/>
  {fit?.status==='registration_ready'&&<svg viewBox={`0 0 ${raster.width} ${raster.height}`} role="img" aria-label="Superposición conceptual aproximada, no georreferenciada" style={{position:'absolute',inset:0,width:'100%',height:'100%',pointerEvents:'none'}}>
   <polygon points={poly(fit.parcelPolygonPx)} fill="none" stroke="#ffda45" strokeWidth="2.5" vectorEffect="non-scaling-stroke" strokeDasharray="6 4"/>
   <polygon points={poly(fit.footprintPolygonPx)} fill="rgba(0,190,205,.23)" stroke="#00e5ff" strokeWidth="2.5" vectorEffect="non-scaling-stroke"/>
  </svg>}
 </Box>;
}
export default function PlusRasterContext({scenarioEnvelope,sourceStatus,scenarioKey}){
 const key=JSON.stringify([sourceStatus,scenarioKey,scenarioEnvelope]);
 const geometry=useMemo(()=>{
  if(sourceStatus!=='operator_declared'||typeof scenarioKey!=='string'||!/^[a-f0-9]{64}$/.test(scenarioKey)||scenarioEnvelope?.status!=='scenario_ready')return null;
  if(scenarioEnvelope.schema==='plus-local-polygon-envelope/v1'||Object.hasOwn(scenarioEnvelope,'polygons')){
   // Parent has already read/verified the exact report and raw digest; the
   // overlay checks its complete geometric assumptions and ready footprint
   // again locally. Neither this digest nor the fit authenticate a real site.
   try{
    if(!(verifyPolygonGeometry(scenarioEnvelope,scenarioEnvelope.assumptions)>0))return null;
    return {polygon:true,parcel:scenarioEnvelope.polygons.parcel,footprint:scenarioEnvelope.polygons.accepted_footprint};
   }catch{return null;}
  }
  const parcel=scenarioEnvelope.rectangles?.parcel,footprint=scenarioEnvelope.rectangles?.footprint;
  return rect(parcel)&&rect(footprint)?{polygon:false,parcel,footprint}:null;
 },[key,sourceStatus,scenarioKey,scenarioEnvelope]);
 const valid=!!geometry,parcel=geometry?.parcel,footprint=geometry?.footprint,polygon=geometry?.polygon===true;
 const [scope,setScope]=useState(null),[file,setFile]=useState(null),[raster,setRaster]=useState(null),[points,setPoints]=useState(blank),[tolerance,setTolerance]=useState(''),[pick,setPick]=useState(null),[fit,setFit]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const current=useRef(key),permission=useRef(null),epoch=useRef(0),bitmap=useRef(null),alive=useRef(true),running=useRef(false);
 current.current=key;
 const allowed=valid&&scope===key;
 function revokeImage(){epoch.current++;running.current=false;bitmap.current?.close();bitmap.current=null;setRaster(null);setPoints(blank());setTolerance('');setPick(null);setFit(null);setBusy(false);setError('');}
 function revokeAll(){permission.current=null;setScope(null);revokeImage();setFile(null);}
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;permission.current=null;epoch.current++;bitmap.current?.close();bitmap.current=null;};},[]);
 useEffect(()=>{
  permission.current=null;epoch.current++;running.current=false;bitmap.current?.close();bitmap.current=null;
  setScope(null);setRaster(null);setFile(null);setPoints(blank());setTolerance('');setPick(null);setFit(null);setBusy(false);setError('');
 },[key]); // exact parent scope, not a site label
 function toggle(checked){if(!valid)return;if(checked){revokeAll();permission.current=key;setScope(key);}else revokeAll();}
 function select(e){if(!allowed||permission.current!==key)return;revokeImage();const selected=Array.from(e.target.files||[]);setFile(selected.length===1?selected[0]:null);if(selected.length!==1)setError('Selecciona exactamente una imagen autorizada.');}
 async function load(){
  if(!allowed||permission.current!==key||!file||running.current)return;
  revokeImage();running.current=true;const version=epoch.current;
  const ok=()=>alive.current&&current.current===key&&permission.current===key&&epoch.current===version;
  setBusy(true);
  try{const result=await decodeAuthorizedRaster(file,ok);if(!ok()){result.bitmap.close();return;}bitmap.current=result.bitmap;setRaster({key,...result,name:file.name});}
  catch(e){if(ok())setError(e.message||'No se pudo leer la imagen local.');}
  finally{if(ok()){running.current=false;setBusy(false);}}
 }
 const shown=allowed&&raster?.key===key?raster:null;
 function update(i,name,value){setFit(null);setError('');setPoints(rows=>rows.map((p,j)=>j===i?{...p,[name]:value}:p));}
 function onPixel(x,y){if(pick===null||!shown)return;setFit(null);setError('');setPoints(rows=>rows.map((p,j)=>j===pick?{...p,px:String(x),py:String(y)}:p));setPick(null);}
 function register(){
  if(!shown||permission.current!==key||!valid)return;
  setFit(null);setError('');
  if(!points.every(p=>Object.values(p).every(numeric))||!numeric(tolerance)){setError('Completa los tres pares de puntos y una tolerancia explícita, en píxeles.');return;}
  try{
   const number=polygon?polygonRasterControlNumber:Number;
   const input={imageWidthPx:shown.width,imageHeightPx:shown.height,localPointsM:points.map(p=>[number(p.x),number(p.y)]),imagePointsPx:points.map(p=>[number(p.px),number(p.py)]),tolerancePx:number(tolerance)};
   const result=polygon?registerPlusPolygonContext({...input,parcelVerticesM:parcel,footprintVerticesM:footprint}):registerPlusContext({...input,parcel});
   setPick(null);setFit({key,...result,footprintPolygonPx:polygon?result.footprintPolygonPx:result.status==='registration_ready'?projectPlusRect(footprint,result):null});
  }
  catch(e){setError(e.message||'No se pudo comprobar el registro manual.');}
 }
 const visibleFit=shown&&fit?.key===key?fit:null;
 if(!valid)return null;
 return <Paper component="section" aria-label={polygon?"Contexto de imagen local autorizada · polígono":"Contexto de imagen local autorizada"} variant="outlined" sx={{p:{xs:1.5,sm:2},minWidth:0,overflowWrap:'anywhere'}}>
  <Stack spacing={1.5}>
   <Typography component="h2" variant="h6" fontWeight={700}>Contexto visual local · experimental</Typography>
   <Alert severity="warning">La imagen no demuestra la ubicación, los límites ni la disponibilidad del terreno. El registro manual aproximado no es georreferenciación, levantamiento, diseño, deslinde ni comprobación normativa. Sólo tú declaras las correspondencias.</Alert>
   <Typography variant="body2">Puedes usar una fotografía, captura o raster PNG/JPEG que tengas autorización para leer (máx. 5 MiB y 4096 × 4096 px). Se lee exclusivamente en memoria de este navegador, sin peticiones, almacenamiento ni publicación.</Typography>
   <FormControlLabel control={<Checkbox checked={allowed} onChange={e=>toggle(e.target.checked)}/>} label="Tengo autorización para usar esta imagen y permito su lectura local en este escenario."/>
   {allowed&&<>
    <label>Imagen autorizada (una sola) <input type="file" aria-label="Seleccionar una imagen autorizada" accept="image/png,image/jpeg,.png,.jpg,.jpeg" onChange={select} style={{display:'block',maxWidth:'100%',marginTop:5}}/></label>
    {file&&<Typography variant="caption">{file.name} · {file.size.toLocaleString('es-CL')} bytes{file.size>RASTER_MAX?' · Excede 5 MiB':''}</Typography>}
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button variant="outlined" disabled={!file||file.size>RASTER_MAX||busy} onClick={load}>Leer imagen autorizada localmente</Button>{busy&&<Button onClick={()=>revokeImage()}>Cancelar lectura local</Button>}<Button onClick={revokeAll}>Retirar permiso y eliminar imagen</Button></Stack>
    {busy&&<LinearProgress aria-label="Decodificando imagen local"/>}
    {shown&&<>
     <Typography variant="caption">Imagen leída y decodificada: {shown.width} × {shown.height} px. SHA-256 de bytes locales: {shown.sha}</Typography>
     <RasterView raster={shown} fit={visibleFit} pick={pick} onPixel={onPixel}/>
     {visibleFit?.status==='registration_ready'&&<Typography variant="caption" sx={{fontWeight:700}}>Amarillo: parcela supuesta. Cian: huella conceptual. Registro manual aproximado, no levantamiento ni diseño.</Typography>}
     <Typography variant="body2">{polygon?'Declara tres correspondencias entre la imagen y la parcela poligonal declarada. Cada control local debe estar dentro o sobre el límite del polígono declarado, no en una concavidad exterior. No se desplazan ni ajustan vértices de la parcela o de la huella aceptada.':<>Declara tres correspondencias entre la imagen y la parcela rectangular supuesta, con origen local (0,0) ({parcel.width} × {parcel.depth} m).</>} Los ejes locales y de píxel crecen hacia la derecha y hacia abajo. Dos controles ajustan rotación, escala y desplazamiento; el tercero, independiente y no colineal, comprueba el error. No elijas el tercero para forzar un ajuste.</Typography>
     {points.map((p,i)=><Box key={i} component="fieldset" sx={{minWidth:0,border:'1px solid',borderColor:'divider',borderRadius:1,p:1,m:0}}><legend>Control {i+1}{i===2?' · comprobación independiente':''}</legend>
      <Button size="small" variant={pick===i?'contained':'outlined'} aria-pressed={pick===i} onClick={()=>{setPick(pick===i?null:i);setFit(null);}}> {pick===i?'Cancelar selección de píxel':'Marcar píxel del control '+(i+1)} </Button>
      {pick===i&&<Typography variant="caption" role="status" display="block">Haz clic en un punto de la imagen o escribe las coordenadas debajo.</Typography>}
      <Box sx={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:1,mt:1}}>{[['px','X píxel'],['py','Y píxel'],['x','X local (m)'],['y','Y local (m)']].map(([name,label])=><TextField key={name} size="small" label={label+' · control '+(i+1)} value={p[name]} inputProps={{inputMode:'decimal'}} onChange={e=>update(i,name,e.target.value)}/>)}</Box>
     </Box>)}
     <Typography variant="caption">Tolerancia explícita entre 0,25 y 50 píxeles naturales, además limitada por la separación de los controles. Una tolerancia más amplia no convierte el registro en válido.</Typography>
     <TextField size="small" label="Tolerancia explícita del tercer control (px)" value={tolerance} inputProps={{inputMode:'decimal'}} onChange={e=>{setTolerance(e.target.value);setFit(null);setError('');}}/>
     <Button variant="contained" onClick={register}>Comprobar registro manual</Button>
     {visibleFit&&<Alert severity={visibleFit.status==='registration_ready'?'info':'warning'}>{visibleFit.status==='registration_ready'?'Registro manual aproximado dentro de la tolerancia declarada. No certifica ningún límite o coordenada real.':'Registro bloqueado. No se dibuja la parcela ni la huella; revisa los controles sin forzar el ajuste.'}{visibleFit.reason&&<> Motivo: {reasonText[visibleFit.reason]||visibleFit.reason}.</>}{visibleFit.residualPx!==null&&<> Error del tercer punto: {visibleFit.residualPx.toLocaleString('es-CL',{maximumFractionDigits:6})} px; tolerancia declarada: {visibleFit.tolerancePx} px.</>}</Alert>}
    </>}
    {error&&<Alert severity="error">{error}</Alert>}
   </>}
  </Stack>
 </Paper>;
}
