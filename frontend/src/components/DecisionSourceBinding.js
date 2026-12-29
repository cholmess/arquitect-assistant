import React,{useEffect,useRef,useState} from 'react';
import {Accordion,AccordionDetails,AccordionSummary,Alert,Box,Button,Checkbox,FormControlLabel,Paper,Stack,TextField,Typography} from '@mui/material';
import {readFile,sha256Bytes} from './dossierModel';
const SOURCE=128*1024,CONTRACT=128*1024,SELECTION=64*1024,RECEIPT=256*1024;
const fields=['id','field','old','new','unit'],roles=['schedule','boq','spec_register','native_dxf'];
const flags=['source_modified','contract_modified','authority_authenticated','authorization_semantically_verified','full_source_context_verified','roles_and_aliases_source_verified','professional_approval_authenticated','engineering_verified','project_reviewed','submitted'];
const limitations=[
 'Only exact literals in explicitly selected unique physical source lines and exact UTF-8 byte spans are checked.',
 'The operator declares how these literals relate. Negation, ordering, context elsewhere, roles, aliases, authorship and authority are not interpreted.',
 'No contract mutation, source write, technical decision, professional approval, project review or submission is performed. Exact originals are required to replay.',
];
const bytes=s=>new TextEncoder().encode(s),canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>sha256Bytes(bytes(canon(x)));
const need=(ok,msg)=>{if(!ok)throw new Error(msg);};
const keys=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x));
const token=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/.test(x)&&!x.endsWith('\n');
const safe=x=>typeof x==='string'&&[...x].length>0&&[...x].length<=256&&x.trim()===x&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(x)&&(!/^[=+@-]/.test(x.normalize('NFKC').trim())||/^-?\p{Nd}+(?:[.,]\p{Nd}+)?$/u.test(x));
const filename=n=>typeof n==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,123}\.txt$/i.test(n)&&!n.endsWith('\n');
function checkContract(c){
 need(keys(c,['approved','approved_by','approval_ref','changes'])&&c.approved===true&&safe(c.approved_by)&&safe(c.approval_ref)&&Array.isArray(c.changes)&&c.changes.length>=1&&c.changes.length<=100,'Declara primero el contrato de cierre completo, incluido responsable y referencia.');
 let seen=new Set();for(const d of c.changes){need(keys(d,[...fields,'required_roles'])&&token(d.id)&&token(d.field)&&['old','new','unit'].every(k=>safe(d[k]))&&d.old!==d.new&&Array.isArray(d.required_roles)&&d.required_roles.length>0&&d.required_roles.every(r=>roles.includes(r))&&new Set(d.required_roles).size===d.required_roles.length&&!seen.has(d.id+'\0'+d.field),'Cambio canónico inválido o duplicado.');seen.add(d.id+'\0'+d.field);}
 need(bytes(JSON.stringify(c)).length<=CONTRACT,'Contrato fuera de límite.');return c;
}
export function decisionLines(raw){
 const b=new Uint8Array(raw);need(b.length>0&&b.length<=SOURCE,'TXT UTF-8 de máximo 128 KiB.');
 const full=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(b);
 need(!/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(full.replace(/[\n\r\t]/g,''))&&!full.replace(/\r\n/g,'').includes('\r'),'TXT con caracteres invisibles o finales de línea no admitidos.');
 let at=0;const physical=full.split('\n');if(full.endsWith('\n'))physical.pop();need(physical.length<=5000,'TXT con más de 5000 líneas.');const lines=physical.map(s=>{const t=s.endsWith('\r')?s.slice(0,-1):s,start=at;at+=bytes(s).length+1;need(bytes(t).length<=4096,'Línea física de más de 4096 bytes.');return {text:t,start,end:start+bytes(t).length};});
 return lines;
}
const word=c=>!!c&&/[\p{L}\p{N}\p{M}_]/u.test(c);
const joined=(chars,p,d,numeric)=>{const c=chars[p];if(!c)return false;const n=c.normalize('NFKC'),outside=chars[p+d],outN=outside?.normalize('NFKC')||'';if(word(c)||['-','/','+','−'].includes(n)||/\p{Pd}/u.test(c))return true;if(numeric){if(['±','∓','%','‰','‱','°'].includes(n)||/\p{Sc}/u.test(c))return true;if(['.',',','٫','٬'].includes(n)&&(d===-1||!!outside&&/\p{N}/u.test(outside)))return true;if((n==="'"||n==='’')&&!!outside&&/\p{N}/u.test(outside))return true;}return ['.',',',':'].includes(n)&&!!outside&&(word(outside)||['-','/'].includes(outN));};
function literal(line,value){
 const chars=Array.from(line.text),v=Array.from(value),hits=[];
 for(let i=0;i<=chars.length-v.length;i++){if(chars[i]!==v[0]||!v.every((c,j)=>chars[i+j]===c))continue;const j=i+v.length;if(!joined(chars,i-1,-1,/\p{N}/u.test(v[0]))&&!joined(chars,j,1,/\p{N}/u.test(v[v.length-1])))hits.push([i,j]);}
 need(hits.length===1,'Literal ausente o ambiguo en la línea seleccionada: '+value);
 const [i,j]=hits[0],a=line.start+bytes(chars.slice(0,i).join('')).length,b=line.start+bytes(chars.slice(0,j).join('')).length;
 return {value,start_byte:a,end_byte_exclusive:b};
}
export function previewDecision(contract,lines,selected){
 checkContract(contract);need(Array.isArray(selected)&&selected.length===contract.changes.length+2,'Selecciona todas las líneas explícitas.');
 const counts=new Map();for(const l of lines)counts.set(l.text,(counts.get(l.text)||0)+1);
 const used=new Set();function evidence(n,vals){need(Number.isSafeInteger(n)&&n>=1&&n<=lines.length&&!used.has(n),'Una línea física distinta por cada declaración.');const l=lines[n-1];need(l.text&&counts.get(l.text)===1,'Línea seleccionada vacía o duplicada.');const literals=Object.fromEntries(Object.entries(vals).map(([k,v])=>[k,literal(l,v)])),ranges=Object.values(literals).sort((a,b)=>a.start_byte-b.start_byte);
 need(ranges.every((x,i)=>!i||ranges[i-1].end_byte_exclusive<=x.start_byte),'Literales seleccionados se solapan.');used.add(n);return {physical_line:n,line_start_byte:l.start,line_end_byte_exclusive:l.end,text:l.text,literals};}
 return [evidence(selected[0],{approved_by:contract.approved_by}),evidence(selected[1],{approval_ref:contract.approval_ref}),...contract.changes.map((d,i)=>evidence(selected[i+2],Object.fromEntries(fields.map(k=>[k,d[k]]))))];
}
export async function prepareDecisionReceipt(name,raw,contract,selected,relationDeclared){
 need(relationDeclared===true,'Relación documental no declarada.');need(filename(name),'Nombre simple .txt requerido.');
 // Capture all three exact inputs synchronously. Async WebCrypto must never
 // mix old evidence with caller-owned mutable bytes, contract or selection.
 need(raw instanceof ArrayBuffer||ArrayBuffer.isView(raw),'TXT UTF-8 no legible.');
 need(raw.byteLength>0&&raw.byteLength<=SOURCE,'TXT UTF-8 de máximo 128 KiB.');
 const sourceBytes=(ArrayBuffer.isView(raw)?new Uint8Array(raw.buffer,raw.byteOffset,raw.byteLength):new Uint8Array(raw)).slice();
 checkContract(contract);const contractRaw=JSON.stringify(contract),snapshot=checkContract(JSON.parse(contractRaw));
 const selectedLines=Array.isArray(selected)?selected.slice():selected;
 const lines=decisionLines(sourceBytes),p=previewDecision(snapshot,lines,selectedLines),sourceHash=await sha256Bytes(sourceBytes),contractRawHash=await sha256Bytes(bytes(contractRaw));
 const selection={schema:'decision-source-selection/v1',source_sha256:sourceHash,contract_raw_sha256:contractRawHash,relation_declared:true,approved_by_line:selectedLines[0],approval_ref_line:selectedLines[1],changes:snapshot.changes.map((c,i)=>({id:c.id,field:c.field,physical_line:selectedLines[i+2]}))};const selectionRaw=canon(selection);need(bytes(selectionRaw).length<=SELECTION,'Selección fuera de límite.');
 const ev=async({text,literals,...rest})=>({...rest,line_sha256:await sha256Bytes(bytes(text)),literals:Object.fromEntries(await Promise.all(Object.entries(literals).map(async([k,{value,...span}])=>[k,{...span,literal_sha256:await sha256Bytes(bytes(value))}])))});
 const [by,ref,...changes]=await Promise.all(p.map(ev));const inventory=snapshot.changes.map((c,i)=>({id:c.id,field:c.field,evidence:changes[i]})).sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:a.field<b.field?-1:a.field>b.field?1:0);
 const r={schema:'decision-source-binding/v1',status:'declared_decision_literals_observed_review_required',source_name:name,source_sha256:sourceHash,source_bytes:sourceBytes.byteLength,contract_raw_sha256:contractRawHash,contract_sha256:await digest(snapshot),selection_raw_sha256:await sha256Bytes(bytes(selectionRaw)),selection,approved_by_evidence:by,approval_ref_evidence:ref,changes:inventory,selected_change_count:changes.length,selected_literal_count:2+5*changes.length,...Object.fromEntries(flags.map(k=>[k,false])),limitations};r.receipt_sha256=await digest(r);let receipt=canon(r);need(bytes(receipt).length<=RECEIPT,'Recibo fuera de límite.');return {receipt,selection:selectionRaw,contract:contractRaw,count:r.selected_literal_count,sourceHash};
}
function download(raw,name){const u=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
function Panel({contract,disabled}){
 const [source,setSource]=useState(null),[lines,setLines]=useState([]),[selected,setSelected]=useState([]),[preview,setPreview]=useState(null),[declared,setDeclared]=useState(false),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);const epoch=useRef(0);useEffect(()=>()=>{epoch.current++;},[]);
 function clear(){epoch.current++;setPreview(null);setDeclared(false);setResult(null);setError('');setBusy(false);}
 async function choose(f){clear();setSource(null);setLines([]);setSelected([]);const ticket=epoch.current;try{need(f&&filename(f.name)&&f.size<=SOURCE&&f.size>0,'Selecciona un TXT UTF-8 simple de hasta 128 KiB.');const raw=await readFile(f);need(raw.byteLength===f.size,'Tamaño de fuente distinto.');const l=decisionLines(raw);if(ticket===epoch.current){setSource({name:f.name,raw});setLines(l);}}catch(e){if(ticket===epoch.current)setError(e.message);}}
 const labels=['Línea de responsable declarado','Línea de referencia declarada',...contract.changes.map((d,i)=>`Línea de cambio ${i+1}: ${d.id} / ${d.field}`)];
 function check(){clear();try{setPreview(previewDecision(contract,lines,labels.map((_,i)=>Number(selected[i]))));}catch(e){setError(e.message);}}
 async function make(){const ticket=++epoch.current;setError('');setResult(null);setBusy(true);try{need(declared&&preview,'Confirma la relación documental revisada.');const r=await prepareDecisionReceipt(source.name,source.raw,contract,labels.map((_,i)=>Number(selected[i])),declared);if(ticket===epoch.current)setResult(r);}catch(e){if(ticket===epoch.current)setError(e.message);}finally{if(ticket===epoch.current)setBusy(false);}}
 return <Stack spacing={1.5} sx={{minWidth:0,maxWidth:'100%'}}><Alert severity="warning">Sólo coincidencias literales de líneas que tú selecciones. No interpreta negaciones, la dirección del cambio, excepciones, otras líneas, roles ni autoridad. No modifica el contrato ni los originales; no habilita la exportación, no certifica nada. Los archivos permanecen en esta pestaña.</Alert>
 <Typography variant="caption">Contrato actual de cierre, sólo lectura. Responsable: {contract.approved_by} · Referencia: {contract.approval_ref}</Typography>
 <input type="file" aria-label="TXT original de decisión documental" accept=".txt,text/plain" disabled={disabled} onChange={e=>{choose(e.target.files[0]);e.target.value='';}}/>
 {source&&<><Typography variant="caption">{source.name} · {source.raw.byteLength} bytes. Lee el original completo; elige números de línea físicos.</Typography><Box component="pre" aria-label="Decisión original numerada" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:250,overflowY:'auto',p:1,border:'1px solid #ddd'}}>{lines.map((l,i)=>`${i+1} │ ${l.text}`).join('\n')}</Box>
 {labels.map((label,i)=><TextField key={i} label={label} size="small" type="number" inputProps={{min:1,max:lines.length}} value={selected[i]??''} disabled={disabled} onChange={e=>{clear();setSelected(s=>{const n=[...s];n[i]=e.target.value;return n;});}} FormHelperTextProps={{sx:{overflowWrap:'anywhere',whiteSpace:'pre-wrap'}}} helperText={lines[Number(selected[i])-1]?.text||'Elige una línea distinta.'}/>)}
 <Button variant="outlined" disabled={disabled||labels.some((_,i)=>!selected[i])} onClick={check}>Comprobar literales seleccionados</Button></>}
 {error&&<Alert severity="error" sx={{'& .MuiAlert-message':{minWidth:0,overflowWrap:'anywhere'}}}>{error}</Alert>}
 {preview&&<><Alert severity="info">Coincidencias observadas, relación documental aún no comprobada por el sistema. Revisa especialmente si hay negación o valores invertidos.</Alert>{preview.map(e=><Paper key={e.physical_line} variant="outlined" sx={{p:1}}><Typography variant="body2" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>Línea {e.physical_line}: {e.text}</Typography>{Object.entries(e.literals).map(([k,v])=><Typography key={k} variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>{k}: {v.value} · bytes [{v.start_byte}, {v.end_byte_exclusive})</Typography>)}</Paper>)}
 <FormControlLabel label="Declaro que revisé la relación entre estos literales y la decisión completa (no es aprobación autenticada)." control={<Checkbox checked={declared} disabled={disabled} onChange={e=>{epoch.current++;setBusy(false);setResult(null);setDeclared(e.target.checked);}}/>}/><Button disabled={disabled||!declared||busy} variant="outlined" onClick={make}>Preparar recibo literal local</Button></>}
 {result&&<Alert severity="warning" sx={{'& .MuiAlert-message':{minWidth:0,width:'100%',overflowWrap:'anywhere'}}}>{result.count} literales exactos observados. Revisión humana requerida; sin aprobación ni autenticación. Conserva los tres JSON y el TXT original para replay local independiente.<Typography variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>SHA-256 TXT: {result.sourceHash}</Typography><Stack direction={{xs:'column',sm:'row'}}><Button onClick={()=>download(result.receipt,'decision-binding.json')}>Descargar recibo literal JSON</Button><Button onClick={()=>download(result.selection,'decision-selection.json')}>Descargar selección JSON</Button><Button onClick={()=>download(result.contract,'decision-contract.json')}>Descargar contrato exacto JSON</Button></Stack></Alert>}</Stack>;
}
export default function DecisionSourceBinding({contract,disabled=false}){let valid=false;try{checkContract(contract);valid=true;}catch{}return <Accordion disableGutters><AccordionSummary expandIcon={<span>▾</span>}>Opcional: vincular fuente escrita de decisión</AccordionSummary><AccordionDetails>{valid?<Panel key={JSON.stringify(contract)} contract={contract} disabled={disabled}/>:<Alert severity="info">Completa el contrato declarado antes de seleccionar la fuente de decisión. Esta herramienta no valida la aprobación profesional.</Alert>}</AccordionDetails></Accordion>;}
