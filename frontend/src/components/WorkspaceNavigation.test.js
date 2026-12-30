import React from 'react';
import {render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import WorkspaceNavigation,{TOOL_GROUPS} from './WorkspaceNavigation';

test('portfolio primary, all technical utilities grouped and keyboard dismissible',async()=>{
  render(<MemoryRouter initialEntries={['/proyectos']}><WorkspaceNavigation/></MemoryRouter>);
  expect(screen.getByRole('link',{name:'Edivetra · Cartera de proyectos'}).getAttribute('href')).toBe('/proyectos');
  expect(screen.getByText('Edivetra',{exact:true})).toBeTruthy();
  expect(screen.getByText('The AI production agent for architecture',{exact:true}).getAttribute('lang')).toBe('en');
  expect(screen.queryByText('Arquitect Assistant',{exact:true})).toBeNull();
  expect(screen.getByRole('link',{name:'Cartera'}).getAttribute('aria-current')).toBe('page');
  expect(screen.queryByRole('link',{name:'CAD',exact:true})).toBeNull();
  const toggle=screen.getByRole('button',{name:'Herramientas'});
  fireEvent.click(toggle);
  const panel=screen.getByRole('navigation',{name:'Herramientas de trabajo'});
  const links=within(panel).getAllByRole('link');
  expect(links).toHaveLength(TOOL_GROUPS.flatMap(g=>g.links).length);
  expect(within(panel).getByRole('link',{name:'Cierre de cambios'}).getAttribute('href')).toBe('/cierre-cambios');
  expect(within(panel).getByRole('link',{name:'Cabidas'}).getAttribute('href')).toBe('/cabidas');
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
