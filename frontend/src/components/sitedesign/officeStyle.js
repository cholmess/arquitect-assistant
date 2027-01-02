// How an office designs, as the brief carries it: {plans, details}. The first plan of a kind and size is the one used.
const KEYS=['name','kind','bedrooms','living_m','beds_m','depth_m','drawing'];
export const bare=plan=>Object.fromEntries(KEYS.filter(k=>plan[k]!==undefined).map(k=>[k,plan[k]]));
const measures=({name,...rest})=>JSON.stringify(rest,KEYS.slice(1).concat(['walls','openings','labels','a','b','t','p','width','wall','swing','hinge','side','sill','head','at','name']));
export const same=(a,b)=>!!a&&!!b&&measures(bare(a))===measures(bare(b));

export const newWork=()=>Array.from(crypto.getRandomValues(new Uint8Array(12)),b=>b.toString(16).padStart(2,'0')).join('');
export const styleOf=memory=>({plans:memory.plans.filter(p=>!p.problem).map(bare),details:Object.fromEntries(Object.entries(memory.details).map(([k,d])=>[k,d.value]))});
const fits=(programme,p)=>p.kind===programme?.kind&&p.bedrooms===(programme?.bedrooms||2);
export const planIn=(brief,plans=brief.style?.plans)=>plans?.find(p=>fits(brief.programme,p))||null;
// Another plan for this programme; null goes back to the starting one.
export function withPlan(brief,plan){
  const style=brief.style||{},rest=(style.plans||[]).filter(p=>!fits(brief.programme,p));
  return {...brief,style:{...style,plans:plan?[bare(plan),...rest]:rest}};
}
export function withDetail(brief,key,value){
  const details={...brief.style?.details};
  if(value===null)delete details[key];else details[key]=value;
  return {...brief,style:{...brief.style,details}};
}
// What somebody opens with: the memory of the office they belong to now, never of another one.
export function seeded(state,memory){
  const mine=memory?.office||null;
  if(state.office===mine&&(state.brief.style||!mine))return state;
  if(!mine&&!state.office)return state;
  const {style,...brief}=state.brief;
  return {...state,office:mine,brief:mine?{...brief,style:styleOf(memory)}:brief,options:[],chosen:null,info:null};
}
// Details that are not what the office remembers, or what the application starts with.
export const unlike=(brief,catalog,memory)=>catalog.details.filter(d=>{const v=brief.style?.details?.[d.key];return v!==undefined&&v!==(memory?.details[d.key]?.value??d.value);});
export const used=(d,kind,drawn)=>!(drawn&&['window_m','corridor_m'].includes(d.key))&&!(kind==='casas'?['terrace_m']:['eave_m','slope_pct']).includes(d.key);
