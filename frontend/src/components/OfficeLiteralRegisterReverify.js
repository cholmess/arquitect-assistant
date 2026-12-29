import React,{useState} from 'react';
import {Accordion,AccordionDetails,AccordionSummary,Alert,Button,Chip,LinearProgress,Stack,Typography} from '@mui/material';
import {readFile,sha256Bytes} from './dossierModel';

const KEYS={
 proof_integrity:'Integridad de la procedencia JSON',
 source_name_exact:'Nombre de fuente original exacto',
 source_bytes_match:'SHA y tamaño de fuente original',
 derivative_declared_sha_match:'SHA declarado del CSV aportado',
 scope_reproduced:'Alcance literal reproducido',
 derivative_bytes_reproduced:'CSV reproducido byte por byte',
 semantic_provenance_reproduced:'Procedencia de celdas reproducida'
};
const FAILURE={
 proof_integrity_mismatch:'La huella de la procedencia o de la selección declarada no coincide.',
 source_name_mismatch:'El nombre aportado no coincide con el declarado en la procedencia. Selecciona la fuente con el nombre original.',
 source_bytes_mismatch:'Los bytes de la fuente aportada difieren del original declarado.',
 derivative_sha_mismatch:'El CSV aportado difiere de los bytes declarados, incluso si sólo cambió BOM, saltos de línea o comillas.',
 rederived_csv_bytes_mismatch:'La selección actual no reproduce el CSV exacto.',
 semantic_provenance_mismatch:'Se reprodujo el alcance, pero la procedencia semántica aportada no coincide con la recalculada.',
 source_scope_no_longer_admitted:'La selección no se puede reproducir con los límites actuales (por ejemplo, una fórmula, celda oculta o ambigüedad).',
 proof_invalid_or_unsupported:'La procedencia JSON no es válida, completa o admitida.'
};
function canonical(x){
 if(Array.isArray(x))return '['+x.map(canonical).join(',')+']';
 if(x&&typeof x==='object')return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
 return JSON.stringify(x);
}
const HEX=/^[a-f0-9]{64}$/;
export async function validateReverification(r,files){
 const checks=r?.checks;
 if(r?.schema!=='office-literal-reverification/v1'||r.source_modified!==false||r.source_authority_authenticated!==false||
    r.professional_approval_inferred!==false||r.derived_register_adopted!==false||r.native_writeback_performed!==false||
    !checks||Object.keys(checks).length!==Object.keys(KEYS).length||Object.keys(KEYS).some(k=>typeof checks[k]!=='boolean')||
    r.uploaded_source_name!==files.source.name||r.uploaded_derivative_name!==files.derivative.name||
    r.uploaded_source_bytes!==files.source.size||r.uploaded_derivative_bytes!==files.derivative.size||r.uploaded_proof_bytes!==files.proof.size||
    !Array.isArray(r.limitations)||!r.limitations.every(x=>typeof x==='string')||
    !HEX.test(r.reverification_sha256))throw new Error('Respuesta de reverificación incompleta.');
 if(r.status==='literal_derivative_reverified'){
  const c=r.verified_counts;
  if(r.reverified!==true||r.failure!==null||!Object.values(checks).every(Boolean)||!c||
    !Number.isSafeInteger(c.selected_rows)||c.selected_rows<1||!Number.isSafeInteger(c.selected_columns)||c.selected_columns<2||
    c.selected_cells!==c.selected_rows*c.selected_columns||c.selected_cells>5000||
    !HEX.test(r.declared_proof?.proof_report_sha256)||!HEX.test(r.declared_proof?.selection_sha256)||
    r.declared_proof.proof_report_sha256!==r.reproduced_proof?.proof_report_sha256||
    r.reproduced_proof?.derived_csv_sha256!==r.uploaded_derivative_sha256)throw new Error('Evidencia de éxito no coincide.');
 }else if(r.status!=='literal_derivative_reverification_blocked'||r.reverified!==false||r.verified_counts!==null||
    !Object.prototype.hasOwnProperty.call(FAILURE,r.failure)||Object.values(checks).every(Boolean))throw new Error('Estado de reverificación inválido.');
 const {reverification_sha256,...body}=r;
 if(await sha256Bytes(new TextEncoder().encode(canonical(body)))!==reverification_sha256||
    await sha256Bytes(await readFile(files.source))!==r.uploaded_source_sha256||
    await sha256Bytes(await readFile(files.derivative))!==r.uploaded_derivative_sha256||
    await sha256Bytes(await readFile(files.proof))!==r.uploaded_proof_bytes_sha256)
   throw new Error('Las huellas de los archivos o del informe no coinciden.');
 return true;
}
function Hash({name,value}){return value&&<Typography variant="caption" sx={{overflowWrap:'anywhere'}}>{name}: {value}</Typography>;}
function download(raw){
 const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');
 a.href=url;a.download='reverificacion-csv-literal.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
const ROLES={
 source:{label:'Fuente original para reverificación',accept:'.xlsx,.csv',cap:1048576,formats:['xlsx','csv']},
 derivative:{label:'CSV derivado para reverificación',accept:'.csv',cap:1048576,formats:['csv']},
 proof:{label:'Procedencia por celda JSON para reverificación',accept:'.json',cap:2097152,formats:['json']}
};
export default function OfficeLiteralRegisterReverify({disabled=false}){
 const [files,setFiles]=useState({}),[result,setResult]=useState(null),[raw,setRaw]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const locked=disabled||busy;
 const acceptable=(key,f)=>Boolean(f&&f.size>0&&f.size<=ROLES[key].cap&&ROLES[key].formats.includes(f.name.split('.').pop().toLowerCase()));
 const ready=Object.keys(ROLES).every(k=>acceptable(k,files[k]));
 function choose(key,file){setResult(null);setRaw('');setError('');setFiles(old=>({...old,[key]:file}));}
 async function verify(){
  if(!ready||locked)return;
  setResult(null);setRaw('');setError('');setBusy(true);
  try{
   const form=new FormData();Object.keys(ROLES).forEach(k=>form.append(k,files[k]));
   const response=await fetch('/api/v1/office-format-triage/reverify',{method:'POST',body:form}),text=await response.text(),data=JSON.parse(text);
   if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'No se pudo reverificar la procedencia.');
   await validateReverification(data,files);
   setResult(data);setRaw(text);
  }catch(e){setError(e.message);}finally{setBusy(false);}
 }
 return <Accordion disableGutters><AccordionSummary expandIcon={<span>▾</span>}>Opcional: reverificar procedencia de un CSV literal</AccordionSummary>
  <AccordionDetails><Stack spacing={1.5}>
   <Alert severity="info">Selecciona el original exacto (incluido su nombre), el CSV derivado sin abrir/re-guardar y la procedencia por celda JSON descargada antes. Se vuelve a leer la selección y se comparan bytes y evidencia semántica. No se autentica la fuente, no se modifica ni adopta ningún registro, no se aprueba un cambio.</Alert>
   {Object.entries(ROLES).map(([key,r])=><Stack key={key} spacing={.5}>
     <Typography variant="subtitle2">{r.label} · máx. {r.cap/1048576} MB</Typography>
     <input type="file" aria-label={r.label} accept={r.accept} disabled={locked} onChange={e=>choose(key,e.target.files?.[0]||null)}/>
     {files[key]&&!acceptable(key,files[key])&&<Alert severity="error">Formato o tamaño no admitido.</Alert>}
   </Stack>)}
   <Button variant="outlined" disabled={!ready||locked} onClick={verify}>Reverificar original, CSV y procedencia</Button>
   {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
   {result&&<Stack spacing={1}>
    <Alert severity={result.reverified?'success':'warning'}>{result.reverified?
      'CSV literal exacto y procedencia reproducidos. No equivale a autoridad ni aprobación del documento.':
      'Reverificación bloqueada: '+FAILURE[result.failure]}</Alert>
    <Stack direction="row" gap={1} flexWrap="wrap">{Object.entries(KEYS).map(([k,label])=><Chip key={k} label={label+' · '+(result.checks[k]?'coincide':'sin verificar')} color={result.checks[k]?'success':'default'} />)}</Stack>
    {result.verified_counts&&<Typography variant="body2">{result.verified_counts.selected_rows} filas · {result.verified_counts.selected_cells} celdas exactas reproducidas.</Typography>}
    <Hash name="SHA fuente aportada" value={result.uploaded_source_sha256}/>
    <Hash name="SHA CSV aportado" value={result.uploaded_derivative_sha256}/>
    <Hash name="SHA bytes de evidencia JSON aportada" value={result.uploaded_proof_bytes_sha256}/>
    <Hash name="SHA procedencia declarada" value={result.declared_proof?.proof_report_sha256}/>
    <Hash name="SHA informe de reverificación" value={result.reverification_sha256}/>
    <Typography variant="caption">El informe es una evidencia de reproducción de este alcance y estos archivos, no un contrato ni una adopción automática para cierre. Descárgalo si necesitas referenciar la comprobación manualmente.</Typography>
    <Button variant="outlined" disabled={locked} onClick={()=>download(raw)}>Descargar informe de reverificación{result.reverified?'':' bloqueada'}</Button>
   </Stack>}
  </Stack></AccordionDetails>
 </Accordion>;
}
