import '@testing-library/jest-dom';
import React from 'react';
import {act,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {MemoryRouter,Route,Routes} from 'react-router-dom';
import SharedOffice from './SharedOffice';
import {element,side,summary} from './officeWords';

const member=(id,name,role)=>({id,name,role,joined:true});
const team=[member('a','Ana','arquitecto'),member('b','Benja','arquitecto'),member('s','Sofía','socio')];
const project=(extra={})=>({id:'p1',name:'Casa Los Robles',stage:'Anteproyecto',lead:null,lead_name:null,due_title:'',due_date:null,days_late:null,archived:false,version:2,version_title:'Antepecho',version_at:'2027-01-01T15:00:00+00:00',waiting:[],observations:[],can:['view','comment','approve','download','propose'],...extra});
const state=(me,can,p)=>({rev:4,office:'Estudio Norte',today:'2027-01-10',stages:['Anteproyecto'],me:{...me,can},members:team,projects:[p]});
const conflict={guid:'g1',kind:'Muro',name:'Muro sur',storey:'Primer piso',conflict:'both_changed',current:[{what:'forma'}],proposal:[{what:'forma'}]};
const proposal={id:'pr1',title:'Dormitorio a estudio',reason:'Programa',author:'Benja',base:1,mine:false,status:'open',created_at:'2027-01-01T15:00:00+00:00',changes:{counts:{added:0,removed:0,modified:1},items:[]},sheets:null,overlaps:[]};
const observation={id:'o1',number:1,proposal:null,proposal_title:'',version:null,author:'Benja',author_id:'b',owner:'Ana',owner_id:'a',text:'¿Lo revisó el calculista?',days:7,due:'2027-01-08',days_late:2,status:'open',created_at:'2027-01-01T15:00:00+00:00',replies:[]};

let calls,answers;
const json=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'content-type':'application/json'}});
beforeEach(()=>{
  calls=[];answers={'':()=>json({enabled:true,setup:false})};localStorage.clear();
  vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
    const path=String(url).replace(/^.*\/api\/v1\/shared-office/,''),[route]=path.split('?');
    calls.push({path,method:options.method||'GET',body:options.body,key:new Headers(options.headers).get('authorization')});
    const reply=answers[`${options.method||'GET'} ${route}`]||answers[route];
    return reply?reply():json({detail:'sin respuesta para '+path},404);
  }));
});
afterEach(()=>vi.unstubAllGlobals());
const open=async path=>{await act(async()=>{render(<MemoryRouter initialEntries={[path]}><Routes><Route path="/oficina/*" element={<SharedOffice/>}/></Routes></MemoryRouter>);});};

test('a server without shared projects says so and never asks for the office',async()=>{
  answers['']=()=>json({enabled:false});
  await open('/oficina');
  expect(await screen.findByText(/no guarda proyectos compartidos/)).toBeInTheDocument();
  expect(calls).toHaveLength(1);
});
test('an invitation is only spent when the person enters, and its key stays in this browser',async()=>{
  const token='x'.repeat(43);
  answers['POST /join']=()=>json({key:'llave'});answers['/state']=()=>json(state(team[0],['view'],project()));
  await open('/oficina#entrar='+token);
  const button=await screen.findByRole('button',{name:'Entrar'});
  expect(calls.some(c=>c.path==='/join')).toBe(false);
  fireEvent.click(button);
  expect(await screen.findByRole('heading',{name:'Estudio Norte'})).toBeInTheDocument();
  expect(JSON.parse(calls.find(c=>c.path==='/join').body)).toEqual({invite:token});
  expect(localStorage.getItem('edivetra:oficina')).toBe('llave');
  expect(calls.find(c=>c.path.startsWith('/state')).key).toBe('Bearer llave');
});
test('a removed person is told and their key is forgotten',async()=>{
  localStorage.setItem('edivetra:oficina','vieja');answers['/state']=()=>json({detail:'Tu acceso terminó.'},401);
  await open('/oficina');
  expect(await screen.findByText('Tu acceso terminó.')).toBeInTheDocument();
  expect(localStorage.getItem('edivetra:oficina')).toBeNull();
});
test('approving waits until every clash has a choice and sends it with the version reviewed',async()=>{
  localStorage.setItem('edivetra:oficina','k');
  answers['/state']=()=>json(state(team[2],['view','approve'],project()));
  answers['/projects/p1']=()=>json({versions:[],proposals:[proposal],observations:[]});
  answers['POST /proposals/pr1/preview']=()=>json({state:'conflict',version:2,conflicts:[conflict]});
  answers['POST /proposals/pr1/approve']=()=>json({version:3});
  await open('/oficina/proyecto/p1');
  fireEvent.click(await screen.findByRole('button',{name:'Revisar y decidir'}));
  expect(await screen.findByRole('button',{name:'Falta elegir en 1 elemento'})).toBeDisabled();
  fireEvent.click(within(screen.getByRole('group',{name:/Muro sur/})).getByRole('radio',{name:/Propuesta de Benja/}));
  fireEvent.click(screen.getByRole('button',{name:'Aprobar versión 3'}));
  await waitFor(()=>expect(calls.some(c=>c.path==='/proposals/pr1/approve')).toBe(true));
  expect(JSON.parse(calls.find(c=>c.path==='/proposals/pr1/approve').body)).toEqual({version:2,choices:{g1:'proposal'},note:''});
});
test('a missed deadline stays visible after the late answer',async()=>{
  localStorage.setItem('edivetra:oficina','k');let o=observation;
  answers['/state']=()=>json(state(team[0],['view'],project({can:['view','comment']})));
  answers['/projects/p1']=()=>json({versions:[],proposals:[],observations:[o]});
  await open('/oficina/proyecto/p1');
  expect(await screen.findByText('Sin respuesta. Venció hace 2 días')).toHaveClass('is-late');
  expect(screen.getByRole('button',{name:'Responder'})).toBeInTheDocument();
  o={...o,status:'answered',replies:[{author:'Ana',kind:'answered',text:'Sí.',days_late:2,at:'2027-01-10T15:00:00+00:00'}]};
  document.body.innerHTML='';
  await open('/oficina/proyecto/p1');
  expect(await screen.findByText('Respondida con 2 días de atraso')).toHaveClass('is-late');
});
test('changes read as sentences',()=>{
  expect(summary({counts:{added:1,removed:2,modified:1}})).toBe('1 elemento modificado, 1 agregado y 2 eliminados.');
  expect([element({kind:'Muro',name:'Muro sur'}),element({kind:'Puerta',name:'P1'}),element({kind:'Losa',name:''})]).toEqual(['Muro sur','Puerta P1','Losa']);
  expect([side('removed'),side([{what:'forma'}])]).toEqual(['lo eliminó','cambia de forma']);
});
