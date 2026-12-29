import { fireEvent, render, screen } from '@testing-library/react';
import PlanAlignment from './PlanAlignment';

test('blocked until two distinct sheets have been selected', () => {
  const pages=[{file:'arq.pdf',page:1,effective_sheet_code:'A-101'},{file:'ele.pdf',page:1,effective_sheet_code:'E-101'}];
  render(<PlanAlignment files={[]} pages={pages}/>);
  expect(screen.getByRole('button',{name:'Preparar vistas'}).disabled).toBe(true);
  expect(screen.getByText(/No detecta interferencias automáticamente/)).toBeTruthy();
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Plano base (azul)'}));
  fireEvent.click(screen.getByRole('option',{name:/arq.pdf/}));
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Especialidad a comparar (naranja)'}));
  fireEvent.click(screen.getByRole('option',{name:/arq.pdf/}));
  expect(screen.getByRole('button',{name:'Preparar vistas'}).disabled).toBe(true);
});
