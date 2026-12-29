// Read-only CDE/contract register intake. Raw CSV is never interpreted as evidence.
import {DISCIPLINES,PHASES,validDate,MAX_ITEMS,editable} from './dossierModel';

export const REGISTER_LIMITS={bytes:512*1024,rows:200,columns:64,cell:2000};
export const REGISTER_FIELDS={code:'Código documental',title:'Título',discipline:'Especialidad',owner:'Responsable',dueDate:'Fecha objetivo (ISO)',revision:'Revisión esperada',required:'Requerido',phase:'Fase',status:'Estado original (solo informativo)'};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const badControl=/[\p{Cc}\p{Cf}\p{Cs}\u2028\u2029]/u;
const formula=/^[\s\uFEFF]*[=+\-@]/u;
const fail=m=>{throw new Error(m);};
const txt=(s,max,empty=false)=>typeof s==='string'&&s.length<=max&&(empty||s.trim().length>0)&&!badControl.test(s)&&!formula.test(s);
export function parseRegisterCsv(input,delimiter=','){
 if(typeof input!=='string'||input.length>REGISTER_LIMITS.bytes||![',',';','\t'].includes(delimiter))fail('CSV o separador no válido.');
 const text=input.replace(/^\uFEFF/,'');
 const records=[];let row=[],cell='',mode='start',ended=false;
 const pushCell=()=>{if(cell.length>REGISTER_LIMITS.cell)fail('Celda demasiado larga.');row.push(cell);if(row.length>REGISTER_LIMITS.columns)fail('Demasiadas columnas.');cell='';mode='start';};
 const pushRow=()=>{pushCell();records.push(row);if(records.length>REGISTER_LIMITS.rows+1)fail('Demasiados registros (máximo 200).');row=[];ended=true;};
 for(let i=0;i<text.length;i++){
  const c=text[i];ended=false;
  if(mode==='quoted'){
   if(c==='"'){if(text[i+1]==='"'){cell+='"';i++;}else mode='closed';}
   else cell+=c;
  }else if(c===delimiter){pushCell();}
  else if(c==='\n'||c==='\r'){if(c==='\r'&&text[i+1]==='\n')i++;pushRow();}
  else if(mode==='closed')fail('Caracteres posteriores a comilla de cierre.');
  else if(c==='"'){if(mode!=='start')fail('Comilla no válida en CSV.');mode='quoted';}
  else{cell+=c;mode='plain';}
  if(cell.length>REGISTER_LIMITS.cell)fail('Celda demasiado larga.');
 }
 if(mode==='quoted')fail('CSV con comilla sin cerrar.');
 if(!ended)pushRow();
 if(records.length<2)fail('Incluye encabezados y al menos un registro.');
 const [headers,...rows]=records;
 if(headers.length<2||headers.some(h=>!txt(h,180)||h!==h.trim())||new Set(headers).size!==headers.length||new Set(headers.map(h=>h.toLowerCase())).size!==headers.length)fail('Encabezados vacíos, inseguros, ambiguos o repetidos.');
 // Ragged records stay visible and are blocked at proposal stage.
 return {headers,rows};
}
const lookup=(map,value)=>Object.keys(map).find(k=>k===value||map[k]===value);
const requiredValues={'true':true,'false':false,'yes':true,'no':false,'sí':true,'si':true,'1':true,'0':false,'requerido':true,'opcional':false};
const knownStatus=new Set(['missing','received','review_required','reviewed','submitted','not_applicable','draft','approved','issued','pending','rejected','not started','in review','accepted','borrador','aprobado','emitido','pendiente','rechazado','recibido','en revisión','presentado','no aplica']);
const norm=s=>s.toLowerCase();
const marker=code=>'Registro externo · Código: '+code+' ·';
// A mutable description is a claim, not an identity. Bind repeat updates to the
// original item_added event from the current replay-validated dossier history.
// V1 does not cryptographically authenticate import origin: original user-created
// lookalike provenance is indistinguishable; explicit user review remains required.
const markerCode=i=>typeof i.description==='string'?/^Registro externo · Código: (.+?) · Fila lógica [0-9]+ · Archivo: .* · SHA-256: [a-f0-9]{64} · Columnas: /.exec(i.description)?.[1]:undefined;
const claimedCode=i=>typeof i?.description==='string'?/^Registro externo · Código: (.+?) ·/.exec(i.description)?.[1]:undefined;
const exactTitleCode=(i,code)=>typeof i?.title==='string'&&(i.title===code||i.title.startsWith(code+' · '));
const titleCollision=(i,code)=>typeof i?.title==='string'&&(norm(i.title)===norm(code)||norm(i.title).startsWith(norm(code)+' · '));
const fields=i=>Object.fromEntries(editable.map(k=>[k,i[k]]));
export function buildRegisterPreview({parsed,source,mapping,defaults,existingItems=[],existingHistory,repeat=false,codeAsTitle=false,disciplineAliases={}}){
 if(!parsed||!source||!(/^[a-f0-9]{64}$/.test(source.sha256))||!txt(source.name,255)||!Number.isSafeInteger(source.bytes)||source.bytes<=0||source.bytes>REGISTER_LIMITS.bytes)fail('Origen CSV inválido.');
 if(typeof repeat!=='boolean'||typeof codeAsTitle!=='boolean'||!disciplineAliases||typeof disciplineAliases!=='object'||Array.isArray(disciplineAliases)||Object.entries(disciplineAliases).some(([k,v])=>!txt(k,180)||!own(DISCIPLINES,v)||lookup(DISCIPLINES,k)))fail('Alias de especialidad inválido o contradice correspondencia exacta.');
 const columns=Object.keys(REGISTER_FIELDS).map(k=>mapping[k]).filter(v=>v!==undefined&&v!==null&&v!=='');
 if(columns.some(i=>!Number.isInteger(i)||i<0||i>=parsed.headers.length)||new Set(columns).size!==columns.length)fail('Mapea columnas diferentes y existentes.');
 if(!Number.isInteger(mapping.code)||(!Number.isInteger(mapping.title)&&!codeAsTitle))fail('Mapea código y título explícitamente, o declara usar código como título.');
 if(codeAsTitle&&Number.isInteger(mapping.title))fail('Elige título de columna o código como título, no ambos.');
 // Never select a target using only the edited item snapshot. Also retain
 // original title/code claims for collision checks even after a rename/removal.
 const creations=new Map();
 for(const event of Array.isArray(existingHistory)?existingHistory:[]){
  if(event?.type!=='item_added'||typeof event.itemId!=='string')continue;
  if(!creations.has(event.itemId))creations.set(event.itemId,[]);
  creations.get(event.itemId).push(event);
 }
 const origin=i=>{const es=creations.get(i.id),e=es?.length===1?es[0]:null;return e&&Number.isInteger(e.seq)&&e.seq>0&&typeof e.details?.data?.title==='string'&&typeof e.details?.data?.description==='string'?e:null;};
 const missingOriginal=existingItems.some(i=>i.custom===true&&!origin(i));
 const matches=(i,code)=>Boolean(i&&((claimedCode(i)!==undefined&&norm(claimedCode(i))===norm(code))||titleCollision(i,code)));
 const mapped=k=>Number.isInteger(mapping[k]);
 const value=(row,k)=>mapped(k)?(row[mapping[k]]||'').trim():'';
 const counts=new Map();
 parsed.rows.forEach(row=>{const code=norm(value(row,'code'));counts.set(code,(counts.get(code)||0)+1);});
 const results=parsed.rows.map((raw,index)=>{
  const record=index+2,errors=[],warnings=[];
  const code=value(raw,'code'),title=codeAsTitle?code:value(raw,'title'),owner=value(raw,'owner'),revision=value(raw,'revision'),dueDate=value(raw,'dueDate'),status=value(raw,'status');
  if(raw.length!==parsed.headers.length)errors.push('Número de columnas diferente al encabezado.');
  if(raw.some(s=>formula.test(s)))errors.push('Contenido con apariencia de fórmula; no se interpreta ni se importa.');
  if(!txt(code,80)||code.includes(' ·'))errors.push('Código vacío, inseguro o demasiado largo.');
  if(!txt(title,180))errors.push('Título vacío, inseguro o demasiado largo.');
  const displayTitle=codeAsTitle?code:code+' · '+title;
  if(displayTitle.length>180)errors.push('Código + título exceden 180 caracteres.');
  if(!txt(owner,120,true)||!txt(revision,80,true)||!txt(dueDate,10,true)||!validDate(dueDate))errors.push('Responsable, revisión o fecha ISO inválidos.');
  if(!txt(status,80,true))errors.push('Estado original inválido.');
  else if(status&&!knownStatus.has(norm(status)))warnings.push('Estado externo no reconocido; no se importa ningún estado.');
  else if(status)warnings.push('El estado externo solo se conserva como texto; no es evidencia.');
  if(counts.get(norm(code))>1)errors.push('Código duplicado o ambiguo (diferencias solo de mayúsculas).');
  const candidates=existingItems.filter(i=>matches(i,code)||matches(origin(i)?.details?.data,code));
  const candidate=candidates.length===1?candidates[0]:null;
  const original= candidate?origin(candidate):null;
  const originalFields=original?.details?.data;
  const target=repeat&&candidate&&originalFields&&markerCode(originalFields)===code&&exactTitleCode(originalFields,code)&&markerCode(candidate)===code&&candidate.custom===true&&!candidate.archived?candidate:null;
  if(candidates.length&&!target)errors.push(repeat?'Código existente ambiguo, sin vínculo original, marcador cambiado, archivado o diferencia de mayúsculas; resolución manual.':'Código ya presente en expediente; no se sobrescribe ni duplica.');
  const rawDiscipline=value(raw,'discipline');
  const discipline=mapped('discipline')?(lookup(DISCIPLINES,rawDiscipline)||(own(disciplineAliases,rawDiscipline)?disciplineAliases[rawDiscipline]:undefined)):(target?.discipline??defaults.discipline);
  const phase=mapped('phase')?lookup(PHASES,value(raw,'phase')):(target?.phase??defaults.phase);
  const required=mapped('required')?requiredValues[norm(value(raw,'required'))]:(target?.required??defaults.required);
  if(!own(DISCIPLINES,discipline))errors.push('Especialidad sin correspondencia explícita; usa clave, etiqueta o alias confirmado.');
  if(!own(PHASES,phase))errors.push('Fase sin correspondencia explícita; usa clave o etiqueta exacta.');
  if(typeof required!=='boolean')errors.push('Obligatoriedad desconocida.');
  const mapText=Object.entries(mapping).filter(([k,v])=>own(REGISTER_FIELDS,k)&&Number.isInteger(v)).map(([k,v])=>k+':'+(v+1)).join(', ');
  const aliasText=own(disciplineAliases,rawDiscipline)&&mapped('discipline')?' · Alias especialidad: '+rawDiscipline+' → '+discipline:'';
  const description=marker(code)+' Fila lógica '+record+' · Archivo: '+source.name+' · SHA-256: '+source.sha256+' · Columnas: '+mapText+(codeAsTitle?' · Título = código (declarado)':'')+aliasText+(status?' · Estado original (no verificado): '+status:'');
  if(!txt(description,1000))errors.push('Referencia de procedencia demasiado larga.');
  const values=target?{...fields(target),...(mapped('title')?{title:displayTitle}:{}),phase,discipline,required,...(mapped('owner')&&owner?{owner}:{}),...(mapped('revision')&&revision?{revision}:{}),...(mapped('dueDate')&&dueDate?{dueDate}:{})}:{title:displayTitle,description,phase,discipline,required,owner,role:'',revision,dueDate};
  // Description retains the original provenance and any user notes. Every actual edit
  // records the new source SHA, exact stable code and mapping in its v1 event reason.
  const changes=target?editable.filter(k=>target[k]!==values[k]):[];
  const reason=target?'Registro externo actualizado · '+description:'';
  if(target&&changes.length&&!txt(reason,1000))errors.push('Motivo de actualización demasiado largo.');
  const action=errors.length?'conflict':target?(changes.length?'update':'no_change'):'add';
  if(action==='update')warnings.push('La edición invalida revisión/presentación anterior; no se promueve estado externo.');
  if(action==='no_change')warnings.push('Sin cambios en campos declarados; no altera historial ni evidencia.');
  return {record,code,raw:[...raw],errors,warnings,action,targetId:target?.id??null,changes,before:target?fields(target):null,priorStatus:target?.status??null,originalEventSeq:target?original.seq:null,priorEvidence:target?target.evidence.map(e=>({sha256:e.sha256,revision:e.revision,at:e.at})):null,reason:target&&changes.length?reason:null,values:errors.length?null:values};
 });
 const errors=[];
 if(missingOriginal)errors.push('Falta historial original de requisitos personalizados; no se puede comprobar su identidad.');
 if(existingItems.length+results.filter(r=>r.action==='add').length>MAX_ITEMS)errors.push('La importación excede el máximo de requisitos del expediente.');
 return {schema:'cde-register-proposal/v1',source:{...source},headers:[...parsed.headers],mapping:{...mapping},defaults:{...defaults},repeat,codeAsTitle,disciplineAliases:{...disciplineAliases},results,errors};
}
export function approvedRegister(preview,selected,acknowledged,existingItems=[],existingHistory){
 if(!acknowledged||!preview||preview.errors.length||preview.results.some(r=>r.errors.length))fail('Corrige todos los errores y confirma antes de importar.');
 const chosen=new Set(selected);
 const rows=preview.results.filter(r=>chosen.has(r.record));
 if(!rows.length||rows.length!==chosen.size||rows.some(r=>!r.values||!['add','update'].includes(r.action)))fail('Selecciona adiciones o actualizaciones válidas.');
 // Recompute mapping, stable code binding, prior editable fields and status against
 // current dossier, never trust a previously captured target ID or raw proposal.
 const fresh=buildRegisterPreview({parsed:{headers:preview.headers,rows:preview.results.map(r=>r.raw)},source:preview.source,mapping:preview.mapping,defaults:preview.defaults,existingItems,existingHistory,repeat:preview.repeat,codeAsTitle:preview.codeAsTitle,disciplineAliases:preview.disciplineAliases});
 if(fresh.errors.length||fresh.results.some(r=>r.errors.length)||JSON.stringify(rows)!==JSON.stringify(fresh.results.filter(r=>chosen.has(r.record))))fail('El expediente cambió: reconstruye la vista previa.');
 return {values:rows.map(r=>({...r.values})),operations:rows.map(r=>({action:r.action,id:r.targetId,values:{...r.values},reason:r.reason})),provenance:{...fresh,approvedRecords:rows.map(r=>r.record)}};
}
