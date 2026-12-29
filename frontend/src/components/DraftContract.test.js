import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import DraftContract from './DraftContract';
test('preview requires explicit hash-bound approval before generating',async()=>{
  global.fetch=jest.fn(async(url)=>({ok:true,json:async()=>({spec_sha256:'sha123',sheets:[{level:'N1',discipline:'arquitectura'}],operations:[{id:'A1',level:'N1',discipline:'arquitectura',kind:'wall',source_ref:'approved'}],limitations:['revision']}),blob:async()=>new Blob(['x'])}));
  URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<DraftContract/>);
  fireEvent.change(screen.getByLabelText('Contrato base JSON'),{target:{files:[new File(['{}'],'a.json')]}});
  fireEvent.click(screen.getByRole('button',{name:'Revisar operaciones y láminas'}));
  await screen.findByText('1 láminas · 1 operaciones');
  const gen=screen.getByRole('button',{name:'Generar todas las láminas PDF + DXF'});
  expect(gen.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo estas operaciones/}));
  fireEvent.click(gen);
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  expect(global.fetch.mock.calls[1][1].body.get('confirmed_sha256')).toBe('sha123');
});
