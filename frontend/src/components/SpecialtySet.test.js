import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import SpecialtySet from './SpecialtySet';
import {openPackage} from './studio/drawingPackage';

jest.mock('./studio/drawingPackage',()=>({openPackage:jest.fn(),save:jest.fn()}));
const sheet=(code,title,specialty,specialty_title)=>({code,title,specialty,specialty_title,drawings:[title],pdf:`pdf/${code}.pdf`,dxf:`dxf/${code}.dxf`,image:'blob:'+code,pdfUrl:'blob:p',dxfUrl:'blob:d'});
const manifest={project:'Casa',scale:50,paper:'A2',paper_mm:[594,420],omitted_elements:[],omitted_labels:[],absent_specialties:['Gas','Climatización'],unclassified_elements:3};
const sheets=[sheet('E-01','Fundaciones','estructura','Estructura'),sheet('E-02','Estructura, cielo de Piso 1','estructura','Estructura'),sheet('EL-01','Electricidad, Piso 1','electricidad','Electricidad')];
beforeEach(()=>{
  URL.revokeObjectURL=jest.fn();
  openPackage.mockImplementation(async()=>({manifest,sheets,zip:'blob:z',whole:'blob:w',urls:['blob:z','blob:w']}));
  global.fetch=jest.fn(async()=>({ok:true,blob:async()=>({})}));
});
const open=()=>render(<MemoryRouter><SpecialtySet/></MemoryRouter>);
const load=()=>fireEvent.change(screen.getByLabelText('Modelo IFC con especialidades'),{target:{files:[new File(['a'],'mi-casa.ifc')]}});

test('sheets are grouped by specialty and what the model lacks is said',async()=>{
  const page=open();load();fireEvent.click(screen.getByRole('button',{name:'Dibujar especialidades'}));
  await screen.findByRole('img',{name:'Lámina E-01: Fundaciones'});
  expect(global.fetch.mock.calls[0][0]).toBe('/api/v1/specialty-set/generate');
  expect(JSON.parse(global.fetch.mock.calls[0][1].body.get('options'))).toEqual({scale:'auto',paper:'auto'});
  expect(screen.getByRole('group',{name:'Estructura'}).querySelectorAll('button').length).toBe(2);
  fireEvent.click(screen.getByRole('button',{name:'EL-01 Electricidad, Piso 1'}));
  expect(screen.getByRole('img',{name:'Lámina EL-01: Electricidad, Piso 1'})).toBeTruthy();
  expect(screen.getByText('El modelo no trae gas ni climatización.')).toBeTruthy();
  expect(screen.getByText(/3 elementos no dicen a qué sistema pertenecen/)).toBeTruthy();
  // Files that lack the last change are not offered.
  fireEvent.change(screen.getByLabelText('Proyecto'),{target:{value:'Otra casa'}});
  expect(screen.queryByRole('button',{name:'Descargar PDF completo'})).toBeNull();
  page.unmount();expect(URL.revokeObjectURL).toHaveBeenCalledTimes(2);
});

test('a model with architecture only is explained and the form stays',async()=>{
  global.fetch=jest.fn(async()=>({ok:false,status:422,json:async()=>({detail:'El modelo sólo trae arquitectura.'})}));
  open();load();fireEvent.click(screen.getByRole('button',{name:'Dibujar especialidades'}));
  await screen.findByText('El modelo sólo trae arquitectura.');
  await waitFor(()=>expect(screen.getByRole('button',{name:'Dibujar especialidades'}).disabled).toBe(false));
  expect(screen.getByText('mi-casa.ifc')).toBeTruthy();
});
