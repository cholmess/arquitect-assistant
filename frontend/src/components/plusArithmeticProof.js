// Read-only browser consistency checks against the existing decimal scenario engine.
export const GEOMETRY_LIMITATIONS=["Escenario conceptual rectangular en coordenadas locales SI; no es un levantamiento catastral, polígono georreferenciado ni una lectura de CIP.","Todos los parámetros son supuestos explícitos no verificados del usuario; cobertura, constructibilidad, altura y retiros no se validan contra OGUC, instrumentos territoriales ni normativa local.","Se supone una huella rectangular idéntica en cada piso, sin sótanos ni exclusiones de superficie, centrada y proporcional al rectángulo disponible.","Superficie bruta conceptual; no equivale a superficie vendible, útil, de terreno neto ni superficie computable según normativa.","No se diseñan unidades, circulaciones, estacionamientos, accesos, estructura, instalaciones, evacuación ni seguridad.","Los rectángulos son esquemáticos; los números de salida en punto flotante representan cálculos decimales con precisión limitada de visualización.","No es certificación, aprobación, permiso, diseño profesional ni decisión de inversión."];
export const ECON_LIMITATIONS=["All inputs are explicit hypothetical assumptions in CLP; no actual prices, future rents, occupancy forecasts or market validation.","Gross floor area is supplied by the caller; no developable area, zoning, surveyed site or design verification.","Soft cost is based on hard build cost; contingency is based on hard plus soft cost; land is added separately.","NOI is effective annual rental income less the declared operating cost ratio. Yield on cost is annual NOI divided by total investment; not ROI or IRR.","No debt, tax, exit value, rent growth, timing, financing, purchase advice, professional approval or feasibility certification.","Optional occupancy hurdle is a static arithmetic threshold, not predicted occupancy. An occupancy over 100% is infeasible under these assumptions.","Calculations use decimal arithmetic before final rounding: area 6 decimal places, CLP whole pesos, ratios 8 decimal places, half up. Positive economic bases rounded to zero block evaluation; a total investment displayed as zero leaves yield undefined.","Computational bounds are input/output safety limits, not market plausibility ranges."];
export const REPORT_LIMITATIONS=["Factibilidad conceptual experimental a partir de dimensiones, restricciones y precios declarados; no se verificó un predio, titularidad, disponibilidad, CIP, planificación territorial u OGUC.","No usa satélite, mapa, demanda, competencia, tráfico, arriendos ni ventas observadas. Las coordenadas declaradas son referencia y no georreferencian el rectángulo.","Los cálculos de cabida y económicos son escenarios, no pronósticos, avalúo, recomendación de inversión ni diseño técnico. Requieren fuentes autorizadas y revisión profesional.","No genera permisos, planos de construcción ni aprobación; no crea proyectos ni persiste datos. La relación posterior con un expediente debe ser explícitamente decidida."];
// Decimal rational arithmetic from the exact declared numeric values, with
// no binary floating-point multiplication in monetary/ratio calculations.
// Inputs already pass bounded scalar validation by the scenario form.
const ten=n=>10n**BigInt(n);
const d=x=>{
 if(typeof x!=='number'||!Number.isFinite(x))throw new Error('Número de escenario no válido.');
 const [m,e='0']=String(x).toLowerCase().split('e'),[a,b='']=m.split('.');
 const exp=Number(e)-b.length,n=BigInt(a+b);
 return exp>=0?[n*ten(exp),1n]:[n,ten(-exp)];
};
const add=(a,b)=>[a[0]*b[1]+b[0]*a[1],a[1]*b[1]];
const sub=(a,b)=>add(a,[-b[0],b[1]]);
const mul=(a,b)=>[a[0]*b[0],a[1]*b[1]];
const div=(a,b)=>[a[0]*b[1],a[1]*b[0]];
const cmp=(a,b)=>{const x=a[0]*b[1]-b[0]*a[1];return x===0n?0:x>0n?1:-1;};
const min=(...xs)=>xs.reduce((a,b)=>cmp(a,b)<=0?a:b);
const zero=[0n,1n],one=[1n,1n];
const positive=a=>cmp(a,zero)>0;
const isZero=a=>a[0]===0n;
const number=a=>Number((a[0]*ten(340)/a[1]).toString()+'e-340');
const half=(a,places)=>Number(((a[0]*ten(places)*2n+a[1])/(a[1]*2n)).toString()+'e-'+places);
const ulpView=new DataView(new ArrayBuffer(8));
function down(x){const n=number(x);if(n===0||cmp(d(n),x)<=0)return n;ulpView.setFloat64(0,n);ulpView.setBigUint64(0,ulpView.getBigUint64(0)-1n);return ulpView.getFloat64(0);}
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const near=(a,b)=>typeof a==='number'&&Number.isFinite(a)&&(a===b||(b!==0&&Math.abs(a-b)<=Math.max(Number.MIN_VALUE,Math.abs(b)*Number.EPSILON*8)));
const need=ok=>{if(!ok)throw new Error('Las cifras o límites del escenario no reproducen los supuestos declarados.');};
const visible=r=>r&&r.width>0&&r.depth>0&&r.x+r.width>r.x&&r.y+r.depth>r.y;
const rectClose=(a,b)=>a&&b&&['x','y','width','depth'].every(k=>near(a[k],b[k]));

/** Independently derive literal rectangular capacity and its blocked reasons.
 * Bounding diagram uses a narrow binary-ULP tolerance only for sqrt/serialization;
 * monetary computations below are exact decimal half-up. Ambiguous precision
 * at representational boundaries may fail closed, never authorize a draft. */
export function verifyGeometryArithmetic(g,q){
 const w=d(q.width_m),dep=d(q.depth_m),l=d(q.setback_left_m),r=d(q.setback_right_m),f=d(q.setback_front_m),back=d(q.setback_back_m),floors=d(q.floors);
 const a=mul(w,dep),ew=sub(sub(w,l),r),ed=sub(sub(dep,f),back),height=mul(d(q.floor_height_m),floors);
 const cov=mul(d(q.max_coverage_ratio),a),far=mul(d(q.max_floor_area_ratio),a),reasons=[];
 let env=null,envArea=zero;
 if(!positive(ew)||!positive(ed))reasons.push('setbacks_leave_no_positive_envelope');
 else{envArea=mul(ew,ed);env={x:q.setback_left_m,y:q.setback_front_m,width:down(ew),depth:down(ed)};if(!visible(env)){reasons.push('envelope_below_coordinate_resolution');env=null;}}
 if(isZero(cov))reasons.push('coverage_limit_zero');
 if(isZero(far))reasons.push('floor_area_ratio_limit_zero');
 const overHeight=cmp(height,d(q.max_height_m))>0;if(overHeight)reasons.push('declared_floor_count_exceeds_height_limit');
 let capacity=min(mul(envArea,floors),mul(cov,floors),far);if(overHeight||!env)capacity=zero;
 const target=q.target_gross_m2===null?null:d(q.target_gross_m2);
 if(target&&cmp(target,capacity)>0)reasons.push('target_exceeds_max_gross_area');
 const desired=target||capacity;
 let foot=null,gross=null,footArea=null;
 if(!reasons.length){
  const share=div(desired,mul(envArea,floors));
  if(!positive(share)||cmp(share,one)>0)reasons.push('no_positive_footprint_capacity');
  else{
   const factor=Math.sqrt(number(share)),fw=number(ew)*factor,fd=number(ed)*factor;
   const candidate={x:number(l)+(number(ew)-fw)/2,y:number(f)+(number(ed)-fd)/2,width:fw,depth:fd};
   if(!visible(candidate))reasons.push('footprint_below_coordinate_resolution');
   else{
    // Compare dimensions independently, then reproduce exact centering
    // from the reported downward-rounded dimensions (not a free placement).
    foot=g.rectangles.footprint;
    need(foot&&near(foot.width,fw)&&near(foot.depth,fd));
    need(near(foot.x,number(add(l,div(sub(ew,d(foot.width)),d(2)))))&&near(foot.y,number(add(f,div(sub(ed,d(foot.depth)),d(2))))));
    gross=down(desired);footArea=down(div(desired,floors));
   }
  }
 }
 need(near(g.parcel_area_m2,number(a))&&near(g.envelope_area_m2,number(envArea))&&near(g.coverage_limit_m2,down(cov))&&near(g.far_limit_m2,down(far))&&near(g.max_gross_floor_area_m2,down(capacity))&&near(g.building_height_m,number(height)));
 need(env===null?g.rectangles.envelope===null:rectClose(g.rectangles.envelope,env));
 need(gross===null?g.gross_floor_area_m2===null&&g.footprint_area_m2===null&&g.rectangles.footprint===null:near(g.gross_floor_area_m2,gross)&&near(g.footprint_area_m2,footArea));
 need(g.status===(reasons.length?'blocked':'scenario_ready')&&eq(g.reasons,reasons)&&eq(g.limitations,GEOMETRY_LIMITATIONS));
 return g.gross_floor_area_m2??0;
}
export function verifyEconomicsArithmetic(e,gross,scenarios){
 const G=d(gross);let blockedCount=0;
 scenarios.forEach((q,i)=>{
  const r=e.scenarios[i],net=mul(G,d(q.net_leasable_ratio)),potential=mul(mul(net,d(q.rent_clp_m2_month)),d(12)),effective=mul(potential,d(q.occupancy_ratio)),operating=mul(effective,d(q.operating_cost_ratio_of_effective_rent)),noi=sub(effective,operating);
  const land=d(q.land_cost_clp),hard=mul(G,d(q.build_cost_clp_m2_gross)),soft=mul(hard,d(q.soft_cost_ratio)),contingency=mul(add(hard,soft),d(q.contingency_ratio)),total=add(add(land,hard),add(soft,contingency)),displayTotal=half(total,0);
  const yieldOnCost=displayTotal?half(div(noi,total),8):null,maxNoi=mul(potential,sub(one,d(q.operating_cost_ratio_of_effective_rent)));
  const reasons=[];
  for(const [x,k] of [[G,'zero_gross_floor_area'],[net,'zero_net_leasable_area'],[potential,'zero_potential_rent'],[effective,'zero_effective_rent'],[noi,'zero_net_operating_income']])if(isZero(x))reasons.push(k);
  if(!displayTotal)reasons.push('zero_total_investment_yield_undefined');
  if([[net,6],[potential,0],[effective,0],[noi,0],[hard,0]].some(([x,n])=>positive(x)&&half(x,n)===0))reasons.push('positive_economic_basis_below_display_precision');
  if(isZero(hard))reasons.push('zero_hard_build_cost');
  const blocked=reasons.length>0;if(blocked)blockedCount++;
  let occupancy=null,hurdle='not_requested';
  if(q.hurdle_yield_ratio!==null){
   if(displayTotal&&half(maxNoi,0)){
    const required=div(mul(d(q.hurdle_yield_ratio),total),maxNoi);occupancy=half(required,8);hurdle=cmp(required,one)<=0?'feasible':'infeasible_under_assumptions';
   }else hurdle='undefined';
   if(hurdle==='infeasible_under_assumptions')reasons.push('occupancy_hurdle_exceeds_100_percent');
   else if(hurdle==='undefined')reasons.push('occupancy_hurdle_undefined');
  }
  const expected={gross_floor_area_m2:half(G,6),net_leasable_area_m2:half(net,6),potential_rent_clp_annual:half(potential,0),effective_rent_clp_annual:half(effective,0),operating_cost_clp_annual:half(operating,0),noi_clp_annual:half(noi,0),land_cost_clp:half(land,0),hard_cost_clp:half(hard,0),soft_cost_clp:half(soft,0),contingency_cost_clp:half(contingency,0),total_investment_clp:displayTotal,yield_on_cost_ratio:yieldOnCost,occupancy_hurdle_ratio:occupancy};
  need(Object.entries(expected).every(([k,v])=>r[k]===v)&&r.status===(blocked?'blocked':'evaluated')&&r.occupancy_hurdle_status===hurdle&&eq(r.reasons,reasons));
 });
 need(e.status===(blockedCount===scenarios.length?'blocked':blockedCount?'partially_blocked':'evaluated')&&eq(e.reasons,blockedCount?['one_or_more_scenarios_have_zero_economic_bases']:[])&&eq(e.limitations,ECON_LIMITATIONS));
}
