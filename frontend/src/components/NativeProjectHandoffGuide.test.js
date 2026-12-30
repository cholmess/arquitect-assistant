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
  const links=screen.getAllByRole('link');expect(links).toHaveLength(3);
  for(const [label,file] of [
   ['Descargar fuentes sintéticas: dos IFC y viñeta (ZIP)','aurora-ordinario-fuentes.zip'],
   ['Descargar fuentes sintéticas: IFC mixto y viñeta (ZIP)','vistas-mixtas-fuentes.zip']
  ]){
   const link=screen.getByRole('link',{name:label});
   expect(link.getAttribute('href')).toBe('/examples/native-training/'+file);
   expect(link.getAttribute('download')).toBe(file);
   expect(link.getAttribute('target')).toBeNull();
  }
  const starter=screen.getByRole('link',{name:'Descargar papelería neutra de borrador (ZIP)'});
  expect(starter.getAttribute('href')).toBe('/examples/neutral-stationery/edivetra-papeleria-neutra.zip');
  expect(starter.getAttribute('download')).toBe('edivetra-papeleria-neutra.zip');expect(starter.getAttribute('target')).toBeNull();
  expect(screen.getByText(/A3 sólo bloque para el operador dedicado guiado/)).toBeTruthy();
  expect(screen.getByText(/La descarga no selecciona fuentes/)).toBeTruthy();
  expect(screen.getAllByRole('button')).toHaveLength(1);
  expect(fetch).not.toHaveBeenCalled();
  fireEvent.click(toggle);expect(toggle.getAttribute('aria-expanded')).toBe('false');
 }finally{global.fetch=previous;}
});
