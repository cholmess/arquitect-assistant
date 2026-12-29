import {MemoryRouter} from 'react-router-dom';
import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import CadRoomDrafting from './CadRoomDrafting';
test('CAD input inventory requires explicit room identity and units before catalog',async()=>{
  global.fetch=jest.fn(async(url)=>({ok:true,json:async()=>url.endsWith('/inventory')?{dxf_version:'AC1015',modelspace_entities:3,insunits:4,layers:[{name:'ROOMS',closed_polylines:1},{name:'TAGS',closed_polylines:0}]}:{anchors:[{anchor_id:'a1',name:'R1',label:'R1',position_m:[1,2]}],omitted:[],catalog_sha256:'c'}}));
  render(<MemoryRouter><CadRoomDrafting/></MemoryRouter>);
  fireEvent.change(screen.getByLabelText('DXF arquitectónico base'),{target:{files:[new File(['a'],'p.dxf')]}});
  fireEvent.click(screen.getByRole('button',{name:'Inspeccionar capas y unidades'}));
  await screen.findByText(/AC1015/);
  const btn=screen.getByRole('button',{name:'Extraer recintos CAD'});
  expect(btn.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo unidades y/}));
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Capa de límites de recintos'}));fireEvent.click(await screen.findByRole('option',{name:'ROOMS (1 cerradas)'}));
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Capa de identidad'}));fireEvent.click(await screen.findByRole('option',{name:'TAGS (0 cerradas)'}));
  expect(btn.disabled).toBe(false);fireEvent.click(btn);
  await screen.findByText('1 recintos elegibles · 0 omisiones');
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  expect(JSON.parse(global.fetch.mock.calls[1][1].body.get('manifest')).unit).toBe('mm');
});
