import '@testing-library/jest-dom';
import React from 'react';
import {act,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter,Route,Routes} from 'react-router-dom';
import SharedOffice from './SharedOffice';
import WorkspaceNavigation from '../WorkspaceNavigation';
import {mark,money,price,readMoney,term,writeMoney} from './clientWords';

const at='2027-01-01T15:00:00+00:00',open={status:'open',decider:'',decided_at:null,note:'',author:'Sofía',created_at:at};
const change={id:'c1',title:'Ventana más ancha',reason:'',asked_by:'',cost:null,delay:null,first:false,answer:'',replaced:false,replaces:null,...open};
const payment={id:'e1',number:1,title:'Anteproyecto',extra:false,amount:12050,currency:'UF',message:'',paid_on:null,checks:[{ok:true,text:'Plantas: en la entrega 1 (A-01).'},{ok:false,text:'Cortes: la entrega 1 no trae láminas.'}],...open};
const view={id:'p1',name:'Casa Los Robles',stage:'Anteproyecto',archived:false,lead_name:'',due_title:'',due_date:null,days_late:null,company:'Inmobiliaria Sur',model:false,active:true,people:[{id:'m',name:'Marta',joined_at:at}],
  deliveries:[{id:'d1',number:1,author:'Sofía',created_at:at,message:'',due:'2027-01-08',days_late:-7,first:true,diff:null,sheets:null,sheets_error:'',sheet_changes:null,areas:{},changes:[change]}],
  accepted:{changes:0,priced:0,cost:0,delay:0},pending:{changes:1,priced:0,cost:0,delay:0},questions:[],plan:null,new_plan:null,payments:[payment],paid:{CLP:0,UF:0},alerts:[],waiting:[],intact:true,events:[]};
const state={client:true,rev:3,office:'Estudio Norte',today:'2027-01-01',me:{id:'m',name:'Marta',company:'Inmobiliaria Sur'},projects:[view]};

let calls;
const json=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'content-type':'application/json'}});
beforeEach(()=>{
  calls=[];localStorage.clear();localStorage.setItem('edivetra:oficina','k');
  vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
    const path=String(url).replace(/^.*\/api\/v1\/shared-office/,'');calls.push({path,body:options.body&&JSON.parse(options.body)});
    return path===''?json({enabled:true}):path.startsWith('/state')?json(state):path==='/client/projects/p1'?json(view):json({});
  }));
});
afterEach(()=>vi.unstubAllGlobals());
const enter=()=>act(async()=>{render(<MemoryRouter initialEntries={['/oficina']}><WorkspaceNavigation/><Routes><Route path="/oficina/*" element={<SharedOffice/>}/></Routes></MemoryRouter>);});

test('a client goes straight to their project, without the tools of the office',async()=>{
  await enter();
  expect(await screen.findByRole('heading',{name:'Casa Los Robles'})).toBeInTheDocument();
  expect(screen.getByRole('link',{name:'Tus proyectos'})).toBeInTheDocument();
  expect(screen.queryByRole('link',{name:'Planos'})).toBeNull();
  expect(screen.getAllByText('No dice')).toHaveLength(3);
});
test('accepting an incomplete payment says so and sends what was missing',async()=>{
  await enter();
  expect(await screen.findByText('Todavía falta algo de lo acordado para este pago.')).toHaveClass('is-late');
  fireEvent.click(screen.getByRole('button',{name:'Dar mi conformidad'}));
  expect(screen.getByText(/aunque hay un punto pendiente/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Aceptar con lo que falta'}));
  await waitFor(()=>expect(calls.find(c=>c.path==='/client/payments/e1/decide')?.body).toEqual({ok:true,note:'',missing:['Cortes: la entrega 1 no trae láminas.']}));
});
test('an objection needs a reason',async()=>{
  await enter();
  await screen.findByRole('heading',{name:'Ventana más ancha'});
  fireEvent.click(screen.getAllByRole('button',{name:'Objetar'})[1]);
  expect(screen.getByLabelText(/Qué objetas/)).toBeRequired();
  fireEvent.change(screen.getByLabelText(/Qué objetas/),{target:{value:'Falta el costo'}});
  fireEvent.click(screen.getByRole('button',{name:'Enviar objeción'}));
  await waitFor(()=>expect(calls.find(c=>c.path==='/client/changes/c1/decide')?.body).toEqual({ok:false,note:'Falta el costo'}));
});
test('amounts survive the trip in pesos and in UF',()=>{
  expect([readMoney('$1.240.000'),readMoney('-50.000'),readMoney('1,5')]).toEqual([1240000,-50000,null]);
  expect([readMoney('UF 1.180,5','UF'),readMoney('120','UF'),readMoney('1,234','UF')]).toEqual([118050,12000,null]);
  expect([money(118050,'UF'),money(12000,'UF'),money(-850000)]).toEqual(['UF 1.180,50','UF 120','-$850.000']);
  expect(readMoney(writeMoney(118050,'UF'),'UF')).toBe(118050);
  expect([price(null),price(0),price(850000),term(0),term(1),term(-3)]).toEqual(['No dice','Sin costo','+$850.000','Sin cambio','+1 día','−3 días']);
});
test('the client reads what the builder got beyond the contract, from its own route',async()=>{
  view.works={company:'Constructora Andes',delivery:1,decider:'Pedro',decided_at:at,unapproved:['Muro más alto'],comparison:{contract:1,now:2,state:'ready',verdict:'La entrega 2 no es igual al plano contratado.',reason:'',unmeasured:'',identity:true,counts:{added:0,removed:0,modified:1},items:[],more:0,gross:null,floors:[],quantities:[],
    changes:[{version:2,delivery:2,title:'Muro más alto',reason:'',undone:false,elements:[],quantities:[],facts:[{what:'Entrega',text:'Llegó en la entrega 2.'}]}]}};
  try{
    await enter();
    const part=(await screen.findByRole('heading',{name:'Lo contratado con la constructora'})).closest('section');
    expect(part).toHaveTextContent('La entrega 2 no es igual al plano contratado.');expect(part).toHaveTextContent('En obraLlegó en la entrega 2.');
    fireEvent.click(Array.from(part.querySelectorAll('button')).find(b=>b.textContent==='Ver en el plano'));
    await waitFor(()=>expect(calls.some(c=>c.path==='/client/projects/p1/drawing')).toBe(true));
    expect(calls.some(c=>c.path.startsWith('/builder'))).toBe(false);
  }finally{delete view.works;}
});
test('a payment says that sheets and documents were only looked for',async()=>{
  const was=payment.checks;payment.checks=[{ok:true,kind:'sheets',text:'Plantas: en la entrega 1 (A-01).'},{ok:true,kind:'paper',text:'Resolución: recibido el 1 de enero.'},{ok:true,text:'Cobra UF 120,50 de los UF 120,50 acordados.'}];
  try{
    await enter();
    expect(await screen.findByText('Está lo que pide el plan y el monto calza.')).toBeInTheDocument();
    expect(screen.getByText(/No revisa si están completos ni bien hechos\./)).toBeInTheDocument();
    expect(['Hay láminas','Recibido','Cumple'].map(t=>screen.getAllByText(t).length)).toEqual([1,1,1]);
  }finally{payment.checks=was;}
  expect([mark({ok:false,kind:'paper'}),mark({ok:null,kind:'sheets'}),mark({ok:false})]).toEqual(['Falta','Por confirmar','No cumple']);
});
test('sheets that could not be drawn are not shown as gone',async()=>{
  const d=view.deliveries[0],was={...d};
  Object.assign(d,{first:false,sheets:[{code:'A-01',title:'Planta',proposed:false}],sheets_failed:{especialidades:'El modelo tarda demasiado.'},sheet_changes:{changed:[],added:[],gone:[],same:1,unknown:[{part:'especialidades',reason:'El modelo tarda demasiado.'}]}});
  try{
    await enter();
    expect(await screen.findByText(/No se pudieron dibujar las láminas de especialidades/)).toBeInTheDocument();
    expect(screen.getByText(/No se pudo comparar con la entrega anterior: especialidades\./)).toBeInTheDocument();
    expect(screen.queryByText(/salen/)).toBeNull();
  }finally{Object.assign(d,was);delete d.sheets_failed;}
});
