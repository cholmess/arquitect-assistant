import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import OfficeMemory,{Lessons} from './OfficeMemory';
import {OfficeContext} from './OfficeContext';

const memory={office:'a',can:true,plans:[],details:{},lessons:[{id:'l1',text:'Cotas al eje',who:'Ana',at:'2027-01-02T12:00:00+00:00'}],
  suggestions:[{kind:'detalle',key:'sill_m',value:1,text:'Antepecho, 1 m',before:.9,times:2,who:['Ana','Beto']}],catalog:{details:[{key:'sill_m',label:'Antepecho',value:.9,low:.3,high:1.5,unit:'m'}]}};
let sent,found;
beforeEach(()=>{sent=[];found=memory;window.confirm=()=>true;global.fetch=jest.fn(async(url,o)=>{if(o.method!=='GET')sent.push([o.method,url.split('/shared-office')[1],o.body&&JSON.parse(o.body)]);return {ok:true,status:200,headers:{get:()=>'application/json'},json:async()=>found};});});
const open=what=>render(<MemoryRouter><OfficeContext.Provider value={{key:'k',state:{office:'Norte',rev:1,memory},refresh:async()=>{}}}>{what}</OfficeContext.Provider></MemoryRouter>);

test('somebody decides what is remembered, and can erase it',async()=>{
  open(<OfficeMemory/>);
  expect(await screen.findByText(/Se usó en 2 encargos distintos. Ana y Beto/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Recordar'}));await waitFor(()=>expect(sent).toHaveLength(1));
  await waitFor(()=>expect(screen.getByRole('button',{name:'No recordar'}).disabled).toBe(false));
  fireEvent.click(screen.getByRole('button',{name:'No recordar'}));await waitFor(()=>expect(sent).toHaveLength(2));
  await waitFor(()=>expect(screen.getByRole('button',{name:'Borrar'}).disabled).toBe(false));
  fireEvent.click(screen.getByRole('button',{name:'Borrar'}));await waitFor(()=>expect(sent).toHaveLength(3));
  expect(sent).toEqual([['POST','/memory',{kind:'detalle',key:'sill_m',value:1}],['POST','/memory/decline',{key:'sill_m',value:1}],['DELETE','/memory/l1',undefined]]);
});

test('who only follows the projects sees it without changing it',async()=>{
  found={...memory,can:false};open(<OfficeMemory/>);
  expect(await screen.findByText('Cotas al eje')).toBeTruthy();
  for(const name of [/Recordar/,/Borrar/,/Definir/,/Agregar/])expect(screen.queryByRole('button',{name})).toBeNull();
});

test('a proposal starts by saying what the office usually corrects',()=>{open(<Lessons/>);expect(screen.getByText('Cotas al eje')).toBeTruthy();});
