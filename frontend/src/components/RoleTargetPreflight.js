import React,{useEffect,useRef,useState} from 'react';
import {Alert,Button,LinearProgress,Stack,Typography} from '@mui/material';
import {readFile,sha256Bytes} from './dossierModel';
import {boundedTriageResponse,verifyTriage,TRIAGE_MAX_BYTES} from './officeTriageSource';
import {useReleaseSession} from './ReleaseSession';
const API='/api/v1/office-format-triage/inspect';
const TOKEN=/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/;
const exactToken=s=>typeof s==='string'&&TOKEN.test(s)&&!s.endsWith('\n');
const wording={formula_observed:'Fórmula observada · no modificar automáticamente',literal_scalar_observed:'Escalar literal observado · no acredita edición',nonliteral_or_empty_observed:'No literal o vacío · revisión manual',target_scope_unverified:'Objetivo no verificable · revisión manual'};
// A response is evidence, never an instruction. Show local wording for
// known issue codes instead of arbitrary service-provided prose.
const issueWording={
 binary_or_active_part:'Partes binarias o activas observadas; conserva el original.',
 external_relationship:'Relaciones externas observadas; no se siguieron.',
 defined_names:'Nombres definidos observados; requieren revisión.',
 unsupported_relationship:'Relaciones fuera del adaptador nativo actual.',
 non_scalar_dependencies:'Dependencias no escalares observadas; no se propone escritura automática.',
 no_direct_tables:'No se observó tabla directa para mapear.',
 merged_or_omitted_table:'Tabla con celdas combinadas u omitidas.',
 no_attributed_inserts:'No se observaron INSERT con ATTRIB en alcance directo.',
 unsupported_dxf_native:'Formato DXF fuera del adaptador nativo actual.',
 filename_not_admitted:'Nombre fuera del contrato actual de archivos.',
 header_ambiguous:'Encabezado ambiguo; declara un encabezado literal único.',
 scope_not_verified:'Alcance mapeado no verificado por el adaptador actual.',
 choose_delimiter:'Declara explícitamente el separador CSV.',
 row_identity_not_token:'La identidad de fila no es un token único verificable.'
};
const mismatch='La inspección no coincide con los bytes y el alcance seleccionado.';

export default function RoleTargetPreflight({file,mapping,targets,roleLabel,disabled=false,currentEpoch,sourceEpoch}){
 const release=useReleaseSession(),releaseRef=useRef(release);releaseRef.current=release;
 const [report,setReport]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),version=useRef(0),abort=useRef(null);
 const fmt=file?.name?.split('.').pop().toLowerCase();
 const scope=release?.capture()??null;
 const sameScope=(a,b)=>a===null?b===null:!!b&&a.id===b.id&&a.version===b.version;
 const selection=mapping?{mapping,...(fmt==='xlsx'?{targets}:{})}:null;
 const request=selection?JSON.stringify(selection):'';
 const ready=Boolean(file&&file.size>0&&file.size<=TRIAGE_MAX_BYTES&&mapping&&targets.length>0&&targets.length<=100&&targets.every(t=>exactToken(t.id)&&exactToken(t.field))&&new Set(targets.map(t=>t.id+'\0'+t.field)).size===targets.length&&new Blob([request]).size<=32768);
 useEffect(()=>{version.current++;abort.current?.abort();setReport(null);setError('');setBusy(false);return()=>{version.current++;abort.current?.abort();};},[file,request,sourceEpoch,scope?.id,scope?.version]);
 async function run(){
  if(!ready||disabled||busy)return;const v=++version.current,c=new AbortController();abort.current?.abort();abort.current=c;setReport(null);setError('');setBusy(true);
  const valid=()=>v===version.current&&!c.signal.aborted&&currentEpoch()===sourceEpoch&&sameScope(scope,releaseRef.current?.capture()??null);
  try{
   const bytes=await readFile(file);if(bytes.byteLength!==file.size)throw Error('El tamaño de fuente no coincide.');const sha=await sha256Bytes(bytes);if(!valid())return;
   const f=new FormData();f.append('source',file);f.append('selection',request);
   const res=await fetch(API,{method:'POST',body:f,signal:c.signal,cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});const {data}=await boundedTriageResponse(res,valid);
   if(!valid())return;if(!res.ok)throw Error('No se pudo comprobar el mapeo.');await verifyTriage(data,{file,fmt,sha,selection});if(valid())setReport(data);
  }catch(e){if(valid())setError(e.message===mismatch?mismatch:'No se pudo comprobar el mapeo exacto con el adaptador actual. Revisa fuente, localizador y alcance.');}finally{if(valid())setBusy(false);}
 }
 if(!file)return null;
 const blocked=report&&(report.selected_mapping_check.status!=='mapped_structure_verified'||report.issues.length>0||report.selected_target_observations?.observations.some(r=>r.status!=='literal_scalar_observed'));
 return <Stack spacing={1}><Typography variant="caption" color="text.secondary">Inspección opcional de sólo lectura, antes de declarar autorización. No comprueba valores anterior/nuevo ni aprueba este rol.</Typography><Button variant="outlined" disabled={!ready||disabled||busy} onClick={run}>Comprobar mapeo y soporte nativo · {roleLabel}</Button>
 {!ready&&<Typography variant="caption">Completa ID canónico, campo, localizador, ID local, alias y columnas/tags de valor/unidad exactos (fuente hasta 1 MiB).</Typography>}{busy&&<LinearProgress/>}{error&&<Alert severity="warning">{error}</Alert>}
 {report&&<><Alert severity={blocked?'warning':'info'}>{blocked?'Soporte nativo bloqueado o pendiente de revisión.':'Estructura mapeada observada; aún requiere verificación completa y autorización explícita.'} <Typography variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>SHA fuente: {report.source_sha256}</Typography></Alert>
 {report.inventory.worksheets?.filter(s=>s.formula_cells>0).map((s,i)=><Typography key={i} variant="body2">{s.worksheet}: {s.formula_cells} fórmula(s) observada(s). No se evaluaron.</Typography>)}
 {report.selected_target_observations?.observations.map(r=><Typography key={r.id+'\0'+r.field} variant="body2">{r.id} / {r.field} (ID local {r.local_id}){r.coordinate?' · '+report.selected_locator.worksheet+'!'+r.coordinate:''}: {wording[r.status]}</Typography>)}
 {fmt!=='xlsx'&&<Typography variant="caption">Se comprobó la estructura mapeada, no el tipo individual de celda o atributo de cada objetivo.</Typography>}
 {report.issues.map(i=><Typography variant="body2" key={i.code}>{Object.hasOwn(issueWording,i.code)?issueWording[i.code]:'Incidencia de inventario no reconocida; revisión manual.'}</Typography>)}
 {blocked&&<Alert severity="warning">Conserva el original como requisito pendiente. Solicita al autor reemisión nativa corregida o un registro literal independiente expresamente autorizado para un alcance diferente; no es equivalente al nativo. Si existe una selección literal verificable, usa la revisión/cambio manual del triage. No sustituyas este archivo ni omitas el rol sin una decisión explícita del responsable. La inspección no modifica ni elimina la obligación.</Alert>}</>}
 </Stack>;
}
