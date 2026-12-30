import {sha256Bytes} from './dossierModel';
export const GATE_TITLE_PROFILE_SCHEMA='gate-title-fields/v1';
export const GATE_TITLE_POLICY='strict-native-literal/v2';
export const GATE_OUTLINE_POLICY='strict-native-literal-first-outline/v3';
const strictVisibility='strict_native_literal_glyph_font_paint_raster_checks_not_render_proof';
const LIMIT=16*1024;
const keys=['pdf_code_box','pdf_revision_box','pdf_code_prefix','pdf_revision_prefix','dxf_block','dxf_code_tag','dxf_revision_tag'];
const req=(v,msg)=>{if(!v)throw new Error(msg);};
const fields=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.prototype.hasOwnProperty.call(v,x));
const print=(s,n,empty=false)=>typeof s==='string'&&(empty||s.length>0)&&Array.from(s).length<=n&&s===s.trim()&&!/[\p{C}\p{Zl}\p{Zp}]/u.test(s)&&!/[\p{Z}]/u.test(s.replace(/ /g,''));
const box=v=>Array.isArray(v)&&v.length===4&&v.every(x=>typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=1)&&v[0]<v[2]&&v[1]<v[3];
function canonical(v){return Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);}
const digest=v=>sha256Bytes(new TextEncoder().encode(canonical(v)));
export function validateTitleConfig(c){
 req(!c||!Object.prototype.hasOwnProperty.call(c,'pdf_identity_policy'),'El perfil y la interfaz actual sólo admiten política PDF v2 original; no conviertas v3.');
 req(!c||!Object.prototype.hasOwnProperty.call(c,'dxf_selector_policy'),'El perfil y la interfaz actual sólo admiten bloque DXF global; no conviertas selectores por lámina.');
 req(fields(c,keys),'El perfil contiene campos adicionales o no declara los siete campos de viñeta.');
 validateTitleFields(c);
 return JSON.parse(canonical(c));
}
// Shared field-only validation; policy/shape checks remain the caller's responsibility.
export function validateTitleFields(c,perSheet=false){
 const a=c.pdf_code_box,b=c.pdf_revision_box;
 req(box(a)&&box(b),'Cajas PDF normalizadas inválidas.');
 req(Math.min(a[2],b[2])<=Math.max(a[0],b[0])||Math.min(a[3],b[3])<=Math.max(a[1],b[1]),'Las cajas de código y revisión PDF no pueden solaparse.');
 req(print(c.pdf_code_prefix,40,true)&&print(c.pdf_revision_prefix,40,true),'Prefijos PDF no admitidos.');
 req((perSheet?['dxf_code_tag','dxf_revision_tag']:['dxf_block','dxf_code_tag','dxf_revision_tag']).every(k=>print(c[k],80)),'Bloque o tags DXF no admitidos.');
 req(c.dxf_code_tag.toUpperCase().toLowerCase()!==c.dxf_revision_tag.toUpperCase().toLowerCase(),'Los tags CAD de código y revisión deben ser distintos.');
}
export function canExportGateTitleProfile(r){
 return !Object.prototype.hasOwnProperty.call(r?.config||{},'pdf_identity_policy')&&!Object.prototype.hasOwnProperty.call(r?.config||{},'dxf_selector_policy')&&r?.status==='document_metadata_verified'&&r.pdf_identity_policy===GATE_TITLE_POLICY&&Array.isArray(r.sheets)&&r.sheets.length>0&&
  r.counts?.expected===r.sheets.length&&r.counts?.metadata_verified===r.sheets.length&&r.counts?.review_required===0&&r.counts?.unsupported_files===0&&r.counts?.unmapped_pages_layouts===0&&
  r.sheets.every(s=>s.status==='metadata_verified'&&['code','revision'].every(k=>s.evidence?.pdf?.[k]?.status==='observed'&&s.evidence.pdf[k].visibility===strictVisibility&&s.evidence?.dxf?.[k]?.status==='observed'));
}
// Only called with the actual current backend report. A later imported profile
// is a user-provided configuration, not a proof of prior verification/authorship.
export async function exportGateTitleProfile(report){
 req(canExportGateTitleProfile(report),'El control debe estar completo y verificado bajo la política estricta vigente.');
 const body={schema:GATE_TITLE_PROFILE_SCHEMA,pdf_identity_policy:GATE_TITLE_POLICY,config:validateTitleConfig(report.config)};
 return canonical({...body,sha256:await digest(body)});
}
export async function importGateTitleProfile(raw){
 req(typeof raw==='string'&&raw.length<=LIMIT&&new TextEncoder().encode(raw).byteLength<=LIMIT,'Perfil de viñeta vacío o supera 16 KB.');
 let v;try{v=JSON.parse(raw);}catch{throw new Error('El perfil no contiene JSON válido.');}
 req(fields(v,['schema','pdf_identity_policy','config','sha256'])&&v.schema===GATE_TITLE_PROFILE_SCHEMA&&v.pdf_identity_policy===GATE_TITLE_POLICY&&/^[a-f0-9]{64}$/.test(v.sha256||''),'Perfil de viñeta incompatible; no importes recibos, fuentes, vinculaciones ni políticas anteriores.');
 const {sha256,...body}=v;validateTitleConfig(v.config);
 req(canonical(v)===raw.trim()&&await digest(body)===sha256,'La copia del perfil no conserva su formato canónico y SHA-256.');
 return v;
}
