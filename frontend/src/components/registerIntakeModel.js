// Read-only CDE/contract register intake. Raw CSV is never interpreted as evidence.
import {DISCIPLINES,PHASES,validDate,MAX_ITEMS} from './dossierModel';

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
export function buildRegisterPreview({parsed,source,mapping,defaults,existingItems=[]}){
 if(!parsed||!source||!(/^[a-f0-9]{64}$/.test(source.sha256))||!txt(source.name,255)||!Number.isSafeInteger(source.bytes)||source.bytes<=0||source.bytes>REGISTER_LIMITS.bytes)fail('Origen CSV inválido.');
 const columns=Object.keys(REGISTER_FIELDS).map(k=>mapping[k]).filter(v=>v!==undefined&&v!==null&&v!=='');
 if(columns.some(i=>!Number.isInteger(i)||i<0||i>=parsed.headers.length)||new Set(columns).size!==columns.length)fail('Mapea columnas diferentes y existentes.');
 if(!Number.isInteger(mapping.code)||!Number.isInteger(mapping.title))fail('Mapea código y título explícitamente.');
 const value=(row,k)=>Number.isInteger(mapping[k])?(row[mapping[k]]||'').trim():'';
 const counts=new Map();
 parsed.rows.forEach(row=>{const code=norm(value(row,'code'));counts.set(code,(counts.get(code)||0)+1);});
 const results=parsed.rows.map((raw,index)=>{
  const record=index+2,errors=[],warnings=[];
  const code=value(raw,'code'),title=value(raw,'title'),owner=value(raw,'owner'),revision=value(raw,'revision'),dueDate=value(raw,'dueDate'),status=value(raw,'status');
  if(raw.length!==parsed.headers.length)errors.push('Número de columnas diferente al encabezado.');
  if(raw.some(s=>formula.test(s)))errors.push('Contenido con apariencia de fórmula; no se interpreta ni se importa.');
  if(!txt(code,80)||code.includes(' ·'))errors.push('Código vacío, inseguro o demasiado largo.');
  if(!txt(title,180))errors.push('Título vacío, inseguro o demasiado largo.');
  const displayTitle=code+' · '+title;
  if(displayTitle.length>180)errors.push('Código + título exceden 180 caracteres.');
  if(!txt(owner,120,true)||!txt(revision,80,true)||!txt(dueDate,10,true)||!validDate(dueDate))errors.push('Responsable, revisión o fecha ISO inválidos.');
  if(!txt(status,80,true))errors.push('Estado original inválido.');
  else if(status&&!knownStatus.has(norm(status)))warnings.push('Estado externo no reconocido; no se importa ningún estado.');
  else if(status)warnings.push('El estado externo solo se conserva como texto; no es evidencia.');
  if(counts.get(norm(code))>1)errors.push('Código duplicado o ambiguo (diferencias solo de mayúsculas).');
  if(existingItems.some(i=>i.description?.startsWith(marker(code))||i.title?.toLowerCase().startsWith((code+' · ').toLowerCase())))errors.push('Código ya presente en expediente; no se sobrescribe ni duplica.');
  const discipline=Number.isInteger(mapping.discipline)?lookup(DISCIPLINES,value(raw,'discipline')):defaults.discipline;
  const phase=Number.isInteger(mapping.phase)?lookup(PHASES,value(raw,'phase')):defaults.phase;
  const required=Number.isInteger(mapping.required)?requiredValues[norm(value(raw,'required'))]:defaults.required;
  if(!own(DISCIPLINES,discipline))errors.push('Especialidad sin correspondencia explícita; usa clave o etiqueta exacta.');
  if(!own(PHASES,phase))errors.push('Fase sin correspondencia explícita; usa clave o etiqueta exacta.');
  if(typeof required!=='boolean')errors.push('Obligatoriedad desconocida.');
  const mapText=Object.entries(mapping).filter(([k,v])=>own(REGISTER_FIELDS,k)&&Number.isInteger(v)).map(([k,v])=>k+':'+(v+1)).join(', ');
  const description=marker(code)+' Fila lógica '+record+' · Archivo: '+source.name+' · SHA-256: '+source.sha256+' · Columnas: '+mapText+(status?' · Estado original (no verificado): '+status:'');
  if(!txt(description,1000))errors.push('Referencia de procedencia demasiado larga.');
  return {record,code,raw:[...raw],errors,warnings,values:errors.length?null:{title:displayTitle,description,phase,discipline,required,owner,role:'',revision,dueDate}};
 });
 const errors=[];
 if(existingItems.length+results.length>MAX_ITEMS)errors.push('La importación excede el máximo de requisitos del expediente.');
 return {schema:'cde-register-proposal/v1',source:{...source},headers:[...parsed.headers],mapping:{...mapping},defaults:{...defaults},results,errors};
}
export function approvedRegister(preview,selected,acknowledged,existingItems=[]){
 if(!acknowledged||!preview||preview.errors.length||preview.results.some(r=>r.errors.length))fail('Corrige todos los errores y confirma antes de importar.');
 const chosen=new Set(selected);
 const rows=preview.results.filter(r=>chosen.has(r.record));
 if(!rows.length||rows.length!==chosen.size||rows.some(r=>!r.values))fail('Selecciona requisitos válidos.');
 if(existingItems.length+rows.length>MAX_ITEMS||rows.some(r=>existingItems.some(i=>i.description?.startsWith(marker(r.code))||i.title?.toLowerCase().startsWith((r.code+' · ').toLowerCase()))))fail('El expediente cambió: reconstruye la vista previa.');
 return {values:rows.map(r=>({...r.values})),provenance:{...preview,approvedRecords:rows.map(r=>r.record)}};
}
