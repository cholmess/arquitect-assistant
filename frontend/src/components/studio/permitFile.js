// What a permit file knows, and how an approved correction changes it. No screen here.
import {BLANK,newSide,turned,written} from './siteOptions';
import {readZipEntries} from './planGeometry';

export const STATUS={corregir:'Por corregir',falta:'Falta un dato',revisar:'Por revisar',sin_diferencias:'Sin diferencias'};
export const GROUPS=[['terreno','Terreno'],['recintos','Recintos'],['laminas','Láminas'],['antecedentes','Antecedentes']];
export const PAPERS=['Solicitud de permiso firmada','Certificado de informaciones previas','Formulario único de estadísticas','Informe del revisor independiente, o declaración del arquitecto','Informe del revisor de cálculo, si corresponde','Factibilidad de agua potable y alcantarillado','Proyecto de cálculo estructural, si corresponde','Levantamiento topográfico, si no está en los planos'];
export const DRAFTS=[['documentos/listado-de-documentos-y-planos.docx','Listado de documentos y planos'],['documentos/cuadro-normativo.docx','Cuadro normativo'],['documentos/declaracion-del-propietario-borrador.docx','Declaración del propietario, borrador'],['documentos/especificaciones-tecnicas-borrador.docx','Especificaciones técnicas, borrador']];
export const WORD='application/vnd.openxmlformats-officedocument.wordprocessingml.document';
const MODEL_OPS=['add_window','remove_window','rename_room'];

export async function readReview(data){
  const files=await readZipEntries(data);
  return {review:JSON.parse(new TextDecoder().decode(files.get('revision.json'))),documents:DRAFTS.filter(([path])=>files.has(path)).map(([path,name])=>({name,file:path.split('/').pop(),blob:new Blob([files.get(path)],{type:WORD})}))};
}

const number=text=>{const v=Number(String(text).trim().replace(',','.'));return String(text).trim()&&Number.isFinite(v)?v:0;};
const tidy=v=>written(Math.round(v*1e4)/1e4);

// One site correction over what is written in the site form. The building stays where the
// model has it, so moving it on its lot moves the lot the other way.
export function applySite(place,op,context){
  const form={...place.form},sides=place.sides.map(s=>({...s}));
  if(op.op==='side'){while(sides.length<=op.index)sides.push(newSide('vecino'));sides[op.index].setback=tidy(op.setback_m);}
  if(op.op==='angle')form.angle=tidy(op.value);
  if(op.op==='limit')form[op.key]=tidy(op.value);
  if(op.op==='shift'){
    if(form.shape==='rectangle'){
      const [x,y]=turned([op.dx,op.dy],-context.angle_deg);
      form.left=tidy(number(form.left)+x);form.below=tidy(number(form.below)+y);
    }else form.points=form.points.split('\n').map(r=>r.trim()).filter(Boolean).map(r=>{const p=r.split(/[;\t ]+/).filter(Boolean).map(number);return [p[0]-op.dx,p[1]-op.dy,...p.slice(2)].map(tidy).join('; ');}).join('\n');
  }
  return {form,sides};
}

// Approved proposals as one list of changes. The same move can answer several problems: it is made once.
export function collect(proposals,values){
  const seen=new Set(),ops=[];
  for(const p of proposals)for(const op of p.ops){
    const full=p.kind==='input'?{...op,[op.op==='detail'?'value':'name']:(values[p.id]||'').trim()}:op,key=JSON.stringify(full);
    if(!seen.has(key)){seen.add(key);ops.push(full);}
  }
  const order=op=>op.op==='shift'?2:1;
  ops.sort((a,b)=>order(a)-order(b));
  return {model:ops.filter(o=>MODEL_OPS.includes(o.op)),own:ops.filter(o=>!MODEL_OPS.includes(o.op))};
}
export function applyOwn(state,ops,context){
  let {place,details,dimensions}=state;
  for(const op of ops){
    if(op.op==='detail')details={...details,[op.key]:op.value.slice(0,80)};
    else if(op.op==='dimensions')dimensions=true;
    else place=applySite(place,op,context);
  }
  return {place,details,dimensions};
}

// Figures of a certificate into the site form. What the architect already wrote stays.
export function placeFrom(norms,place){
  const form={...BLANK,...place?.form},sides=(place?.sides||[newSide('calle'),newSide('vecino'),newSide('vecino'),newSide('vecino')]).map(s=>({...s}));
  const put=(key,value)=>{if(!form[key]&&value!=null)form[key]=written(value);};
  const rows=Object.fromEntries((norms.certificate?.rows||[]).map(r=>[r.key,r.value]));
  put('height_m',rows.height_m);put('far',rows.far);put('occupancy_pct',rows.occupancy_pct);put('angle',rows.angle);
  if(!form.region&&norms.region)form.region=norms.region;
  if(!form.source&&norms.certificate)form.source=norms.certificate.source;
  sides.forEach(s=>{
    if(s.kind==='calle'){if(!s.setback&&rows.front!=null)s.setback=written(rows.front);if(!s.width&&rows.street!=null)s.width=written(rows.street);}
    else if(s.kind==='vecino'&&!s.setback&&rows.setback!=null)s.setback=written(rows.setback);
  });
  return {form,sides};
}

// What each municipality has observed before: subjects and counts only, never the text of an acta.
const MEMORY='edivetra:observaciones';
export function remembered(comuna){
  try{
    const actas=Object.values(JSON.parse(localStorage.getItem(MEMORY))?.[comuna]||{}),count={};
    actas.forEach(names=>names.forEach(n=>{count[n]=(count[n]||0)+1;}));
    return Object.entries(count).sort((a,b)=>b[1]-a[1]).slice(0,5);
  }catch{return [];}
}
export function remember(comuna,acta,names){
  if(!comuna)return;
  try{const all=JSON.parse(localStorage.getItem(MEMORY))||{};localStorage.setItem(MEMORY,JSON.stringify({...all,[comuna]:{...all[comuna],[acta||'sin número']:[...new Set(names)]}}));}catch{/* only a help */}
}

// One permit file in progress, kept in this browser.
function store(mode,work){
  return new Promise((resolve,reject)=>{
    if(typeof indexedDB==='undefined'){resolve(null);return;}
    const open=indexedDB.open('edivetra-expediente',1);
    open.onupgradeneeded=()=>open.result.createObjectStore('expediente');
    open.onerror=()=>reject(open.error);
    open.onsuccess=()=>{
      const db=open.result,t=db.transaction('expediente',mode),r=work(t.objectStore('expediente'));
      t.oncomplete=()=>{db.close();resolve(r.result??null);};t.onerror=t.onabort=()=>{db.close();reject(t.error);};
    };
  });
}
export const loadDraft=()=>store('readonly',s=>s.get('actual')).catch(()=>null);
export const saveDraft=draft=>store('readwrite',s=>s.put(draft,'actual')).then(()=>true,()=>false);
export const dropDraft=()=>store('readwrite',s=>s.delete('actual')).catch(()=>null);
