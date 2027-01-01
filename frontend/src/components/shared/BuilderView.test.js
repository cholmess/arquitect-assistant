import '@testing-library/jest-dom';
import React from 'react';
import {act,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {MemoryRouter,Route,Routes} from 'react-router-dom';
import SharedOffice from './SharedOffice';

const at='2027-01-01T15:00:00+00:00',open={status:'open',decider:'',decided_at:null,note:'',author:'Sofía',created_at:at,due:'2027-01-08',days_late:3};
const question=(number,owes,by,text)=>({id:`q${number}`,number,owes,by,text,builder:true,client:false,author:'X',author_id:'x',owner:'Y',owner_id:'y',due:'2027-01-08',days_late:-2,status:'open',created_at:at,replies:[],proposal_title:'',delivery:2});
const side={asked:1,on_time:0,late:0,missed:1,waiting:0,worst:3};
const view={id:'p1',name:'Casa Los Robles',stage:'Obra',archived:false,lead_name:'',due_title:'',due_date:null,days_late:null,company:'Constructora Andes',model:false,active:true,days:7,people:[{id:'m',name:'Pedro',joined_at:at}],
  deliveries:[{id:'d2',number:2,message:'',first:false,current:true,changes:[{title:'Ventana más ancha',reason:'',asked_by:''}],receipts:[],sheets:null,sheets_error:'',sheet_changes:null,areas:{},...open}],
  contract:{id:'k',delivery:1,delivery_id:'d1',days:7,text:'',...open,status:'accepted',decider:'Pedro',decided_at:at},new_contract:null,
  comparison:{contract:1,now:2,state:'ready',verdict:'La entrega 2 no es igual al plano contratado.',reason:'',unmeasured:'',identity:true,counts:{added:0,removed:0,modified:1},items:[],more:0,gross:{before:100,after:102.1},floors:[],
    quantities:[{kind:'Muros',unit:'m²',before:50,after:48.5,diff:-1.5}],changes:[{version:3,delivery:2,title:'Ventana más ancha',reason:'',undone:false,elements:[],quantities:[],facts:[{what:'Lo pidió',text:'La oficina no declaró quién lo pidió.'}]}]},
  questions:[question(4,'oficina','constructora','¿Qué baranda va?'),question(5,'constructora','oficina','¿Cuándo hormigonan?')],punctuality:{oficina:side,constructora:side},waiting:[],intact:true,events:[]};
const state={builder:true,rev:3,office:'Estudio Norte',today:'2027-01-11',me:{id:'m',name:'Pedro',company:'Constructora Andes'},projects:[view]};

let calls;
const json=body=>new Response(JSON.stringify(body),{status:200,headers:{'content-type':'application/json'}});
beforeEach(()=>{
  calls=[];localStorage.clear();localStorage.setItem('edivetra:oficina','k');
  vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
    const path=String(url).replace(/^.*\/api\/v1\/shared-office/,'');calls.push({path,body:options.body&&JSON.parse(options.body)});
    return path===''?json({enabled:true}):path.startsWith('/state')?json(state):path==='/builder/projects/p1'?json(view):path.endsWith('/drawing')?new Response('{"detail":"Sin plano"}',{status:404,headers:{'content-type':'application/json'}}):json({});
  }));
});
afterEach(()=>vi.unstubAllGlobals());
const enter=()=>act(async()=>{render(<MemoryRouter initialEntries={['/oficina']}><Routes><Route path="/oficina/*" element={<SharedOffice/>}/></Routes></MemoryRouter>);});

test('a builder reads what differs from the contract and that silence is not a yes',async()=>{
  await enter();
  expect(await screen.findByText('La entrega 2 no es igual al plano contratado.')).toBeInTheDocument();
  expect(screen.getByText('+2,1 m²')).toBeInTheDocument();expect(screen.getByText('-1,5 m²')).toBeInTheDocument();
  expect(screen.getByText('La oficina no declaró quién lo pidió.')).toBeInTheDocument();
  expect(screen.getByText(/Venció hace 3 días. No se da por aceptada./)).toHaveClass('is-late');
  expect(calls.some(c=>c.path.startsWith('/client'))).toBe(false);
});
test('each company answers what it owes and closes only what it asked',async()=>{
  await enter();
  const mine=(await screen.findByText('¿Qué baranda va?')).closest('article'),theirs=screen.getByText('¿Cuándo hormigonan?').closest('article');
  expect(within(mine).getByRole('button',{name:'Cerrar sin respuesta'})).toBeInTheDocument();expect(within(mine).queryByRole('button',{name:'Responder'})).toBeNull();
  expect(within(theirs).queryByRole('button',{name:'Cerrar sin respuesta'})).toBeNull();
  fireEvent.click(within(theirs).getByRole('button',{name:'Responder'}));fireEvent.change(within(theirs).getByLabelText(/Tu respuesta/),{target:{value:'El lunes'}});fireEvent.click(within(theirs).getByRole('button',{name:'Enviar'}));
  await waitFor(()=>expect(calls.find(c=>c.path==='/builder/questions/q5')?.body).toEqual({kind:'reply',text:'El lunes'}));
});
test('objecting a delivery needs a reason',async()=>{
  await enter();
  fireEvent.click(await screen.findByRole('button',{name:'Objetar'}));
  expect(screen.getByLabelText(/Qué objetas/)).toBeRequired();
  fireEvent.change(screen.getByLabelText(/Qué objetas/),{target:{value:'Topa con la viga'}});fireEvent.click(screen.getByRole('button',{name:'Enviar objeción'}));
  await waitFor(()=>expect(calls.find(c=>c.path==='/builder/deliveries/d2/decide')?.body).toEqual({ok:false,note:'Topa con la viga'}));
});
