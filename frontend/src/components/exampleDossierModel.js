// Explicit, synthetic retail example. No source bytes are persisted.
import {addItem,attachEvidence,createDossier,editItem,editable,evidenceMetadata,MAX_PROJECTS,MAX_LOCAL,saveProject,validDate,validateWorkspace} from './dossierModel';

export const EXAMPLE_ID='demo-retail-local017-v1';
export const EXAMPLE_CODE='DEMO-LOCAL017';
const ACTOR='Generador de ejemplo sintético (no autenticado)';
const BASE='/examples/retail-mep-pilot/';
const PLANS_REV='SAN-101 C / SAN-601 B';
const OFFICE_REV='DEMO · estado inicial GR-100';
const file=(name,bytes,sha256,mime)=>Object.freeze({name,bytes,sha256,mime});
const assets={
 register:file('sheet-register.csv',363,'a0b112d98b7d90a135942036e956b76cdc124799db2ce0d94a381a4e325a8de4','text/csv'),
 pdf:file('local-017-planos.pdf',3085,'8ecad939bcd47f963df52b1a4a753b57cfaa8d077faa039a3f46948d7529895c','application/pdf'),
 dxf:file('local-017-planos.dxf',19866,'9e87c4f50f12a3dd2de507c10f12c813fb54db8956869618d801f5b26dca2340','application/dxf'),
 xlsx:file('local017-equipos.xlsx',5079,'1c0c1b6328440d81f1053793ed65c730bf16cb0a3c18b74a3bc31909d827b1d1','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
 boq:file('local017-boq.csv',160,'1ef686030c279295eb5c67065eec7f8d93210aea6a36817c738425fa11e96a50','text/csv'),
 docx:file('local017-eett.docx',36968,'1b94264c4c764a5f7a46b9c89a64eb0de6a6a532c723f1e17f2ff625a381b995','application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
};
export const EXAMPLE_FILES=Object.freeze(Object.values(assets));
function due(today,days){
 if(!today||!validDate(today))throw new Error('Fecha base del ejemplo inválida.');
 const d=new Date(today+'T00:00:00Z'); d.setUTCDate(d.getUTCDate()+days);
 const result=d.toISOString().slice(0,10);
 if(!validDate(result))throw new Error('La fecha del ejemplo excede el rango permitido.');
 return result;
}
export function canCreateExample(w){
 return w.projects.length<MAX_PROJECTS&&!w.projects.some(d=>d.project.id===EXAMPLE_ID||d.project.code===EXAMPLE_CODE);
}
function fields(item){return Object.fromEntries(editable.map(k=>[k,item[k]]));}
export function createExampleDossier(today){
 const project=createDossier({id:EXAMPLE_ID,code:EXAMPLE_CODE,name:'DEMO · Local 017 retail MEP (sintético)',template:'technical_delivery',owner:'Coordinación ficticia DEMO',dueDate:due(today,14)},ACTOR);
 let d=project;
 for(const item of project.items){
  const patch={owner:'Equipo ficticio DEMO · '+(item.discipline==='costs'?'Costos':'Coordinación'),role:'Rol ficticio DEMO',dueDate:due(today,item.id==='scope'?1:item.id==='register'?3:item.id==='handoff'?14:7)};
  if(item.id==='register')Object.assign(patch,{description:'Registro sintético: SAN-101 revisión C y SAN-601 revisión B; ambas láminas de agua potable. El CSV no acredita el resto de especialidades.',revision:PLANS_REV});
  d=editItem(d,item.id,{...fields(item),...patch},ACTOR,'Asignación ficticia para explorar el flujo de trabajo.');
 }
 const bindings=[{id:'register',files:[assets.register]}];
 const rows=[
  ['Planos SAN-101 y SAN-601 · PDF y DXF','Dos láminas sintéticas de agua potable. Verificar correspondencia del registro y modelo GR-100; no prueba de instalaciones reales.','water','design',PLANS_REV,3,[assets.pdf,assets.dxf]],
  ['Cuadro de equipos sanitarios · XLSX','Cuadro sintético con identificación de equipo SAN-LAV-01 y modelo inicial GR-100.','water','design',OFFICE_REV,5,[assets.xlsx]],
  ['Presupuesto / cantidades · CSV','Partida sintética BOQ-LAV-01 de modelo inicial GR-100; sin validación contractual.','costs','issue',OFFICE_REV,7,[assets.boq]],
  ['Especificaciones sanitarias · DOCX','Tabla EETT sintética ET-LAV-01, modelo inicial GR-100; sin revisión profesional.','water','design',OFFICE_REV,7,[assets.docx]],
 ];
 for(const [title,description,discipline,phase,revision,days,files] of rows){
  d=addItem(d,{title,description,discipline,phase,revision,required:true,owner:'Especialista ficticio DEMO',role:'Rol ficticio DEMO',dueDate:due(today,days)},ACTOR);
  bindings.push({id:d.items[d.items.length-1].id,files});
 }
 return {dossier:d,bindings};
}
async function checkedAsset(asset,revision,fetcher){
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),15000);
 try{
 const response=await fetcher(BASE+asset.name,{mode:'same-origin',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:controller.signal});
 if(!response.ok||response.redirected)throw new Error('No se pudo leer el archivo sintético '+asset.name+'.');
 // Bounded read of real response bytes. Never trust Content-Type, names or declared length alone.
 const reader=response.body?.getReader?.();
 if(!reader)throw new Error('No se puede verificar la lectura de '+asset.name+'.');
 const bytes=new Uint8Array(asset.bytes); let offset=0;
 try{
  for(;;){const {done,value}=await reader.read();if(done)break;
   if(!(value instanceof Uint8Array)||offset+value.byteLength>asset.bytes)throw new Error('Tamaño inesperado del ejemplo '+asset.name+'.');
   bytes.set(value,offset);offset+=value.byteLength;
  }
 }finally{try{await reader.cancel();}catch{}reader.releaseLock?.();}
 if(offset!==asset.bytes)throw new Error('Tamaño inesperado del ejemplo '+asset.name+'.');
 const evidence=await evidenceMetadata(new File([bytes],asset.name,{type:asset.mime}),revision);
 if(evidence.sha256!==asset.sha256)throw new Error('Hash inesperado del ejemplo '+asset.name+'. No se adjuntó evidencia.');
 return evidence;
 }finally{clearTimeout(timeout);}
}
// Builds entirely in memory; callers publish exactly once, using the latest checked workspace.
export async function buildExampleWorkspace(w,{today,includeEvidence=false,fetcher=globalThis.fetch}={}){
 validateWorkspace(w);
 if(!canCreateExample(w))throw new Error('El ejemplo ya existe o se alcanzó el máximo de proyectos. No se reemplazó nada.');
 let {dossier,bindings}=createExampleDossier(today);
 if(includeEvidence){
  for(const {id,files} of bindings){
   const revision=dossier.items.find(i=>i.id===id).revision;
   for(const asset of files)dossier=attachEvidence(dossier,id,await checkedAsset(asset,revision,fetcher),ACTOR);
  }
 }
 const next=saveProject(w,dossier,{select:true});
 if(new TextEncoder().encode(JSON.stringify(next)).byteLength>MAX_LOCAL)throw new Error('El ejemplo excede el límite de metadatos de la cartera.');
 return next;
}
