import '@testing-library/jest-dom';
import React from 'react';
import {act,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {MemoryRouter,Route,Routes} from 'react-router-dom';
import {ReleaseSessionProvider} from '../ReleaseSession';
import ProjectWorkspace from '../ProjectWorkspace';
import {LOCAL_KEY,createDossier,emptyWorkspace,saveProject,setProjectArchived} from '../dossierModel';
import {alone,origin,readPortfolio} from '../localPortfolio';
import SharedOffice from './SharedOffice';

const json=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'content-type':'application/json'}});
const ana={id:'a',name:'Ana Díaz',role:'arquitecto',joined:true},sofia={id:'s',name:'Sofía Rojas',role:'socio',joined:true};
const office=(extra={})=>({id:'p1',name:'Casa Sur',stage:'Anteproyecto',lead:null,lead_name:null,due_title:'',due_date:null,days_late:null,archived:false,version:0,waiting:[],observations:[],can:['view','documents'],documents:null,...extra});
const kept=(d,extra={})=>({rev:1,required:5,reviewed:0,received:0,overdue:0,owner:'',origin:origin(d),origin_events:d.history.length,origin_last:d.history.at(-1).at,...extra});
let calls,answers,me,can,projects,rev;
beforeEach(()=>{
  calls=[];me=sofia;can=['view','manage'];projects=[];rev=1;localStorage.clear();localStorage.setItem('edivetra:oficina','k');
  answers={'':()=>json({enabled:true,setup:false}),'/state':()=>json({rev:rev++,office:'Estudio',today:'2027-01-10',stages:['Anteproyecto'],me:{...me,can},members:[ana,sofia],projects})};
  vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
    const path=String(url).replace(/^.*\/api\/v1\/shared-office/,'').split('?')[0],method=options.method||'GET';
    calls.push({path,method,body:options.body&&JSON.parse(options.body)});
    const reply=answers[`${method} ${path}`]||answers[path];return reply?reply():json({detail:'nada en '+path},404);
  }));
});
afterEach(()=>vi.unstubAllGlobals());
const store=(...list)=>{let w=emptyWorkspace();for(const d of list)w=saveProject(w,d,{select:false});localStorage.setItem(LOCAL_KEY,JSON.stringify(w));return localStorage.getItem(LOCAL_KEY);};
const open=async path=>{await act(async()=>{render(<MemoryRouter initialEntries={[path]}><ReleaseSessionProvider><Routes><Route path="/oficina/*" element={<SharedOffice/>}/><Route path="/proyectos" element={<ProjectWorkspace/>}/></Routes></ReleaseSessionProvider></MemoryRouter>);});};
const sent=(method,path)=>calls.filter(c=>c.method===method&&c.path===path);

test('projects of this browser join the same table and move whole, without touching the copy',async()=>{
  const a=createDossier({name:'Casa Norte',owner:'Ana Díaz'},'Ana'),b=createDossier({name:'Local Centro'},'Ana'),twin=createDossier({name:'casa sur'},'Ana'),raw=store(a,b,twin);
  projects=[office()];
  answers['POST /documents']=()=>json({id:'p2'});
  await open('/oficina');
  const row=(await screen.findByRole('link',{name:'Casa Norte'})).closest('tr');
  expect(row).toHaveTextContent('Sólo en este navegador');expect(row).toHaveTextContent('Ana Díaz');
  // The one that shares its name with a project of the office is left for somebody to decide.
  fireEvent.click(screen.getByRole('button',{name:'Pasar 2 proyectos a la oficina'}));
  await waitFor(()=>expect(sent('POST','/documents')).toHaveLength(2));
  expect(sent('POST','/documents').map(c=>c.body)).toEqual([a,b].map(d=>({body:alone(d)})));
  fireEvent.click(await screen.findByRole('button',{name:'Pasar casa sur a la oficina'}));
  await waitFor(()=>expect(screen.getByRole('button',{name:'Pasar a la oficina'})).toBeEnabled());
  fireEvent.click(screen.getByRole('button',{name:'Pasar a la oficina'}));
  await waitFor(()=>expect(sent('POST','/documents')).toHaveLength(3));
  expect(sent('POST','/documents')[2].body).toEqual({body:alone(twin),project:'p1'});
  expect(localStorage.getItem(LOCAL_KEY)).toBe(raw);
});
test('an architect without a project to join is told who creates it',async()=>{
  me=ana;can=['view'];store(createDossier({name:'Casa Norte'},'Ana'));
  await open('/oficina');
  fireEvent.click(await screen.findByRole('button',{name:'Pasar Casa Norte a la oficina'}));
  expect(screen.getByText(/un socio o el gerente general debe crear antes/)).toBeInTheDocument();
});
test('a copy that changed after moving is shown, never hidden',async()=>{
  const d=createDossier({name:'Casa Norte'},'Ana'),later=setProjectArchived(d,true,'Ana','Pausa');store(later);
  projects=[office({name:'Casa Norte',documents:kept(d)})];
  await open('/oficina');
  expect(await screen.findByText(/historial distinto al de la oficina/)).toBeInTheDocument();
});
test('a portfolio that cannot be read is announced and left alone',async()=>{
  localStorage.setItem(LOCAL_KEY,'{roto');
  await open('/oficina');
  expect(await screen.findByText(/no se pudieron leer/)).toBeInTheDocument();
  expect(localStorage.getItem(LOCAL_KEY)).toBe('{roto');
});
test('the old address leads to the office only when nothing is left behind',async()=>{
  const d=createDossier({name:'Casa Norte'},'Ana');store(d);projects=[office({name:'Casa Norte',documents:kept(d)})];
  await open('/proyectos');
  expect(await screen.findByRole('heading',{name:'Estudio'})).toBeInTheDocument();
  document.body.innerHTML='';
  store(d,createDossier({name:'Casa Nueva'},'Ana'));
  await open('/proyectos');
  expect(await screen.findByRole('region',{name:'Casa Nueva'})).toBeInTheDocument();
  expect(screen.queryByRole('region',{name:'Casa Norte'})).toBeNull();
  expect(within(screen.getByRole('region',{name:'Ya en la oficina'})).getByRole('link',{name:'Casa Norte'})).toHaveAttribute('href','/oficina/proyecto/p1/documentos');
});
test('without an answer from the office the portfolio opens as always',async()=>{
  store(createDossier({name:'Casa Norte'},'Ana'));answers['/state']=()=>json({detail:'caído'},500);
  await open('/proyectos');
  expect(await screen.findByRole('region',{name:'Casa Norte'})).toBeInTheDocument();
});
test('a change is signed by whoever is in, follows the office and waits for the latest version',async()=>{
  const d=createDossier({name:'Nombre antiguo'},'Otra persona');me=ana;
  projects=[office({due_date:'2027-03-01',documents:kept(d)})];
  answers['/projects/p1/documents']=()=>json({rev:1,body:alone(d)});
  answers['PUT /projects/p1/documents']=()=>json({rev:2});
  await open('/oficina/proyecto/p1/documentos');
  fireEvent.click(await screen.findByRole('button',{name:'Agregar requisito'}));
  expect(screen.queryByLabelText('Tu nombre declarado')).toBeNull();
  const add=()=>{fireEvent.change(screen.getByLabelText('Nombre del requisito'),{target:{value:'Mecánica de suelos'}});fireEvent.click(within(screen.getByRole('dialog')).getByRole('button',{name:/^Guardar/}));};
  add();
  await waitFor(()=>expect(sent('PUT','/projects/p1/documents')).toHaveLength(1));
  const {rev:base,body}=sent('PUT','/projects/p1/documents')[0].body,[now]=body.workspace.projects;
  expect(base).toBe(1);expect(now.project).toMatchObject({name:'Casa Sur',dueDate:'2027-03-01'});
  expect(now.history.slice(0,d.history.length)).toEqual(d.history);
  expect(now.history.slice(d.history.length).map(e=>[e.type,e.actor])).toEqual([['item_added','Ana Díaz'],['project_edited','Ana Díaz']]);
  // Somebody saved first: nothing is overwritten and the screen brings what is there.
  await waitFor(()=>expect(screen.queryByRole('dialog')).toBeNull());
  const theirs={...now,items:now.items},served=alone(theirs);
  answers['/projects/p1/documents']=()=>json({rev:3,body:served});
  answers['PUT /projects/p1/documents']=()=>json({detail:'Otra persona cambió los documentos mientras trabajabas.'},409);
  fireEvent.click(screen.getByRole('button',{name:'Agregar requisito'}));add();
  expect(await within(screen.getByRole('dialog')).findByText(/mientras trabajabas/)).toBeInTheDocument();
  expect(sent('GET','/projects/p1/documents')).toHaveLength(2);
});
test('a project without a list starts one from a template',async()=>{
  projects=[office()];answers['/projects/p1/documents']=()=>json({rev:0,body:null});answers['PUT /projects/p1/documents']=()=>json({rev:1});
  await open('/oficina/proyecto/p1/documentos');
  fireEvent.click(await screen.findByRole('button',{name:'Crear la lista'}));
  expect(await screen.findByRole('button',{name:'Agregar requisito'})).toBeInTheDocument();
  const {rev:base,body}=sent('PUT','/projects/p1/documents')[0].body;
  expect([base,body.workspace.projects[0].history[0].actor,body.workspace.projects[0].project.name]).toEqual([0,'Sofía Rojas','Casa Sur']);
});
test('reading the portfolio of a browser without one writes nothing',async()=>{
  expect(await readPortfolio()).toEqual([]);expect(localStorage.getItem(LOCAL_KEY)).toBeNull();
});
