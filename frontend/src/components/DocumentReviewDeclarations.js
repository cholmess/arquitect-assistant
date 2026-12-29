import React,{useEffect,useRef,useState} from 'react';
import {Alert,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
import {readFile,sha256Bytes} from './dossierModel';
import {storedReviewMembers,verifyReviewArchive,REVIEW_MEMBER_NAMES as NAMES} from './reviewPackageArchive';
import {parseReleaseJSON} from './releaseConfigJSON';
const MAX=42*1024*1024,LIMIT=2*1024*1024;
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const sha=x=>sha256Bytes(new TextEncoder().encode(canonical(x)));
const check=ok=>{if(!ok)throw new Error('Respuesta no coincide con el archivo y declaraciones exactas.');};
const DECS={reviewed_content_declared:'Contenido revisado según declaración',correction_required:'Corrección requerida',pending:'Pendiente'};
const literal=(v,limit)=>typeof v==='string'&&[...v].length<=limit&&v.trim().length>0&&[...v].every(c=>c===' '||!/[\p{C}\p{Z}]/u.test(c));
function validDate(s){
 if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(s))return false;
 const [y,m,d]=s.split('-').map(Number),leap=y%4===0&&(y%100!==0||y%400===0);
 return y>=1&&m>=1&&m<=12&&d>=1&&d<=[31,leap?29:28,31,30,31,30,31,31,30,31,30,31][m-1];
}
export function validDeclaration(r){
 if(!r||!literal(r.reviewer_declared,120)||!literal(r.note,500)||!literal(r.evidence_ref_declared,300)||!validDate(r.date_declared)||!Object.hasOwn(DECS,r.decision)||!Array.isArray(r.source_locators)||!Array.isArray(r.evidence_locators_declared))return false;
 const allowed=new Set(r.source_locators.map(canonical)),chosen=r.evidence_locators_declared.map(canonical);
 return chosen.length>0&&chosen.length<=allowed.size&&new Set(chosen).size===chosen.length&&chosen.every(x=>allowed.has(x));
}
const bound=async res=>{const reader=res.body?.getReader();check(reader);let size=0,chunks=[];try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;check(size<=LIMIT);chunks.push(value);}}finally{await reader.cancel().catch(()=>{});reader.releaseLock();}const b=new Uint8Array(size);let pos=0;for(const c of chunks){b.set(c,pos);pos+=c.length;}return new TextDecoder('utf-8',{fatal:true}).decode(b);};
export async function expectedDocumentReviewTemplate(bytes,current=()=>true){
 const members=storedReviewMembers(bytes),dec=new TextDecoder('utf-8',{fatal:true});
 const m=parseReleaseJSON(dec.decode(members[NAMES[4]]),8*1024*1024),p=parseReleaseJSON(dec.decode(members[NAMES[6]]),32*1024);
 check(m.status==='human_drawing_review_required'&&m.counts.blockers===0&&m.counts.drawing_content_reviewed===0&&m.professional_approval===false);
 const roles=['closure','gate','register','mapping','ledger'],entries={};
 for(let i=0;i<roles.length;i++){
  check(current());const member=members[NAMES[i]];
  entries[roles[i]]={bytes:member.byteLength,sha256:await sha256Bytes(member)};
 }
 entries.ledger={...entries.ledger,manifestSha256:m.manifest_sha256,declaredStatus:m.status};
 await verifyReviewArchive(bytes,entries,current);check(current());
 const baseline={ledger_file_sha256:entries.ledger.sha256,ledger_manifest_sha256:m.manifest_sha256,ledger_source_bindings:m.source_bindings,
 review_archive:{archive_sha256:await sha256Bytes(bytes),archive_bytes:bytes.byteLength,package_manifest_sha256:p.package_manifest_sha256}};
 const sheets=new Map();
 for(const c of m.cases)for(const l of c.sheet_links){
  check(l.metadata_status==='metadata_receipt_matches_current_register'&&l.declared_revision===l.current_revision&&l.drawing_content_status==='not_reviewed');
  const refs=[];for(const format of ['pdf','dxf']){const item=l.evidence[format],loc=format==='pdf'?'page':'layout';if(item?.filename&&item.file_sha256&&item[loc]!=null)refs.push({format,filename:item.filename,file_sha256:item.file_sha256,[loc]:item[loc]});}
  check(refs.length);const row=sheets.get(l.sheet_id)||{sheet_id:l.sheet_id,revision:l.current_revision,discipline:l.discipline,source_locators:refs,affected_changes:[]};
  check(row.revision===l.current_revision&&row.discipline===l.discipline&&canonical(row.source_locators)===canonical(refs));
  row.affected_changes.push({canonical_id:c.canonical_id,field:c.field,old:c.old,new:c.new,unit:c.unit});sheets.set(l.sheet_id,row);
 }
 check(sheets.size>0&&sheets.size<=1000);const rows=[];
 for(const key of [...sheets.keys()].sort()){check(current());const row=sheets.get(key);row.affected_changes.sort((a,b)=>a.canonical_id<b.canonical_id?-1:a.canonical_id>b.canonical_id?1:a.field<b.field?-1:a.field>b.field?1:0);rows.push({row_id:await sha({baseline,sheet:row}),...row,reviewer_declared:'',date_declared:'',decision:'',note:'',evidence_ref_declared:'',evidence_locators_declared:[]});}
 return {schema:'document-review-declarations/v1',baseline,rows};
}
export async function verifyDocumentReviewReceipt(r,decl,bytes){
 check(decl?.rows?.length&&decl.rows.every(validDeclaration));
 const rows=[...decl.rows].sort((a,b)=>a.row_id<b.row_id?-1:1),counts={};for(const row of rows)counts[row.decision]=(counts[row.decision]||0)+1;
 const expected={schema:'document-review-declaration-receipt/v1',status:'received_only_human_declarations',baseline:decl.baseline,declaration_file_sha256:await sha256Bytes(bytes),counts,rows,
 ledger_exactly_reproduced:true,gate_original_source_bytes_reread:false,drawing_content_independently_verified:false,reviewer_identity_authenticated:false,professional_approval:false,submission_performed:false,project_review_status_changed:false,impact_scope_complete_verified:false,
 limitations:['Declaraciones humanas de contenido por lámina explícitamente afectada; no verificación independiente de notas ni referencias declaradas.','El expediente se reproduce con los cinco archivos exactos aportados; originales del control PDF/DXF no se reciben ni releen.','No implica aprobación profesional, autenticación, estado de proyecto revisado, emisión, entrega ni cobertura de impacto completa.']};
 expected.receipt_sha256=await sha(expected);check(canonical(r)===canonical(expected));
}
export default function DocumentReviewDeclarations(){
 const [file,setFile]=useState(null),[decl,setDecl]=useState(null),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const epoch=useRef(0),abort=useRef(null);
 useEffect(()=>()=>{epoch.current++;abort.current?.abort();},[]);
 function clear(){epoch.current++;abort.current?.abort();setResult(null);setError('');setBusy(false);}
 function choose(f){clear();setFile(f);setDecl(null);}
 function edit(id,patch){clear();setDecl(d=>({...d,rows:d.rows.map(r=>r.row_id===id?{...r,...patch}:r)}));}
 async function run(build){
  const selected=file,v=++epoch.current,c=new AbortController();abort.current?.abort();abort.current=c;setBusy(true);setError('');setResult(null);if(!build)setDecl(null);
  try{
   const form=new FormData();form.append('archive',selected);let bytes;
   if(build){check(decl?.rows?.length&&decl.rows.every(validDeclaration));bytes=new TextEncoder().encode(canonical(decl));check(bytes.byteLength<=LIMIT);form.append('declarations',new Blob([bytes],{type:'application/json'}),'declaraciones.json');}
   else bytes=await readFile(selected);
   if(v!==epoch.current)return;
   const res=await fetch('/api/v1/release-ledger/document-review-'+(build?'build':'template'),{method:'POST',body:form,signal:c.signal,cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'}),raw=await bound(res);
   if(v!==epoch.current)return;const data=parseReleaseJSON(raw,LIMIT);if(!res.ok)throw new Error(typeof data.detail==='string'?data.detail:'Declaraciones no verificables.');
   if(build){check(canonical(data)===raw);await verifyDocumentReviewReceipt(data,decl,bytes);if(v===epoch.current)setResult({receiptRaw:raw,declarationsRaw:new TextDecoder().decode(bytes)});}
   else{const expected=await expectedDocumentReviewTemplate(bytes,()=>v===epoch.current);check(canonical(data)===canonical(expected));if(v===epoch.current)setDecl(data);}
  }catch(e){if(v===epoch.current&&!c.signal.aborted)setError(e.message);}finally{if(v===epoch.current)setBusy(false);}
 }
 const ready=!!decl&&decl.rows.every(validDeclaration);
 function download(original=false){if(!result)return;const url=URL.createObjectURL(new Blob([original?result.declarationsRaw:result.receiptRaw],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=original?'declaraciones-originales.json':'declaraciones-revision-recibidas.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 return <Paper component="section" aria-label="Declaraciones humanas por lámina archivada" variant="outlined" sx={{p:2}}><Stack spacing={2}>
  <Typography component="h2" variant="h6">Declaraciones humanas por lámina archivada</Typography>
  <Alert severity="warning">Sólo declaraciones recibidas. No autentica responsable, vigencia de proyecto ni originales de planos; no aprueba, emite o cambia estado de proyecto. Conserva el ZIP exacto.</Alert>
  <Button variant="outlined" component="label">Elegir ZIP para declaraciones<input hidden type="file" accept=".zip" aria-label="ZIP para declaraciones humanas" onChange={e=>{choose(e.target.files[0]||null);e.target.value='';}}/></Button>
  {file&&<Typography>{file.name}</Typography>}
  <Button disabled={!file||!file.size||file.size>MAX||!file.name.toLowerCase().endsWith('.zip')||busy} onClick={()=>run(false)}>Preparar declaraciones por lámina</Button>
  {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
  {decl&&<><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA ZIP: {decl.baseline.review_archive.archive_sha256}</Typography>{decl.rows.map(r=><Paper key={r.row_id} variant="outlined" sx={{p:2}}><Stack spacing={1}>
   <Typography variant="subtitle1">{r.sheet_id} · revisión {r.revision} · {r.discipline}</Typography>{r.affected_changes.map(c=><Typography key={c.canonical_id+'|'+c.field} variant="body2">{c.canonical_id} · {c.field}: {c.old} → {c.new} ({c.unit})</Typography>)}
   <TextField label={'Responsable declarado '+r.sheet_id} value={r.reviewer_declared} inputProps={{maxLength:120}} onChange={e=>edit(r.row_id,{reviewer_declared:e.target.value})}/>
   <TextField label={'Fecha declarada '+r.sheet_id} type="date" InputLabelProps={{shrink:true}} value={r.date_declared} onChange={e=>edit(r.row_id,{date_declared:e.target.value})}/>
   <TextField select label={'Decisión declarada '+r.sheet_id} value={r.decision} onChange={e=>edit(r.row_id,{decision:e.target.value})}>{Object.entries(DECS).map(([k,t])=><MenuItem value={k} key={k}>{t}</MenuItem>)}</TextField>
   <TextField label={'Nota de revisión '+r.sheet_id} inputProps={{maxLength:500}} value={r.note} onChange={e=>edit(r.row_id,{note:e.target.value})}/>
   <TextField label={'Referencia concreta de evidencia '+r.sheet_id} inputProps={{maxLength:300}} value={r.evidence_ref_declared} onChange={e=>edit(r.row_id,{evidence_ref_declared:e.target.value})}/>
   {r.source_locators.map((l,i)=><FormControlLabel key={i} label={`${r.sheet_id} · ${l.filename} · ${l.format==='pdf'?'página '+l.page:'layout '+l.layout} · ${l.file_sha256}`} control={<Checkbox checked={r.evidence_locators_declared.some(x=>canonical(x)===canonical(l))} onChange={e=>edit(r.row_id,{evidence_locators_declared:e.target.checked?[...r.evidence_locators_declared,l]:r.evidence_locators_declared.filter(x=>canonical(x)!==canonical(l))})}/>}/>)}
  </Stack></Paper>)}<Button variant="contained" disabled={!ready||busy} onClick={()=>run(true)}>Comprobar declaraciones recibidas</Button></>}
  {result&&<><Alert severity="info">Recibo de declaraciones humanas recibido; no aprobado.</Alert><Button onClick={()=>download()}>Descargar recibo de declaraciones (no aprobado)</Button><Button onClick={()=>download(true)}>Descargar declaraciones originales exactas</Button></>}
 </Stack></Paper>;
}
