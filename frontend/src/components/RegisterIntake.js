import React,{useState,useRef} from 'react';
import {finishMutation} from './awaitMutation';
import {REGISTER_FIELDS,REGISTER_LIMITS,parseRegisterCsv,buildRegisterPreview,approvedRegister} from './registerIntakeModel';
import {DISCIPLINES,PHASES,sha256Bytes,readFile} from './dossierModel';

const initial={discipline:'other',phase:'design',required:true};
export default function RegisterIntake({existingItems=[],existingHistory,onImport}){
 const [source,setSource]=useState(null),[parsed,setParsed]=useState(null),[delimiter,setDelimiter]=useState(','),[mapping,setMapping]=useState({}),[defaults,setDefaults]=useState(initial),[preview,setPreview]=useState(null),[selected,setSelected]=useState([]),[ack,setAck]=useState(false),[error,setError]=useState(''),[provenance,setProvenance]=useState(null),[repeat,setRepeat]=useState(false),[codeAsTitle,setCodeAsTitle]=useState(false),[aliases,setAliases]=useState({}),[committing,setCommitting]=useState(false);
 const sequence=useRef(0);
 function clearPreview(){setPreview(null);setSelected([]);setAck(false);setError('');setProvenance(null);}
 async function load(file,sep){
  const current=++sequence.current;clearPreview();setParsed(null);setSource(null);setMapping({});setAliases({});setCodeAsTitle(false);
  if(!file)return;
  try{
   if(!/\.csv$/i.test(file.name)||!file.size||file.size>REGISTER_LIMITS.bytes)throw new Error('Selecciona CSV UTF-8 de hasta 512 KiB.');
   const bytes=await readFile(file);const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
   const data=parseRegisterCsv(text,sep);const sha256=await sha256Bytes(bytes);
   if(current===sequence.current){setParsed(data);setSource({name:file.name,bytes:file.size,sha256,delimiter:sep});}
  }catch(e){if(current===sequence.current)setError(e.message);}
 }
 const select=(k,v)=>{clearPreview();if(k==='discipline')setAliases({});if(k==='title')setCodeAsTitle(false);setMapping(m=>({...m,[k]:v===''?'':Number(v)}));};
 const changeDefault=(k,v)=>{clearPreview();setDefaults(d=>({...d,[k]:v}));};
 function makePreview(){
  try{const p=buildRegisterPreview({parsed,source,mapping,defaults,existingItems,existingHistory,repeat,codeAsTitle,disciplineAliases:aliases});setPreview(p);setSelected([]);setAck(false);setError('');}catch(e){setError(e.message);}
 }
 function accept(){
  try{
   if(typeof onImport!=='function')throw new Error('Este expediente no admite importación.');
   const result=approvedRegister(preview,selected,ack,existingItems,existingHistory);
   finishMutation(()=>onImport(result.values,result.provenance,result.operations),()=>{setProvenance(result.provenance);setPreview(null);setSelected([]);setAck(false);setError('');},e=>setError(e.message),setCommitting);
  }catch(e){setError(e.message);}
 }
 function save(){
  const url=URL.createObjectURL(new Blob([JSON.stringify(provenance,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='registro-importado.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }
 const unmappedDisciplines=parsed&&Number.isInteger(mapping.discipline)?[...new Set(parsed.rows.map(r=>(r[mapping.discipline]||'').trim()))].filter(v=>v&&!Object.entries(DISCIPLINES).some(([k,label])=>k===v||label===v)):[];
 return <section style={{padding:16,border:'1px solid #bcc8d1',borderRadius:8,margin:'16px 0'}}>
  <h3>Importar requisitos desde registro CSV</h3>
  <fieldset disabled={committing} style={{border:0,padding:0,margin:0,minWidth:0}}><p>Exporta el registro desde tu CDE o plan de entregables. No se modifica el archivo, no se evalúan fórmulas y ningún estado externo acredita recepción, revisión, aprobación o cumplimiento.</p>
  <label>Separador <select value={delimiter} onChange={e=>{++sequence.current;setDelimiter(e.target.value);setSource(null);setParsed(null);setMapping({});setAliases({});setCodeAsTitle(false);clearPreview();}}><option value=",">Coma</option><option value=";">Punto y coma</option><option value={'\t'}>Tabulador</option></select></label>{' '}
  <label>Registro CSV UTF-8 <input key={delimiter} type="file" accept=".csv,text/csv" onChange={e=>load(e.target.files?.[0],delimiter)}/></label>
  <p><label><input type="checkbox" checked={repeat} onChange={e=>{setRepeat(e.target.checked);clearPreview();}}/> Actualizar registro existente por código exacto (no elimina filas ausentes)</label></p>
  {repeat&&<p>Los campos sin columna y las celdas vacías de responsable, revisión y fecha se conservan. Una edición reinicia la revisión/presentación. Los códigos archivados, ambiguos o con vínculo original ausente/cambiado requieren resolución manual. El historial declarado no autentica la identidad.</p>}
  {error&&<p role="alert">{error}</p>}
  {parsed&&<>
   <p>{source.name} · {parsed.rows.length} registros · SHA-256 <code style={{overflowWrap:'anywhere'}}>{source.sha256}</code></p>
   <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(210px,1fr))',gap:12}}>
   {Object.entries(REGISTER_FIELDS).map(([k,label])=><label key={k}>{label}<br/><select aria-label={label} value={mapping[k]??''} onChange={e=>select(k,e.target.value)}><option value="">{['code','title'].includes(k)?'Elige columna':'Sin columna'}</option>{parsed.headers.map((h,i)=><option key={i} value={i}>{h}</option>)}</select></label>)}
   {!Number.isInteger(mapping.title)&&<label><input type="checkbox" checked={codeAsTitle} onChange={e=>{clearPreview();setCodeAsTitle(e.target.checked);}}/> Usar código como título (declarado; conserva título existente en actualización)</label>}
   {!Number.isInteger(mapping.discipline)&&<label>Especialidad por defecto <select value={defaults.discipline} onChange={e=>changeDefault('discipline',e.target.value)}>{Object.entries(DISCIPLINES).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>}
   {!Number.isInteger(mapping.phase)&&<label>Fase por defecto <select value={defaults.phase} onChange={e=>changeDefault('phase',e.target.value)}>{Object.entries(PHASES).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>}
   {!Number.isInteger(mapping.required)&&<label><input type="checkbox" checked={defaults.required} onChange={e=>changeDefault('required',e.target.checked)}/> Requerido por defecto (declarado)</label>}
   </div>
   {unmappedDisciplines.length>0&&<fieldset><legend>Alias explícitos de especialidad</legend>{unmappedDisciplines.map(v=><label key={v} style={{display:'block'}}>{v} → <select aria-label={'Alias especialidad '+v} value={Object.prototype.hasOwnProperty.call(aliases,v)?aliases[v]:''} onChange={e=>{clearPreview();setAliases(a=>{const next={...a};if(e.target.value)Object.defineProperty(next,v,{value:e.target.value,enumerable:true,writable:true,configurable:true});else delete next[v];return next;});}}><option value="">Sin correspondencia</option>{Object.entries(DISCIPLINES).map(([k,label])=><option key={k} value={k}>{label}</option>)}</select></label>)}</fieldset>}
   <details><summary>Valores admitidos</summary><p>Especialidad y fase: clave exacta o etiqueta exacta del formulario. Requerido: true/false, sí/no, yes/no, 1/0, requerido/opcional. Fecha: AAAA-MM-DD. La revisión se conserva como texto esperado, nunca verificado.</p></details>
   <button type="button" onClick={makePreview}>Revisar propuesta</button>
  </>}
  {preview&&<>
   {preview.errors.map(e=><p role="alert" key={e}>{e}</p>)}
   <p>{preview.results.filter(r=>r.action==='add').length} nuevos · {preview.results.filter(r=>r.action==='update').length} actualizaciones · {preview.results.filter(r=>r.action==='no_change').length} sin cambios · {preview.results.filter(r=>r.action==='conflict').length} conflictos. Nuevos requisitos pendientes; actualizaciones invalidan revisiones previas.</p>
   <div style={{overflowX:'auto'}}><table><thead><tr><th>Elegir</th><th>Fila / acción</th><th>Código / Título</th><th>Especialidad / Fase</th><th>Responsable / fecha</th><th>Revisión / requerido</th><th>Observaciones</th></tr></thead><tbody>
   {preview.results.map(r=><tr key={r.record}><td><input type="checkbox" aria-label={'Seleccionar fila '+r.record} disabled={!['add','update'].includes(r.action)} checked={selected.includes(r.record)} onChange={e=>{setAck(false);setSelected(s=>e.target.checked?[...s,r.record]:s.filter(v=>v!==r.record));}}/></td><td>{r.record} · {{add:'Agregar',update:'Actualizar',no_change:'Sin cambios',conflict:'Conflicto'}[r.action]}</td><td>{r.values?.title||r.code}</td><td>{r.values&&DISCIPLINES[r.values.discipline]+' / '+PHASES[r.values.phase]}</td><td>{r.values&&r.values.owner+' / '+r.values.dueDate}</td><td>{r.values&&r.values.revision+' / '+(r.values.required?'Sí':'No')}</td><td>{r.changes.map(k=>k+': '+String(r.before[k])+' → '+String(r.values?.[k])).join(' · ')} {[...r.errors,...r.warnings].join(' ')}</td></tr>)}
   </tbody></table></div>
   <button type="button" onClick={()=>{setSelected(preview.results.filter(r=>['add','update'].includes(r.action)).map(r=>r.record));setAck(false);}}>{repeat?'Seleccionar adiciones y actualizaciones válidas':'Seleccionar válidos'}</button>
   <p><label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/> Confirmo el alcance, mapeo, valores y selección. No se aporta evidencia documental.</label></p>
   <button type="button" disabled={!ack||!selected.length||preview.errors.length>0||preview.results.some(r=>r.errors.length)} onClick={accept}>{repeat?'Aplicar '+selected.length+' requisitos seleccionados':'Agregar '+selected.length+' requisitos pendientes'}</button>
  </>}
  </fieldset>{provenance&&<p role="status">{repeat?'Propuesta aplicada.':'Requisitos importados.'} <button type="button" onClick={save}>Descargar procedencia original y selección (JSON)</button></p>}
 </section>;
}
