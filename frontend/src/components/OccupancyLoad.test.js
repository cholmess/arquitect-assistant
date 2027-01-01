import {useState} from 'react';
import {fireEvent,render,screen} from '@testing-library/react';
import OccupancyLoad,{EMPTY_OCCUPANCY,badOccupancy,occupancyOptions} from './OccupancyLoad';

const load={mode:'vivienda',persons:5,pending:[],proposed:{a:'vivienda',b:'no_suma',c:null},uses:[{key:'oficinas',group:'Oficinas',name:'Oficinas',m2_per_person:10},{key:'reuniones',group:'Otros',name:'Salones de reuniones',m2_per_person:.8}]};
const areas={gross_m2:149.76,floors:[{level:'Piso 1',rooms:[{id:'a',number:'101',name:'Estar',m2:40},{id:'b',number:'',name:'Baño',m2:5},{id:'c',number:'',name:'Recinto 7',m2:9}]}]};
let now;
function Page({start=load}){const [value,setValue]=useState(EMPTY_OCCUPANCY);now=value;return <OccupancyLoad load={start} areas={areas} value={value} onChange={setValue}/>;}

test('a house needs nothing, and several dwellings are typed as areas',()=>{
  render(<Page/>);
  expect(screen.getByText('5 personas')).toBeTruthy();
  expect(occupancyOptions(now)).toEqual({});
  const field=screen.getByLabelText('Superficie útil de cada vivienda, en m²');
  fireEvent.change(field,{target:{value:'55; 72,5'}});
  expect(occupancyOptions(now)).toEqual({occupancy:{mode:'vivienda',units:[55,72.5]}});
  fireEvent.change(field,{target:{value:'55; x'}});
  expect(badOccupancy(now)).toBe(true);
});

test('each room can change its use or count fixed seats',()=>{
  render(<Page start={{...load,mode:'recintos',persons:null,pending:['falta el uso de 1 recinto en Piso 1']}}/>);
  expect(screen.getByText('Falta para el total: falta el uso de 1 recinto en Piso 1.')).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Uso de Recinto 7'),{target:{value:'reuniones'}});
  fireEvent.change(screen.getByLabelText('Uso de 101 Estar'),{target:{value:'asientos'}});
  expect(badOccupancy(now)).toBe(true);
  fireEvent.change(screen.getByLabelText('Asientos de 101 Estar'),{target:{value:'24'}});
  expect(badOccupancy(now)).toBe(false);
  expect(occupancyOptions(now)).toEqual({occupancy:{mode:'recintos',rooms:{a:{seats:24},c:'reuniones'}}});
  fireEvent.change(screen.getByLabelText('Uso de 101 Estar'),{target:{value:'vivienda'}});
  expect(now.rooms).toEqual({c:'reuniones'});
});
