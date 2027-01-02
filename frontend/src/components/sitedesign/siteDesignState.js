import {written} from '../studio/siteOptions';

export const START='Cuéntame del encargo: el terreno, qué quieres construir y las normas que ya conoces. Puedes pegar los deslindes de la escritura, los vértices, o cargar el plano o las bases.';
export const EXAMPLE='Terreno de 60 x 50 m en Viña del Mar. Quiero 32 departamentos de 2 dormitorios y 55 m² útiles, hasta 4 pisos, 1 estacionamiento por vivienda y 2 viviendas accesibles. Antejardín 3 m, calle de 12 m entre líneas oficiales. Ocupación de suelo 0,5 y constructibilidad 1,5.';
// A real public tender. Its lot was traced from a figure of the published document, which brings no vertices.
const VINA_LOT=[[0.0,63.17],[7.26,45.75],[13.67,29.77],[19.85,19.85],[27.47,12.11],[36.54,5.57],[47.19,1.46],[57.96,0.0],[68.37,0.73],[63.17,12.95],[57.96,25.17],[53.36,38.85],[51.07,51.07],[51.07,63.17],[53.36,75.51],[59.54,87.61],[67.16,99.11],[77.08,112.06],[17.06,144.85]],VINA_STREETS=[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16];
export const VINA={text:'Concurso de Serviu en Viña del Mar, Lote 4, 6.405,72 m². 120 departamentos de dos dormitorios y 58 m² útiles como mínimo, de 5 a 8 pisos, sin ascensor, con 1 estacionamiento por vivienda y 6 viviendas accesibles. Ocupación de suelo 0,6, constructibilidad 2,0, antejardín 3 m y calle de 12 m entre líneas oficiales. El contorno está calcado de la figura de las bases.',
  brief:{lot:VINA_LOT,ground:0,area_m2:6405.72,edges:VINA_LOT.map((_,i)=>VINA_STREETS.includes(i)?{kind:'calle',width_m:12,setback_m:3}:{kind:'vecino',width_m:null,setback_m:null})}};
export const EMPTY={messages:[{role:'assistant',text:START}],brief:{},options:[],chosen:null,shown:0,info:null,shapes:null,away:null,place:null,office:null,work:''};

const KEY='trazavera:proyectar';
export function restore(){
  try{const kept=JSON.parse(sessionStorage.getItem(KEY));return kept&&Array.isArray(kept.messages)&&kept.messages.length?{...EMPTY,...kept}:EMPTY;}catch{return EMPTY;}
}
export function remember(state){try{sessionStorage.setItem(KEY,JSON.stringify(state));}catch{/* the work goes on without the copy */}}

// What the server needs of each proposal to talk about it.
export const forChat=options=>options.map(({name,units,rows,buildings})=>({name,units,rows,buildings:buildings.map(({ring,...b})=>b)}));
export const placed=buildings=>buildings.map(({x,y,angle_deg,modules,floors,own_level_m})=>({x,y,angle_deg,modules,floors,...(own_level_m===undefined||own_level_m===null?{}:{own_level_m})}));

// An answer of the assistant over the state of the screen.
export function applied(state,answer){
  const options=!answer.options?state.options:answer.info?answer.options:answer.options.map((o,i)=>({...state.options[i],...o}));
  const changed=JSON.stringify(answer.brief)!==JSON.stringify(state.brief);
  return {...state,brief:answer.brief,chosen:answer.chosen,...(answer.brief.lot?.length===state.brief.lot?.length?{}:{away:null,place:null}),shapes:answer.shapes||(changed?null:state.shapes),info:answer.info||state.info,
    options:changed&&!answer.options?[]:options,shown:answer.chosen??(answer.info?0:state.shown),
    messages:[...state.messages,{role:'assistant',text:answer.reply,found:answer.found,notes:answer.notes}]};
}

export const number=text=>{const t=String(text).trim().replace(',','.');return t===''?null:/^\d+(\.\d+)?$/.test(t)?Number(t):NaN;};
export const level=text=>{const t=String(text).trim().replace(',','.').replace(/^\u2212/,'-');return t===''?null:/^[+-]?\d+(\.\d+)?$/.test(t)?Number(t):NaN;};
// A place as maps copy it, "-33.0153, -71.5500", or with decimal commas and a space or semicolon between.
export function place(text){
  const m=String(text).trim().match(/^(-?\d{1,3}(?:[.,]\d+)?)\s*(?:[,;]\s*|\s+)(-?\d{1,3}(?:[.,]\d+)?)$/);
  if(!m)return null;
  const [latitude,longitude]=[m[1],m[2]].map(v=>Number(v.replace(',','.')));
  return latitude<-17&&latitude>-57&&longitude<-66&&longitude>-110?{latitude,longitude}:null;
}
export const COMPASS=['norte','nororiente','oriente','suroriente','sur','surponiente','poniente','norponiente'];
export const levelled=brief=>brief.ground==='vertices'&&!!brief.lot?.length;
// The ground of a brief, in words.
export const GROUNDS={topografia:'según el plano cargado',estimado:'estimado con datos públicos, preliminar',mapa:'según el archivo de Google Earth, preliminar',declarado:'pendiente pareja declarada'};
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
