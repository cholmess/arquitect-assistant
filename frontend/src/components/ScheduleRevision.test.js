import {fireEvent,render,screen} from '@testing-library/react';
import ScheduleRevision from './ScheduleRevision';

test('suggests mappings but requires user selection before preview',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({source:{changes:[{id:'R1',before:'A',after:'B'}],added_ids:[],removed_ids:[]},files:[{file:'a.dxf',candidates:[{block:'ROOM',id_tag:'KEY',label_tag:'NAME',matching_pairs:2}]}],warning:'Confirmar esquema'})}));
  render(<ScheduleRevision/>);
  fireEvent.change(screen.getByLabelText('Cuadro anterior CSV'),{target:{files:[new File(['a'],'a.csv')]}});
  fireEvent.change(screen.getByLabelText('Cuadro nuevo CSV'),{target:{files:[new File(['b'],'b.csv')]}});
  fireEvent.change(screen.getByLabelText('DXF de especialidades'),{target:{files:[new File(['x'],'a.dxf')]}});
  fireEvent.click(screen.getByRole('button',{name:'Detectar cambios y sugerir esquemas'}));
  const candidate=await screen.findByRole('button',{name:'Usar ROOM / KEY / NAME (2 pares)'});
  expect(screen.getByRole('button',{name:'Confirmar esquemas y generar propuestas'}).disabled).toBe(true);
  fireEvent.click(candidate);
  expect(screen.getByRole('button',{name:'Confirmar esquemas y generar propuestas'}).disabled).toBe(false);
});
