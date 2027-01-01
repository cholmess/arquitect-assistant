export const ROLES=[['arquitecto','Arquitecto','Propone cambios y responde observaciones.'],['socio','Socio','Revisa, aprueba y administra la oficina.'],['gerencia','Gerente general','Ve el avance de todos los proyectos y lo que está pendiente. No descarga modelos.']];
export const roleName=role=>ROLES.find(r=>r[0]===role)?.[1]||role;
export const plural=(n,one,many)=>`${n} ${n===1?one:many}`;
const DAY={day:'numeric',month:'short',timeZone:'America/Santiago'};
export const moment=at=>new Date(at).toLocaleString('es-CL',{...DAY,hour:'2-digit',minute:'2-digit',hour12:false});
// A calendar day has no hour: noon keeps it on the same date in Chile.
export const calendar=day=>new Date(day+'T16:00:00Z').toLocaleDateString('es-CL',{...DAY,year:new Date().getFullYear()===Number(day.slice(0,4))?undefined:'numeric'});
export const late=(n,prefix='Atrasada')=>`${prefix} ${plural(n,'día','días')}`;
export const join=list=>list.length>1?list.slice(0,-1).join(', ')+' y '+list[list.length-1]:list[0]||'';

export const pesos=v=>(v<0?'-':'')+'$'+Math.abs(v).toLocaleString('es-CL');
// What a change costs, as whoever proposed it declared. Silence is said, not hidden.
export const cost=c=>c.cost===null||c.cost===undefined?'Costo sin declarar':c.cost===0?'Sin costo':`${c.cost>0?'+ ':'- '}${pesos(Math.abs(c.cost))}`;
export const delay=c=>!c.delay?'':`${c.delay>0?'+ ':'- '}${plural(Math.abs(c.delay),'día','días')}`;
export const asked=c=>c.asked_by?`Lo pidió: ${c.asked_by}`:'No dice quién lo pidió';

export function summary(changes){
  if(!changes)return 'Primer modelo del proyecto.';
  const {added,removed,modified}=changes.counts;
  const parts=[modified&&plural(modified,'elemento modificado','elementos modificados'),added&&plural(added,'agregado','agregados'),removed&&plural(removed,'eliminado','eliminados')].filter(Boolean);
  return parts.length?join(parts)+'.':'Cambiaron relaciones internas del modelo, sin elementos visibles.';
}
// A name that says what the thing is, like "Muro sur" or "Ventanal del estar", stands alone.
// A code or the family name of a program ("Basic Wall:Generic 200") needs its kind.
const tells=i=>i.kind==='Recinto'&&/\p{L}{3,}/u.test(i.name||'')||i.name?.toLowerCase().startsWith(i.kind?.toLowerCase())||!i.name?.includes(':')&&(i.name?.match(/\p{L}{3,}/gu)||[]).length>1;
export const element=i=>tells(i)?i.name:[i.kind,i.name].filter(Boolean).join(' ');
const STATUS={added:'se agrega',removed:'se saca'};
export function what(item){
  if(STATUS[item.status])return STATUS[item.status];
  return tellDetails(item.details)||'cambia';
}
const BARE={forma:'cambia de forma',posición:'cambia de lugar'};
// A new width already tells that the shape changed.
export const tellDetails=details=>details.filter(d=>d.what!=='forma'||d.after||details.length===1)
  .map(d=>d.what==='nombre'&&d.before?`antes era ${d.before}`:d.before&&d.after?`${d.what}: de ${d.before} a ${d.after}`:d.after?d.what==='posición'?d.after:`${d.what}: ${d.after}`:BARE[d.what]||`cambia ${d.what}`).join('; ');
// What one side did to an element that both touched.
export const side=value=>value==='removed'?'lo eliminó':value==='added'?'lo agregó':value==='same'?'no lo cambió':tellDetails(value)||'lo cambió';
