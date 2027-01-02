import {fireEvent,render,screen,within} from '@testing-library/react';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {MemoryRouter} from 'react-router-dom';
import Recorrido from './Recorrido';

const STORY=JSON.parse(readFileSync(resolve(__dirname,'../../../public/examples/recorrido/historia.json'),'utf8'));
test('the fictional project can be followed from the change to the sheet',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>({ok:true,json:async()=>STORY})));
  render(<MemoryRouter><Recorrido/></MemoryRouter>);
  expect(await screen.findByText('Proyecto ficticio')).toBeTruthy();
  expect(screen.getByText('$2.270.000')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/Dormitorio principal más grande/}));
  expect(screen.getByText('de 16,8 m² a 18,0 m²')).toBeTruthy();
  expect(screen.getByText('Benjamín Soto lo propuso y Sofía Rojas lo aprobó.')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Antes'}));
  expect(screen.getAllByText('16,8 m²')).toHaveLength(2);
  const signed=screen.getByRole('region',{name:'Qué cambió desde que se firmó el contrato'});
  expect(within(signed).getByText('+1,82')).toBeTruthy();
  expect(within(signed).getByText('Mandante, según declaró la oficina.')).toBeTruthy();
  const pay=screen.getByRole('region',{name:'Qué está pagando el mandante'});
  expect(within(pay).getByText('Cobra $2.150.000, pero el cambio se presentó por $1.850.000.')).toBeTruthy();
  expect(within(pay).getByText('Memoria de cálculo firmada: no figura como entregado.')).toBeTruthy();
  expect(within(pay).getAllByText('No cumple')).toHaveLength(1);expect(within(pay).getAllByText('Falta')).toHaveLength(1);
  expect(screen.getByText('Vence sin respuesta')).toBeTruthy();
  fireEvent.click(within(screen.getByRole('group',{name:'Láminas'})).getByRole('button',{name:/Cortes/}));
  expect(screen.getByRole('img',{name:'Lámina A-04, Cortes'})).toBeTruthy();
  vi.unstubAllGlobals();
});
