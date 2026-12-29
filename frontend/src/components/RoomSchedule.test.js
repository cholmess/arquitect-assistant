import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import RoomSchedule from './RoomSchedule';
test('schedule and template produce selected quantity proposals with explicit approval',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({proposed:4,requested_placements:6,rules_count:2,resolved_rows:[{}],schedule_blockers:[{row:3,room:'X',reason:'missing'}],placement_proposal:{blocked:[],limitations:['revision']},limitations:['review'],confirmation_sha256:'s'}),blob:async()=>new Blob(['zip'])}));
  URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<RoomSchedule model={new File(['a'],'a.ifc')} config={{levels:[]}} catalog={{anchors:[]}}/>);
  fireEvent.change(screen.getByLabelText('Cuadro de equipos CSV'),{target:{files:[new File(['a'],'s.csv')]}});
  fireEvent.change(screen.getByLabelText('Biblioteca de plantillas JSON'),{target:{files:[new File(['b'],'t.json')]}});
  fireEvent.click(screen.getByRole('button',{name:'Proponer documentación por cuadro'}));
  await screen.findByText('4/6 colocaciones · 2 reglas agrupadas');
  const btn=screen.getByRole('button',{name:'Exportar paquete generado desde cuadro'});
  expect(btn.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo los datos y plantillas/}));
  fireEvent.click(btn);
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  expect(global.fetch.mock.calls[1][1].body.get('confirmation_sha256')).toBe('s');
});
