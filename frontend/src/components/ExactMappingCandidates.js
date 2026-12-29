import React,{useEffect,useRef,useState} from 'react';
import {Alert,Button,LinearProgress,Stack,Typography} from '@mui/material';
import {readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {useReleaseSession} from './ReleaseSession';
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const digest=x=>sha256Bytes(new TextEncoder().encode(canonical(x)));
const require=ok=>{if(!ok)throw new Error('Candidato no coincide con fuente y declaración exactas.');};
const keys=(o,ks)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join('|')===[...ks].sort().join('|');
const reasons=['hidden_or_unsupported_dependencies','ambiguous_headers_or_rows','nonliteral_cells','declared_unit_missing','missing_or_ambiguous_id_column','declared_unit_mismatch','missing_or_ambiguous_value_column','source_not_supported'];
export async function checkExactMappingCandidate(data,request,file,options){
 const fields=['schema','source_sha256','source_bytes','filename','request_sha256','locator','role','contract_sha256','read_only','authority_inferred','writeability_inferred','mapping_applied','status','reason','candidate','report_sha256'];
 require(keys(data,fields)&&data.schema==='office-mapping-candidates/v1'&&data.filename===file.name&&data.source_bytes===file.size&&data.source_sha256===request.source_sha256&&data.request_sha256===await digest(request)&&data.contract_sha256===await digest(request.contract)&&canonical(data.locator)===canonical(request.locator)&&data.role===request.role&&data.read_only===true&&data.authority_inferred===false&&data.writeability_inferred===false&&data.mapping_applied===false);
 const {report_sha256,...body}=data;require(report_sha256===await digest(body));
 if(data.status==='review_required'){require(data.candidate===null&&reasons.includes(data.reason));return null;}
 const c=data.candidate,fieldsExpected=Object.keys(request.units);
 require(data.status==='unique_literal_candidate_review_required'&&data.reason==='exact_declared_ids_values_units_only'&&keys(c,['id_column','fields','aliases','matched_changes'])&&keys(c.fields,fieldsExpected)&&canonical(c.aliases)===canonical(request.aliases)&&c.matched_changes===request.contract.changes.filter(ch=>ch.required_roles.includes(request.role)).length);
 const validLabel=x=>typeof x==='string'&&x.length>0&&[...x].length<=256&&x.trim()===x&&(!options||options.includes(x))&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(x)&&(!/^[=+@-]/.test(x.normalize('NFKC').trim())||/^-?\d+(?:[.,]\d+)?$/.test(x));
 const unitColumns=Object.values(request.units).flatMap(b=>b.unit_column?[b.unit_column]:[]);
 require(validLabel(c.id_column)&&unitColumns.every(validLabel)&&!unitColumns.includes(c.id_column));const seen=new Set([c.id_column,...unitColumns]);
 for(const f of fieldsExpected){const b=c.fields[f],unit=request.units[f],{value_column,...actual}=b;require(validLabel(value_column)&&!seen.has(value_column)&&canonical(actual)===canonical(unit));seen.add(value_column);}
 return c;
}
export default function ExactMappingCandidates({file,role,roleLabel,locator,contract,aliases,units,observedOptions,disabled,sourceEpoch,currentEpoch,onCopy}){
 const release=useReleaseSession(),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const generation=useRef(0),abort=useRef(null),latest=useRef(sourceEpoch);latest.current=sourceEpoch;
 const sessionVersion=release?.state.version;
 useEffect(()=>{generation.current++;abort.current?.abort();setResult(null);setError('');setBusy(false);},[sourceEpoch,file,sessionVersion]);
 useEffect(()=>()=>{generation.current++;abort.current?.abort();},[]);
 const ready=!disabled&&file&&aliases&&locator&&Object.keys(units).length&&Object.values(units).every(b=>Object.values(b).every(v=>typeof v==='string'&&v.trim()))&&contract.approved===true;
 function current(v,epoch,ticket){return generation.current===v&&latest.current===epoch&&currentEpoch()===epoch&&(!release||release.matches(ticket)||ticket?.id===null&&release.capture()?.id===null&&release.capture()?.version===ticket.version);}
 async function scan(){
  const v=++generation.current,epoch=sourceEpoch,ticket=release?.capture()??{id:null},controller=new AbortController();abort.current?.abort();abort.current=controller;setBusy(true);setError('');setResult(null);
  try{const bytes=await readFile(file),request={schema:'office-mapping-candidate-request/v1',source_sha256:await sha256Bytes(bytes),role,locator,contract,aliases,units};if(!current(v,epoch,ticket))return;
   require(bytes.byteLength===file.size);const f=new FormData();f.append('source',file);f.append('selection',JSON.stringify(request));
   const res=await fetch('/api/v1/office-format-triage/mapping-candidates',{method:'POST',body:f,cache:'no-store',signal:controller.signal,redirect:'error',mode:'same-origin',referrerPolicy:'no-referrer'}),reader=res.body?.getReader();require(reader);let size=0,chunks=[];
   try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;require(size<=524288);chunks.push(value);}}finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
   const dataBytes=new Uint8Array(size);let pos=0;for(const c of chunks){dataBytes.set(c,pos);pos+=c.length;}const data=parseReleaseJSON(new TextDecoder('utf-8',{fatal:true}).decode(dataBytes),524288);
   if(!current(v,epoch,ticket))return;if(!res.ok)throw new Error(typeof data.detail==='string'?data.detail:'Fuente no verificable.');
   const candidate=await checkExactMappingCandidate(data,request,file,observedOptions);if(current(v,epoch,ticket))setResult({candidate,reason:data.reason,v,epoch,ticket});
  }catch(e){if(current(v,epoch,ticket)&&!controller.signal.aborted)setError(e.message);}finally{if(current(v,epoch,ticket))setBusy(false);}
 }
 return <Stack spacing={1}>
  <Typography variant="caption">Opcional: declara contrato, alias y unidad por campo. Elige localizador exacto y busca coincidencias literales de ID/valores, no nombres de columnas ni semántica. No se verifica aprobación ni editabilidad.</Typography>
  <Button variant="outlined" disabled={!ready||busy} onClick={scan}>Buscar candidato literal · {roleLabel}</Button>
  {locator&&<Typography variant="caption">Localizador declarado: {JSON.stringify(locator)}</Typography>}
  {busy&&<LinearProgress/>}{error&&<Alert severity="warning">{error}</Alert>}
  {result&&!result.candidate&&<Alert severity="warning">Sin candidato único literal ({result.reason}). Continúa con mapeo manual.</Alert>}
  {result?.candidate&&<Alert severity="info"><Typography>Coincidencia literal propuesta: ID «{result.candidate.id_column}»</Typography>{Object.entries(result.candidate.fields).map(([f,b])=><Typography key={f}>{f} → «{b.value_column}»</Typography>)}<Button disabled={disabled||!current(result.v,result.epoch,result.ticket)} onClick={()=>{if(current(result.v,result.epoch,result.ticket))onCopy(result.candidate);}}>Confirmar y copiar candidato · {roleLabel}</Button></Alert>}
 </Stack>;
}
