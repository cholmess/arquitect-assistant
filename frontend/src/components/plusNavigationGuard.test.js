import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import {hasTransientPlusDraft,usePlusLossGuard,PLUS_LOSS_WARNING} from './plusNavigationGuard';
import {emptyPlusForm} from './plusFeasibilityModel';
test('empty form is clean; manual fields, rows, current report or frozen-only are dirty',()=>{
 const b=emptyPlusForm();expect(hasTransientPlusDraft(b,null,0)).toBe(false);
 expect(hasTransientPlusDraft(b,null,1)).toBe(true);expect(hasTransientPlusDraft(b,{},0)).toBe(true);
 b.geometry.width_m='12';expect(hasTransientPlusDraft(b,null,0)).toBe(true);
});
test('guard skips hash, downloads, new tab, modified/external clicks; cleans up native unload',()=>{
 window.history.replaceState(null,'','/plus');
 const confirm=jest.spyOn(window,'confirm').mockReturnValue(false),go=jest.fn();
 function Host({active}){usePlusLossGuard(active);return <>{[['#panel','hash'],['/proyectos','route'],['/x','download'],['/x','new tab'],['https://example.invalid','external']].map(([href,label])=><a key={label} href={href} download={label==='download'?true:undefined} target={label==='new tab'?'_blank':undefined} onClick={e=>{e.preventDefault();go(label);}}>{label}</a>)}</>;}
 const v=render(<Host active/>);
 for(const label of ['hash','download','new tab','external'])fireEvent.click(screen.getByText(label));
 fireEvent.click(screen.getByText('route'),{ctrlKey:true});expect(confirm).not.toHaveBeenCalled();
 fireEvent.click(screen.getByText('route'),{button:0,detail:0});expect(confirm).toHaveBeenCalledWith(PLUS_LOSS_WARNING);expect(go).toHaveBeenCalledTimes(5);
 v.rerender(<Host active={false}/>);const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);expect(e.defaultPrevented).toBe(false);
 v.unmount();confirm.mockRestore();window.history.replaceState(null,'','/');
});
