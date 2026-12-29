import React from 'react';
import {fireEvent,render,screen} from '@testing-library/react';
import {ProjectReporting,PortfolioReporting} from './DossierReporting';
const H='a'.repeat(64);
function d(id,archivedAt=null){
 return {project:{id,name:'Proyecto '+id,code:id,dueDate:'2027-01-05',owner:'Coordinador',archivedAt},items:[
  {id:'a',title:'Planos de arquitectura',discipline:'architecture',phase:'design',required:true,revision:'A',dueDate:'2026-12-29',status:'received',evidence:[{revision:'A',sha256:H}],owner:'Ana',applicability:'conditional',applicabilityDecision:null},
  {id:'b',title:'Cuadro de equipos',discipline:'electricity',phase:'issue',required:true,revision:'B',dueDate:'2026-12-28',status:'missing',evidence:[],owner:'Luis',applicability:'base'},
  {id:'c',title:'Informe final',discipline:'architecture',phase:'issue',required:true,revision:'A',dueDate:'2026-12-30',status:'reviewed',evidence:[{revision:'A',sha256:H}],owner:'Eva',applicability:'base',
   review:{actor:'Eva',at:'2026-12-28T00:00:00Z',note:'revisado',revision:'A',hashes:[H]}}
 ]};
}
test('project reports active requirements, explicit applicability, read-only board, month and agenda',()=>{
  render(<ProjectReporting dossier={d('A')} asOf="2026-12-29"/>);
  expect(screen.getByText('33%')).toBeTruthy();
  expect(screen.getByText(/1 condicionales requeridos por confirmar/)).toBeTruthy();
  expect(screen.getByText('Bloqueos requeridos (2)')).toBeTruthy();
  fireEvent.click(screen.getByRole('tab',{name:'Kanban'}));
  expect(screen.getByText(/Tablero de solo lectura/)).toBeTruthy();
  expect(screen.getByText('Planos de arquitectura')).toBeTruthy();
  expect(screen.getAllByText('Aplicabilidad pendiente').length).toBeGreaterThan(0);
  fireEvent.click(screen.getByRole('tab',{name:'Calendario'}));
  expect(screen.getByRole('button',{name:'2026-12-29 · 1 evento'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'2026-12-29 · 1 evento'}));
  expect(screen.getByText('Agenda del 2026-12-29')).toBeTruthy();
  expect(screen.queryByText('Cuadro de equipos')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Mes siguiente'}));
  expect(screen.getByText('2027-01')).toBeTruthy();
  expect(screen.getByRole('button',{name:'2027-01-05 · 1 evento'})).toBeTruthy();
});
test('portfolio excludes archived project from aggregate, can open project and export HTML',()=>{
  const select=jest.fn();global.URL.createObjectURL=jest.fn(()=> 'blob:report');global.URL.revokeObjectURL=jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<PortfolioReporting dossiers={[d('A'),d('B','2026-12-01')]} asOf="2026-12-29" onSelectProject={select}/>);
  expect(screen.getByText(/1 proyectos activos · 1 archivados/)).toBeTruthy();
  expect(screen.queryByText('Proyecto B')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Abrir proyecto Proyecto A'}));expect(select).toHaveBeenCalledWith('A');
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Proyectos visibles'}));fireEvent.click(screen.getByRole('option',{name:'Todos'}));
  expect(screen.getByText('Proyecto B')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Descargar informe HTML imprimible'}));
  expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
  expect(URL.createObjectURL.mock.calls[0][0].type).toBe('text/html;charset=utf-8');
  fireEvent.change(screen.getByLabelText('Fecha de corte'),{target:{value:''}});
  expect(screen.getByText('Selecciona una fecha de corte válida.')).toBeTruthy();
});
