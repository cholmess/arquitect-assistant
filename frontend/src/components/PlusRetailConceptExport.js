import React,{useEffect,useRef,useState} from 'react';
import {Alert,Button,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {exportScope,verifyConceptResponse} from './plusRetailConceptExportModel';
import {sha256Bytes} from './dossierModel';
import brand from '../brand.json';

export default function PlusRetailConceptExport({geometry,program,layout,layoutBytes,scopeKey}){
 const key=JSON.stringify([scopeKey,geometry,program,layout]);
 const [state,setState]=useState(null),current=useRef({key,layoutBytes}),run=useRef(null),alive=useRef(true);
 current.current={key,layoutBytes};
 const valid=layout?.status==='layout_ready'&&layoutBytes instanceof Uint8Array&&/^[a-f0-9]{64}$/.test(scopeKey||'');
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;run.current?.abort();run.current=null;};},[]);
 useEffect(()=>{run.current?.abort();run.current=null;setState(null);},[key,layoutBytes]);
 const shown=state?.key===key&&state?.layoutBytes===layoutBytes?state:null,busy=shown?.status==='busy';
 function cancel(){run.current?.abort();run.current=null;setState(null);}
 async function generate(){
  if(!valid||run.current)return;
  const c=new AbortController();run.current=c;const matches=()=>alive.current&&!c.signal.aborted&&run.current===c&&current.current.key===key&&current.current.layoutBytes===layoutBytes;
  setState({key,layoutBytes,status:'busy'});
  try{
   const scope=await exportScope({geometry,program,layout,layoutBytes,scopeKey}),body=JSON.stringify(scope.request),requestSha=await sha256Bytes(new TextEncoder().encode(body));if(!matches())return;
   const r=await fetch('/api/v1/plus-feasibility/retail-concept-export',{method:'POST',headers:{'Content-Type':'application/json'},body,signal:c.signal,credentials:'omit',cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
   if(!matches()){try{await r.body?.cancel?.();}catch{}return;}
   if(!r.ok){try{await r.body?.cancel?.();}catch{}}
   if(r.status===404)throw new Error('La exportación conceptual no está habilitada en este entorno.');
   if(!r.ok)throw new Error('No se generó un paquete conceptual. Revisa el programa o sus dimensiones; no se exportaron resultados parciales.');
   const result=await verifyConceptResponse(r,scope,layout,requestSha,matches);
   if(matches())setState({key,layoutBytes,status:'ready',result});
  }catch(e){if(matches())setState({key,layoutBytes,status:'error',message:e.message});}
  finally{if(run.current===c)run.current=null;}
 }
 function download(){
  if(!valid||shown?.status!=='ready')return;
  const u=URL.createObjectURL(new Blob([shown.result.bytes],{type:'application/zip'})),a=document.createElement('a');a.href=u;a.download=`${brand.name.toLowerCase()}-plus-concepto-no-constructivo.zip`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }
 if(!valid)return null;
 return <Paper variant="outlined" component="section" aria-label="Exportación conceptual editable" sx={{p:1.5,minWidth:0,overflowWrap:'anywhere'}}>
  <Stack spacing={1.2}>
   <Typography component="h3" variant="subtitle1" fontWeight={700}>Borrador conceptual editable · DXF + PDF</Typography>
   <Alert severity="warning">Experimental, no constructivo ni georreferenciado. Las cifras provienen de supuestos declarados (el ejemplo ficticio no es terreno real). No es un plano de arquitectura, permiso, aprobación, diseño técnico ni recomendación de inversión.</Alert>
   <Typography variant="body2">Genera una copia esquemática de los rectángulos vigentes con unidades locales en metros. El servidor vuelve a leer sus propios DXF/PDF; el navegador verifica únicamente los bytes, inventario y huellas del paquete, no la geometría nativa ni el terreno.</Typography>
   {shown?.status==='error'&&<Alert severity="error">{shown.message}</Alert>}
   {busy&&<LinearProgress aria-label="Generando paquete conceptual"/>}
   <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button variant="outlined" disabled={busy} onClick={generate}>Generar ZIP del esquema vigente</Button>{busy&&<Button onClick={cancel}>Cancelar exportación conceptual</Button>}</Stack>
   {shown?.status==='ready'&&<>
    <Alert severity="info">{shown.result.manifest.source_status==='synthetic'?'FICTICIO · NO TERRENO REAL. ':'DATOS DECLARADOS · NO VERIFICADOS. '}Paquete exacto comprobado; requiere revisión humana. No se ha adjuntado, presentado ni aprobado.</Alert>
    <Typography variant="body2">3 archivos: manifest.json, retail-concept.dxf y retail-concept.pdf. {shown.result.manifest.counts.rectangles} rectángulos declarados, {shown.result.manifest.counts.units} recintos.</Typography>
    <Typography variant="caption">SHA-256 del ZIP: {shown.result.rawSha}</Typography>
    <Button variant="outlined" onClick={download}>Descargar ZIP conceptual exacto</Button>
   </>}
  </Stack>
 </Paper>;
}
