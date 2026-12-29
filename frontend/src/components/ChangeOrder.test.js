import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import ChangeOrder from './ChangeOrder';
test('controlled instructions show explicit before/after and require confirmation',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({order:{schema:'draft-change-order/v1'},confirmation_sha256:'s1',evidence:[{id:'E1',action:'translate',before:{at:[0,0]},after:{at:[1,2]}}],delta:{baseline_revision:'A',current_revision:'B',sheets:[{level:'N1',discipline:'electricidad',status:'regenerate'}]},limitations:['No diseño']}),blob:async()=>new Blob(['zip'])}));
  URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<ChangeOrder baseline={new File(['a'],'a.json')}/>);
  fireEvent.change(screen.getByLabelText('Instrucciones controladas'),{target:{value:'MOVER E1 DX 1 DY 2'}});
  fireEvent.change(screen.getByLabelText('Referencia de la decisión'),{target:{value:'Fuente'}});
  fireEvent.click(screen.getByRole('button',{name:'Interpretar orden y proponer delta'}));
  await screen.findByText('E1 · translate');
  const btn=screen.getByRole('button',{name:'Exportar láminas afectadas y nuevo contrato'});
  expect(btn.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo las operaciones propuestas/}));
  fireEvent.click(btn);
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  expect(global.fetch.mock.calls[1][1].body.get('confirmation_sha256')).toBe('s1');
});
