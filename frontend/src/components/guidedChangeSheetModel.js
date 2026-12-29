import {readFile,sha256Bytes} from './dossierModel';
const SHA=/^[a-f0-9]{64}$/;
const CHANGE=/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$(?![\s\S])/;
const SHEET=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$(?![\s\S])/;
const LIMITS={closure:16*1024*1024,gate:8*1024*1024,register:256*1024};
const invalid=()=>new Error('Las fuentes o su registro de cambios no coinciden. Vuelve a cargar las evidencias actuales.');
const keys=['closure','gate','register'];
const token=(re,v)=>typeof v==='string'&&re.test(v);
const plain=(v)=>typeof v==='string'&&v.length>0&&v.length<=1000;
export async function sourceProof(files){
 const out={};for(const k of keys){const f=files[k];if(!(f instanceof File)||!f.size||f.size>LIMITS[k])throw invalid();const bytes=await readFile(f);if(bytes.byteLength!==f.size)throw invalid();out[k]=await sha256Bytes(bytes);}
 return out;
}
export function validateGuide(template,register,gate,proof){
 if(!keys.every(k=>SHA.test(proof?.[k]))||template?.closure_archive_sha256!==proof.closure||!SHA.test(template?.receipt_sha256)||register?.register_sha256!==proof.register||gate?.register_sha256!==proof.register||gate?.pdf_identity_policy!=='strict-native-literal/v2'||!SHA.test(gate?.report_sha256)||!['document_metadata_verified','document_metadata_review_required'].includes(gate?.status))throw invalid();
 const changes=template.change_rows,sheets=register.sheets;
 if(!Array.isArray(changes)||changes.length<1||changes.length>100||template.changes!==changes.length||!Array.isArray(sheets)||sheets.length<1||sheets.length>100)throw invalid();
 const ids=new Set(),sheetIds=new Set();
 for(const c of changes){if(!token(CHANGE,c?.canonical_id)||!token(CHANGE,c?.field)||![c.old,c.new,c.unit].every(plain)||c.old===c.new)throw invalid();const k=JSON.stringify([c.canonical_id,c.field]);if(ids.has(k))throw invalid();ids.add(k);}
 const expectedTemplate='canonical_id,field,sheet_id,sheet_revision\n'+changes.map(c=>[c.canonical_id,c.field,'',''].join(',')).join('\n')+'\n';
 if(template.mapping_template_csv!==expectedTemplate)throw invalid();
 for(const s of sheets){if(!token(SHEET,s?.sheet_id)||!token(SHEET,s?.revision)||!plain(s.discipline)||sheetIds.has(s.sheet_id.toLowerCase()))throw invalid();sheetIds.add(s.sheet_id.toLowerCase());}
 return {changes:changes.map(c=>({...c})),sheets:sheets.map(s=>({...s})),proof:{...proof},receiptSha:template.receipt_sha256};
}
export function sameProof(a,b){return keys.every(k=>a?.[k]===b?.[k]);}
export function mappingCSV(guide,choices){
 if(!guide||!Array.isArray(choices)||choices.length!==guide.changes.length)throw invalid();
 const rows=[];
 for(let i=0;i<choices.length;i++){
  const c=guide.changes[i],list=choices[i];if(!Array.isArray(list)||!list.length)throw invalid();
  if(list.length===1&&list[0]==='pending'){rows.push([c.canonical_id,c.field,'','']);continue;}
  const seen=new Set();
  for(const v of list){if(typeof v!=='string'||!(/^(0|[1-9]\d*)$/.test(v))||!guide.sheets[Number(v)]||seen.has(v))throw new Error('Selecciona cada lámina una sola vez o declara el cambio pendiente sin vínculo.');seen.add(v);const s=guide.sheets[Number(v)];rows.push([c.canonical_id,c.field,s.sheet_id,s.revision]);}
 }
 if(rows.length>1000)throw new Error('Máximo 1000 filas de vínculo.');
 // Tokens have no formula prefixes, commas, quotes or whitespace (server-validated exact IDs/revisions).
 if(rows.some(row=>!token(CHANGE,row[0])||!token(CHANGE,row[1])||(row[2]!==''&&!token(SHEET,row[2]))||(row[3]!==''&&!token(SHEET,row[3]))))throw invalid();
 const csv='canonical_id,field,sheet_id,sheet_revision\n'+rows.map(r=>r.join(',')).join('\n')+'\n';
 if(csv.length>256*1024)throw invalid();return csv;
}
