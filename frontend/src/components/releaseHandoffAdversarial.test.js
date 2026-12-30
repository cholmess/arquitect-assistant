import React from 'react';
import {act,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter,Routes,Route} from 'react-router-dom';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import {ReleaseSessionProvider,ReleaseSessionBanner,useReleaseSession} from './ReleaseSession';
import ProjectWorkspace from './ProjectWorkspace';
import DossierDashboard from './DossierDashboard';
import {createDossier,editItem,editable,emptyWorkspace,saveProject,writeLocalWorkspace,LOCAL_KEY,readLocalWorkspace,setProjectArchived,editProject} from './dossierModel';
const hash=x=>Uint8Array.from(createHash('sha256').update(Buffer.from(x)).digest()).buffer;
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>hash(bytes)}}});
});
beforeEach(()=>localStorage.clear());
function prepared({id='p1',name='Proyecto A'}={}){
 let d=createDossier({id,name},'Ana');const item=d.items.find(x=>x.id==='register');
 return editItem(d,'register',{...Object.fromEntries(editable.map(k=>[k,item[k]])),revision:'A',owner:'Ana'},'Ana','Asignación');
}
const zip=new File(['synthetic ZIP'],'cierre.zip');
let ctx;
function Capture(){ctx=useReleaseSession();return null;}
function mountSession(){return render(<MemoryRouter><ReleaseSessionProvider><Capture/><ReleaseSessionBanner/></ReleaseSessionProvider></MemoryRouter>);}
test('cross-route session refuses archived project changed in storage, even before storage event',async()=>{
 const d=prepared();const w=saveProject(emptyWorkspace(),d);writeLocalWorkspace(w,localStorage,null);
 mountSession();await act(async()=>ctx.startProject(d));
 const t=ctx.capture();const archived=setProjectArchived(d,true,'Ana','Archivo');
 writeLocalWorkspace(saveProject(w,archived),localStorage,w);
 await expect(ctx.storeClosure(zip,t)).rejects.toThrow();
});
test('pending generic evidence must not commit after navigation unmounts project workspace',async()=>{
 const d=prepared();const w=saveProject(emptyWorkspace(),d);writeLocalWorkspace(w,localStorage,null);
 const before=localStorage.getItem(LOCAL_KEY);let resolve;
 const original=globalThis.crypto.subtle.digest;
 globalThis.crypto.subtle.digest=jest.fn(()=>new Promise(r=>{resolve=r;}));
 try{
  render(<MemoryRouter initialEntries={['/proyectos']}><Routes><Route path="/proyectos" element={<ProjectWorkspace/>}/><Route path="/caso-entrega" element={<h1>Otra ruta</h1>}/></Routes></MemoryRouter>);
  const input=screen.getByLabelText('Adjuntar evidencia Registro de documentos y láminas');
  fireEvent.change(input,{target:{files:[new File(['late evidence'],'late.txt')]}});
  await waitFor(()=>expect(resolve).toBeDefined());
  fireEvent.click(screen.getAllByRole('link',{name:'Flujo de entrega'})[0]);
  await screen.findByRole('heading',{name:'Otra ruta'});
  await act(async()=>resolve(hash('late evidence')));
  expect(localStorage.getItem(LOCAL_KEY)).toBe(before);
 }finally{globalThis.crypto.subtle.digest=original;}
});
test('same-ID source replacement must not attach delayed file to different dossier creation',async()=>{
 const a=prepared();let b=prepared({id:'p1',name:'Reemplazo'});
 // Force a distinct valid creation timestamp through actual model creation.
 // Creation history and every event retain their exact valid timestamp.
 const offset='2026-01-01T00:00:00.000Z';
 b={...b,project:{...b.project,createdAt:offset,updatedAt:offset},history:b.history.map(e=>({...e,at:offset}))};
 const onChange=jest.fn();let resolve;
 const original=globalThis.crypto.subtle.digest;globalThis.crypto.subtle.digest=jest.fn(()=>new Promise(r=>{resolve=r;}));
 try{
  const view=render(<MemoryRouter><DossierDashboard dossier={a} actor="Ana" onChange={onChange}/></MemoryRouter>);
  fireEvent.change(screen.getByLabelText('Adjuntar evidencia Registro de documentos y láminas'),{target:{files:[new File(['late evidence'],'late.txt')]}});
  await waitFor(()=>expect(resolve).toBeDefined());
  view.rerender(<MemoryRouter><DossierDashboard dossier={b} actor="Ana" onChange={onChange}/></MemoryRouter>);
  await act(async()=>resolve(hash('late evidence')));
  expect(onChange).not.toHaveBeenCalled();
 }finally{globalThis.crypto.subtle.digest=original;}
});

test('ordinary same-project metadata append retains exact files; rapid archive/restore invalidates',async()=>{
 const d=prepared();let w=saveProject(emptyWorkspace(),d);writeLocalWorkspace(w,localStorage,null);
 mountSession();await act(async()=>ctx.startProject(d));
 await act(async()=>{await ctx.storeClosure(zip,ctx.capture());});
 const changed=editProject(d,{name:'Proyecto renombrado',code:'QA',owner:'Ana',dueDate:''},'Ana','Datos corregidos');
 const next=saveProject(w,changed),oldRaw=localStorage.getItem(LOCAL_KEY);writeLocalWorkspace(next,localStorage,w);
 act(()=>window.dispatchEvent(new StorageEvent('storage',{key:LOCAL_KEY,oldValue:oldRaw,newValue:localStorage.getItem(LOCAL_KEY)})));
 expect(ctx.state.session.name).toBe('Proyecto renombrado');
 expect(ctx.state.entries.closure.file).toBe(zip);
 const archived=setProjectArchived(changed,true,'Ana','Archivo');
 const restored=setProjectArchived(archived,false,'Ana','Restauración');
 const t=ctx.capture();const final=saveProject(next,restored);writeLocalWorkspace(final,localStorage,next);
 await expect(ctx.storeClosure(zip,t)).rejects.toThrow(/fuentes cambiaron/);
 act(()=>window.dispatchEvent(new StorageEvent('storage',{key:LOCAL_KEY,newValue:localStorage.getItem(LOCAL_KEY)})));
 expect(ctx.state.session).toBeNull();
});

test('intentional memory session remains usable, but external raw mutation fails closed',async()=>{
 const d=prepared();mountSession();
 await act(async()=>ctx.startProject(d,{persisted:false}));
 await act(async()=>{await ctx.storeClosure(zip,ctx.capture());});
 expect(ctx.state.entries.closure.file).toBe(zip);
 const t=ctx.capture(),other=saveProject(emptyWorkspace(),prepared({id:'p2'}));
 localStorage.setItem(LOCAL_KEY,JSON.stringify(other));
 await expect(ctx.storeClosure(zip,t)).rejects.toThrow();
 act(()=>window.dispatchEvent(new StorageEvent('storage',{key:LOCAL_KEY,newValue:localStorage.getItem(LOCAL_KEY)})));
 expect(ctx.state.session).toBeNull();
 expect(()=>ctx.startProject(d,{persisted:false,conflict:true})).toThrow();
 localStorage.setItem(LOCAL_KEY,'');
 expect(()=>ctx.startProject(d,{persisted:false})).toThrow();
});

test('inspected receipt cannot attach after target item meaning changes at same revision',async()=>{
 const d=prepared(),onChange=jest.fn();const text='receipt bytes';
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({
  schema:'dossier-receipt-inspection/v1',kind:'release_ledger',label:'Exact receipt',
  declared_status:'human_drawing_review_required',receipt_integrity:'self_digest_and_declared_structure_consistent',
  file_sha256:createHash('sha256').update(text).digest('hex'),bytes:text.length,embedded_digest:{field:'manifest_sha256',sha256:'a'.repeat(64)},
  metrics:[],references:[],source_artifact_bytes_reread:false,current_project_revision_verified:false,authorship_authenticated:false,professional_approval:false
 })}));
 const view=render(<MemoryRouter><DossierDashboard dossier={d} actor="Ana" onChange={onChange}/></MemoryRouter>);
 const item=screen.getByRole('region',{name:'Registro de documentos y láminas'});
 fireEvent.click(withinReceipt(item));
 fireEvent.change(screen.getByLabelText('Recibo JSON para inspección'),{target:{files:[new File([text],'receipt.json')]}});
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Exact receipt');
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(false);
 const source=d.items.find(x=>x.id==='register');
 const changed=editItem(d,'register',{...Object.fromEntries(editable.map(k=>[k,source[k]])),title:'Registro con otro alcance'},'Ana','Cambió alcance');
 const changedItem=changed.items.find(x=>x.id==='register');
 expect(changedItem.revision).toBe(source.revision);
 expect(changedItem.title).not.toBe(source.title);
 view.rerender(<MemoryRouter><DossierDashboard dossier={changed} actor="Ana" onChange={onChange}/></MemoryRouter>);
 await screen.findByText(/El expediente o el requisito cambió. Cierra esta inspección y vuelve a abrirla desde el requisito actual/);
 expect(screen.queryByText('Exact receipt')).toBeNull();
 const attach=screen.getByRole('button',{name:'Adjuntar como recibido'}),inspect=screen.getByRole('button',{name:'Inspeccionar JSON'}),input=screen.getByLabelText('Recibo JSON para inspección');
 expect(attach.disabled).toBe(true);expect(inspect.disabled).toBe(true);expect(input.disabled).toBe(true);
 // Even programmatic attempts to reuse the stale dialog cannot inspect or attach.
 fireEvent.change(input,{target:{files:[new File([text],'receipt.json')]}});
 fireEvent.click(inspect);fireEvent.click(attach);
 expect(global.fetch).toHaveBeenCalledTimes(1);
 expect(onChange).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Cancelar'}));
 fireEvent.click(withinReceipt(screen.getByRole('region',{name:'Registro con otro alcance'})));
 fireEvent.change(screen.getByLabelText('Recibo JSON para inspección'),{target:{files:[new File([text],'receipt.json')]}});
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Exact receipt');
 const fresh=screen.getByRole('button',{name:'Adjuntar como recibido'});expect(fresh.disabled).toBe(false);
 fireEvent.click(fresh);
 await waitFor(()=>expect(onChange).toHaveBeenCalledTimes(1));
 expect(onChange.mock.calls[0][1]).toBe(changed);
 const attached=onChange.mock.calls[0][0].items.find(x=>x.id==='register');
 expect(attached.revision).toBe(source.revision);
 expect(attached.title).toBe(changedItem.title);
 expect(attached.status).toBe('received');
},15000); // Two async inspections and complete dossier rerenders under CI.
function withinReceipt(item){return Array.from(item.querySelectorAll('button')).find(b=>b.textContent.includes('Inspeccionar recibo'));}

test('v2 controller exact raw mode refreshes only explicit same-tab verified snapshot and invalidates external change',async()=>{
 const d=prepared(),key='arquitect-assistant:project-workspace:v2';
 // Provider does not validate v2 envelopes; caller is the actual validated
 // WorkspaceV2Local controller. It binds only that exact observed raw key.
 localStorage.setItem(key,'validated snapshot one');mountSession();
 await act(async()=>ctx.startProject(d,{mode:'v2',raw:'validated snapshot one'}));
 await act(async()=>{await ctx.storeClosure(zip,ctx.capture());});
 const changed=editProject(d,{name:'Proyecto v2 renombrado',code:'QA',owner:'Ana',dueDate:''},'Ana','Datos');
 localStorage.setItem(key,'validated snapshot two');
 act(()=>ctx.projectSelection(changed,{mode:'v2',raw:'validated snapshot two'}));
 expect(ctx.state.session.name).toBe('Proyecto v2 renombrado');
 expect(ctx.state.entries.closure.file).toBe(zip);
 const ticket=ctx.capture();
 // Historical v1 writes neither update nor invalidate active v2.
 localStorage.setItem(LOCAL_KEY,'old historical');
 act(()=>window.dispatchEvent(new StorageEvent('storage',{key:LOCAL_KEY,newValue:'old historical'})));
 expect(ctx.matches(ticket)).toBe(true);
 localStorage.setItem(key,'external v2 replacement');
 await expect(ctx.storeClosure(zip,ticket)).rejects.toThrow();
 act(()=>window.dispatchEvent(new StorageEvent('storage',{key,newValue:'external v2 replacement'})));
 expect(ctx.state.session).toBeNull();
 expect(()=>ctx.startProject(changed,{mode:'v2',raw:'validated snapshot two'})).toThrow();
});

test('v1 scoped handoff cannot survive v2 activation even if v1 raw is unchanged',async()=>{
 const d=prepared(),w=saveProject(emptyWorkspace(),d);writeLocalWorkspace(w,localStorage,null);
 mountSession();await act(async()=>ctx.startProject(d));
 const ticket=ctx.capture(),key='arquitect-assistant:project-workspace:v2';
 localStorage.setItem(key,'new generation');
 await expect(ctx.storeClosure(zip,ticket)).rejects.toThrow();
 act(()=>window.dispatchEvent(new StorageEvent('storage',{key,newValue:'new generation'})));
 expect(ctx.state.session).toBeNull();
 expect(()=>ctx.startProject(d)).toThrow();
});
