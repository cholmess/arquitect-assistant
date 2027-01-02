import {written} from '../studio/siteOptions';

export const START='Cuéntame del encargo: el terreno, qué quieres construir y las normas que ya conoces. Puedes pegar los deslindes de la escritura, los vértices, o cargar el plano o las bases.';
export const EXAMPLE='Terreno de 60 x 50 m en Viña del Mar. Quiero 32 departamentos de 2 dormitorios y 55 m² útiles, hasta 4 pisos, 1 estacionamiento por vivienda y 2 viviendas accesibles. Antejardín 3 m, calle de 12 m entre líneas oficiales. Ocupación de suelo 0,5 y constructibilidad 1,5.';
export const EMPTY={messages:[{role:'assistant',text:START}],brief:{},options:[],chosen:null,shown:0,info:null,shapes:null};

const KEY='trazavera:proyectar';
export function restore(){
  try{const kept=JSON.parse(sessionStorage.getItem(KEY));return kept&&Array.isArray(kept.messages)&&kept.messages.length?{...EMPTY,...kept}:EMPTY;}catch{return EMPTY;}
}
export function remember(state){try{sessionStorage.setItem(KEY,JSON.stringify(state));}catch{/* the work goes on without the copy */}}

// What the server needs of each proposal to talk about it.
export const forChat=options=>options.map(({name,units,rows,buildings})=>({name,units,rows,buildings:buildings.map(({ring,...b})=>b)}));
export const placed=buildings=>buildings.map(({x,y,angle_deg,modules,floors})=>({x,y,angle_deg,modules,floors}));

// An answer of the assistant over the state of the screen.
export function applied(state,answer){
  const options=!answer.options?state.options:answer.info?answer.options:answer.options.map((o,i)=>({...state.options[i],...o}));
  const changed=JSON.stringify(answer.brief)!==JSON.stringify(state.brief);
  return {...state,brief:answer.brief,chosen:answer.chosen,shapes:answer.shapes||(changed?null:state.shapes),info:answer.info||state.info,
    options:changed&&!answer.options?[]:options,shown:answer.chosen??(answer.info?0:state.shown),
    messages:[...state.messages,{role:'assistant',text:answer.reply,found:answer.found,notes:answer.notes}]};
}

export const number=text=>{const t=String(text).trim().replace(',','.');return t===''?null:/^\d+(\.\d+)?$/.test(t)?Number(t):NaN;};
// The brief as fields: [key, label, where it is kept, unit]
export const FIELDS=[['units','Viviendas','programme'],['unit_m2','Superficie interior','programme','m²'],['bedrooms','Dormitorios','programme'],['floors_min','Pisos, mínimo','programme'],['floors_max','Pisos, máximo','programme'],
  ['parking_per_unit','Estacionamientos por vivienda','programme'],['accessible_units','Viviendas accesibles','programme'],['occupancy_pct','Ocupación de suelo','limits','%'],['far','Constructibilidad','limits'],
  ['height_m','Altura máxima','limits','m'],['density_viv_ha','Densidad','','viv/ha']];
const WHOLE=['units','bedrooms','floors_min','floors_max','accessible_units'];
export const valueOf=(brief,key,place)=>{const v=(place?brief[place]:brief)?.[key];return v===undefined||v===null?'':written(v);};
export function withValue(brief,key,place,text){
  const v=number(text);
  if(Number.isNaN(v)||(WHOLE.includes(key)&&v!==null&&!Number.isInteger(v)))return null;
  if(!place)return {...brief,[key]:v};
  const group={...brief[place]};
  if(v===null)delete group[key];else group[key]=v;
  return {...brief,[place]:group};
}
export const ready=brief=>!!(brief.lot?.length&&brief.programme?.kind&&brief.edges?.some(e=>e.kind.startsWith('calle')));
