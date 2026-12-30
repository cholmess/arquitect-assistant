import React from 'react';
import {render,screen,fireEvent,within,waitFor} from '@testing-library/react';
import {MemoryRouter,useLocation} from 'react-router-dom';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import ProjectWorkspace from './ProjectWorkspace';
import {validatePlusDraft,createFromPlus} from './plusProjectDraft';
import {readLocalWorkspace} from './dossierModel';

const draft={schema:'edivetra-plus-project-draft/v1',name:'Local experimental',code:'',report_sha256:'a'.repeat(64),source_status:'synthetic'};
beforeAll(()=>{Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});});
const old=process.env.REACT_APP_ENABLE_EDIVETRA_PLUS;
beforeEach(()=>{localStorage.clear();process.env.REACT_APP_ENABLE_EDIVETRA_PLUS='true';});
afterEach(()=>{if(old===undefined)delete process.env.REACT_APP_ENABLE_EDIVETRA_PLUS;else process.env.REACT_APP_ENABLE_EDIVETRA_PLUS=old;});
function DisplayState(){const current=useLocation();return <span data-testid="state">{JSON.stringify(current.state)}</span>;}
function start(value=draft){return render(<MemoryRouter initialEntries={[{pathname:'/proyectos',state:{plusDraft:value}}]}><ProjectWorkspace/><DisplayState/></MemoryRouter>);}
test('strictly limited route draft, no extra fields or control characters',()=>{
 expect(validatePlusDraft(draft)).toEqual(draft);
 for(const value of [{...draft,latitude:-33.4},{...draft,name:' x'},{...draft,name:'x\nY'},{...draft,report_sha256:'x'.repeat(64)},{...draft,code:'Lote'},{...draft,source_status:'verified'}])expect(validatePlusDraft(value)).toBeNull();
 const d=createFromPlus({name:'Test'},'',draft),item=d.items.find(i=>i.custom);
 expect(item.status).toBe('missing');expect(item.evidence).toEqual([]);expect(item.review).toBeNull();expect(item.submission).toBeNull();
 expect(item.description).toContain(draft.report_sha256);expect(item.description).toContain('Ejemplo ficticio');
});
test('route state is consumed; navigation never creates, opening form does not commit, explicit creation records only a missing review requirement',async()=>{
 start();const banner=await screen.findByRole('region',{name:'Borrador experimental Plus'});
 await waitFor(()=>expect(screen.getByTestId('state').textContent).toBe('null'));
 expect(readLocalWorkspace().projects).toHaveLength(0);
 fireEvent.click(within(banner).getByRole('button',{name:'Abrir formulario de nuevo proyecto Plus'}));
 const dialog=screen.getByRole('dialog');expect(within(dialog).getByLabelText('Nombre del proyecto').value).toBe(draft.name);expect(within(dialog).getByLabelText('Plantilla documental inicial').value).toBe('prospect_feasibility');
 expect(readLocalWorkspace().projects).toHaveLength(0);
 fireEvent.click(within(dialog).getByRole('button',{name:'Crear proyecto'}));
 await screen.findByRole('heading',{name:draft.name});
 await waitFor(()=>expect(readLocalWorkspace().projects).toHaveLength(1));
 const [d]=readLocalWorkspace().projects;expect(d.project.name).toBe(draft.name);
 expect(d.project.template).toBe('prospect_feasibility');expect(d.items).toHaveLength(5);expect(d.items.every(i=>i.status==='missing'&&i.applicabilityDecision===null&&!i.evidence.length&&!i.review&&!i.submission)).toBe(true);
 const item=d.items.find(i=>i.id==='prospect_report');expect(item.status).toBe('missing');expect(item.evidence).toEqual([]);
 expect(item.review).toBeNull();expect(item.submission).toBeNull();expect(item.description).toContain(draft.report_sha256);expect(item.description).toContain('Ejemplo ficticio');
 expect(screen.queryByRole('region',{name:'Borrador experimental Plus'})).toBeNull();
});
test('cancel and disabled or invalid state do not create projects',async()=>{
 const first=start();const banner=await screen.findByRole('region',{name:'Borrador experimental Plus'});
 fireEvent.click(within(banner).getByRole('button',{name:'Abrir formulario de nuevo proyecto Plus'}));
 fireEvent.click(within(screen.getByRole('dialog')).getByRole('button',{name:'Cancelar'}));
 expect(readLocalWorkspace().projects).toHaveLength(0);first.unmount();
 const invalid=start({...draft,report_sha256:'bad'});expect(screen.queryByRole('region',{name:'Borrador experimental Plus'})).toBeNull();invalid.unmount();
 process.env.REACT_APP_ENABLE_EDIVETRA_PLUS='false';start();expect(screen.queryByRole('region',{name:'Borrador experimental Plus'})).toBeNull();
 expect(readLocalWorkspace().projects).toHaveLength(0);
});
