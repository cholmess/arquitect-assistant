import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import NativeProjectHandoffGuide from './NativeProjectHandoffGuide';

test('native handoff is optional guidance, not an inferred task or a portal action',()=>{
 const fetch=jest.fn(),previous=global.fetch;
 global.fetch=fetch;
 try{
  render(<NativeProjectHandoffGuide/>);
  const toggle=screen.getByRole('button',{name:'Preparar borradores de planos IFC en el operador local'});
  expect(toggle.getAttribute('aria-expanded')).toBe('false');
  fireEvent.click(toggle);
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
  expect(screen.getByText('IFC separados por especialidad:')).toBeTruthy();
  expect(screen.getByText(/formulario guiado sin editar JSON/)).toBeTruthy();
  expect(screen.getByText('Un único IFC con vistas de varias especialidades:')).toBeTruthy();
  expect(screen.getByText(/No dupliques un mismo IFC/)).toBeTruthy();
  expect(screen.getByText(/descarga la orden de dibujo o candidata mixta/)).toBeTruthy();
  expect(screen.getByText(/No se coteja automáticamente/)).toBeTruthy();
  expect(screen.getByText(/Todavía se requiere revisión humana/)).toBeTruthy();
  expect(screen.queryAllByRole('link')).toHaveLength(0);
  expect(screen.getAllByRole('button')).toHaveLength(1);
  expect(fetch).not.toHaveBeenCalled();
  fireEvent.click(toggle);expect(toggle.getAttribute('aria-expanded')).toBe('false');
 }finally{global.fetch=previous;}
});
