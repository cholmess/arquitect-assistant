import {sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {verifyGeometryArithmetic,verifyEconomicsArithmetic,REPORT_LIMITATIONS} from './plusArithmeticProof';

export const REQUEST_SCHEMA='edivetra-plus-scenario/v1';
export const REPORT_SCHEMA='edivetra-plus-report/v1';
export const MAX_REPORT=32*1024;
export const SITE_FIELDS=['label','latitude','longitude','lot_reference','source_status','source_note','planned_use','availability','zoning_status'];
export const GEOMETRY_FIELDS=['width_m','depth_m','setback_left_m','setback_right_m','setback_front_m','setback_back_m','max_coverage_ratio','max_floor_area_ratio','floors','floor_height_m','max_height_m','target_gross_m2'];
export const SCENARIO_FIELDS=['label','net_leasable_ratio','occupancy_ratio','rent_clp_m2_month','land_cost_clp','build_cost_clp_m2_gross','soft_cost_ratio','contingency_ratio','operating_cost_ratio_of_effective_rent','hurdle_yield_ratio'];
export const SCENARIO_METRICS=['gross_floor_area_m2','net_leasable_area_m2','potential_rent_clp_annual','effective_rent_clp_annual','operating_cost_clp_annual','noi_clp_annual','land_cost_clp','hard_cost_clp','soft_cost_clp','contingency_cost_clp','total_investment_clp','yield_on_cost_ratio','occupancy_hurdle_ratio'];
export const SITE_CHOICES={
 source_status:[['synthetic','Escenario ficticio'],['operator_declared','Datos declarados por operador']],
 planned_use:[['strip_center','Strip center'],['retail_pad','Local / retail pad'],['other','Otro uso declarado']],
 availability:[['unknown','No confirmada'],['operator_declared_available','Disponible según declaración del operador'],['operator_declared_unavailable','No disponible según declaración del operador']],
 zoning_status:[['unknown','No confirmada'],['operator_declared_reviewed','Revisada por el operador (no verificada)'],['operator_declared_incompatible','Incompatible según declaración del operador']]
};
const blanks=keys=>Object.fromEntries(keys.map(k=>[k,'']));
export const emptyFinancial=()=>blanks(SCENARIO_FIELDS);
export const emptyPlusForm=(source='')=>({site:{...blanks(SITE_FIELDS),source_status:source},geometry:blanks(GEOMETRY_FIELDS),financial_scenarios:[emptyFinancial()]});
export function fictionalPlusForm(){
 const base={net_leasable_ratio:'75',occupancy_ratio:'85',rent_clp_m2_month:'12000',land_cost_clp:'450000000',build_cost_clp_m2_gross:'780000',soft_cost_ratio:'12',contingency_ratio:'8',operating_cost_ratio_of_effective_rent:'18',hurdle_yield_ratio:'8'};
 return {
  site:{label:'Strip center ficticio',latitude:'',longitude:'',lot_reference:'SIM-01',source_status:'synthetic',source_note:'Supuestos totalmente inventados para mostrar el cálculo. No corresponden a un terreno, precio o mercado real.',planned_use:'strip_center',availability:'unknown',zoning_status:'unknown'},
  geometry:{width_m:'60',depth_m:'45',setback_left_m:'5',setback_right_m:'5',setback_front_m:'8',setback_back_m:'5',max_coverage_ratio:'55',max_floor_area_ratio:'1.1',floors:'2',floor_height_m:'4',max_height_m:'9',target_gross_m2:'1800'},
  financial_scenarios:[
   {...base,label:'Caso A ficticio',occupancy_ratio:'70',rent_clp_m2_month:'9500',build_cost_clp_m2_gross:'850000'},
   {...base,label:'Caso B ficticio'},
   {...base,label:'Caso C ficticio',occupancy_ratio:'95',rent_clp_m2_month:'14500',build_cost_clp_m2_gross:'720000'}
  ]
 };
}
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const eq=(a,b)=>Object.is(a,b)||a!==null&&b!==null&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&eq(a[k],b[k]));
const validHash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const need=(v,msg='El informe no corresponde a los supuestos exactos o declara un alcance no permitido.')=>{if(!v)throw new Error(msg);};
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const positive=v=>finite(v)&&v>0;
const nonnegative=v=>finite(v)&&v>=0;
const text=(v,label,optional=false,max=500)=>{
 const t=typeof v==='string'?v.trim():'';
 if(optional&&!t)return null;
 need(t.length>0&&t.length<=max&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(t),'Completa '+label+' con texto válido.');
 return t;
};
const num=(v,label,{min=0,max=Number.MAX_SAFE_INTEGER,optional=false,integer=false,strictPositive=false,minPositive=0}={})=>{
 if(optional&&typeof v==='string'&&!v.trim())return null;
 need(typeof v==='string'&&v.trim()&&v===v.trim()&&/^-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(v),'Completa '+label+' con un número válido.');
 const n=Number(v);
 need(finite(n)&&!(n===0&&/[1-9]/.test(v.split(/[eE]/)[0]))&&n>=min&&n<=max&&(minPositive===0||n===0||n>=minPositive)&&(!integer||Number.isSafeInteger(n))&&(!strictPositive||n>0),'Revisa '+label+' (número válido'+(integer?' entero':'')+').');
 return n===0?0:n;
};
const percent=(v,label,optional=false,minPositive=0)=>{const n=num(v,label,{max:100,optional,minPositive});if(n===null)return null;const ratio=n/100;need(n===0||ratio>0,'Revisa '+label+' (valor demasiado pequeño).');return ratio;};
export function plusRequest(form){
 const s=form.site,g=form.geometry;
 const site={label:text(s.label,'nombre del escenario',false,120),latitude:num(s.latitude,'latitud',{min:-90,max:90,optional:true}),longitude:num(s.longitude,'longitud',{min:-180,max:180,optional:true}),lot_reference:text(s.lot_reference,'referencia de terreno',true,120),
  source_status:s.source_status,source_note:text(s.source_note,'origen y vigencia de los datos',false,500),planned_use:s.planned_use,availability:s.availability,zoning_status:s.zoning_status};
 need((site.latitude===null)===(site.longitude===null),'Declara latitud y longitud juntas, o deja ambas vacías.');
 for(const [k,options] of Object.entries(SITE_CHOICES))need(options.some(([v])=>v===site[k]),'Declara '+({source_status:'origen de los datos',planned_use:'uso previsto',availability:'disponibilidad',zoning_status:'estado declarado del uso/normativa'})[k]+'.');
 const geometry={
  width_m:num(g.width_m,'ancho',{min:0.001,max:10000}),depth_m:num(g.depth_m,'fondo',{min:0.001,max:10000}),
  setback_left_m:num(g.setback_left_m,'retiro izquierdo',{max:10000}),setback_right_m:num(g.setback_right_m,'retiro derecho',{max:10000}),
  setback_front_m:num(g.setback_front_m,'retiro frontal',{max:10000}),setback_back_m:num(g.setback_back_m,'retiro posterior',{max:10000}),
  max_coverage_ratio:percent(g.max_coverage_ratio,'cobertura supuesta'),max_floor_area_ratio:num(g.max_floor_area_ratio,'factor máximo de superficie bruta',{max:1000}),
  floors:num(g.floors,'pisos',{min:1,max:200,integer:true}),floor_height_m:num(g.floor_height_m,'altura por piso',{min:0.001,max:1000}),max_height_m:num(g.max_height_m,'altura máxima supuesta',{max:10000}),
  target_gross_m2:num(g.target_gross_m2,'superficie bruta objetivo',{optional:true,max:1e11,strictPositive:true})
 };
 need(Array.isArray(form.financial_scenarios)&&form.financial_scenarios.length>=1&&form.financial_scenarios.length<=3,'Declara entre uno y tres escenarios financieros.');
 const financial_scenarios=form.financial_scenarios.map((a,i)=>{
  const label=text(a.label,'nombre de alternativa '+(i+1),false,80);
  const rate=(k,title)=>num(a[k],title+' · '+label,{max:1e9,minPositive:0.01});
  const pct=(k,title,optional=false)=>percent(a[k],title+' · '+label,optional,0.000001);
  return {label,net_leasable_ratio:pct('net_leasable_ratio','superficie arrendable'),occupancy_ratio:pct('occupancy_ratio','ocupación'),rent_clp_m2_month:rate('rent_clp_m2_month','renta CLP/m²/mes'),land_cost_clp:num(a.land_cost_clp,'costo terreno · '+label,{max:1e15,minPositive:0.01}),build_cost_clp_m2_gross:rate('build_cost_clp_m2_gross','costo directo CLP/m² bruto'),soft_cost_ratio:pct('soft_cost_ratio','costos indirectos'),contingency_ratio:pct('contingency_ratio','contingencia'),operating_cost_ratio_of_effective_rent:pct('operating_cost_ratio_of_effective_rent','gasto operativo'),hurdle_yield_ratio:pct('hurdle_yield_ratio','rendimiento objetivo',true)};
 });
 need(new Set(financial_scenarios.map(x=>x.label.normalize('NFC').toLocaleLowerCase('es'))).size===financial_scenarios.length,'Usa nombres distintos para cada alternativa.');
 return {schema:REQUEST_SCHEMA,site,geometry,financial_scenarios};
}
const RECT=['x','y','width','depth'];
const rect=v=>exact(v,RECT)&&nonnegative(v.x)&&nonnegative(v.y)&&positive(v.width)&&positive(v.depth)&&v.x+v.width>v.x&&v.y+v.depth>v.y;
const inRect=(a,b)=>{
 const eps=1e-8; // Float display coordinates only, not a regulatory/geometric recalculation.
 return a.x>=b.x-eps&&a.y>=b.y-eps&&a.x+a.width<=b.x+b.width+eps&&a.y+a.depth<=b.y+b.depth+eps;
};
const listText=x=>Array.isArray(x)&&x.length<=30&&x.every(v=>typeof v==='string'&&v.length>0&&v.length<=1000);
const GEOMETRY_KEYS=['status','parcel_area_m2','envelope_area_m2','coverage_limit_m2','far_limit_m2','max_gross_floor_area_m2','gross_floor_area_m2','footprint_area_m2','floor_count','building_height_m','rectangles','assumptions','reasons','limitations'];
const ECON_KEYS=['status','currency','scenarios','limitations','reasons'];
const REPORT_KEYS=['schema','status','site','geometry','economics','request_sha256','report_sha256','limitations','reasons','site_evidence','professional_approval','investment_recommendation','zoning_compliance_verified'];
const EVIDENCE_KEYS=['availability_verified','zoning_verified','site_geometry_georeferenced','market_data_verified'];
const ROW_KEYS=['label','status','assumptions',...SCENARIO_METRICS,'occupancy_hurdle_status','reasons'];
export function validatePlusReport(r,request,requestSha){
 need(exact(r,REPORT_KEYS)&&r.schema===REPORT_SCHEMA&&validHash(r.report_sha256)&&r.request_sha256===requestSha&&eq(r.site,request.site)&&['scenario_ready','scenario_blocked'].includes(r.status)&&listText(r.limitations)&&r.limitations.length>0&&listText(r.reasons)&&['professional_approval','investment_recommendation','zoning_compliance_verified'].every(k=>r[k]===false)&&exact(r.site_evidence,EVIDENCE_KEYS)&&EVIDENCE_KEYS.every(k=>r.site_evidence[k]===false));
 const g=r.geometry,q=request.geometry,b=g?.rectangles;
 need(exact(g,GEOMETRY_KEYS)&&eq(g.assumptions,q)&&['scenario_ready','blocked'].includes(g.status)&&g.floor_count===q.floors&&positive(g.building_height_m)&&positive(g.parcel_area_m2)&&['envelope_area_m2','coverage_limit_m2','far_limit_m2','max_gross_floor_area_m2'].every(k=>nonnegative(g[k]))&&listText(g.reasons)&&listText(g.limitations)&&g.limitations.length>0&&exact(b,['parcel','envelope','footprint'])&&rect(b.parcel)&&b.parcel.x===0&&b.parcel.y===0&&b.parcel.width===q.width_m&&b.parcel.depth===q.depth_m&&(b.envelope===null||rect(b.envelope)&&inRect(b.envelope,b.parcel)));
 const ready=g.status==='scenario_ready';
 need(ready?g.reasons.length===0&&positive(g.gross_floor_area_m2)&&positive(g.footprint_area_m2)&&g.gross_floor_area_m2<=g.max_gross_floor_area_m2&&rect(b.footprint)&&b.envelope&&inRect(b.footprint,b.envelope):g.reasons.length>0&&g.gross_floor_area_m2===null&&g.footprint_area_m2===null&&b.footprint===null);
 const e=r.economics;
 need(exact(e,ECON_KEYS)&&e.currency==='CLP'&&['evaluated','partially_blocked','blocked'].includes(e.status)&&Array.isArray(e.scenarios)&&e.scenarios.length===request.financial_scenarios.length&&listText(e.limitations)&&e.limitations.length>0&&listText(e.reasons));
 for(const [i,row] of e.scenarios.entries()){
  const {label,...assumptions}=request.financial_scenarios[i];
  need(exact(row,ROW_KEYS)&&row.label===label&&eq(row.assumptions,assumptions)&&['evaluated','blocked'].includes(row.status)&&['not_requested','feasible','infeasible_under_assumptions','undefined'].includes(row.occupancy_hurdle_status)&&listText(row.reasons));
  need(SCENARIO_METRICS.every(k=>['yield_on_cost_ratio','occupancy_hurdle_ratio'].includes(k)?row[k]===null||nonnegative(row[k]):nonnegative(row[k])&&(!k.includes('_clp')||Number.isSafeInteger(row[k]))));
  if(!ready)need(row.status==='blocked'&&row.gross_floor_area_m2===0);
  if(row.status==='evaluated')need(ready&&positive(row.gross_floor_area_m2)&&positive(row.net_leasable_area_m2)&&positive(row.total_investment_clp)&&row.yield_on_cost_ratio!==null);
 }
 const evaluated=e.scenarios.filter(x=>x.status==='evaluated').length;
 need(e.status===(evaluated===0?'blocked':evaluated===e.scenarios.length?'evaluated':'partially_blocked'));
 const reasons=[...(!ready?['geometry_blocked']:[]),...(!evaluated?['economics_blocked']:[]),...(request.site.availability==='operator_declared_unavailable'?['site_declared_unavailable']:[]),...(request.site.zoning_status==='operator_declared_incompatible'?['site_declared_incompatible']:[])];
 need(r.status===(reasons.length?'scenario_blocked':'scenario_ready')&&eq(r.reasons,reasons)&&eq(r.limitations,REPORT_LIMITATIONS));
 verifyEconomicsArithmetic(e,verifyGeometryArithmetic(g,q),request.financial_scenarios);
 return r;
}
export async function readPlusResponse(response,request,requestSha,current=()=>true){
 const header=response.headers?.get?.('X-Plus-Report-SHA256'),length=response.headers?.get?.('content-length')??null;
 const size=length===null?null:Number(length);
 if(!(validHash(header)&&response.headers?.get?.('content-type')?.split(';')[0]==='application/json'&&(size===null||(/^\d+$/.test(length)&&Number.isSafeInteger(size)&&size>0&&size<=MAX_REPORT)))){
  try{await response.body?.cancel?.();}catch{}throw new Error('Encuadre o huella del informe experimental incorrecto.');
 }
 const reader=response.body?.getReader();need(reader,'Lectura acotada del informe no disponible.');
 const chunks=[];let count=0;
 try{for(;;){need(current(),'Solicitud obsoleta.');const {done,value}=await reader.read();need(current(),'Solicitud obsoleta.');if(done)break;need(value instanceof Uint8Array,'Respuesta binaria inválida.');count+=value.byteLength;need(count<=MAX_REPORT&&(size===null||count<=size),'Informe fuera del límite.');chunks.push(value);}}
 finally{try{await reader.cancel();}catch{}reader.releaseLock();}
 need(count>0&&(size===null||count===size),'Longitud del informe incorrecta.');
 const bytes=new Uint8Array(count);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
 const rawSha=await sha256Bytes(bytes);need(rawSha===header&&current(),'La huella de los bytes del informe no coincide.');
 let raw,r;try{raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);r=parseReleaseJSON(raw,MAX_REPORT);}catch{throw new Error('Informe JSON inválido o ambiguo.');}
 // Remove only the exact canonical report hash member; retain Python's
 // original lexical numbers and UTF-8 for the independently checked digest.
 const field='"report_sha256":"'+r.report_sha256+'",';
 need(validHash(r.report_sha256)&&raw.indexOf(field)>=0&&raw.indexOf(field)===raw.lastIndexOf(field));
 need(await sha256Bytes(new TextEncoder().encode(raw.replace(field,'')))===r.report_sha256&&current(),'Huella interna del informe no coincide.');
 validatePlusReport(r,request,requestSha);
 return {report:r,bytes,rawSha};
}
