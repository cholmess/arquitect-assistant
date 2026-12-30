import {sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
const MAX=2*1024*1024,H=/^[a-f0-9]{64}$/;
const NAMES=['manifest.json','retail-concept.dxf','retail-concept.pdf'];
export const EXPORT_SCHEMA='edivetra-plus-retail-concept-export-request/v1';
const need=(ok)=>{if(!ok)throw new Error('El ZIP conceptual no coincide con el programa vigente o sus huellas exactas.');};
const exact=(o,ks)=>!!o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k));
const eq=(a,b)=>Object.is(a,b)||a&&b&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&eq(a[k],b[k]));
const enc=s=>new TextEncoder().encode(s),dec=b=>new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(b);
const hash=s=>sha256Bytes(enc(s));
// The exact Python canonical bytes retain .0, scientific notation and -0.0.
// Do not regenerate numeric tokens with JS JSON.stringify.
function lexical(bytes){
 const s=dec(bytes),value=parseReleaseJSON(s,MAX);let i=0;
 function readString(){const start=i++;while(i<s.length){const c=s[i++];if(c==='\\'){i++;continue;}if(c==='"'){const raw=s.slice(start,i),value=JSON.parse(raw);need(JSON.stringify(value)===raw);return value;}}need(false);}
 function node(){
  const start=i,fields=new Map(),c=s[i];
  if(c==='{'){i++;let prev;while(s[i]!=='}'){need(s[i]==='"');const k=readString();need((prev===undefined||prev<k)&&s[i++]===':');prev=k;fields.set(k,node());if(s[i]!=='}')need(s[i++]===',');}i++;}
  else if(c==='['){i++;while(s[i]!==']'){node();if(s[i]!==']')need(s[i++]===',');}i++;}
  else if(c==='"')readString();
  else{const re=/(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:e[+-]\d+)?)/y;re.lastIndex=i;const m=re.exec(s);need(m);i=re.lastIndex;
   const token=m[0];if(!['true','false','null'].includes(token)){
    const n=Number(token);need(Number.isFinite(n));
    if(!/[.e]/.test(token))need(Number.isSafeInteger(n)&&String(n)===token);
    else if(Object.is(n,-0))need(token==='-0.0');
    else if(n===0)need(token==='0.0');
    else if(Math.abs(n)<1e-4||Math.abs(n)>=1e16)need(/^-?[1-9](?:\.\d*[1-9])?e[+-](?:0[1-9]|[1-9]\d{1,2})$/.test(token));
    else need(/^-?(?:0|[1-9]\d*)\.(?:0|\d*[1-9])$/.test(token));
   }}
  return {raw:s.slice(start,i),fields};
 }
 const root=node();need(i===s.length);return {value,...root};
}
const field=(n,k)=>{const v=n.fields.get(k);need(v);return v;};
const objectRaw=entries=>'{'+entries.sort(([a],[b])=>a<b?-1:a>b?1:0).map(([k,v])=>JSON.stringify(k)+':'+v).join(',')+'}';
const without=(n,k)=>objectRaw([...n.fields].filter(([name])=>name!==k).map(([name,v])=>[name,v.raw]));
const table=Uint32Array.from({length:256},(_,i)=>{let n=i;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n;});
function crc(b){let n=0xffffffff;for(const x of b)n=table[(n^x)&255]^(n>>>8);return(n^0xffffffff)>>>0;}
async function inflate(data,size,method,current=()=>true){
 need(current());
 if(method===0){need(data.length===size);return data;}
 need(method===8&&typeof DecompressionStream==='function');
 const reader=new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(),out=new Uint8Array(size);let at=0;
 try{for(;;){need(current());const {value,done}=await reader.read();need(current());if(done)break;need(value instanceof Uint8Array&&at+value.length<=size);out.set(value,at);at+=value.length;}need(at===size);return out;}
 finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
const ascii=b=>Array.from(b,x=>String.fromCharCode(x)).join('');
export async function readConceptZip(b,current=()=>true){
 need(current());
 need(b instanceof Uint8Array&&b.length>=22&&b.length<=MAX);
 const d=new DataView(b.buffer,b.byteOffset,b.byteLength),u16=i=>d.getUint16(i,true),u32=i=>d.getUint32(i,true),end=b.length-22;
 need(u32(end)===0x06054b50&&u16(end+4)===0&&u16(end+6)===0&&u16(end+8)===3&&u16(end+10)===3&&u16(end+20)===0);
 const dir=u32(end+16);need(dir+u32(end+12)===end);
 const records=[];let c=dir,total=0;
 for(let i=0;i<3;i++){
  need(c+46<=end&&u32(c)===0x02014b50&&u16(c+8)===0&&u16(c+30)===0&&u16(c+32)===0&&u16(c+34)===0&&[0,0x8000].includes((u32(c+38)>>>16)&0xf000));
  const n=u16(c+28),method=u16(c+10),size=u32(c+24),compressed=u32(c+20),pos=u32(c+42),checksum=u32(c+16);
  need(n>0&&n<=32&&c+46+n<=end&&[0,8].includes(method)&&size>0&&compressed>0);
  const name=ascii(b.subarray(c+46,c+46+n));need(NAMES.includes(name)&&!records.some(r=>r.name===name));
  total+=size;need(total<=MAX&&(name!=='manifest.json'||size<=64*1024));
  records.push({name,n,method,size,compressed,pos,checksum});c+=46+n;
 }
 need(c===end);let cursor=0;const members={};
 for(const r of records.sort((a,b)=>a.pos-b.pos)){
  const {name,n,method,size,compressed,pos,checksum}=r,start=pos+30+n;
  need(pos===cursor&&pos+30<=dir&&start+compressed<=dir&&u32(pos)===0x04034b50&&u16(pos+6)===0&&u16(pos+8)===method&&u32(pos+14)===checksum&&u32(pos+18)===compressed&&u32(pos+22)===size&&u16(pos+26)===n&&u16(pos+28)===0&&ascii(b.subarray(pos+30,start))===name);
  members[name]=await inflate(b.subarray(start,start+compressed),size,method,current);need(crc(members[name])===checksum);cursor=start+compressed;
 }
 need(cursor===dir);return members;
}
export async function boundedResponse(response,current=()=>true){
 const len=response.headers?.get?.('content-length')??null,declared=len===null?null:Number(len);
 if(!(current()&&response.headers?.get?.('content-type')?.split(';')[0]==='application/zip'&&(declared===null||(/^\d+$/.test(len)&&Number.isSafeInteger(declared)&&declared>0&&declared<=MAX)))){
  try{await response.body?.cancel?.();}catch{}need(false);
 }
 const reader=response.body?.getReader();need(reader);
 const chunks=[];let size=0;
 try{for(;;){need(current());const {done,value}=await reader.read();need(current());if(done)break;need(value instanceof Uint8Array);size+=value.byteLength;need(size<=MAX&&(declared===null||size<=declared));chunks.push(value);}need(size>0&&(declared===null||size===declared));const b=new Uint8Array(size);let at=0;for(const x of chunks){b.set(x,at);at+=x.length;}return b;}
 finally{try{await reader.cancel();}catch{}reader.releaseLock();}
}
const LAYERS={parcel:'PLUS_PARCEL',envelope:'PLUS_ENVELOPE',building:'PLUS_BUILDING',unit:'PLUS_UNIT',aisle:'PLUS_AISLE',parking:'PLUS_PARKING'};
const WARNING='EXPERIMENTAL / NO CONSTRUCTIVO / NO GEORREFERENCIADO';
const LIMITATIONS=[
 'Conceptual local metric diagram from operator-declared assumptions only; not a survey, georeferenced parcel, source CAD/BIM or construction drawing.',
 'No design, optimization, parking capacity, access, structure, safety, regulatory/permit check, approval or submission.',
 'PDF page-fit is uniform for display, not an engineering drawing scale. Overlapping boundaries can coincide visually; identification remains in the layer/rectangle inventory.',
 'Tiny inline unit IDs that do not fit legibly are printed in the complete separate rectangle inventory; no rectangle or declared unit is omitted.',
 'Editable DXF model units are metres; writer metadata may vary across exports. Hashes bind these exact emitted bytes, not an authoritative source or signer.',
 'Source status and parent scenario raw SHA are operator declarations. The parent report is not supplied or revalidated here; no source truth or parent authenticity is established.'
];
// Specific generated writer envelope/literal checks, not a general CAD or
// PDF parser or a proof of display/visibility. The trusted local backend
// independently re-reads actual geometry and annotations before returning.
const records=l=>[
 ['PARCELA','parcel',l.site_envelope.rectangles.parcel],
 ['ENVOLVENTE','envelope',l.site_envelope.rectangles.envelope],
 ['HUELLA EDIFICIO','building',l.site_envelope.rectangles.footprint],
 ...l.rectangles.units.map(u=>['U'+String(u.unit_index).padStart(3,'0'),'unit',u]),
 ['BANDA PEATONAL','aisle',l.rectangles.aisle],
 ...(l.rectangles.parking?[['ESTACIONAMIENTO DECLARADO','parking',l.rectangles.parking]]:[])
];
const sourceText=m=>'ORIGEN DECLARADO: '+(m.source_status==='synthetic'?'SINTETICO / NO TERRENO REAL':'DATOS DECLARADOS / NO VERIFICADOS');
const parentText=m=>'ESCENARIO PADRE SHA256 DECLARADO (NO REVALIDADO) '+m.parent_scenario_sha256;
function verifyDxf(raw,l,m){
 // Limit physical lines before decoding/allocating the split table. CRLF
 // counts once; a final LF has no retained empty line.
 const maxLines=100000;let count=0;
 for(let i=0;i<raw.length;i++)if(raw[i]===10)need(++count<=maxLines);
 need(count+(raw.length>0&&raw[raw.length-1]!==10?1:0)<=maxLines);
 const text=dec(raw),lines=text.split(/\r?\n/);if(lines.at(-1)==='')lines.pop();need(lines.length%2===0&&lines.length<=maxLines&&!text.includes('\0'));
 const p=[];for(let i=0;i<lines.length;i+=2){need(/^ *\d{1,4}$/.test(lines[i]));p.push([Number(lines[i]),lines[i+1]]);}
 const sections=p.map((x,i)=>x[0]===0&&x[1]==='SECTION'?i:-1).filter(i=>i>=0);
 need(eq(sections.map(i=>p[i+1]),[[2,'HEADER'],[2,'CLASSES'],[2,'TABLES'],[2,'BLOCKS'],[2,'ENTITIES'],[2,'OBJECTS']])&&eq(p.at(-1),[0,'EOF']));
 const units=p.map((x,i)=>x[0]===9&&x[1]==='$INSUNITS'?i:-1).filter(i=>i>=0);need(units.length===1&&eq(p[units[0]+1],[70,'6']));
 const start=sections[4]+2,end=sections[5]-1;need(eq(p[end],[0,'ENDSEC']));
 const entities=[];for(let i=start;i<end;){need(p[i][0]===0);let j=i+1;while(j<end&&p[j][0]!==0)j++;entities.push(p.slice(i,j));i=j;}
 const rows=records(l),labels=[WARNING,'COORDENADAS LOCALES / METROS','SUPUESTOS SHA256 '+m.assumptions_sha256,sourceText(m),parentText(m)];
 need(entities.length===rows.length*2+labels.length);
 const handles=new Set(),numeric=v=>{need(/^-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(v)&&Number.isFinite(Number(v)));return Number(v);};
 const sides=e=>{need(/^[0-9A-F]+$/.test(e[1][1])&&!handles.has(e[1][1])&&/^[0-9A-F]+$/.test(e[2][1]));handles.add(e[1][1]);};
 const owner=entities[0][2][1];
 const codes=(e,c)=>{need(eq(e.map(x=>x[0]),c));sides(e);need(e[2][1]===owner);};
 rows.forEach(([label,role,r],i)=>{
  const e=entities[i*2],t=entities[i*2+1];codes(e,[0,5,330,100,8,100,90,70,10,20,10,20,10,20,10,20]);
  need(e[0][1]==='LWPOLYLINE'&&e[3][1]==='AcDbEntity'&&e[4][1]===LAYERS[role]&&e[5][1]==='AcDbPolyline'&&e[6][1]==='4'&&e[7][1]==='1'&&eq(e.slice(8).map(x=>numeric(x[1])),[r.x,r.y,r.x+r.width,r.y,r.x+r.width,r.y+r.depth,r.x,r.y+r.depth]));
  codes(t,[0,5,330,100,8,100,10,20,30,40,1,72,11,21,31,100,73]);
  need(t[0][1]==='TEXT'&&t[3][1]==='AcDbEntity'&&t[4][1]==='PLUS_ANNOTATION'&&t[5][1]==='AcDbText'&&numeric(t[6][1])===r.x+r.width/2&&numeric(t[7][1])===r.y+r.depth/2&&numeric(t[8][1])===0&&numeric(t[9][1])>0&&t[10][1]===label&&t[11][1]==='1'&&numeric(t[12][1])===r.x+r.width/2&&numeric(t[13][1])===r.y+r.depth/2&&numeric(t[14][1])===0&&t[15][1]==='AcDbText'&&t[16][1]==='2');
 });
 const parcel=l.site_envelope.rectangles.parcel,h=Math.max(parcel.width,parcel.depth)/120;
 labels.forEach((label,i)=>{const t=entities[rows.length*2+i];codes(t,[0,5,330,100,8,100,10,20,30,40,1,100]);need(t[0][1]==='TEXT'&&t[3][1]==='AcDbEntity'&&t[4][1]==='PLUS_ANNOTATION'&&t[5][1]==='AcDbText'&&numeric(t[6][1])===0&&numeric(t[7][1])===parcel.depth+(i+1)*h*2&&numeric(t[8][1])===0&&numeric(t[9][1])===h&&t[10][1]===label&&t[11][1]==='AcDbText');});
 // Generated layer table records must remain on, unfrozen and unhidden.
 for(const layer of [...Object.values(LAYERS),'PLUS_ANNOTATION']){
  const a=p.slice(sections[2],sections[3]).map((x,i)=>x[0]===0&&x[1]==='LAYER'?i+sections[2]:-1).filter(i=>i>=0);
  const definitions=a.map(i=>{let j=i+1;while(j<p.length&&p[j][0]!==0)j++;return p.slice(i,j);}).filter(e=>e.some(x=>eq(x,[2,layer])));
  need(definitions.length===1);const e=definitions[0];need(e.filter(x=>x[0]===70).length===1&&e.some(x=>eq(x,[70,'0']))&&e.filter(x=>x[0]===62).length===1&&Number(e.find(x=>x[0]===62)[1])>0&&!e.some(x=>eq(x,[290,'0'])));
 }
}
function verifyPdfEnvelope(raw,l){
 const text=new TextDecoder('latin1').decode(raw),pages=1+Math.ceil(records(l).length/46),objects=6+2*pages;
 need(text.startsWith('%PDF-1.3\n')&&text.includes('ReportLab Generated PDF document')&&text.endsWith('%%EOF\n'));
 const end=/startxref\n(\d+)\n%%EOF\n$/.exec(text);need(end);const offset=Number(end[1]);need(Number.isSafeInteger(offset)&&offset>0&&offset<text.length);
 const trailer=text.slice(offset),header='xref\n0 '+(objects+1)+'\n';need(trailer.startsWith(header));
 const lines=trailer.slice(header.length).split('\n');need(lines[0]==='0000000000 65535 f ');
 let previous=0;const offsets=[];
 for(let i=1;i<=objects;i++){const e=/^(\d{10}) 00000 n $/.exec(lines[i]);need(e);const at=Number(e[1]);need(at>previous&&at<offset&&text.startsWith(i+' 0 obj\n',at));offsets.push(at);previous=at;}
 const obj=offsets.map((at,i)=>{const s=text.slice(at,offsets[i+1]??offset);need(s.endsWith('endobj\n'));return s;});
 const tail=lines.slice(objects+1).join('\n');need(tail.startsWith('trailer\n<<\n')&&tail.includes('/Size '+(objects+1)+'\n')&&tail.includes('/Root '+(4+pages)+' 0 R\n')&&!/\/(?:Prev|Encrypt|XRefStm)\b/.test(tail));
 const catalog=obj[3+pages],tree=obj[5+pages];need(catalog.includes('/PageMode /UseNone /Pages '+(6+pages)+' 0 R /Type /Catalog'));
 const kids=Array.from({length:pages},(_,i)=>(4+i)+' 0 R').join(' ');
 need(tree.includes('/Count '+pages+' /Kids [ '+kids+' ] /Type /Pages'));
 for(let i=0;i<pages;i++){
  const p=obj[3+i],contents=7+pages+i,stream=obj[contents-1];
  need(p.includes('/Contents '+contents+' 0 R /MediaBox [ 0 0 1190.551 841.8898 ] /Parent '+(6+pages)+' 0 R /Resources <<')&&p.includes('/Font 1 0 R /ProcSet [ /PDF /Text /ImageB /ImageC /ImageI ]')&&p.includes('/Rotate 0')&&p.includes('/Type /Page')&&!/\/(?:Annots|AA|OpenAction|XObject|Encrypt)\b/.test(p));
  const match=/^\d+ 0 obj\n<<\n\/Filter \[ \/ASCII85Decode \/FlateDecode \] \/Length (\d+)\n>>\nstream\n([!-uz]+~>)endstream\nendobj\n$/.exec(stream);
  need(match&&Number(match[1])===match[2].length);
 }
}
export async function exportScope({geometry,program,layout,layoutBytes,scopeKey}){
 need(layout?.status==='layout_ready'&&layoutBytes instanceof Uint8Array&&layoutBytes.length<=32*1024&&H.test(scopeKey||'')&&await sha256Bytes(layoutBytes)===scopeKey);
 const n=lexical(layoutBytes),v=n.value;
 need(exact(v,['schema','source_status','parent_scenario_sha256','parent_scenario_verified','source_verified','request_sha256','layout'])&&v.schema==='edivetra-plus-retail-layout-report/v1'&&['synthetic','operator_declared'].includes(v.source_status)&&H.test(v.parent_scenario_sha256||'')&&H.test(v.request_sha256||'')&&v.parent_scenario_verified===false&&v.source_verified===false&&eq(v.layout,layout)&&eq(layout.program,program)&&eq(layout.site_envelope.assumptions,geometry));
 const l=field(n,'layout'),assumptions=objectRaw([['site',field(field(l,'site_envelope'),'assumptions').raw],['program',field(l,'program').raw]]);
 return {request:{schema:EXPORT_SCHEMA,source_status:v.source_status,parent_scenario_sha256:v.parent_scenario_sha256,geometry,program},layoutSha:await hash(l.raw),assumptionsSha:await hash(assumptions),assumptions};
}
export async function verifyConceptResponse(response,scope,layout,rawRequestSha,current=()=>true){
 const h=response.headers?.get?.('X-Plus-Report-SHA256'),requestH=response.headers?.get?.('X-Plus-Request-SHA256');need(H.test(h||'')&&requestH===rawRequestSha);
 const bytes=await boundedResponse(response,current);need(await sha256Bytes(bytes)===h&&current());
 const members=await readConceptZip(bytes,current),node=lexical(members['manifest.json']),m=node.value;
 need(exact(m,['schema','status','warning','assumptions','assumptions_sha256','layout_sha256','source_status','parent_scenario_sha256','coordinate_units','coordinate_space','counts','layers','annotation_layer','pdf_display_transform','artifacts','editable_dxf_geometry_reread','pdf_rectangles_reread','source_cad_bim_read','survey_verified','georeferencing_verified','professional_approval','submission_performed','limitations','manifest_sha256']));
 need(m.schema==='plus-retail-concept-drawing/v1'&&m.status==='conceptual_draft_review_required'&&m.warning===WARNING&&m.source_status===scope.request.source_status&&m.parent_scenario_sha256===scope.request.parent_scenario_sha256&&m.coordinate_units==='m'&&m.coordinate_space==='declared_local_not_georeferenced');
 need(field(node,'assumptions').raw===scope.assumptions&&m.assumptions_sha256===scope.assumptionsSha&&m.layout_sha256===scope.layoutSha&&H.test(m.manifest_sha256||'')&&await hash(without(node,'manifest_sha256'))===m.manifest_sha256);
 need(m.editable_dxf_geometry_reread===true&&m.pdf_rectangles_reread===true&&['source_cad_bim_read','survey_verified','georeferencing_verified','professional_approval','submission_performed'].every(k=>m[k]===false));
 const units=layout.rectangles.units.length,parking=Number(layout.rectangles.parking!==null);
 need(eq(m.counts,{rectangles:4+units+parking,units,parking_rectangles:parking})&&eq(m.layers,LAYERS)&&m.annotation_layer==='PLUS_ANNOTATION');
 need(eq(m.limitations,[...layout.site_envelope.limitations,...layout.limitations,...LIMITATIONS]));
 const parcel=layout.site_envelope.rectangles.parcel,W=1190.5511811023623,Ht=841.8897637795277,w=W-100,height=Ht-260,s=Math.min(w/parcel.width,height/parcel.depth);
 need(eq(m.pdf_display_transform,{page_width_pt:W,page_height_pt:Ht,uniform_pt_per_local_m:s,origin_x_pt:50+(w-s*parcel.width)/2,origin_y_pt:75+(height-s*parcel.depth)/2}));
 need(exact(m.artifacts,NAMES.slice(1)));
 for(const name of NAMES.slice(1)){const b=members[name],id=m.artifacts[name];need(exact(id,['bytes','sha256'])&&id.bytes===b.length&&id.sha256===await sha256Bytes(b)&&current());}
 // Literal generated-DXF inventory and classic generated-PDF envelope,
 // not native CAD/PDF rendering/visibility verification.
 verifyDxf(members['retail-concept.dxf'],layout,m);verifyPdfEnvelope(members['retail-concept.pdf'],layout);need(current());
 return {bytes,rawSha:h,manifest:m};
}
