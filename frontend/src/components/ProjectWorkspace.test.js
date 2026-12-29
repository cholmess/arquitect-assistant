import React from 'react';
import {render,screen,fireEvent,within,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import ProjectWorkspace from './ProjectWorkspace';
import {LOCAL_KEY,readLocalWorkspace} from './dossierModel';

beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
beforeEach(()=>localStorage.clear());
function setup(){return render(<MemoryRouter><ProjectWorkspace/></MemoryRouter>);}
function newProject(name='Edificio prueba'){
 fireEvent.click(screen.getByRole('button',{name:'Crear primer proyecto'}));
 const modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Nombre del proyecto'),{target:{value:name}});
 fireEvent.change(within(modal).getByLabelText('Responsable del proyecto'),{target:{value:'Ana'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Crear proyecto'}));
}
test('create project, edit requirement, hash attachment and record review, persist on reopen',async()=>{
 const view=setup();newProject();
 expect(screen.getByRole('heading',{name:'Edificio prueba'})).toBeTruthy();
 fireEvent.change(screen.getByLabelText('Tu nombre declarado'),{target:{value:'Ana'}});
 const region=screen.getByRole('region',{name:'Registro de documentos y láminas'});
 fireEvent.click(within(region).getByRole('button',{name:'Editar requisito'}));
 const modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Responsable del requisito'),{target:{value:'Ana'}});
 fireEvent.change(within(modal).getByLabelText('Revisión esperada'),{target:{value:'A'}});
 fireEvent.change(within(modal).getByLabelText('Motivo de edición'),{target:{value:'Asignación inicial'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Guardar requisito'}));
 fireEvent.change(within(region).getByLabelText('Adjuntar evidencia Registro de documentos y láminas'),{target:{files:[new File(['abc'],'registro.csv')]}});
 await within(region).findByText('Recibido · sin revisar');
 fireEvent.click(within(region).getByRole('button',{name:'Registrar estado'}));
 const status=screen.getByRole('dialog');
 fireEvent.change(within(status).getByLabelText('Nota o justificación'),{target:{value:'Revisé código y versión'}});
 fireEvent.click(within(status).getByRole('button',{name:'Confirmar registro'}));
 await within(region).findByText('Revisado documentalmente');
 const item=readLocalWorkspace().projects[0].items.find(i=>i.id==='register');
 expect(item.evidence[0].sha256).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
 expect(item.review.revision).toBe('A');expect(localStorage.getItem(LOCAL_KEY)).not.toContain('data:');
 view.unmount();setup();
 expect(screen.getByRole('heading',{name:'Edificio prueba'})).toBeTruthy();
 expect(within(screen.getByRole('region',{name:'Registro de documentos y láminas'})).getByText('Revisado documentalmente')).toBeTruthy();
});
test('archive restore and explicitly typed deletion of project',async()=>{
 setup();newProject('Bodega demo');
 fireEvent.change(screen.getByLabelText('Tu nombre declarado'),{target:{value:'Ana'}});
 fireEvent.click(screen.getByRole('button',{name:'Archivar',exact:true}));
 let modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Motivo de archivo'),{target:{value:'Pausa'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Confirmar archivo'}));
 await screen.findByText('Proyecto archivado. Restaura desde la cartera para editar.');
 fireEvent.click(screen.getByRole('button',{name:'Restaurar',exact:true}));
 modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Motivo de restauración'),{target:{value:'Retoma'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Confirmar restauración'}));
 fireEvent.click(screen.getByRole('button',{name:'Eliminar',exact:true}));
 modal=screen.getByRole('dialog');
 const confirm=within(modal).getByRole('button',{name:'Eliminar definitivamente'});
 expect(confirm.disabled).toBe(true);
 fireEvent.change(within(modal).getByLabelText('Escribe el nombre exacto para eliminar'),{target:{value:'Bodega demo'}});
 fireEvent.click(confirm);
 await screen.findByText('Aún no hay proyectos');
 expect(readLocalWorkspace().projects.length).toBe(0);
});

test('in-flight evidence hash cannot resurrect an explicitly deleted project',async()=>{
 setup();newProject('Temporal');
 const region=screen.getByRole('region',{name:'Registro de documentos y láminas'});
 fireEvent.click(within(region).getByRole('button',{name:'Editar requisito'}));
 let modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Revisión esperada'),{target:{value:'A'}});
 fireEvent.change(within(modal).getByLabelText('Motivo de edición'),{target:{value:'Revision'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Guardar requisito'}));
 let complete;
 const original=globalThis.crypto.subtle.digest;
 const deferred=jest.fn(()=>new Promise(r=>{complete=r;}));
 globalThis.crypto.subtle.digest=deferred;
 try{
  fireEvent.change(within(region).getByLabelText('Adjuntar evidencia Registro de documentos y láminas'),{target:{files:[new File(['abc'],'registro.csv')]}});
  await waitFor(()=>expect(deferred).toHaveBeenCalled());
  fireEvent.click(screen.getByRole('button',{name:'Volver a cartera'}));
  const card=screen.getByRole('region',{name:'Temporal'});
  fireEvent.click(within(card).getByRole('button',{name:'Eliminar'}));
  modal=screen.getByRole('dialog');
  fireEvent.change(within(modal).getByLabelText('Escribe el nombre exacto para eliminar'),{target:{value:'Temporal'}});
  fireEvent.click(within(modal).getByRole('button',{name:'Eliminar definitivamente'}));
  await screen.findByText('Aún no hay proyectos');
  complete(Uint8Array.from(createHash('sha256').update('abc').digest()).buffer);
  await new Promise(r=>setTimeout(r,20));
  expect(readLocalWorkspace().projects.length).toBe(0);
  expect(screen.getByText('Aún no hay proyectos')).toBeTruthy();
 }finally{globalThis.crypto.subtle.digest=original;}
});
test('clear storage confirmation cannot erase a changed copy from another tab',()=>{
 setup();newProject('Original');
 fireEvent.click(screen.getByRole('button',{name:'Eliminar copia guardada'}));
 const old=localStorage.getItem(LOCAL_KEY),changed=old+' ';
 localStorage.setItem(LOCAL_KEY,changed);
 fireEvent.click(within(screen.getByRole('dialog')).getByRole('button',{name:'Confirmar'}));
 expect(screen.getByText(/La copia local cambió desde que abriste esta confirmación/)).toBeTruthy();
 expect(localStorage.getItem(LOCAL_KEY)).toBe(changed);
});

test('conditional receipt stays pending applicability until explicit named decision; N/A blocks attachment',async()=>{
 setup();
 fireEvent.click(screen.getByRole('button',{name:'Crear primer proyecto'}));
 let modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Nombre del proyecto'),{target:{value:'Solicitud demo'}});
 fireEvent.change(within(modal).getByLabelText('Plantilla documental inicial'),{target:{value:'application_dossier'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Crear proyecto'}));
 const region=screen.getByRole('region',{name:'Estudios y especialidades aplicables'});
 fireEvent.click(within(region).getByRole('button',{name:'Editar requisito'}));
 modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Responsable del requisito'),{target:{value:'Ana'}});
 fireEvent.change(within(modal).getByLabelText('Revisión esperada'),{target:{value:'A'}});
 fireEvent.change(within(modal).getByLabelText('Motivo de edición'),{target:{value:'Definir revisión'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Guardar requisito'}));
 fireEvent.change(within(region).getByLabelText('Adjuntar evidencia Estudios y especialidades aplicables'),{target:{files:[new File(['abc'],'estudio.pdf')]}});
 await within(region).findByText('Recibido · sin revisar');
 expect(within(region).getByText('Aplicabilidad por confirmar')).toBeTruthy();
 fireEvent.click(within(region).getByRole('button',{name:'Registrar estado'}));
 modal=screen.getByRole('dialog');
 expect(within(modal).getByLabelText('Acción documental').value).toBe('applicable');
 fireEvent.change(within(modal).getByLabelText('Nombre declarado para esta decisión'),{target:{value:'Ana'}});
 fireEvent.change(within(modal).getByLabelText('Justificación de aplicabilidad'),{target:{value:'Confirmado con requisitos del encargo'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Confirmar registro'}));
 await within(region).findByText('Aplicabilidad declarada');
 expect(within(region).getByText('Recibido · sin revisar')).toBeTruthy();
 fireEvent.click(within(region).getByRole('button',{name:'Registrar estado'}));
 modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Acción documental'),{target:{value:'not_applicable'}});
 fireEvent.change(within(modal).getByLabelText('Justificación de no aplicabilidad'),{target:{value:'Cambio de alcance documentado'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Confirmar registro'}));
 await within(region).findByText('No aplica · justificado');
 expect(within(region).getByLabelText('Adjuntar evidencia Estudios y especialidades aplicables').disabled).toBe(true);
});

test('portfolio reporting receives archived dossiers as well as active ones',()=>{
 const Reporting=({dossiers})=><div data-testid="reporting">{dossiers.length} dossiers · {dossiers.filter(d=>d.project.archivedAt).length} archived</div>;
 render(<MemoryRouter><ProjectWorkspace PortfolioReporting={Reporting}/></MemoryRouter>);
 newProject('Archivo informe');
 fireEvent.change(screen.getByLabelText('Tu nombre declarado'),{target:{value:'Ana'}});
 fireEvent.click(screen.getByRole('button',{name:'Archivar',exact:true}));
 const modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Motivo de archivo'),{target:{value:'Pausa'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Confirmar archivo'}));
 fireEvent.click(screen.getByRole('button',{name:'Volver a cartera'}));
 expect(screen.getByTestId('reporting').textContent).toBe('1 dossiers · 1 archived');
});

test('CDE import creates selected pending requirements atomically with no evidence promotion',async()=>{
 const {TextDecoder}=require('util');globalThis.TextDecoder=TextDecoder;
 setup();newProject('CDE demo');
 const button=screen.getByRole('button',{name:'Importar requisitos desde registro CSV'});
 expect(button.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('Tu nombre declarado'),{target:{value:'Ana'}});
 expect(button.disabled).toBe(false);
 const before=readLocalWorkspace().projects[0].items.length;
 fireEvent.click(button);
 const dialog=screen.getByRole('dialog');
 const csv='Code,Title,Status\nSAN-1,Planta,Approved\nSAN-2,Detalle,Issued';
 fireEvent.change(within(dialog).getByLabelText('Registro CSV UTF-8'),{target:{files:[new File([csv],'register.csv',{type:'text/csv'})]}});
 await within(dialog).findByText(/register.csv · 2 registros/);
 fireEvent.change(within(dialog).getByLabelText('Código documental'),{target:{value:'0'}});
 fireEvent.change(within(dialog).getByLabelText('Título'),{target:{value:'1'}});
 fireEvent.change(within(dialog).getByLabelText('Estado original (solo informativo)'),{target:{value:'2'}});
 fireEvent.click(within(dialog).getByText('Revisar propuesta'));
 fireEvent.click(within(dialog).getByText('Seleccionar válidos'));
 fireEvent.click(within(dialog).getByLabelText(/Confirmo el alcance/));
 fireEvent.click(within(dialog).getByText('Agregar 2 requisitos pendientes'));
 await within(dialog).findByText(/Requisitos importados/);
 fireEvent.click(within(dialog).getByRole('button',{name:'Cerrar importación'}));
 const imported=readLocalWorkspace().projects[0];
 expect(imported.items.length).toBe(before+2);
 const rows=imported.items.filter(i=>i.title.startsWith('SAN-'));
 expect(rows).toHaveLength(2);
 expect(rows.every(i=>i.status==='missing'&&i.evidence.length===0&&i.review===null&&i.submission===null)).toBe(true);
 expect(rows[0].description).toContain('Estado original (no verificado): Approved');
 expect(rows[0].description).toContain(createHash('sha256').update(csv).digest('hex'));
 expect(within(screen.getByRole('region',{name:'SAN-1 · Planta'})).getByText('Pendiente de recibir')).toBeTruthy();
});

test('portfolio-only explicit sample creates separate missing dossier without fetching or replacing',async()=>{
 global.fetch=jest.fn();
 setup();
 expect(global.fetch).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Crear proyecto de ejemplo'}));
 await screen.findByRole('heading',{name:'DEMO · Local 017 retail MEP (sintético)'});
 const w=readLocalWorkspace();expect(w.projects).toHaveLength(1);
 expect(w.projects[0].items.every(i=>i.status==='missing'&&!i.evidence.length&&i.review===null&&i.submission===null)).toBe(true);
 expect(global.fetch).not.toHaveBeenCalled();
 expect(screen.queryByRole('button',{name:'Crear proyecto de ejemplo'})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Volver a cartera'}));
 expect(screen.getByRole('button',{name:'Crear proyecto de ejemplo'}).disabled).toBe(true);
});
test('optional six exact sample files are received metadata only on actual portfolio mount',async()=>{
 const fs=require('fs'),path=require('path');
 const response=name=>{const bytes=fs.readFileSync(path.resolve('public/examples/retail-mep-pilot',name));let sent=false;return {ok:true,redirected:false,body:{getReader:()=>({read:async()=>sent?{done:true}:(sent=true,{done:false,value:new Uint8Array(bytes)}),cancel:async()=>{},releaseLock:()=>{}})}};};
 global.fetch=jest.fn(async url=>response(url.split('/').pop()));
 setup();
 fireEvent.click(screen.getByRole('checkbox',{name:'Adjuntar también los seis archivos sintéticos incluidos (hash de bytes)'}));
 fireEvent.click(screen.getByRole('button',{name:'Crear proyecto de ejemplo'}));
 await screen.findByRole('heading',{name:'DEMO · Local 017 retail MEP (sintético)'});
 const d=readLocalWorkspace().projects[0],e=d.items.flatMap(i=>i.evidence);
 expect(e).toHaveLength(6);expect(global.fetch).toHaveBeenCalledTimes(6);
 expect(d.items.every(i=>['received','missing'].includes(i.status)&&i.review===null&&i.submission===null)).toBe(true);
 for(const v of e)expect(v.sha256).toBe(createHash('sha256').update(fs.readFileSync(path.resolve('public/examples/retail-mep-pilot',v.name))).digest('hex'));
});
test('pending sample rejects stale persisted CAS without publishing candidate',async()=>{
 const fs=require('fs'),path=require('path');
 const model=require('./dossierModel');
 const response=name=>{const bytes=fs.readFileSync(path.resolve('public/examples/retail-mep-pilot',name));let sent=false;return {ok:true,redirected:false,body:{getReader:()=>({read:async()=>sent?{done:true}:(sent=true,{done:false,value:new Uint8Array(bytes)}),cancel:async()=>{},releaseLock:()=>{}})}};};
 let release;global.fetch=jest.fn(url=>global.fetch.mock.calls.length===1?new Promise(resolve=>{release=()=>resolve(response(url.split('/').pop()));}):Promise.resolve(response(url.split('/').pop())));
 setup();fireEvent.click(screen.getByRole('checkbox',{name:'Adjuntar también los seis archivos sintéticos incluidos (hash de bytes)'}));
 fireEvent.click(screen.getByRole('button',{name:'Crear proyecto de ejemplo'}));
 await waitFor(()=>expect(global.fetch).toHaveBeenCalled());
 // A different tab wrote a valid project while sample hashes were running.
 const external=model.saveProject(model.emptyWorkspace(),model.createDossier({id:'other-tab',name:'Otro proyecto'}));
 localStorage.setItem(LOCAL_KEY,JSON.stringify(external));
 release();
 await screen.findByText(/No se creó el ejemplo: la copia local cambió o no pudo guardarse/);
 expect(readLocalWorkspace().projects.map(d=>d.project.id)).toEqual(['other-tab']);
 expect(screen.getByText('Aún no hay proyectos')).toBeTruthy();
 expect(screen.queryByRole('heading',{name:'DEMO · Local 017 retail MEP (sintético)'})).toBeNull();
});
