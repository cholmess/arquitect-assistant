import {useLayoutEffect} from 'react';

export const DRAFT_WARNING='Hay datos de un borrador manual no enviado. Si sales de Cierre, se perderán los campos y selecciones no guardados. ¿Salir sin conservarlos?';
const nonblank=v=>typeof v==='string'&&v.trim()!=='';
const defaultRoles=['schedule','boq','spec_register'];
export function hasUnsubmittedClosureDraft({contract,artifacts,importText,result,sourceClass}){
 if(sourceClass!=='manual'||result)return false;
 return !!(nonblank(importText)||contract.approved||nonblank(contract.approved_by)||nonblank(contract.approval_ref)||
  contract.changes.length!==1||contract.changes.some(c=>['id','field','old','new','unit'].some(k=>nonblank(c[k]))||
    c.required_roles.length!==defaultRoles.length||defaultRoles.some(r=>!c.required_roles.includes(r)))||
  Object.values(artifacts).some(a=>a.file||['expectedName','id_column','worksheet','layout','block','id_tag'].some(k=>nonblank(a[k]))||
    a.delimiter!==','||a.table_index!==1||a.header_row!==1||a.aliasesText!=='{}'||Object.keys(a.fields).length));
}
// Intercepts ordinary explicit same-origin navigation links, including keyboard
// activation. SPA history or programmatic routing is not a completeness guarantee.
export function useUnsubmittedClosureGuard(active){
 useLayoutEffect(()=>{
  if(!active)return;
  const onClick=e=>{
   if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
   const a=e.target?.closest?.('a[href]');
   if(!a||a.hasAttribute('download')||(a.target&&a.target!=='_self'))return;
   const dest=new URL(a.href,window.location.href);
   if(dest.origin!==window.location.origin||dest.pathname===window.location.pathname||window.location.pathname!=='/cierre-cambios')return;
   if(!window.confirm(DRAFT_WARNING)){e.preventDefault();e.stopPropagation();}
  };
  const onUnload=e=>{e.preventDefault();e.returnValue='';};
  document.addEventListener('click',onClick,true);
  window.addEventListener('beforeunload',onUnload);
  return()=>{document.removeEventListener('click',onClick,true);window.removeEventListener('beforeunload',onUnload);};
 },[active]);
}
