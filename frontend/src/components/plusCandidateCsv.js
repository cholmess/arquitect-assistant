// Strict, bounded local import. Never evaluates formulas or exports user rows.
export const CANDIDATE_CSV_CAP=64*1024;
export const CANDIDATE_CSV_COLUMNS=Object.freeze(['id','label','commune','latitude','longitude','area_m2','availability','zoning_status','asking_land_price_clp','source_status','source_note','source_date']);
export const CANDIDATE_CSV_TEMPLATE=CANDIDATE_CSV_COLUMNS.join(',')+'\n';
const need=(ok,msg)=>{if(!ok)throw new Error(msg);};
const bad='CSV inválido: usa las columnas exactas de la plantilla y valores literales.';
const AVAIL=new Set(['unknown','operator_declared_available','operator_declared_unavailable']);
const ZONING=new Set(['unknown','operator_declared_reviewed_compatible','operator_declared_reviewed_incompatible']);
const fold=s=>s.normalize('NFKC').toLowerCase().replace(/ß/g,'ss').replace(/ς/g,'σ');

// RFC-style quotes/escaped quotes and LF or CRLF; no embedded line breaks or
// blank rows because the declared backend text schema forbids controls.
function records(text){
 const rows=[];let row=[],v='',state='start',ended=false;
 const push=()=>{row.push(v);v='';state='start';need(row.length<=CANDIDATE_CSV_COLUMNS.length,bad);};
 const end=()=>{push();rows.push(row);row=[];need(rows.length<=31,'CSV: máximo 30 candidatos.');ended=true;};
 for(let i=0;i<text.length;i++){
  const c=text[i];ended=false;
  if(state==='quoted'){
   need(c!=='\r'&&c!=='\n',bad);
   if(c==='"')state='closed';else v+=c;
  }else if(state==='closed'&&c==='"'){v+='"';state='quoted';}
  else if(c===',')push();
  else if(c==='\n')end();
  else if(c==='\r'){need(text[i+1]==='\n',bad);i++;end();}
  else if(c==='"'){need(state==='start',bad);state='quoted';}
  else{need(state!=='closed',bad);v+=c;state='plain';}
 }
 need(state!=='quoted',bad);
 if(!ended)end();
 return rows;
}
function literal(raw,max,optional=false){
 if(optional&&raw==='')return;
 need(raw.length>0&&[...raw].length<=max&&raw.trim()===raw&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(raw),bad);
 // No formula evaluation; refuse spreadsheet-formula-like literal text rather
 // than reinterpret it, including fullwidth signs. Signed numeric fields below
 // retain their ordinary decimal meaning. Only a blank template can be exported.
 need(!/^[=+\-@]/.test(raw.normalize('NFKC')), 'CSV: texto con prefijo de fórmula no admitido.');
}
function number(raw,min,max,integer=false,positive=false){
 if(raw==='')return;
 need(raw.length<=64&&(integer?/^(?:0|[1-9][0-9]*)$/:/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$/).test(raw),bad);
 const n=Number(raw);need(Number.isFinite(n)&&n>=min&&n<=max&&(!integer||Number.isSafeInteger(n))&&(!positive||n>0)&&!(n===0&&/[1-9]/.test(raw)),bad);
}
function date(v){
 if(v==='')return;
 need(/^\d{4}-\d{2}-\d{2}$/.test(v),bad);
 const [y,m,d]=v.split('-').map(Number),leap=y%4===0&&(y%100!==0||y%400===0);
 need(y>=1&&m>=1&&m<=12&&d>=1&&d<=[31,leap?29:28,31,30,31,30,31,31,30,31,30,31][m-1],bad);
}
export function parseCandidateCsv(bytes){
 need(bytes instanceof Uint8Array&&bytes.byteLength>0&&bytes.byteLength<=CANDIDATE_CSV_CAP,'CSV: tamaño admitido 1 a 64 KiB.');
 // ignoreBOM=true exposes BOM; no hidden normalization of exact header/bytes.
 let text;try{text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);}catch{throw new Error('CSV: se requiere UTF-8 válido.');}
 need(!text.startsWith('\uFEFF')&&!text.includes('\0'),bad);
 const [header,...rows]=records(text);
 need(header.length===CANDIDATE_CSV_COLUMNS.length&&header.every((v,i)=>v===CANDIDATE_CSV_COLUMNS[i]),bad);
 need(rows.length>=1&&rows.length<=30,'CSV: declara entre 1 y 30 candidatos.');
 const ids=new Set(),labels=new Set();
 return rows.map((values,index)=>{
  try{
   need(values.length===header.length,bad);
   const r=Object.fromEntries(header.map((h,i)=>[h,values[i]]));
   need(/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/.test(r.id),bad);
   literal(r.label,160);literal(r.commune,100,true);literal(r.source_note,500);
   need(r.source_status==='operator_declared','CSV: sólo datos propios declarados (operator_declared); los ejemplos sintéticos no se convierten.');
   need(AVAIL.has(r.availability)&&ZONING.has(r.zoning_status),bad);
   number(r.latitude,-90,90);number(r.longitude,-180,180);
   need((r.latitude==='')===(r.longitude===''),bad);
   number(r.area_m2,0,1e9,false,true);number(r.asking_land_price_clp,0,1e15,true);date(r.source_date);
   const id=fold(r.id),label=fold(r.label);need(!ids.has(id)&&!labels.has(label),'CSV: identificador o nombre duplicado/ambiguo.');
   ids.add(id);labels.add(label);return r;
  }catch(e){throw new Error(`Fila ${index+2}: ${e.message}`);}
 });
}
