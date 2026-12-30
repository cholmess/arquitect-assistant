import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import {hasUnsubmittedClosureDraft,useUnsubmittedClosureGuard,DRAFT_WARNING} from './closureDraftGuard';

const empty=()=>({contract:{approved:false,approved_by:'',approval_ref:'',changes:[{id:'',field:'',old:'',new:'',unit:'',required_roles:['schedule','boq','spec_register']}]},artifacts:{schedule:{file:null,expectedName:'',id_column:'',delimiter:',',worksheet:'',layout:'',block:'',id_tag:'',table_index:1,header_row:1,aliasesText:'{}',fields:{}}},importText:'',result:null,sourceClass:'manual'});
test('only a real unsent manual draft warns, not blank defaults or submitted/demo results',()=>{
 const x=empty();expect(hasUnsubmittedClosureDraft(x)).toBe(false);
 x.contract.changes[0].field='catalogo';expect(hasUnsubmittedClosureDraft(x)).toBe(true);
 expect(hasUnsubmittedClosureDraft({...x,result:{status:'blocked'}})).toBe(false);
 expect(hasUnsubmittedClosureDraft({...x,sourceClass:'synthetic'})).toBe(false);
 const y=empty();y.artifacts.schedule.file=new File(['x'],'source.csv');expect(hasUnsubmittedClosureDraft(y)).toBe(true);
 expect(hasUnsubmittedClosureDraft({...empty(),importText:'{' })).toBe(true);
});
test('explicit internal link cancel/accept, keyboard-style click and cleanup',()=>{
 window.history.replaceState(null,'','/cierre-cambios');
 const confirm=jest.spyOn(window,'confirm').mockReturnValue(false),go=jest.fn();
 function Host({active}){useUnsubmittedClosureGuard(active);return <><a href="/proyectos" onClick={e=>{e.preventDefault();go();}}>Cartera</a><a href="#seccion" onClick={e=>e.preventDefault()}>Aquí</a></>;}
 const v=render(<Host active/>);
 fireEvent.click(screen.getByText('Cartera'),{detail:0,button:0});
 expect(confirm).toHaveBeenCalledWith(DRAFT_WARNING);expect(go).not.toHaveBeenCalled();
 confirm.mockReturnValue(true);fireEvent.click(screen.getByText('Cartera'));expect(go).toHaveBeenCalledTimes(1);
 const prev=confirm.mock.calls.length;fireEvent.click(screen.getByText('Aquí'));expect(confirm).toHaveBeenCalledTimes(prev);
 const unload=new Event('beforeunload',{cancelable:true});window.dispatchEvent(unload);expect(unload.defaultPrevented).toBe(true);
 v.rerender(<Host active={false}/>);fireEvent.click(screen.getByText('Cartera'));expect(confirm).toHaveBeenCalledTimes(prev);
 v.unmount();confirm.mockRestore();window.history.replaceState(null,'','/');
});
