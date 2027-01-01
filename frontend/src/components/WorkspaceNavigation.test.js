import React from 'react';
import {render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import brand from '../brand.json';
import WorkspaceNavigation,{TOOL_GROUPS} from './WorkspaceNavigation';

test('portfolio primary, all technical utilities grouped and keyboard dismissible',async()=>{
  render(<MemoryRouter initialEntries={['/proyectos']}><WorkspaceNavigation/></MemoryRouter>);
  expect(screen.getByRole('link',{name:`${brand.name} · Inicio`}).getAttribute('href')).toBe('/');
  expect(screen.getByText(brand.name,{exact:true})).toBeTruthy();
  expect(within(screen.getByRole('navigation',{name:'Navegación principal'})).getAllByRole('link').map(l=>l.textContent)).toEqual(['Inicio','Cartera','Planos','Expediente']);
  expect(screen.getByRole('link',{name:'Cartera'}).getAttribute('aria-current')).toBe('page');
  expect(screen.queryByRole('link',{name:'CAD',exact:true})).toBeNull();
  const toggle=screen.getByRole('button',{name:'Herramientas'});
  fireEvent.click(toggle);
  const panel=screen.getByRole('navigation',{name:'Herramientas de trabajo'});
  const links=within(panel).getAllByRole('link');
  expect(links).toHaveLength(TOOL_GROUPS.flatMap(g=>g.links).length+1);
  expect(within(panel).getByRole('link',{name:'Cierre de cambios'}).getAttribute('href')).toBe('/cierre-cambios');
  expect(within(panel).queryByRole('link',{name:/Cabidas/i})).toBeNull();
  fireEvent.keyDown(panel,{key:'Escape'});
  await waitFor(()=>expect(screen.queryByRole('navigation',{name:'Herramientas de trabajo'})).toBeNull());
  expect(document.activeElement).toBe(toggle);
});

test('tool link changes location and closes menu without hiding the active breadcrumb',async()=>{
  render(<MemoryRouter initialEntries={['/proyectos']}><WorkspaceNavigation/></MemoryRouter>);
  fireEvent.click(screen.getByRole('button',{name:'Herramientas'}));
  fireEvent.click(screen.getByRole('link',{name:'Control de entrega'}));
  await waitFor(()=>expect(screen.queryByRole('navigation',{name:'Herramientas de trabajo'})).toBeNull());
  expect(screen.getByText('Herramientas · Control de entrega')).toBeTruthy();
});
