import {sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {emptyPlusForm,emptyFinancial,fictionalPlusForm,SITE_CHOICES,SCENARIO_METRICS} from './plusFeasibilityModel';
import {verifyEconomicsArithmetic,ECON_LIMITATIONS} from './plusArithmeticProof';

export const POLYGON_REQUEST='edivetra-plus-polygon-scenario/v1',POLYGON_REPORT='edivetra-plus-polygon-report/v1';
const MAX_REPORT=512*1024,MAX_INSET_PROOF=2048;
export const POLYGON_FIELDS=['parcel_vertices_m','footprint_vertices_m','setback_m','max_coverage_ratio','max_floor_area_ratio','floors','floor_height_m','max_height_m'];
export const POLYGON_LIMITATIONS=[
 'Escenario conceptual local SI a partir de dos polígonos expresamente declarados; no catastro, georreferenciación, imagen satelital, levantamiento ni CIP.',
 'Vértices de entrada en una cuadrícula exacta de milímetros. Áreas de terreno y huella por fórmula poligonal entera; área de retiro aproximada conservadoramente.',
 'Retiro uniforme euclidiano y margen numérico adicional estricto. No se incluye contacto con el límite interior; pueden rechazarse propuestas factibles cercanas al límite o retiros que dividen la envolvente.',
 'Supuestos de cobertura, constructibilidad, altura y retiro no verificados; no validación OGUC, normativa local, ni reglas de cómputo de superficies.',
 'Huella propuesta idéntica en cada piso declarado, sin sótanos ni exclusiones. No se optimiza, mueve, repara o diseña la geometría. Superficie bruta conceptual no equivale a superficie vendible o útil.',
 'No se diseñan unidades, estacionamientos, circulación, estructura, instalaciones, evacuación ni seguridad. No es aprobación, permiso, certificación, decisión de inversión ni diseño profesional.'
];
const need=(ok,m='El informe poligonal no reproduce exactamente los supuestos o sus límites.')=>{if(!ok)throw new Error(m);};
const keys=(x,ks)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===ks.length&&ks.every(k=>Object.hasOwn(x,k));
const eq=(a,b)=>Object.is(a,b)||a!==null&&b!==null&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&eq(a[k],b[k]));
const finite=n=>typeof n==='number'&&Number.isFinite(n);
const hashOK=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const enc=s=>new TextEncoder().encode(s);
export const serializePolygonRequest=x=>Array.isArray(x)?'['+x.map(serializePolygonRequest).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+serializePolygonRequest(x[k])).join(',')+'}':JSON.stringify(x);
const ten=n=>10n**BigInt(n),abs=n=>n<0n?-n:n;
const gcd=(a,b)=>{a=abs(a);b=abs(b);while(b){const t=a%b;a=b;b=t;}return a||1n;};
function rat(a,b=1n){need(b>0n);const g=gcd(a,b);return [a/g,b/g];}
function decimalText(s){
 need(typeof s==='string'&&s.length<=64&&s===s.trim());
 const m=/^(-?)(?:(\d+)(?:\.(\d*))?|\.(\d+))(?:[eE]([+-]?\d+))?$/.exec(s);need(m,'Número decimal explícito inválido.');
 const f=m[3]??m[4]??'',n=BigInt((m[2]??'0')+f)*(m[1]?-1n:1n),p=Number(m[5]||0)-f.length;need(Number.isSafeInteger(p)&&Math.abs(p)<=340);
 return p>=0?rat(n*ten(p)):rat(n,ten(-p));
}
const decimal=n=>{need(finite(n));return decimalText(String(n));};
const mul=(a,b)=>rat(a[0]*b[0],a[1]*b[1]),cmp=(a,b)=>{const x=a[0]*b[1]-b[0]*a[1];return x===0n?0:x>0n?1:-1;};
const num=a=>Number((a[0]*ten(340)/a[1]).toString()+'e-340');
const view=new DataView(new ArrayBuffer(8));
function down(a){const n=num(a);if(n===0||cmp(decimal(n),a)<=0)return n;view.setFloat64(0,n);view.setBigUint64(0,view.getBigUint64(0)-1n);return view.getFloat64(0);}
function exactInput(s,label,{min=0,max=Number.MAX_SAFE_INTEGER,optional=false,integer=false,ratio=false,minPositive=0}={}){
 if(optional&&typeof s==='string'&&!s.trim())return null;
 let a;try{a=decimalText(s);}catch{throw new Error('Completa '+label+' con un decimal válido.');}
 if(ratio)a=rat(a[0],a[1]*100n);
 const n=num(a);need(finite(n)&&cmp(decimal(n),a)===0&&n>=min&&n<=max&&(!integer||Number.isSafeInteger(n))&&(n===0||n>=minPositive),'Revisa la precisión y el rango de '+label+'.');
 return n===0?0:n;
}
function mmText(s,label,nonnegative=false){
 let a;try{a=decimalText(s.trim());}catch{throw new Error(label+': usa coordenadas decimales con punto, una pareja X,Y por línea.');}
 const mm=mul(a,[1000n,1n]);need(mm[1]===1n&&abs(mm[0])<=10000000n&&(!nonnegative||mm[0]>=0n),label+': se requiere cuadrícula exacta de 1 mm y coordenadas entre -10.000 y 10.000 m.');return mm[0];
}
const numericMm=n=>{const a=mul(decimal(n),[1000n,1n]);need(a[1]===1n&&abs(a[0])<=10000000n);return a[0];};
const twice=pts=>pts.reduce((sum,p,i)=>{const q=pts[(i+1)%pts.length];return sum+p[0]*q[1]-p[1]*q[0];},0n);
const comparePoint=(a,b)=>a[0]===b[0]?(a[1]===b[1]?0:a[1]<b[1]?-1:1):a[0]<b[0]?-1:1;
function normalRing(pts){
 need(pts.length>=3&&new Set(pts.map(p=>p.join(','))).size===pts.length&&twice(pts)!==0n,'Polígono con área nula, vértices repetidos o cierre duplicado.');
 let p=twice(pts)<0n?[...pts].reverse():[...pts],i=0;for(let j=1;j<p.length;j++)if(comparePoint(p[j],p[i])<0)i=j;
 return [...p.slice(i),...p.slice(0,i)];
}
const diff=(a,b)=>[a[0]-b[0],a[1]-b[1]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1],cross=(a,b)=>a[0]*b[1]-a[1]*b[0],orient=(a,b,c)=>cross(diff(b,a),diff(c,a));
const min=(a,b)=>a<b?a:b,max=(a,b)=>a>b?a:b;
const edge=(a,b)=>({a,b,x0:min(a[0],b[0]),x1:max(a[0],b[0]),y0:min(a[1],b[1]),y1:max(a[1],b[1])});
const edges=pts=>pts.map((p,i)=>edge(p,pts[(i+1)%pts.length]));
const on=(a,b,p)=>orient(a,b,p)===0n&&min(a[0],b[0])<=p[0]&&p[0]<=max(a[0],b[0])&&min(a[1],b[1])<=p[1]&&p[1]<=max(a[1],b[1]);
function intercept(e,f){
 if(e.x1<f.x0||f.x1<e.x0||e.y1<f.y0||f.y1<e.y0)return false;
 const a=orient(e.a,e.b,f.a),b=orient(e.a,e.b,f.b),c=orient(f.a,f.b,e.a),d=orient(f.a,f.b,e.b);
 return a===0n&&on(e.a,e.b,f.a)||b===0n&&on(e.a,e.b,f.b)||c===0n&&on(f.a,f.b,e.a)||d===0n&&on(f.a,f.b,e.b)||(a>0n&&b<0n||a<0n&&b>0n)&&(c>0n&&d<0n||c<0n&&d>0n);
}
function pointDistanceSquared(p,e){
 const ab=diff(e.b,e.a),ap=diff(p,e.a),l=dot(ab,ab),t=dot(ap,ab);need(l>0n);
 if(t<=0n)return [dot(ap,ap),1n];if(t>=l){const bp=diff(p,e.b);return [dot(bp,bp),1n];}
 const c=cross(ab,ap);return [c*c,l];
}
function withinDistance(p,e,limit){
 // Exact comparison; bbox guard avoids expensive rationals for distant edges.
 if(p[0]<e.x0-limit||p[0]>e.x1+limit||p[1]<e.y0-limit||p[1]>e.y1+limit)return false;
 const [n,d]=pointDistanceSquared(p,e);return n<limit*limit*d;
}
function simple(pts,clearance=0n){
 const es=edges(pts),n=pts.length;
 for(let i=0;i<n;i++){const prev=pts[(i+n-1)%n],p=pts[i],next=pts[(i+1)%n];
  need(orient(prev,p,next)!==0n||dot(diff(p,prev),diff(next,p))>0n,'Polígono con aristas adyacentes superpuestas.');
  for(let j=i+1;j<n;j++)if(j!==i+1&&!(i===0&&j===n-1))need(!intercept(es[i],es[j]),'Polígono con aristas que se cruzan.');
  if(clearance>0n)for(let j=0;j<n;j++)if(j!==i&&j!==(i+n-1)%n)need(!withinDistance(p,es[j],clearance),'Polígono casi degenerado: separación mínima de 1 mm.');
 }
 return es;
}
function pointInside(p,es){
 let winding=0;for(const e of es){if(on(e.a,e.b,p))return false;const o=orient(e.a,e.b,p);if(e.a[1]<=p[1]&&e.b[1]>p[1]&&o>0n)winding++;if(e.a[1]>p[1]&&e.b[1]<=p[1]&&o<0n)winding--;}
 return winding!==0;
}
function insideGuard(outer,inner,guard){
 const a=edges(outer),b=edges(inner);
 if(!inner.every(p=>pointInside(p,a)))return false;
 for(const e of a)for(const f of b)if(intercept(e,f))return false;
 if(guard>0n){for(const p of inner)for(const e of a)if(withinDistance(p,e,guard))return false;for(const p of outer)for(const e of b)if(withinDistance(p,e,guard))return false;}
 return true;
}
export function parseVertexText(s,label){
 need(typeof s==='string'&&s.length<=6400,label+': demasiado texto.');
 const lines=s.trim().split(/\r?\n/);need(lines.length>=3&&lines.length<=100,label+': declara 3–100 vértices, sin repetir el primero al final.');
 const mm=lines.map(line=>{const p=line.split(',');need(p.length===2,label+': escribe X,Y por línea, punto para decimales.');return p.map(x=>mmText(x,label));});
 const canonical=normalRing(mm);simple(canonical,1n);
 // Keep the actual declared order in the request. Only canonical output is
 // checked modulo cyclic rotation and reversal; no repair or simplification.
 return mm.map(p=>p.map(n=>Number(n)/1000));
}
const blankGeometry=()=>Object.fromEntries(POLYGON_FIELDS.map(k=>[k,'']));
export const emptyPolygonForm=(source='')=>({...emptyPlusForm(source),geometry:blankGeometry()});
export function fictionalPolygonForm(){
 const base=fictionalPlusForm();
 return {...base,site:{...base.site,label:'Parcela poligonal ficticia',lot_reference:'POL-SIM',source_note:'Polígonos y cifras inventados, sin terreno real ni georreferenciación.'},geometry:{parcel_vertices_m:'0,0\n60,0\n60,45\n35,45\n35,35\n0,35',footprint_vertices_m:'8,8\n42,8\n42,26\n8,26',setback_m:'5',max_coverage_ratio:'55',max_floor_area_ratio:'1.1',floors:'2',floor_height_m:'4',max_height_m:'9'}};
}
export {emptyFinancial};
const txt=(s,label,n,optional=false)=>{const t=typeof s==='string'?s.trim():'';if(optional&&!t)return null;need(t.length>0&&t.length<=n&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(t),'Completa '+label+' con texto válido.');return t;};
export function polygonRequest(form){
 const s=form.site,g=form.geometry;
 const site={label:txt(s.label,'nombre del escenario',120),latitude:exactInput(s.latitude,'latitud',{min:-90,max:90,optional:true}),longitude:exactInput(s.longitude,'longitud',{min:-180,max:180,optional:true}),lot_reference:txt(s.lot_reference,'referencia',120,true),source_status:s.source_status,source_note:txt(s.source_note,'origen y vigencia',500),planned_use:s.planned_use,availability:s.availability,zoning_status:s.zoning_status};
 need((site.latitude===null)===(site.longitude===null),'Declara ambas coordenadas de referencia o ninguna.');
 for(const [k,options] of Object.entries(SITE_CHOICES))need(options.some(([v])=>v===site[k]),'Completa la declaración de sitio: '+k+'.');
 const geometry={parcel_vertices_m:parseVertexText(g.parcel_vertices_m,'Parcela'),footprint_vertices_m:parseVertexText(g.footprint_vertices_m,'Huella propuesta'),setback_m:Number(mmText(g.setback_m,'Retiro uniforme',true))/1000,max_coverage_ratio:exactInput(g.max_coverage_ratio,'cobertura máxima (%)',{max:1,ratio:true}),max_floor_area_ratio:exactInput(g.max_floor_area_ratio,'factor bruto máximo',{max:1000}),floors:exactInput(g.floors,'pisos',{min:1,max:200,integer:true}),floor_height_m:exactInput(g.floor_height_m,'altura por piso',{min:.001,max:1000}),max_height_m:exactInput(g.max_height_m,'altura máxima',{max:10000})};
 need(Array.isArray(form.financial_scenarios)&&form.financial_scenarios.length>=1&&form.financial_scenarios.length<=3,'Declara entre una y tres alternativas económicas.');
 const financial_scenarios=form.financial_scenarios.map((a,i)=>{
  const label=txt(a.label,'nombre de alternativa '+(i+1),80),rate=(k,title)=>exactInput(a[k],title+' · '+label,{max:1e9,minPositive:.01}),pct=(k,title,optional=false)=>exactInput(a[k],title+' · '+label,{max:1,ratio:true,optional,minPositive:1e-8});
  return {label,net_leasable_ratio:pct('net_leasable_ratio','superficie arrendable (%)'),occupancy_ratio:pct('occupancy_ratio','ocupación (%)'),rent_clp_m2_month:rate('rent_clp_m2_month','renta'),land_cost_clp:exactInput(a.land_cost_clp,'costo terreno · '+label,{max:1e15,minPositive:.01}),build_cost_clp_m2_gross:rate('build_cost_clp_m2_gross','obra directa'),soft_cost_ratio:pct('soft_cost_ratio','indirectos (%)'),contingency_ratio:pct('contingency_ratio','contingencia (%)'),operating_cost_ratio_of_effective_rent:pct('operating_cost_ratio_of_effective_rent','gasto operativo (%)'),hurdle_yield_ratio:pct('hurdle_yield_ratio','rendimiento objetivo (%)',true)};
 });
 need(new Set(financial_scenarios.map(x=>x.label.normalize('NFC').toLocaleLowerCase('es'))).size===financial_scenarios.length,'Usa nombres distintos en cada alternativa.');
 return {schema:POLYGON_REQUEST,site,geometry,financial_scenarios};
}
const MM_HUNDREDTH=100n;
const INSET_SCALE=ten(30);
function insetPoint(p){
 need(Array.isArray(p)&&p.length===2&&p.every(x=>finite(x)&&Math.abs(x)<=10000),'Vértice de envolvente no verificable.');
 return p.map(x=>{const a=decimal(x);need((a[0]*INSET_SCALE)%a[1]===0n,'La precisión de la envolvente excede la comprobación local.');return a[0]*INSET_SCALE/a[1];});
}
function verifyInset(raw,area,parcel,footprint,setback){
 need(Array.isArray(raw)&&raw.length>=3&&raw.length<=MAX_INSET_PROOF,'La envolvente conservadora excede el límite de verificación geométrica local (2048 vértices); no se presenta como válida.');
 const p=raw.map(insetPoint),normal=normalRing(p);need(eq(normal,p),'La envolvente no conserva el anillo canónico.');
 simple(p);
 const orig=parcel.map(x=>x.map(n=>n*(INSET_SCALE/1000n))),prop=footprint.map(x=>x.map(n=>n*(INSET_SCALE/1000n)));
 const guard=INSET_SCALE/100000n,setbackScaled=setback*(INSET_SCALE/1000n)+guard;
 need(insideGuard(orig,p,setbackScaled),'La envolvente informada no queda estrictamente dentro del retiro declarado.');
 // The server's GEOS area of the non-grid inset is a floating-point
 // approximation, not the exact requested area/coverage basis. Bound its
 // displayed number against independent rational shoelace; do not draw it.
 const approx=num(rat(abs(twice(p)),2n*INSET_SCALE*INSET_SCALE));
 need(finite(area)&&area>0&&approx>0&&Math.abs(area-approx)<=Math.max(1e-7,approx*1e-10),'Área aproximada de la envolvente incoherente.');
 return insideGuard(p,prop,guard);
}
const GEO_KEYS=['schema','status','parcel_area_m2','proposed_footprint_area_m2','proposed_gross_floor_area_m2','coverage_limit_m2','far_limit_m2','conservative_envelope_area_m2','gross_floor_area_m2','footprint_area_m2','floor_count','building_height_m','polygons','assumptions','exact_twice_area_mm2','geometry_precision','reasons','limitations'];
const INSET_REASONS=['setback_leaves_no_conservative_envelope','split_or_holed_inset_not_supported','conservative_inset_not_verified','serialized_inset_not_verified'];
export function verifyPolygonGeometry(g,q){
 need(keys(g,GEO_KEYS)&&g.schema==='plus-local-polygon-envelope/v1'&&['scenario_ready','blocked'].includes(g.status)&&eq(g.limitations,POLYGON_LIMITATIONS)&&keys(g.polygons,['parcel','proposed_footprint','conservative_envelope','accepted_footprint']));
 const ring=v=>{need(Array.isArray(v)&&v.length>=3&&v.length<=100&&v.every(p=>Array.isArray(p)&&p.length===2));const p=normalRing(v.map(a=>a.map(numericMm)));simple(p,1n);return p;};
 const a=ring(q.parcel_vertices_m),b=ring(q.footprint_vertices_m),av=a.map(p=>p.map(n=>Number(n)/1000)),bv=b.map(p=>p.map(n=>Number(n)/1000));
 need(eq(g.polygons.parcel,av)&&eq(g.polygons.proposed_footprint,bv)&&eq(g.assumptions,{...q,parcel_vertices_m:av,footprint_vertices_m:bv}),'El informe cambió o reparó vértices declarados.');
 const A=abs(twice(a)),B=abs(twice(b)),G=B*BigInt(q.floors),parcel=rat(A,2000000n),foot=rat(B,2000000n),gross=rat(G,2000000n);
 const cov=mul(parcel,decimal(q.max_coverage_ratio)),far=mul(parcel,decimal(q.max_floor_area_ratio)),height=mul(decimal(q.floor_height_m),[BigInt(q.floors),1n]);
 need(eq(g.exact_twice_area_mm2,{parcel:String(A),proposed_footprint:String(B),proposed_gross:String(G)})&&g.parcel_area_m2===num(parcel)&&g.proposed_footprint_area_m2===num(foot)&&g.proposed_gross_floor_area_m2===num(gross)&&g.coverage_limit_m2===down(cov)&&g.far_limit_m2===down(far)&&g.floor_count===q.floors&&g.building_height_m===num(height),'Superficies, cobertura, factor bruto o altura no reproducen el cálculo decimal.');
 const precision=g.geometry_precision;
 need(keys(precision,['input_grid_m','strict_boundary_guard_m','buffer_radius_multiplier'])&&precision.input_grid_m===.001&&precision.strict_boundary_guard_m===.00001&&finite(precision.buffer_radius_multiplier)&&Math.abs(precision.buffer_radius_multiplier-1/Math.cos(Math.PI/64))<=Number.EPSILON*2);
 const setbacks=numericMm(q.setback_m);need(setbacks>=0n&&Array.isArray(g.reasons)&&new Set(g.reasons).size===g.reasons.length);
 const reasons=[];let insetAccept=false;
 if(g.polygons.conservative_envelope===null){
  need(g.conservative_envelope_area_m2===null&&INSET_REASONS.includes(g.reasons[0]),'No hay prueba de envolvente conservadora y bloqueo explícito.');reasons.push(g.reasons[0]);
 }else{
  insetAccept=verifyInset(g.polygons.conservative_envelope,g.conservative_envelope_area_m2,a,b,setbacks);
  need(g.conservative_envelope_area_m2<=g.parcel_area_m2,'Envolvente excede área declarada.');
 }
 if(cmp(foot,cov)>0)reasons.push('declared_footprint_exceeds_coverage');
 if(cmp(gross,far)>0)reasons.push('declared_gross_exceeds_floor_area_ratio');
 if(cmp(height,decimal(q.max_height_m))>0)reasons.push('declared_floors_exceed_height');
 const a100=a.map(p=>p.map(n=>n*MM_HUNDREDTH)),b100=b.map(p=>p.map(n=>n*MM_HUNDREDTH));
 const inside=insideGuard(a100,b100,setbacks*MM_HUNDREDTH+1n);
 if(!inside)reasons.push('footprint_outside_or_touching_setback');
 else if(g.polygons.conservative_envelope!==null&&!insetAccept)reasons.push('footprint_outside_or_touching_conservative_inset');
 // A GEOS numerical abstention can only block, never make a scenario ready.
 const exceptional=g.reasons.includes('footprint_containment_not_verified');
 if(exceptional){
  const base=reasons.filter(x=>!['footprint_outside_or_touching_setback','footprint_outside_or_touching_conservative_inset'].includes(x));
  need(eq(g.reasons,[...base,'footprint_containment_not_verified'])&&g.status==='blocked','Bloqueo de contención incoherente.');
 }else need(eq(g.reasons,reasons),'Motivos de bloqueo no reproducibles con los polígonos y límites declarados.');
 const ready=!exceptional&&reasons.length===0;
 need(g.status===(ready?'scenario_ready':'blocked')&&(ready?eq(g.polygons.accepted_footprint,bv)&&g.footprint_area_m2===num(foot)&&g.gross_floor_area_m2===num(gross):g.polygons.accepted_footprint===null&&g.footprint_area_m2===null&&g.gross_floor_area_m2===null),'Huella aceptada no corresponde exactamente a la propuesta o al bloqueo.');
 return ready?g.gross_floor_area_m2:0;
}
const REPORT_KEYS=['schema','status','site','geometry','economics','request_sha256','report_sha256','limitations','reasons','site_evidence','professional_approval','investment_recommendation','zoning_compliance_verified'];
const EVIDENCE=['availability_verified','zoning_verified','site_geometry_georeferenced','market_data_verified'],ECON_KEYS=['status','currency','scenarios','limitations','reasons'];
const ROW_KEYS=['label','status','assumptions',...SCENARIO_METRICS,'occupancy_hurdle_status','reasons'];
// The polygon wrapper uses a separate explicit limitation set; retain
// exact wording rather than accepting fabricated authority or site claims.
export const POLYGON_REPORT_LIMITATIONS=[
 'Factibilidad poligonal conceptual experimental a partir de geometría local, restricciones y precios declarados; no se verificó un predio, titularidad, disponibilidad, CIP, planificación territorial u OGUC.',
 'No usa satélite, mapa, demanda, competencia, tráfico, arriendos ni ventas observadas. Las coordenadas declaradas son referencia y no georreferencian los polígonos.',
 'Los cálculos de cabida y económicos son escenarios, no pronósticos, avalúo, recomendación de inversión ni diseño técnico. Requieren fuentes autorizadas y revisión profesional.',
 'No genera permisos, planos de construcción ni aprobación; no crea proyectos ni persiste datos. La relación posterior con un expediente debe ser explícitamente decidida.'
];
const textArray=x=>Array.isArray(x)&&x.length<=30&&x.every(t=>typeof t==='string'&&t.length>0&&t.length<=1000);
export function validatePolygonReport(r,request,requestSha){
 need(keys(r,REPORT_KEYS)&&r.schema===POLYGON_REPORT&&hashOK(r.report_sha256)&&r.request_sha256===requestSha&&hashOK(requestSha)&&eq(r.site,request.site)&&['scenario_ready','scenario_blocked'].includes(r.status)&&eq(r.limitations,POLYGON_REPORT_LIMITATIONS)&&textArray(r.reasons)&&keys(r.site_evidence,EVIDENCE)&&EVIDENCE.every(k=>r.site_evidence[k]===false)&&['professional_approval','investment_recommendation','zoning_compliance_verified'].every(k=>r[k]===false));
 const gross=verifyPolygonGeometry(r.geometry,request.geometry),geoReady=r.geometry.status==='scenario_ready',e=r.economics;
 need(keys(e,ECON_KEYS)&&e.currency==='CLP'&&['evaluated','partially_blocked','blocked'].includes(e.status)&&eq(e.limitations,ECON_LIMITATIONS)&&textArray(e.reasons)&&Array.isArray(e.scenarios)&&e.scenarios.length===request.financial_scenarios.length);
 for(const [i,row] of e.scenarios.entries()){
  const {label,...assumptions}=request.financial_scenarios[i];
  need(keys(row,ROW_KEYS)&&row.label===label&&eq(row.assumptions,assumptions)&&['evaluated','blocked'].includes(row.status)&&['not_requested','feasible','infeasible_under_assumptions','undefined'].includes(row.occupancy_hurdle_status)&&textArray(row.reasons));
  need(SCENARIO_METRICS.every(k=>['yield_on_cost_ratio','occupancy_hurdle_ratio'].includes(k)?row[k]===null||finite(row[k])&&row[k]>=0:finite(row[k])&&row[k]>=0&&(!k.includes('_clp')||Number.isSafeInteger(row[k]))));
  if(!geoReady)need(row.status==='blocked'&&row.gross_floor_area_m2===0);
 }
 verifyEconomicsArithmetic(e,gross,request.financial_scenarios);
 const n=e.scenarios.filter(x=>x.status==='evaluated').length,reasons=[...(!geoReady?['geometry_blocked']:[]),...(!n?['economics_blocked']:[]),...(request.site.availability==='operator_declared_unavailable'?['site_declared_unavailable']:[]),...(request.site.zoning_status==='operator_declared_incompatible'?['site_declared_incompatible']:[])];
 need(r.status===(reasons.length?'scenario_blocked':'scenario_ready')&&eq(r.reasons,reasons));
 return r;
}
function lexical(raw){
 const value=parseReleaseJSON(raw,MAX_REPORT);let i=0;const fields=new Map();
 const compare=(a,b)=>{const x=Array.from(a,c=>c.codePointAt(0)),y=Array.from(b,c=>c.codePointAt(0));for(let j=0;j<Math.min(x.length,y.length);j++)if(x[j]!==y[j])return x[j]-y[j];return x.length-y.length;};
 function quoted(){const start=i++;while(i<raw.length){const c=raw[i++];if(c==='\\'){i++;continue;}if(c==='"'){const s=JSON.parse(raw.slice(start,i));need(JSON.stringify(s)===raw.slice(start,i));return s;}}throw Error('Cadena incompleta.');}
 function node(depth=0){need(depth<=32);const start=i,c=raw[i];
  if(c==='{'){i++;let prev;while(raw[i]!=='}'){need(raw[i]==='"');const k=quoted();need((prev===undefined||compare(prev,k)<0)&&raw[i++]===':');prev=k;const s=node(depth+1);if(depth===0)fields.set(k,s);if(raw[i]!=='}')need(raw[i++]===',');}i++;}
  else if(c==='['){i++;while(raw[i]!==']'){node(depth+1);if(raw[i]!==']')need(raw[i++]===',');}i++;}
  else if(c==='"')quoted();
  else{const re=/(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:e[+-]\d+)?)/y;re.lastIndex=i;const m=re.exec(raw);need(m);i=re.lastIndex;const t=m[0];
   if(!['true','false','null'].includes(t)){const n=Number(t);need(finite(n));if(!/[.e]/.test(t))need(Number.isSafeInteger(n)&&String(n)===t);else{
    // Fail closed on a noncanonical decimal alias which rounds to the same
    // binary Number (e.g. 8.0000000000000001) rather than silently accepting
    // a changed textual vertex. Rare Python/JS shortest-spelling ambiguity
    // is intentionally an abstention, not a numeric tolerance.
    let shortest;if(Object.is(n,-0))shortest='-0.0';else if(n===0)shortest='0.0';else if(Math.abs(n)<1e-4||Math.abs(n)>=1e16)shortest=n.toExponential().replace(/e([+-])(\d)$/,(m,sign,exp)=>'e'+sign+'0'+exp);
    else {shortest=String(n);if(!shortest.includes('.'))shortest+='.0';}
    need(t===shortest,'Número de informe no reproduce la representación decimal canónica.');
   }}
  }return raw.slice(start,i);
 }
 need(raw[0]==='{');node();need(i===raw.length);
 return {value,without:k=>'{'+[...fields].filter(([key])=>key!==k).map(([key,s])=>JSON.stringify(key)+':'+s).join(',')+'}'};
}
export async function readPolygonResponse(response,request,requestSha,current=()=>true){
 const h=response.headers?.get?.('X-Plus-Report-SHA256'),length=response.headers?.get?.('content-length')??null,size=length===null?null:Number(length);
 if(!(hashOK(h)&&response.headers?.get?.('content-type')?.split(';')[0]==='application/json'&&(size===null||(/^\d+$/.test(length)&&Number.isSafeInteger(size)&&size>0&&size<=MAX_REPORT)))){
  try{await response.body?.cancel?.();}catch{}throw new Error('Encuadre o huella del informe poligonal no verificable.');
 }
 const reader=response.body?.getReader();need(reader,'Lectura acotada del informe no disponible.');const chunks=[];let count=0;
 try{for(;;){need(current(),'Solicitud obsoleta.');const {done,value}=await reader.read();need(current(),'Solicitud obsoleta.');if(done)break;need(value instanceof Uint8Array);count+=value.byteLength;need(count<=MAX_REPORT&&(size===null||count<=size),'Informe fuera del límite de 512 KiB.');chunks.push(value);}}
 finally{try{await reader.cancel();}catch{}reader.releaseLock();}
 need(count>0&&(size===null||count===size));const bytes=new Uint8Array(count);let at=0;for(const chunk of chunks){bytes.set(chunk,at);at+=chunk.byteLength;}
 const rawSha=await sha256Bytes(bytes);need(rawSha===h&&current(),'Huella de bytes poligonales no coincide.');
 const p=lexical(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes));
 need(hashOK(p.value.report_sha256)&&await sha256Bytes(enc(p.without('report_sha256')))===p.value.report_sha256&&current(),'Huella interna del informe no coincide.');
 const report=validatePolygonReport(p.value,request,requestSha);need(current());return {report,bytes,rawSha};
}

// Raster registration only: validate both declared local mm-grid rings and
// return a boundary-inclusive exact point predicate. This never fits a polygon
// to an image or to a site. Preserve input order for drawing.
export function polygonRasterScope(parcel,footprint){
 const ring=raw=>{
  need(Array.isArray(raw)&&raw.length>=3&&raw.length<=100,'Se requieren 3–100 vértices locales declarados.');
  const p=Array.from(raw,v=>{
   need(Array.isArray(v)&&v.length===2&&finite(v[0])&&finite(v[1]),'Vértice local no verificable.');
   return [numericMm(v[0]),numericMm(v[1])];
  });
  simple(normalRing(p),1n);return p;
 };
 const land=ring(parcel),prop=ring(footprint);
 need(insideGuard(land.map(p=>p.map(n=>n*100n)),prop.map(p=>p.map(n=>n*100n)),1n),
  'La huella aceptada no está estrictamente dentro de la parcela declarada.');
 const xs=parcel.map(p=>p[0]),ys=parcel.map(p=>p[1]),width=Math.max(...xs)-Math.min(...xs),depth=Math.max(...ys)-Math.min(...ys);
 const contains=p=>{
  if(!Array.isArray(p)||p.length!==2||!finite(p[0])||!finite(p[1])||p.some(x=>Math.abs(x)>10000))return false;
  // Two decimal Number spellings may have different denominators; their
  // common integer scale includes the source mm grid. No rounding or fuzzy
  // boundary tolerance, including on a concave notch or diagonal edge.
  const c=p.map(decimal),scale=1000n*c[0][1]*c[1][1];
  const point=c.map(([n,d])=>n*(scale/d)),boundary=edges(land.map(v=>v.map(n=>n*(scale/1000n))));
  return boundary.some(e=>on(e.a,e.b,point))||pointInside(point,boundary);
 };
 return {width,depth,contains};
}

// Avoid silently rounding a typed control just outside a declared boundary
// onto the boundary when passing it to the Number-based similarity fit.
export function polygonRasterControlNumber(text){
 const r=decimalText(text),v=Number(text);
 need(finite(v)&&cmp(r,decimal(v))===0,'La precisión del control no se reproduce exactamente.');
 return v===0?0:v;
}
