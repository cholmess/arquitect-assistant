import {pesos,plural} from './officeWords';

// UF travels in hundredths, pesos as they are.
export const money=(v,currency='CLP')=>currency==='UF'?`${v<0?'-':''}UF ${(Math.abs(v)/100).toLocaleString('es-CL',{minimumFractionDigits:v%100?2:0,maximumFractionDigits:2})}`:pesos(v);
// What somebody typed, as it travels; null when it is not an amount.
export function readMoney(text,currency='CLP'){
  const clean=text.replace(/[\s$.]|^UF/gi,'');
  if(currency==='UF'){const m=/^(\d{1,9})(?:,(\d{1,2}))?$/.exec(clean);return m?Number(m[1])*100+Number((m[2]||'').padEnd(2,'0')):null;}
  return /^-?\d{1,13}$/.test(clean)?Number(clean):null;
}
export const writeMoney=(v,currency='CLP')=>v===null||v===undefined?'':currency==='UF'?(v/100).toLocaleString('es-CL',{maximumFractionDigits:2}):v.toLocaleString('es-CL');
export const term=v=>v===null||v===undefined?'No dice':v===0?'Sin cambio':`${v>0?'+':'−'}${plural(Math.abs(v),'día','días')}`;
export const price=v=>v===null||v===undefined?'No dice':v===0?'Sin costo':`${v>0?'+':'−'}${pesos(Math.abs(v))}`;
export const STATUS={open:'Espera respuesta',accepted:'Con visto bueno',objected:'Objetado'};
export const PAYMENT={open:'Por revisar',accepted:'Conforme, falta pagar',objected:'Objetado',withdrawn:'Retirado por la oficina',paid:'Pagado'};
const MARK={true:'Cumple',false:'No cumple',null:'Por confirmar'};
// Sheets and documents are only looked for: being there is not being complete or well done.
const THERE={sheets:{true:'Hay láminas',false:'Falta',null:'Por confirmar'},paper:{true:'Recibido',false:'Falta',null:'Por confirmar'}};
export const mark=c=>(THERE[c.kind]||MARK)[c.ok];
export const onlyLooks=checks=>checks.some(c=>c.kind);
