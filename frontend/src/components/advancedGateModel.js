import {parseRegisterCsv} from './registerIntakeModel';
import {buildSheetBinding} from './sheetBindingModel';
import {validateTitleFields} from './gateTitleProfileModel';
import {readFile,sha256Bytes} from './dossierModel';
import {gateLexical} from './agentConfigExport';

export const V2='strict-native-literal/v2', V3='strict-native-literal-first-outline/v3';
export const PER_SHEET='per-sheet-exact/v1';
const STRICT='strict_native_literal_glyph_font_paint_raster_checks_not_render_proof';
const OUTLINE='experimental_first_outline_nonintersecting_not_render_proof';
const WITNESS='experimental-pdf-first-outline-clearance/v1';
const baseColumns=['sheet_id','pdf_file','pdf_page','dxf_file','dxf_layout'];
const columns=perSheet=>perSheet?[...baseColumns,'dxf_block']:baseColumns;
const blockName=s=>typeof s==='string'&&s.trim()===s&&/^[A-Za-z0-9_][A-Za-z0-9_. -]{0,79}$(?![\s\S])/.test(s);
const req=(v,m)=>{if(!v)throw new Error(m||'El recibo no coincide con la configuración avanzada y sus fuentes exactas.');};
const keys=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.prototype.hasOwnProperty.call(v,x));
const canon=v=>Array.isArray(v)?'['+v.map(canon).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canon(v[k])).join(',')+'}':JSON.stringify(v);
const eq=(a,b)=>canon(a)===canon(b);
const hash=/^[a-f0-9]{64}$/;
export function advancedTitleConfig(base,policy,perSheet){
 req(policy===V2||policy===V3,'Política PDF desconocida.');
 req(keys(base,['pdf_code_box','pdf_revision_box','pdf_code_prefix','pdf_revision_prefix','dxf_block','dxf_code_tag','dxf_revision_tag']),'Campos de viñeta no admitidos.');
 // Reuse legacy field validation without exporting/converting a profile.
 const checked={...base};
 validateTitleFields(checked,perSheet);
 if(perSheet){delete checked.dxf_block;checked.dxf_selector_policy=PER_SHEET;}
 if(policy===V3)checked.pdf_identity_policy=V3;
 return checked;
}
export function advancedTemplate(info,perSheet){
 const ids=info?.sheets?.map(s=>s.sheet_id);
 req(Array.isArray(ids)&&ids.length>0&&ids.length<=100&&ids.every(id=>typeof id==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$(?![\s\S])/.test(id)),'Registro no verificable.');
 return columns(perSheet).join(',')+'\n'+ids.map(id=>[id,...columns(perSheet).slice(1).map(()=> '')].join(',')).join('\n')+'\n';
}
export async function readAdvancedBindings(file,info,files,perSheet){
 req(file&&file.size>0&&file.size<=256*1024,'CSV vacío o supera 256 KB.');
 const {headers,rows}=parseRegisterCsv(await readFile(file,true));
 const cols=columns(perSheet);
 req(eq(headers,cols),'Usa exactamente las columnas de la plantilla del modo seleccionado.');
 req(rows.every(r=>r.length===cols.length),'Cada fila debe tener todas las columnas del modo seleccionado.');
 const declared=rows.map(row=>Object.fromEntries(cols.map((c,i)=>[c,row[i]])));
 const byId=Object.fromEntries(declared.map(({sheet_id,...r})=>[sheet_id,r]));
 req(Object.keys(byId).length===declared.length,'Cada lámina debe aparecer una sola vez.');
 buildSheetBinding({info,files,rows:byId});
 if(perSheet)for(const row of declared)req(row.dxf_file?blockName(row.dxf_block):row.dxf_block==='',
  row.sheet_id+': declara bloque DXF literal sin comodines, o vacío si no hay DXF.');
 return declared;
}
const finite=n=>typeof n==='number'&&Number.isFinite(n);
const box=b=>Array.isArray(b)&&b.length===4&&b.every(finite)&&b[0]<b[2]&&b[1]<b[3];
const contains=(a,b,t=0)=>box(a)&&box(b)&&a[0]-t<=b[0]&&a[1]-t<=b[1]&&a[2]+t>=b[2]&&a[3]+t>=b[3];
const sameBox=(a,b)=>box(a)&&box(b)&&a.every((x,i)=>Math.abs(x-b[i])<=.002);
const displayBox=([x0,y0,x1,y1],w,h,rotation)=>({
 0:[x0,y0,x1,y1],90:[w-y1,x0,w-y0,x1],180:[w-x1,h-y1,w-x0,h-y0],270:[y0,h-x1,y1,h-x0]
})[rotation];
const token=v=>typeof v==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$(?![\s\S])/.test(v);
const handle=v=>typeof v==='string'&&/^[0-9A-Fa-f]{1,16}$(?![\s\S])/.test(v);
const printable=v=>typeof v==='string'&&v.length>0&&v.length<=80&&!/[\p{C}\p{Zl}\p{Zp}]/u.test(v);
// Compatibility normalization is only for conservative duplicate rejection.
// Exact source identity comparisons must never equate lookalike characters.
const fold=v=>v.normalize('NFKC').toUpperCase().toLowerCase();
const identity=v=>v.toLowerCase();
const locus=(name,loc)=>JSON.stringify([name,loc]);
const sorted=rows=>rows.map(canon).sort();
function readExpectedRegister(text){
 const {headers,rows}=parseRegisterCsv(text);
 req(['sheet_id','discipline','sheet_revision'].every(k=>headers.includes(k))&&rows.length>0&&rows.length<=100&&rows.every(r=>r.length===headers.length&&r.every(v=>v===v.trim()&&v.length<=250)));
 const out=new Map(),ids=new Set();
 for(const row of rows){
  const v=Object.fromEntries(headers.map((k,i)=>[k,row[i]])),e={sheet_id:v.sheet_id,discipline:v.discipline,revision:v.sheet_revision};
  req(token(e.sheet_id)&&token(e.revision)&&typeof e.discipline==='string'&&e.discipline.length>0&&!ids.has(fold(e.sheet_id)));ids.add(fold(e.sheet_id));
  for(const k of ['pdf_sha256','dxf_sha256'])if(v[k]){req(hash.test(v[k]));e[k]=v[k];}
  out.set(e.sheet_id,e);
 }
 return out;
}
const observedKeys=['status','value','text','bbox_pt','bbox_display_pt','text_bbox_display_pt','visibility'];
function validPdfField(item,pdf,policy,region){
 if(!item||item.status!=='observed')return !!item&&typeof item.status==='string'&&!Object.prototype.hasOwnProperty.call(item,'outline_witness');
 const wpt=pdf.page_width_pt,hpt=pdf.page_height_pt,rot=pdf.page_rotation;
 if(!token(item.value)||!box(item.bbox_pt)||!box(item.bbox_display_pt)||!box(item.text_bbox_display_pt))return false;
 const expected=[region[0]*wpt,region[1]*hpt,region[2]*wpt,region[3]*hpt];
 if(!sameBox(item.bbox_display_pt,expected)||!sameBox(item.text_bbox_display_pt,displayBox(item.bbox_pt,wpt,hpt,rot))||
  !contains(expected,item.text_bbox_display_pt,.002)||!contains([0,0,wpt,hpt],item.text_bbox_display_pt,.002))return false;
 if(item.visibility===STRICT)return keys(item,observedKeys);
 const w=item.outline_witness;
 if(policy!==V3||item.visibility!==OUTLINE||!keys(item,[...observedKeys,'outline_witness'])||
   !keys(w,['schema','stroke_seqno','rectangle_pt','whole_glyph_envelope_pt','width_pt','minimum_edge_clearance_pt','required_clearance_pt','rendered_visibility_proven'])||
   w.schema!==WITNESS||w.stroke_seqno!==0||w.rendered_visibility_proven!==false||rot!==0)return false;
 const r=w.rectangle_pt,g=w.whole_glyph_envelope_pt;
 if(!contains([0,0,wpt,hpt],r)||!contains(r,g)||!contains(g,item.bbox_pt))return false;
 const measured=Math.min(g[0]-r[0],g[1]-r[1],r[2]-g[2],r[3]-g[3]);
 return finite(w.width_pt)&&w.width_pt>=.05&&w.width_pt<=10&&finite(w.minimum_edge_clearance_pt)&&finite(w.required_clearance_pt)&&
  w.minimum_edge_clearance_pt>w.required_clearance_pt&&Math.abs(w.minimum_edge_clearance_pt-measured)<=1e-9&&Math.abs(w.required_clearance_pt-(10*w.width_pt+.5))<=1e-9;
}
function formatProblems(expected,ev,fmt){
 if(ev.status!=='observed_fields')return [ev.status];
 const problems=[];
 for(const [k,wanted] of [['code',expected.sheet_id],['revision',expected.revision]]){
  const field=ev[k];
  if(field.status!=='observed')problems.push(k+'_'+field.status);
  else if(field.value!==wanted)problems.push(k+'_mismatch');
 }
 if(expected[fmt+'_sha256']&&expected[fmt+'_sha256']!==ev.file_sha256)problems.push('file_hash_mismatch');
 return problems;
}
export const isOutlineField=item=>item?.status==='observed'&&item.visibility===OUTLINE;
export async function validateAdvancedReport(r,{config,policy,register,registerInfo,bindings,files,rows,rawReport,guard}){
 const check=()=>req(guard());
 check();
 req(keys(r,['status','pdf_identity_policy','register_sha256','bindings_sha256','bindings_source_base64','config','input_files','artifact_inventory','sheets','counts','unmapped','unsupported','limitations','report_sha256'])&&r.pdf_identity_policy===policy&&eq(r.config,config)&&hash.test(r.report_sha256||'')&&Array.isArray(r.sheets)&&r.sheets.length===rows.length&&
  ['document_metadata_verified','document_metadata_review_required'].includes(r.status)&&Array.isArray(r.unmapped)&&Array.isArray(r.unsupported)&&Array.isArray(r.limitations));
 const lexical=gateLexical(rawReport);
 req(eq(lexical.value,r)&&await sha256Bytes(new TextEncoder().encode(lexical.body))===r.report_sha256);check();
 const c=r.counts;
 req(keys(c,['expected','metadata_verified','review_required','unmapped_pages_layouts','unsupported_files'])&&c.expected===rows.length&&c.metadata_verified===r.sheets.filter(s=>s.status==='metadata_verified').length&&c.review_required===rows.length-c.metadata_verified&&c.unsupported_files===r.unsupported.length&&c.unmapped_pages_layouts===r.unmapped.length&&
  (r.status==='document_metadata_verified')===(c.review_required===0&&c.unsupported_files===0&&c.unmapped_pages_layouts===0));
 req(registerInfo.register_sha256===r.register_sha256&&await sha256Bytes(await readFile(register))===r.register_sha256);check();
 const expectedRows=readExpectedRegister(await readFile(register,true));check();
 req(expectedRows.size===rows.length&&registerInfo.sheets.length===expectedRows.size&&registerInfo.sheets.every(e=>eq(e,expectedRows.get(e.sheet_id))));
 const bytes=new Uint8Array(await readFile(bindings));check();
 req(await sha256Bytes(bytes)===r.bindings_sha256&&typeof r.bindings_source_base64==='string'&&atob(r.bindings_source_base64)===Array.from(bytes,b=>String.fromCharCode(b)).join(''));check();
 const reread=await readAdvancedBindings(bindings,registerInfo,files,config.dxf_selector_policy===PER_SHEET);check();
 req(eq(reread,rows));
 req(Array.isArray(r.input_files)&&r.input_files.length===files.length&&Array.isArray(r.artifact_inventory)&&r.artifact_inventory.length===files.length);
 const sources=new Map(),requiredUnsupported=[];
 for(const file of files){
  const found=r.input_files.filter(x=>x.filename===file.name),matches=r.artifact_inventory.filter(x=>x.filename===file.name);
  req(found.length===1&&keys(found[0],['filename','sha256'])&&await sha256Bytes(await readFile(file))===found[0].sha256);check();
  const inv=matches[0];
  req(matches.length===1&&inv.sha256===found[0].sha256&&inv.format===file.name.split('.').pop().toLowerCase());
  const common=['filename','sha256','format','status'];
  if(inv.status==='unsupported'){req(keys(inv,common));requiredUnsupported.push(found[0]);}
  else{
   req(inv.status==='parsed');
   if(inv.format==='pdf')req(keys(inv,[...common,'page_count'])&&Number.isInteger(inv.page_count)&&inv.page_count>=1&&inv.page_count<=100);
   else req(keys(inv,[...common,'layouts','issued_layouts'])&&Array.isArray(inv.layouts)&&inv.layouts.length>=1&&inv.layouts.length<=101&&inv.layouts.every(printable)&&new Set(inv.layouts.map(fold)).size===inv.layouts.length&&
     Array.isArray(inv.issued_layouts)&&new Set(inv.issued_layouts).size===inv.issued_layouts.length&&inv.issued_layouts.every(l=>typeof l==='string'&&inv.layouts.includes(l)));
  }
  sources.set(file.name,inv);
 }
 const seen=new Set(),pages=new Set(),layouts=new Set(),handles=new Set();
 for(const s of r.sheets){
  req(keys(s,['expected','binding','evidence','issues','status'])&&keys(s.evidence,['pdf','dxf']));
  const sid=s.expected?.sheet_id,row=rows.find(x=>x.sheet_id===sid),expected=expectedRows.get(sid);
  req(expected&&eq(expected,s.expected));
  req(row&&!seen.has(sid)&&eq(s.binding,{...row,pdf_page:row.pdf_page?Number(row.pdf_page):null}));seen.add(sid);
  const problems=[];
  for(const fmt of ['pdf','dxf']){
   const ev=s.evidence[fmt],name=row[fmt+'_file'],loc=fmt==='pdf'?Number(row.pdf_page):row.dxf_layout;
   req(ev&&typeof ev.status==='string'&&ev.status.length>0);
   if(!name)req(eq(ev,{status:'missing_binding'}));
   else{
    const inv=sources.get(name);
    req(inv&&ev.filename===name&&ev.file_sha256===inv.sha256);
    const seenLoc=fmt==='pdf'?pages:layouts,location=locus(name,fmt==='pdf'?loc:identity(loc));
    req(!seenLoc.has(location));seenLoc.add(location);
    if(inv.status==='unsupported')req(ev.status==='unsupported_or_unverified_file');
    else{
     const exists=fmt==='pdf'?loc>=1&&loc<=inv.page_count:inv.layouts.some(l=>identity(l)===identity(loc));
     if(!exists)req(ev.status===(fmt==='pdf'?'missing_page':'missing_layout'));
     else req(!['missing_page','missing_layout','missing_file','missing_binding','unsupported_or_unverified_file'].includes(ev.status));
     if(ev.status==='observed_fields'){
      if(fmt==='pdf'){
       req(keys(ev,['status','page','page_width_pt','page_height_pt','page_rotation','code','revision','filename','file_sha256'])&&ev.page===loc&&[ev.page_width_pt,ev.page_height_pt].every(n=>finite(n)&&n>0&&n<=1e6)&&[0,90,180,270].includes(ev.page_rotation));
       for(const key of ['code','revision']){
        const item=ev[key],prefix=config['pdf_'+key+'_prefix'];
        req(validPdfField(item,ev,policy,config['pdf_'+key+'_box']));
        if(item.status==='observed')req(item.text===(prefix?prefix+' ':'')+item.value);
       }
      }else{
       const block=config.dxf_selector_policy===PER_SHEET?row.dxf_block:config.dxf_block;
       req(keys(ev,['status','layout','block','block_handle','code','revision','filename','file_sha256'])&&ev.layout===loc&&inv.issued_layouts.includes(ev.layout)&&typeof ev.block==='string'&&identity(ev.block)===identity(block)&&handle(ev.block_handle));
       const useHandle=h=>{const k=locus(name,h.toUpperCase());req(!handles.has(k));handles.add(k);};
       useHandle(ev.block_handle);
       for(const k of ['code','revision']){
        const item=ev[k];req(item&&typeof item.status==='string'&&item.status.length>0);
        if(item.status==='observed'){
         req(keys(item,['status','value','text','attribute_handle','tag'])&&token(item.value)&&item.text===item.value&&handle(item.attribute_handle)&&typeof item.tag==='string'&&identity(item.tag)===identity(config['dxf_'+k+'_tag']));
         useHandle(item.attribute_handle);
        }
       }
      }
     }
    }
   }
   if(ev.status!=='observed_fields')req(!['code','revision'].some(k=>ev[k]?.status==='observed'||ev[k]?.outline_witness));
   problems.push(...formatProblems(expected,ev,fmt).map(reason=>({format:fmt,reason})));
  }
  req(eq(s.issues,problems)&&s.status===(problems.length?'review_required':'metadata_verified'));
 }
 const requiredUnmapped=[];
 for(const [name,inv] of sources)if(inv.status==='parsed'){
  if(inv.format==='pdf'){for(let page=1;page<=inv.page_count;page++)if(!pages.has(locus(name,page)))requiredUnmapped.push({filename:name,page});}
  else for(const layout of inv.issued_layouts)if(!layouts.has(locus(name,identity(layout))))requiredUnmapped.push({filename:name,layout});
 }
 req(eq(sorted(r.unmapped),sorted(requiredUnmapped))&&eq(sorted(r.unsupported),sorted(requiredUnsupported)));
 check();
}
