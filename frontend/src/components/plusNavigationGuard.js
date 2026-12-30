import {useLayoutEffect} from 'react';

export const PLUS_LOSS_WARNING='Hay datos del escenario rectangular, un informe o alternativas congeladas de Plus que sólo existen en memoria. Al salir se perderán; guarda antes los informes JSON exactos que necesites. ¿Salir sin conservar estos datos en Plus?';
const meaningful=v=>typeof v==='string'?v.trim()!=='':typeof v==='number'&&Number.isFinite(v);

export function hasTransientPlusDraft(form,result,frozenCount){
 return !!(result||frozenCount>0||form.financial_scenarios.length>1||
  Object.values(form.site).some(meaningful)||Object.values(form.geometry).some(meaningful)||
  form.financial_scenarios.some(row=>Object.values(row).some(meaningful)));
}

// Explicit cross-route link navigation (including keyboard-generated click)
// and the browser's standard unload warning. History/programmatic SPA routing
// cannot be guaranteed by these listeners. Never persist or download data here.
export function usePlusLossGuard(active){
 useLayoutEffect(()=>{
  if(!active)return;
  const onClick=e=>{
   if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
   const a=e.target?.closest?.('a[href]');
   if(!a||a.hasAttribute('download')||(a.target&&a.target!=='_self'))return;
   const dest=new URL(a.href,window.location.href);
   const source=window.location.pathname;
   if(source!=='/plus'||dest.origin!==window.location.origin||dest.pathname===source)return;
   if(!window.confirm(PLUS_LOSS_WARNING)){e.preventDefault();e.stopPropagation();}
  };
  const onUnload=e=>{e.preventDefault();e.returnValue='';};
  document.addEventListener('click',onClick,true);
  window.addEventListener('beforeunload',onUnload);
  return()=>{document.removeEventListener('click',onClick,true);window.removeEventListener('beforeunload',onUnload);};
 },[active]);
}
