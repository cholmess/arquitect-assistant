import {fireEvent,render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import StudioHome from './StudioHome';
import ToolsIndex,{TOOL_NOTES} from './ToolsIndex';
import {TOOL_GROUPS} from '../WorkspaceNavigation';

const STORY=JSON.parse(readFileSync(resolve(__dirname,'../../../public/examples/recorrido/historia.json'),'utf8'));
test('start page tells what changed, who asked and what it costs',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>({ok:true,json:async()=>STORY})));
  render(<MemoryRouter><StudioHome/></MemoryRouter>);
  expect(screen.getByRole('link',{name:'Dibujar mis planos'}).getAttribute('href')).toBe('/juego');
  expect(screen.getByRole('link',{name:'Ver un proyecto completo'}).getAttribute('href')).toBe('/recorrido');
  expect(screen.getByRole('link',{name:'todas las herramientas'}).getAttribute('href')).toBe('/herramientas');
  expect(await screen.findByRole('img',{name:/Dormitorio principal más grande, Segundo piso. 1 lugar cambia/})).toBeTruthy();
  expect(screen.getByText('de 16,8 m² a 18,0 m²')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/Por aprobar.*Cocina abierta al pasillo.*Constructora.*2\.400\.000.*10 días/}));
  expect(screen.getByRole('img',{name:/Cocina abierta al pasillo/})).toBeTruthy();
  expect(screen.getByText('Casa Los Robles es un proyecto ficticio',{exact:false})).toBeTruthy();
  vi.unstubAllGlobals();
});
test('the tools page names and explains every tool',()=>{
  render(<MemoryRouter><ToolsIndex/></MemoryRouter>);
  for(const [name,path] of TOOL_GROUPS.flatMap(g=>g.links)){
    expect(TOOL_NOTES[path]).toBeTruthy();
    expect(screen.getByRole('link',{name}).getAttribute('href')).toBe(path);
  }
});
