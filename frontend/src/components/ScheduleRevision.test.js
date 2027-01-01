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

test('IFC requires explicit semantic confirmation and sends reusable prefix mapping',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({proposals:[],blockers:[],coverage:[],limitations:[],source:{kind:'ifc_space_name_longname',changes:[],added_ids:[],removed_ids:[],excluded:[],baseline_spaces:2,current_spaces:2,warning:'Confirmar campos'},files:[{file:'a.dxf',candidates:[{block:'ROOM',id_tag:'KEY',label_tag:'NAME',matching_pairs:2}]}],warning:'Confirmar esquema'})}));
  render(<ScheduleRevision/>);
  fireEvent.change(screen.getByLabelText('Cuadro anterior CSV'),{target:{files:[new File(['a'],'a.ifc')]}});
  fireEvent.change(screen.getByLabelText('Cuadro nuevo CSV'),{target:{files:[new File(['b'],'b.ifc')]}});
  fireEvent.change(screen.getByLabelText('DXF de especialidades'),{target:{files:[new File(['x'],'a.dxf')]}});
  fireEvent.click(screen.getByRole('button',{name:'Detectar cambios y sugerir esquemas'}));
  fireEvent.click(await screen.findByRole('button',{name:'Usar ROOM / KEY / NAME (2 pares)'}));
  fireEvent.change(screen.getByLabelText('Prefijo fuente 1'),{target:{value:'R-'}});
  fireEvent.change(screen.getByLabelText('Prefijo local 1'),{target:{value:'SAN-'}});
  const preview=screen.getByRole('button',{name:'Confirmar esquemas y generar propuestas'});
  expect(preview.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo que Name/}));
  expect(preview.disabled).toBe(false);
  fireEvent.click(preview);
  const body=global.fetch.mock.calls[1][1].body;
  expect(JSON.parse(body.get('manifest'))).toEqual({confirm_ifc_metadata:true,mappings:{'a.dxf':{block:'ROOM',id_tag:'KEY',label_tag:'NAME',aliases:{},prefix:{from:'R-',to:'SAN-'}}}});
});
