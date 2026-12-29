/** Independent readback of the exact, stored-only outer review ZIP.
 * Does not re-open nested closure archives, parse source drawings, or infer
 * authority/approval. A response hash alone is not a member binding. */
import {sha256Bytes} from './dossierModel';

const MIB=1024*1024,MAX_PACKAGE=42*MIB,MAX_MANIFEST=64*1024,MAX_CHECKLIST=8*MIB;
const ROLES=['closure','gate','register','mapping','ledger'];
export const REVIEW_MEMBER_NAMES=[
 'cierre-documental.zip','control-entrega.json','registro-laminas.csv','vinculos-cambio-lamina.csv','expediente-cambio.json',
 'revision-planos.csv','paquete-revision.json',
];
const HASH=/^[a-f0-9]{64}$/;
const invalid=()=>new Error('El inventario, las huellas o la declaración del paquete no coinciden con los archivos exactos de sesión.');
const stale=()=>new Error('La sesión o sus fuentes cambiaron. No se descargó el paquete de revisión.');
function need(ok){if(!ok)throw invalid();}
function keys(v,expected){return !!v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===expected.length&&expected.every(k=>Object.hasOwn(v,k));}
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(v!==null&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 need(v===null||typeof v==='string'||typeof v==='boolean'||Number.isSafeInteger(v));return JSON.stringify(v);
}
const crcTable=Uint32Array.from({length:256},(_,i)=>{let n=i;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n;});
function crc32(bytes){let n=0xffffffff;for(const b of bytes)n=crcTable[(n^b)&255]^(n>>>8);return (n^0xffffffff)>>>0;}
function ascii(bytes){return Array.from(bytes,b=>String.fromCharCode(b)).join('');}
export function storedReviewMembers(raw){
 const bytes=raw instanceof Uint8Array?raw:new Uint8Array(raw);
 need(bytes.byteLength>=22&&bytes.byteLength<=MAX_PACKAGE);
 const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
 const u16=i=>view.getUint16(i,true),u32=i=>view.getUint32(i,true);
 const end=bytes.byteLength-22;
 need(u32(end)===0x06054b50&&u16(end+4)===0&&u16(end+6)===0&&u16(end+8)===7&&u16(end+10)===7&&u16(end+20)===0);
 const directorySize=u32(end+12),directory=u32(end+16);
 need(directorySize<=4096&&directorySize>0&&directory+directorySize===end);
 let central=directory,local=0;const members={};
 for(const name of REVIEW_MEMBER_NAMES){
  need(central+46<=end&&u32(central)===0x02014b50);
  const crc=u32(central+16),compressed=u32(central+20),size=u32(central+24);
  const nl=u16(central+28),el=u16(central+30),cl=u16(central+32);
  need(u16(central+8)===0&&u16(central+10)===0&&u16(central+34)===0&&el===0&&cl===0&&
       compressed===size&&size>0&&size<=MAX_PACKAGE&&u32(central+42)===local&&nl===name.length&&central+46+nl<=end&&
       ascii(bytes.subarray(central+46,central+46+nl))===name);
  need(((u32(central+38)>>>16)&0xf000)===0x8000);
  need(local+30<=directory&&u32(local)===0x04034b50&&u16(local+6)===0&&u16(local+8)===0&&u32(local+14)===crc&&
       u32(local+18)===compressed&&u32(local+22)===size&&u16(local+26)===nl&&u16(local+28)===0);
  const data=local+30+nl;
  need(data+size<=directory&&ascii(bytes.subarray(local+30,data))===name);
  const value=bytes.subarray(data,data+size);need(crc32(value)===crc);members[name]=value;
  local=data+size;central+=46+nl;
 }
 need(local===directory&&central===end);
 return members;
}
function decode(bytes){return new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);}
const FIELDS=['manifest_sha256','canonical_id','field','old','new','unit','roles','role_cell_refs','sheet_id','declared_revision','current_revision','metadata_status','drawing_content_status','pdf_file','pdf_page','pdf_sha256','dxf_file','dxf_layout','dxf_sha256','human_reviewer','human_decision','human_evidence_ref'];
function checklistRows(bytes,ledger,manifestSha){
 need(bytes.length>=3&&bytes.length<=MAX_CHECKLIST&&bytes[0]===0xef&&bytes[1]===0xbb&&bytes[2]===0xbf);
 const text=decode(bytes.subarray(3));need(text.endsWith('\n'));
 let state='start',field='',row=[],rows=[];
 const fieldEnd=()=>{row.push(field);field='';state='start';need(row.length<=FIELDS.length);};
 const rowEnd=()=>{fieldEnd();rows.push(row);need(rows.length<=1101);row=[];};
 for(const c of text){
  if(state==='quoted'){if(c==='"')state='after';else field+=c;continue;}
  if(state==='after'&&c==='"'){field+='"';state='quoted';continue;}
  if(c===','){fieldEnd();continue;}
  if(c==='\n'){rowEnd();continue;}
  need(c!=='\r'&&state!=='after');
  if(c==='"'){need(state==='start');state='quoted';}
  else{field+=c;state='unquoted';}
 }
 need(state==='start'&&row.length===0&&field==='');
 need(rows.length>=2&&rows[0].length===FIELDS.length&&FIELDS.every((k,i)=>rows[0][i]===k));
 need(Array.isArray(ledger.cases)&&ledger.cases.length>=1&&ledger.cases.length<=100);
 const expected=[];
 for(const c of ledger.cases){
  need(Array.isArray(c.sheet_links));
  for(const x of c.sheet_links.length?c.sheet_links:[null]){need(expected.length<1100);expected.push([c.canonical_id,c.field,x?.sheet_id??'',x?.declared_revision??'',x?.current_revision??'',x?.metadata_status??'missing_sheet_mapping']);}
 }
 need(rows.length===expected.length+1);
 rows.slice(1).forEach((r,i)=>{
  need(r.length===FIELDS.length&&r[0]===manifestSha&&r[1]===expected[i][0]&&r[2]===expected[i][1]&&r[8]===expected[i][2]&&
       r[9]===expected[i][3]&&r[10]===expected[i][4]&&r[11]===expected[i][5]&&r[12]==='not_reviewed'&&r.slice(19).every(x=>x===''));
 });
}
export async function verifyReviewArchive(raw,entries,isCurrent){
 const current=()=>{if(!isCurrent())throw stale();};
 current();let members,manifest,ledger,manifestText;
 try{
  members=storedReviewMembers(raw);
  need(members[REVIEW_MEMBER_NAMES[6]].length<=MAX_MANIFEST);
  manifestText=decode(members[REVIEW_MEMBER_NAMES[6]]);manifest=JSON.parse(manifestText);
  ledger=JSON.parse(decode(members[REVIEW_MEMBER_NAMES[4]]));
  need(canonical(manifest)===manifestText);
 }catch(e){throw invalid();}
 const m=manifest,allowed=['schema','status','ledger_declared_status','ledger_manifest_sha256','ledger_file_sha256','ledger_exactly_reproduced','closure_zip_preserved_untouched',
  'gate_source_artifact_members_added','gate_source_artifact_bytes_rechecked','drawing_content_reviewed','receipt_authorship_authenticated','professional_approval','submission_performed',
  'impact_scope_completeness_verified','counts','members','limitations','package_manifest_sha256'];
 need(keys(m,allowed)&&m.schema==='release-review-package/v1'&&m.ledger_declared_status===entries.ledger.declaredStatus&&
  m.status===(m.ledger_declared_status==='blocked'?'documentary_review_blocked':'human_drawing_review_required')&&
  m.ledger_manifest_sha256===entries.ledger.manifestSha256&&m.ledger_file_sha256===entries.ledger.sha256&&
  m.ledger_exactly_reproduced===true&&m.closure_zip_preserved_untouched===true&&
  ['gate_source_artifact_members_added','gate_source_artifact_bytes_rechecked','drawing_content_reviewed','receipt_authorship_authenticated','professional_approval','submission_performed','impact_scope_completeness_verified'].every(k=>m[k]===false)&&
  HASH.test(m.package_manifest_sha256||'')&&Array.isArray(m.members)&&m.members.length===6&&Array.isArray(m.limitations)&&m.limitations.length>0&&m.limitations.every(x=>typeof x==='string'&&x.length>0&&x.length<=2000));
 need(ledger?.schema==='release-case-ledger/v1'&&ledger.status===m.ledger_declared_status&&ledger.manifest_sha256===m.ledger_manifest_sha256&&
  ledger.professional_approval===false&&ledger.gate_pdf_identity_policy==='strict-native-literal/v2'&&ledger.counts?.drawing_content_reviewed===0&&
  ledger.verification_boundaries?.drawing_artifact_bytes_rechecked===false&&ledger.verification_boundaries?.receipt_authorship_authenticated===false&&ledger.verification_boundaries?.impact_scope_completeness_verified===false);
 const bindings={closure:'closure_archive_sha256',gate:'gate_json_sha256',register:'current_register_sha256',mapping:'mapping_csv_sha256'};
 need(Object.keys(bindings).every(k=>ledger.source_bindings?.[bindings[k]]===entries[k].sha256));
 const countKeys=['changes','role_checks','sheet_links','metadata_matched_links','drawing_content_reviewed','blockers'];
 need(keys(m.counts,countKeys)&&keys(ledger.counts,countKeys)&&Object.values(m.counts).every(v=>Number.isSafeInteger(v)&&v>=0)&&countKeys.every(k=>m.counts[k]===ledger.counts[k])&&m.counts.metadata_matched_links<=m.counts.sheet_links&&
      m.counts.changes===ledger.cases?.length&&(m.ledger_declared_status==='blocked'?m.counts.blockers>0:m.counts.blockers===0));
 const {package_manifest_sha256:own,...body}=m;
 current();need(await sha256Bytes(new TextEncoder().encode(canonical(body)))===own);current();
 for(let i=0;i<6;i++){
  const name=REVIEW_MEMBER_NAMES[i],value=members[name],record=m.members[i];
  need(keys(record,['name','bytes','sha256'])&&record.name===name&&record.bytes===value.byteLength&&HASH.test(record.sha256||''));
  if(i<5){const e=entries[ROLES[i]];need(record.bytes===e.bytes&&record.sha256===e.sha256);}
  current();need(await sha256Bytes(value)===record.sha256);current();
 }
 checklistRows(members[REVIEW_MEMBER_NAMES[5]],ledger,m.ledger_manifest_sha256);current();
}
