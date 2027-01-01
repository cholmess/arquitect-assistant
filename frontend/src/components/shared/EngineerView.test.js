import '@testing-library/jest-dom';
import React from 'react';
import {act,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {MemoryRouter,Route,Routes} from 'react-router-dom';
import SharedOffice from './SharedOffice';
import {touches} from './EngineerView';

const at='2027-01-01T15:00:00+00:00',open={status:'open',decider:'',decided_at:null,note:'',author:'Sofía',created_at:at,due:'2027-01-08',days_late:3,current:true};
const side={asked:1,on_time:0,late:0,missed:1,waiting:0,worst:3},sheets={receipts:[],sheets:null,sheets_error:'',sheet_changes:null,areas:{}};
const base={id:'p1',name:'Casa Los Robles',stage:'Obra',archived:false,lead_name:'',due_title:'',due_date:null,days_late:null,model:false,active:true,days:7,questions:[],waiting:[],intact:true,events:[]};
const item={guid:'g',ifc_class:'IfcWall',kind:'Muro',name:'Muro norte',storey:'Piso 1',status:'modified',structure:null,details:[{what:'alto',before:'2,50 m',after:'2,20 m'}]};
const bench={...base,company:'Cálculo Austral',people:[{id:'m',name:'Elena',joined_at:at}],punctuality:{oficina:side,calculista:side},
  deliveries:[{id:'r2',number:2,version:3,message:'',first:false,told:[{version:2,title:'Muro más bajo',reason:'',elements:1,unsure:1},{version:3,title:'Otro nombre',reason:'',elements:0,unsure:0}],changes:{counts:{added:0,removed:0,modified:1},items:[item],more:0,unsure:1},...sheets,...open}]};
const works={...base,company:'Constructora Andes',people:[{id:'b',name:'Pedro',joined_at:at}],contract:null,new_contract:null,comparison:null,punctuality:{oficina:side,constructora:side,ito:side},
  deliveries:[{id:'d1',number:1,message:'',first:true,changes:[],review:{id:'v1',number:1,...open},...sheets,...open}],inspector:{company:'Inspecciones Maipo',active:true,model:false,people:[{id:'i',name:'Iván',joined_at:at}],waiting:[{kind:'review',id:'v1',title:'entrega 1',due:'2027-01-08',days_late:3}]}};

let calls,state,view;
const json=body=>new Response(JSON.stringify(body),{status:200,headers:{'content-type':'application/json'}});
beforeEach(()=>{
  calls=[];localStorage.clear();localStorage.setItem('edivetra:oficina','k');
  vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
    const path=String(url).replace(/^.*\/api\/v1\/shared-office/,'');calls.push({path,body:options.body&&JSON.parse(options.body)});
    return path===''?json({enabled:true}):path.startsWith('/state')?json(state):/^\/(engineer|builder)\/projects\/p1$/.test(path)?json(view):path.endsWith('/drawing')?new Response('{"detail":"Sin plano"}',{status:404,headers:{'content-type':'application/json'}}):json({});
  }));
});
afterEach(()=>vi.unstubAllGlobals());
const enter=(kind,page,company)=>act(async()=>{view=page;state={[kind]:true,rev:3,office:'Estudio Norte',today:'2027-01-11',me:{id:'m',name:'X',company},projects:[page]};render(<MemoryRouter initialEntries={['/oficina']}><Routes><Route path="/oficina/*" element={<SharedOffice/>}/></Routes></MemoryRouter>);});

test('says what touches the structure, and what the model leaves unsaid',()=>{
  expect(touches({elements:0,unsure:0})).toBe('No toca la estructura, según el modelo');
  expect(touches({elements:1,unsure:0})).toBe('Toca 1 elemento estructural');
  expect(touches({elements:3,unsure:1})).toBe('Toca 2 elementos estructurales y 1 elemento sin declarar si es estructural');
  expect(touches({elements:2,unsure:2})).toBe('Toca 2 elementos sin declarar si son estructurales');
});
test('an engineer reviews what touches the structure, and observing needs a reason',async()=>{
  await enter('engineer',bench,'Cálculo Austral');
  expect(await screen.findByText('Desde la revisión anterior cambió 1 elemento que es o puede ser estructural.')).toBeInTheDocument();
  expect(screen.getByText(/No se da por revisada/)).toHaveClass('is-late');
  fireEvent.click(screen.getByRole('button',{name:'Observar'}));expect(screen.getByLabelText(/Qué observas/)).toBeRequired();
  fireEvent.change(screen.getByLabelText(/Qué observas/),{target:{value:'Falta la cadena'}});fireEvent.click(screen.getByRole('button',{name:'Enviar observación'}));
  await waitFor(()=>expect(calls.find(c=>c.path==='/engineer/reviews/r2/decide')?.body).toEqual({ok:false,note:'Falta la cadena'}));
  expect(calls.some(c=>/^\/(client|builder)/.test(c.path))).toBe(false);
});
test('an inspector reviews the delivery, never answers it for the builder, and says who must reply',async()=>{
  await enter('inspector',works,'Inspecciones Maipo');
  const part=(await screen.findByRole('heading',{name:'Revisión del ITO'})).closest('div');
  expect(screen.queryByRole('button',{name:'Aceptar la entrega'})).toBeNull();
  fireEvent.click(within(part).getByRole('button',{name:'Observar'}));
  fireEvent.change(within(part).getByLabelText(/Qué observas/),{target:{value:'Falta recubrimiento'}});
  fireEvent.mouseDown(within(part).getByRole('combobox'));fireEvent.click(await screen.findByRole('option',{name:'Pedro, de Constructora Andes'}));
  fireEvent.click(within(part).getByRole('button',{name:'Enviar observación'}));
  await waitFor(()=>expect(calls.find(c=>c.path==='/inspector/reviews/v1/decide')?.body).toEqual({ok:false,note:'Falta recubrimiento',owner:'b'}));
});
