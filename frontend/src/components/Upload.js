import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import axios from 'axios';
import Results from './Results';
import CabidaEnvelope from './CabidaEnvelope';
import CabidaPlanarCuts from './CabidaPlanarCuts';
import {keepForSite} from './studio/siteHandoff';
import {CERTIFICATE_NUMBERS,HOUSING_ZONES,SCENARIO_ZONES,certificateUnit,createCabidaRequest,fieldReview,formatCabida,initialReview,matchesCabidaRequest,scenarioReview} from './cabidasExperimental';
import './Cabidas.css';

const blankScenario={floors:'',floor_height_m:'',zone_type:'',min_dwelling_area:''};
const errorText=(err)=>{
 const detail=err.response?.data?.detail;
 if(typeof detail==='string')return detail;
 if(Array.isArray(detail))return detail.map(d=>d.msg).filter(Boolean).join(' · ')||'Datos inválidos.';
 return err.message||'La solicitud no pudo completarse.';
};
const numberField=(label,name,value,onChange,disabled,helperText,error=false,integer=false)=>
 <TextField key={name} label={label} value={value} name={name} fullWidth size="small" inputProps={{inputMode:integer?'numeric':'decimal'}} onChange={onChange} disabled={disabled} helperText={helperText} error={error}/>;

export function CabidasUnavailable(){
 return <Box sx={{maxWidth:780,py:4}}><Typography variant="overline">Módulo experimental</Typography><Typography component="h1" variant="h4" gutterBottom>Cabidas en revisión</Typography><Typography sx={{mb:3}}>La estimación de cabidas permanece fuera del entorno comercial mientras se valida la extracción, el modelo de cálculo y las reglas urbanísticas contra fuentes oficiales. No se emiten aprobaciones ni informes desde esta vista.</Typography><Button component={Link} to="/proyectos" variant="contained">Volver a cartera</Button></Box>;
}

const methodName={pdf_text:'Texto PDF',ocr:'OCR',text:'Texto'};
function Evidence({review,field,pdfUrl,onUseCandidate}){
 return <details className="cabidas-evidence">
  <summary>{review.evidence.length?review.evidence.length+' referencias de extracción':'Sin referencia localizada'}</summary>
  {!review.evidence.length?<p>Contrasta el valor con el archivo original; la extracción no aporta página ni literal para este campo.</p>:
   <ul>{review.evidence.map((e,index)=><li key={index}>
    <div className="cabidas-evidence-label">{e.page?('Pág. '+e.page+' · '):'Sin página · '}{methodName[e.method]} · {e.status==='parsed'?'Valor leído':'Requiere revisión'}</div>
    <p className="cabidas-literal">{e.literal}</p>
    {pdfUrl&&e.page&&<Button component="a" href={pdfUrl+'#page='+e.page} target="_blank" rel="noopener noreferrer" size="small">Abrir página {e.page} del PDF original</Button>}
    {e.status==='parsed'&&typeof e.value==='number'&&<span>{formatCabida(e.value,certificateUnit(field))}</span>}
    {e.status==='unresolved'&&typeof e.candidate_value==='number'&&Number.isFinite(e.candidate_value)&&<span className="cabidas-issue">Posible valor: {formatCabida(e.candidate_value)} {e.candidate_unit==='confirmar'?'· unidad por confirmar':e.candidate_unit||'· unidad no confirmada'}. Revisa la fila y su uso en el CIP; no precargado.</span>}
    {e.status==='unresolved'&&Number.isFinite(e.candidate_value)&&e.candidate_value>0&&e.candidate_unit===({superficie_terreno:'m²',altura_maxima:'m',coeficiente_constructibilidad:'coeficiente',porcentaje_ocupacion:'%'})[field]&&onUseCandidate&&<Button size="small" onClick={()=>onUseCandidate(e.candidate_value)}>Copiar valor revisado</Button>}
   </li>)}</ul>}
 </details>;
}

export default function Upload(){
 const [file,setFile]=useState(null),[original,setOriginal]=useState(null),[reviewed,setReviewed]=useState({}),[scenario,setScenario]=useState(blankScenario);
 const [confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[completed,setCompleted]=useState(null);
 const [mode,setMode]=useState('simple'),[localUrl,setLocalUrl]=useState(''),[envelopeSeed,setEnvelopeSeed]=useState(null);
 const pending=useRef(null);
 useEffect(()=>()=>{
  pending.current?.abort();
 },[]);
 useEffect(()=>{
  if(!file||typeof URL.createObjectURL!=='function')return;
  const url=URL.createObjectURL(file);setLocalUrl(url);
  return ()=>{URL.revokeObjectURL(url);setLocalUrl('');};
 },[file]);
 const resetResult=()=>{setCompleted(null);setConfirmed(false);setError('');setEnvelopeSeed(null);};
 const selectFile=e=>{const selected=e.target.files?.[0]||null;e.target.value='';setFile(selected);setOriginal(null);setReviewed({});resetResult();};
 const extract=async()=>{
  if(!file||busy)return;
  if(file.size>10*1024*1024){setError('El archivo supera 10 MB. Selecciona un CIP más pequeño.');return;}
  const controller=new AbortController();pending.current=controller;
  setBusy(true);setError('');setOriginal(null);setReviewed({});resetResult();
  try{
   const form=new FormData();form.append('file',file);
   const response=await axios.post('/api/v1/upload/certificate',form,{signal:controller.signal});
   if(controller.signal.aborted)return;
   if(response.data?.success!==true||!response.data.certificate_data)throw Error('No se pudo extraer el certificado.');
   const data=response.data.certificate_data;
   setOriginal(data);setReviewed(initialReview(data));
  }catch(err){if(!controller.signal.aborted)setError(errorText(err));}
  finally{if(!controller.signal.aborted)setBusy(false);if(pending.current===controller)pending.current=null;}
 };
 const changeReviewed=e=>{const {name,value}=e.target;setReviewed(prev=>({...prev,[name]:value}));resetResult();};
 const restoreValue=(name,value)=>{setReviewed(prev=>({...prev,[name]:value}));resetResult();};
 const changeScenario=e=>{const {name,value}=e.target;setScenario(prev=>({...prev,[name]:value}));resetResult();};
 const calculate=async()=>{
  if(busy)return;
  setCompleted(null);setError('');
  const controller=new AbortController();
  try{
   if(!confirmed)throw Error('Confirma la revisión de los valores antes de calcular.');
   const request=createCabidaRequest(original,reviewed,scenario);
   pending.current=controller;setBusy(true);
   const response=await axios.post('/api/v1/calculate/cabida',request,{signal:controller.signal});
   if(controller.signal.aborted)return;
   if(!matchesCabidaRequest(response.data,request))throw Error('La API no devolvió una estimación preliminar completa y coherente con estos datos. No se mostrará el resultado.');
   setCompleted({request,result:response.data});
  }catch(err){if(!controller.signal.aborted)setError(errorText(err));}
  finally{if(!controller.signal.aborted)setBusy(false);if(pending.current===controller)pending.current=null;}
 };
 const fields=Object.fromEntries(CERTIFICATE_NUMBERS.map(([field])=>[field,fieldReview(original,reviewed,field)]));
 const valid=Object.values(fields).filter(x=>x.value!==null).length;
 const scenarioErrors=scenarioReview(scenario);
 const scenarioReady=!Object.values(scenarioErrors).some(Boolean);
 const ready=!!original&&valid===CERTIFICATE_NUMBERS.length&&scenarioReady;
 const step=completed?4:original?(valid===4?3:2):1;
 const corrected=Object.values(fields).filter(x=>x.source==='operator_declared').length;
 const metadata=original?.additional_data;
 return <Stack className="cabidas-workbench" spacing={3}>
  <Box component="header" className="cabidas-title">
   <Typography className="studio-kicker">Laboratorio / Cabidas</Typography>
   <Typography component="h1" variant="h4">Estimación preliminar de cabida</Typography>
   <Typography color="text.secondary">Lee tu CIP, distingue qué valores provienen de una extracción y explora los límites aritméticos del escenario.</Typography>
   <Box className="cabidas-scope" role="note"><strong>Alcance experimental</strong><span>No acredita permisos, uso permitido, cumplimiento OGUC ni viabilidad comercial. No usar para compra de terrenos o decisiones de edificación.</span></Box>
  </Box>
  <Box className="cabidas-mode" role="group" aria-label="Método de estimación">
   <Button variant={mode==='simple'?'contained':'outlined'} disabled={busy} onClick={()=>{setMode('simple');resetResult();}}>Escenario básico</Button>
   <Button variant={mode==='envelope'?'contained':'outlined'} disabled={busy} onClick={()=>{setMode('envelope');resetResult();}}>Modelo por restricciones adicionales</Button>
   <Button variant={mode==='planar'?'contained':'outlined'} disabled={busy} onClick={()=>{setMode('planar');resetResult();}}>Cortes de rasantes</Button>
  </Box>
  {mode==='planar'?<CabidaPlanarCuts/>:mode==='envelope'?<CabidaEnvelope seed={envelopeSeed}/>:<>
  <ol className="cabidas-steps" aria-label="Etapas de la estimación">
   {['Certificado','Datos del CIP','Escenario','Resultado'].map((label,i)=><li key={label} aria-current={i+1===step?'step':undefined}><span>0{i+1}</span> {label}</li>)}
  </ol>
  <Paper component="section" variant="outlined" className="cabidas-stage">
   <Typography component="h2" variant="h6" gutterBottom>01 · Certificado de Informaciones Previas</Typography>
   <Typography variant="body2" color="text.secondary">Sube el CIP que corresponde al predio. La extracción detecta valores posibles; conserva el documento original para contrastarlos.</Typography>
   <Box className="cabidas-file">
    <Button component="label" variant="outlined" disabled={busy}>Seleccionar archivo<input aria-label="Archivo CIP" type="file" accept=".pdf,.jpg,.jpeg,.png" hidden onChange={selectFile} disabled={busy}/></Button>
    <Box><Typography sx={{overflowWrap:'anywhere'}}>{file?.name||'Ningún archivo seleccionado'}</Typography><Typography variant="caption">{file?formatCabida(file.size/1024,' KB'):'PDF, JPG o PNG · máximo 10 MB'}</Typography></Box>
    <Button variant="contained" disabled={!file||busy} onClick={extract}>Extraer datos</Button>
   </Box>
   {file&&localUrl&&<Button variant="text" href={localUrl} download={file.name}>Descargar el original seleccionado</Button>}
  </Paper>
  {original&&<Paper component="section" variant="outlined" className="cabidas-stage">
   <Box className="cabidas-section-head"><Typography component="h2" variant="h6">02 · Revisar datos de origen</Typography><span role="status">{valid} de 4 valores ingresados</span></Box>
   <Typography color="text.secondary" variant="body2">Compara cada valor con el CIP y, cuando corresponda, corrígelo manualmente. La aplicación no resuelve discrepancias ni prueba que el dato siga vigente. Introduce números sin separador de miles, con coma o punto decimal.</Typography>
   <dl className="cabidas-identity">
    {[[ 'Rol',original.rol],['Comuna',original.comuna],['Zona CIP',original.zona],['Dirección',original.direccion]].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value||'No extraído'}</dd></div>)}
   </dl>
   <Typography className="cabidas-kicker">Datos para el cálculo · no autenticados</Typography>
   <div className="cabidas-ledger">
    {CERTIFICATE_NUMBERS.map(([name,label])=>{
     const review=fields[name],unresolved=review.original===null;
     const status=review.error?(review.issue||review.evidence.some(e=>e.status==='unresolved')?'Resolver discrepancia':'Pendiente'):(review.source==='operator_declared'?'Declaración del operador':'Extracción para revisar');
     return <div key={name} className="cabidas-ledger-row">
      <div className="cabidas-origin">
       <Typography component="h3" variant="subtitle2">{label}</Typography>
       <Typography variant="caption">Valor extraído · no confirmado</Typography>
       <Typography className="cabidas-original-value">{unresolved?'Sin valor concluyente':formatCabida(review.original,certificateUnit(name))}</Typography>
       {review.issue&&<Typography variant="body2" className="cabidas-issue">{review.issue}</Typography>}
       <Evidence review={review} field={name} pdfUrl={file?.type==='application/pdf'?localUrl:null} onUseCandidate={busy?null:value=>restoreValue(name,value)}/>
      </div>
      <div className="cabidas-input">
       <span className="cabidas-tag" data-state={review.error?'missing':review.source==='operator_declared'?'manual':'read'}>{status}</span>
       {numberField(label,name,reviewed[name]??'',changeReviewed,busy,
        review.error|| (review.source==='operator_declared'?'El informe distinguirá este dato del texto extraído.':'Comprueba el valor antes de confirmar.'),!!review.error)}
       {review.source==='operator_declared'&&review.original!==null&&<Button size="small" onClick={()=>restoreValue(name,review.original)} disabled={busy}>Restaurar valor extraído</Button>}
       {reviewed[name]!==''&&unresolved&&<Button size="small" onClick={()=>restoreValue(name,'')} disabled={busy}>Borrar valor declarado</Button>}
      </div>
     </div>;
    })}
   </div>
   <Typography variant="caption" color="text.secondary">{corrected} {corrected===1?'dato declarado por ti':'datos declarados por ti'}. Los vacíos impiden el cálculo básico.</Typography>
   {metadata?.document_sha256&&<details className="cabidas-document-proof"><summary>Identificación de archivo · huella declarada</summary><p>{metadata.document_sha256}</p><span>La huella identifica los bytes de la extracción; no autentica el certificado.</span></details>}
  </Paper>}
  {original&&<Paper component="section" variant="outlined" className="cabidas-stage">
   <Typography component="h2" variant="h6" gutterBottom>03 · Definir escenario</Typography>
   <Typography variant="body2" color="text.secondary" sx={{mb:2}}>Estos supuestos son tuyos, no límites legales. El cálculo básico usa una huella uniforme por piso y no incorpora retiros, superficies excluidas, rasantes ni densidades.</Typography>
   <Box className="cabidas-scenario">
    {numberField('Número de pisos','floors',scenario.floors,changeScenario,busy,scenario.floors?scenarioErrors.floors:'Cantidad solicitada, no permiso.',!!scenario.floors&&!!scenarioErrors.floors,true)}
    {numberField('Altura supuesta por piso (m)','floor_height_m',scenario.floor_height_m,changeScenario,busy,scenario.floor_height_m?scenarioErrors.floor_height_m:'Altura declarada por nivel.',!!scenario.floor_height_m&&!!scenarioErrors.floor_height_m)}
    <TextField select size="small" label="Uso de escenario" name="zone_type" value={scenario.zone_type} onChange={changeScenario} disabled={busy} helperText="Categoría de cálculo, no zonificación oficial.">
     <MenuItem value="">Seleccionar</MenuItem>{SCENARIO_ZONES.map(x=><MenuItem key={x} value={x}>{x}</MenuItem>)}
    </TextField>
    {HOUSING_ZONES.includes(scenario.zone_type)&&numberField('Superficie bruta supuesta por vivienda (m²)','min_dwelling_area',scenario.min_dwelling_area,changeScenario,busy,scenario.min_dwelling_area?scenarioErrors.min_dwelling_area:'Cociente bruto del modelo; no mínimo legal.',!!scenario.min_dwelling_area&&!!scenarioErrors.min_dwelling_area)}
   </Box>
   <Box className="cabidas-review-check">
    <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy||!ready} onChange={e=>{setConfirmed(e.target.checked);setCompleted(null);}}/>} label="He revisado los datos de origen y los supuestos de este escenario. Entiendo que no es una aprobación."/>
    {!ready&&<Typography variant="caption" display="block">Completa los cuatro valores del CIP y todos los supuestos aplicables.</Typography>}
    <Button variant="contained" disabled={!ready||!confirmed||busy} onClick={calculate}>Calcular estimación</Button>
   </Box>
  </Paper>}
  {busy&&<Typography role="status">Procesando…</Typography>}
  {error&&<Alert severity="error">{error}</Alert>}
  {completed&&<><Results key={JSON.stringify(completed.request)} request={completed.request} result={completed.result}/>
   <Button variant="outlined" sx={{alignSelf:'flex-start'}} onClick={()=>{
    const r=completed.request,c=r.certificate_data;
    // Do not map the CIP's surface to gross/net/density area without evidence.
    // Only the clearly named limits and declared scenario values are copied.
    setEnvelopeSeed({use_category:r.zone_type,constructibility_coefficient:String(c.coeficiente_constructibilidad),max_occupation_first_pct:String(c.porcentaje_ocupacion),max_height_m:String(c.altura_maxima),...(r.floors<=200?{floor_heights_m:Array(r.floors).fill(String(r.floor_height_m)).join(';')}: {})});
    setMode('envelope');
   }}>Usar valores revisados como punto de partida</Button>
   <Button component={Link} to="/juego" variant="outlined" sx={{alignSelf:'flex-start'}} onClick={()=>{const c=completed.request.certificate_data;keepForSite({height_m:c.altura_maxima,far:c.coeficiente_constructibilidad,occupancy_pct:c.porcentaje_ocupacion});}}>Usar estas exigencias en los planos</Button></>}
  </>}
 </Stack>;
}
