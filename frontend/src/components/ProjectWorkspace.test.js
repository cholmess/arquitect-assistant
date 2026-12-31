import React from 'react';
import {act,render,screen,fireEvent,within,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import ProjectWorkspace from './ProjectWorkspace';
import {LOCAL_KEY,readLocalWorkspace,createDossier,editItem,editable} from './dossierModel';
import DossierDashboard from './DossierDashboard';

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
 const confirm=within(modal).getByRole('button',{name:'Eliminar de cartera local'});
 expect(confirm.disabled).toBe(true);
 fireEvent.change(within(modal).getByLabelText('Escribe el nombre exacto para eliminar'),{target:{value:'Bodega demo'}});
 fireEvent.click(confirm);
 await screen.findByText('Aún no hay proyectos');
 expect(readLocalWorkspace().projects.length).toBe(0);
});

test('memory-only deletion discloses retained saved copy and reload reopens it',async()=>{
 const view=setup();newProject('Privado sintético');
 const raw=localStorage.getItem(LOCAL_KEY);
 fireEvent.click(screen.getByRole('checkbox',{name:'Guardar metadatos en este navegador'}));
 fireEvent.click(within(screen.getByRole('dialog')).getByRole('button',{name:'Confirmar'}));
 expect(screen.getByText(/la copia previa guardada no se elimina/)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Eliminar',exact:true}));
 const modal=screen.getByRole('dialog');
 expect(within(modal).getByText(/solo de esta vista en memoria; no modifica la copia guardada previa/)).toBeTruthy();
 expect(within(modal).queryByRole('button',{name:'Eliminar de cartera local'})).toBeNull();
 fireEvent.change(within(modal).getByLabelText('Escribe el nombre exacto para eliminar'),{target:{value:'Privado sintético'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Eliminar solo de esta vista'}));
 await screen.findByText('Aún no hay proyectos');
 expect(localStorage.getItem(LOCAL_KEY)).toBe(raw);
 expect(readLocalWorkspace().projects[0].project.name).toBe('Privado sintético');
 view.unmount();setup();expect(screen.getByRole('heading',{name:'Privado sintético'})).toBeTruthy();
});

test('failed persisted deletion cannot remove visible project or claim stored deletion',async()=>{
 setup();newProject('Persistido sintético');const raw=localStorage.getItem(LOCAL_KEY);
 fireEvent.click(screen.getByRole('button',{name:'Eliminar',exact:true}));
 const modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Escribe el nombre exacto para eliminar'),{target:{value:'Persistido sintético'}});
 const original=Storage.prototype.setItem;
 const failure=jest.spyOn(Storage.prototype,'setItem').mockImplementation(function(k,v){if(k===LOCAL_KEY)throw new Error('synthetic storage failure');return original.call(this,k,v);});
 try{
  fireEvent.click(within(modal).getByRole('button',{name:'Eliminar de cartera local'}));
  await within(modal).findByText(/No se guardó el cambio: la copia local cambió o no pudo guardarse/);
  expect(localStorage.getItem(LOCAL_KEY)).toBe(raw);
  expect(readLocalWorkspace().projects[0].project.name).toBe('Persistido sintético');
  expect(screen.queryByText('Aún no hay proyectos')).toBeNull();
  fireEvent.click(within(modal).getByRole('button',{name:'Cancelar'}));
  expect(screen.getByRole('heading',{name:'Persistido sintético'})).toBeTruthy();
 }finally{failure.mockRestore();}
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
  fireEvent.click(within(modal).getByRole('button',{name:'Eliminar de cartera local'}));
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
 fireEvent.change(await within(region).findByLabelText('Adjuntar evidencia Estudios y especialidades aplicables'),{target:{files:[new File(['abc'],'estudio.pdf')]}});
 await within(region).findByText('Recibido · sin revisar');
 expect(within(region).getByText('Aplicabilidad por confirmar')).toBeTruthy();
 fireEvent.click(within(region).getByRole('button',{name:'Registrar estado'}));
 modal=screen.getByRole('dialog');
 expect(within(modal).getByLabelText('Acción documental').value).toBe('');
 fireEvent.change(within(modal).getByLabelText('Acción documental'),{target:{value:'applicable'}});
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
 expect(within(region).queryByLabelText('Adjuntar evidencia Estudios y especialidades aplicables')).toBeNull();
 expect(within(region).getByText('Reabre el requisito para adjuntar evidencia.')).toBeTruthy();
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
 expect(screen.getByRole('region',{name:'DEMO · Local 017 retail MEP (sintético)'})).toBeTruthy();
 expect(screen.queryByRole('button',{name:'Crear proyecto de ejemplo'})).toBeNull();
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

test('retail legal route selection requires explicit professional, reference, actor and checkbox; remains pending',()=>{
 setup();
 fireEvent.click(screen.getByRole('button',{name:'Crear primer proyecto'}));
 const modal=screen.getByRole('dialog'),inside=within(modal),create=inside.getByRole('button',{name:'Crear proyecto'});
 fireEvent.change(inside.getByLabelText('Nombre del proyecto'),{target:{value:'Local demo'}});
 fireEvent.change(inside.getByLabelText('Plantilla documental inicial'),{target:{value:'cl_retail_exempt_5121'}});
 expect(create.disabled).toBe(true);
 fireEvent.change(inside.getByLabelText('Profesional que confirmó el alcance o trámite'),{target:{value:'Arquitecta demo'}});
 fireEvent.change(inside.getByLabelText('Referencia y fundamento de confirmación'),{target:{value:'Acta alcance demo'}});
 fireEvent.change(inside.getByLabelText('Nombre declarado de quien registra'),{target:{value:'Coordinador demo'}});
 expect(create.disabled).toBe(true);
 fireEvent.click(inside.getByLabelText('Confirmo que el profesional indicado determinó este alcance o trámite para este proyecto.'));
 expect(create.disabled).toBe(false);
 const confirmation=inside.getByLabelText('Confirmo que el profesional indicado determinó este alcance o trámite para este proyecto.');
 fireEvent.change(inside.getByLabelText('Nombre del proyecto'),{target:{value:'Local demo corregido'}});
 expect(create.disabled).toBe(true);
 fireEvent.click(confirmation);
 fireEvent.change(inside.getByLabelText('Código del proyecto'),{target:{value:'DEMO-CORREGIDO'}});
 expect(create.disabled).toBe(true);
 fireEvent.click(confirmation);
 fireEvent.change(inside.getByLabelText('Nombre declarado de quien registra'),{target:{value:'Coordinador revisado'}});
 expect(create.disabled).toBe(true);
 fireEvent.click(confirmation);
 fireEvent.change(inside.getByLabelText('Plantilla documental inicial'),{target:{value:'cl_retail_obra_menor_5141b'}});
 expect(create.disabled).toBe(true);
 fireEvent.change(inside.getByLabelText('Plantilla documental inicial'),{target:{value:'cl_retail_exempt_5121'}});
 fireEvent.change(inside.getByLabelText('Profesional que confirmó el alcance o trámite'),{target:{value:'Arquitecta demo'}});
 fireEvent.change(inside.getByLabelText('Referencia y fundamento de confirmación'),{target:{value:'Acta alcance demo'}});
 fireEvent.click(inside.getByLabelText('Confirmo que el profesional indicado determinó este alcance o trámite para este proyecto.'));
 fireEvent.click(create);
 const project=readLocalWorkspace().projects[0];
 expect(project.project.template).toBe('cl_retail_exempt_5121');
 expect(project.history[0].actor).toBe('Coordinador revisado');
 expect(project.history[0].details.data.name).toBe('Local demo corregido');
 expect(project.history[0].details.data.code).toBe('DEMO-CORREGIDO');
 expect(project.history[0].details.data.routeConfirmation.professional).toBe('Arquitecta demo');
 expect(project.items.every(i=>i.status==='missing')).toBe(true);
});

test('direct applicability decision has no default, preserves receipt and filters without writing',async()=>{
 setup();
 fireEvent.click(screen.getByRole('button',{name:'Crear primer proyecto'}));
 let modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Nombre del proyecto'),{target:{value:'Cambio acotado demo'}});
 fireEvent.change(within(modal).getByLabelText('Plantilla documental inicial'),{target:{value:'bounded_change'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Crear proyecto'}));
 fireEvent.change(screen.getByLabelText('Tu nombre declarado'),{target:{value:'Ana DEMO'}});
 const title='Expediente exacto del cambio',region=screen.getByRole('region',{name:title});
 fireEvent.click(within(region).getByRole('button',{name:'Editar requisito'}));modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Revisión esperada'),{target:{value:'R1'}});
 fireEvent.change(within(modal).getByLabelText('Responsable del requisito'),{target:{value:'Ana DEMO'}});
 fireEvent.change(within(modal).getByLabelText('Motivo de edición'),{target:{value:'Revisión declarada'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Guardar requisito'}));
 fireEvent.change(within(region).getByLabelText('Adjuntar evidencia '+title),{target:{files:[new File(['abc'],'demo.txt')]}});
 await within(region).findByText('Recibido · sin revisar');
 const raw=localStorage.getItem(LOCAL_KEY);
 fireEvent.click(screen.getByRole('button',{name:'Ver decisiones de aplicabilidad pendientes (3)'}));
 expect(screen.queryByRole('region',{name:'Alcance y autorización del cambio'})).toBeNull();
 expect(localStorage.getItem(LOCAL_KEY)).toBe(raw);
 fireEvent.click(within(region).getByRole('button',{name:'Decidir aplicabilidad'}));modal=screen.getByRole('dialog');
 expect(within(modal).getByLabelText('Decisión de aplicabilidad').value).toBe('');
 expect(within(modal).getByRole('button',{name:'Confirmar registro'}).disabled).toBe(true);
 fireEvent.click(within(modal).getByRole('button',{name:'Cancelar'}));
 expect(localStorage.getItem(LOCAL_KEY)).toBe(raw);
 fireEvent.click(within(region).getByRole('button',{name:'Decidir aplicabilidad'}));modal=screen.getByRole('dialog');
 fireEvent.change(within(modal).getByLabelText('Decisión de aplicabilidad'),{target:{value:'applicable'}});
 fireEvent.change(within(modal).getByLabelText('Justificación de aplicabilidad'),{target:{value:'Alcance explícito confirmado'}});
 fireEvent.click(within(modal).getByRole('button',{name:'Confirmar registro'}));
 await waitFor(()=>expect(screen.queryByRole('region',{name:title})).toBeNull());
 const before=JSON.parse(raw).projects[0],after=readLocalWorkspace().projects[0],old=before.items.find(i=>i.id==='change_dossier'),item=after.items.find(i=>i.id===old.id);
 expect(item.status).toBe('received');expect(item.evidence).toEqual(old.evidence);expect(item.review).toBeNull();expect(item.submission).toBeNull();expect(item.applicabilityDecision.reason).toBe('Alcance explícito confirmado');
 expect(after.history.length).toBe(before.history.length+1);
 fireEvent.click(screen.getByRole('button',{name:'Quitar filtro'}));
 expect(within(screen.getByRole('region',{name:title})).getByText('Recibido · sin revisar')).toBeTruthy();
});


test.each(['Decidir aplicabilidad','Registrar estado'])('open conditional decision is revoked by exact dossier revision change: %s',button=>{
 const d=createDossier({id:'qa-stale',name:'QA stale',template:'bounded_change'},'Ana'),item=d.items.find(i=>i.id==='change_dossier'),onChange=jest.fn();
 const view=render(<MemoryRouter><DossierDashboard dossier={d} actor="Ana" onChange={onChange}/></MemoryRouter>);
 const region=screen.getByRole('region',{name:item.title});fireEvent.click(within(region).getByRole('button',{name:button}));
 const modal=screen.getByRole('dialog'),choice=button==='Decidir aplicabilidad'?'Decisión de aplicabilidad':'Acción documental';
 expect(within(modal).getByLabelText(choice).value).toBe('');
 fireEvent.change(within(modal).getByLabelText(choice),{target:{value:'applicable'}});
 fireEvent.change(within(modal).getByLabelText('Justificación de aplicabilidad'),{target:{value:'old scope'}});
 expect(within(modal).getByRole('button',{name:'Confirmar registro'}).disabled).toBe(false);
 const values=Object.fromEntries(editable.map(k=>[k,item[k]]));values.revision='R2';
 const changed=editItem(d,item.id,values,'Ana','revision changed while dialog open');
 view.rerender(<MemoryRouter><DossierDashboard dossier={changed} actor="Ana" onChange={onChange}/></MemoryRouter>);
 expect(within(modal).getByRole('button',{name:'Confirmar registro'}).disabled).toBe(true);
 expect(within(modal).getByText(/La copia actual no admite cambios/)).toBeTruthy();
 fireEvent.click(within(modal).getByRole('button',{name:'Confirmar registro'}));
 expect(onChange).not.toHaveBeenCalled();
});
test('normal checklist navigation clears route-driven applicability filter without touching dossier',()=>{
 const d=createDossier({id:'qa-filter',name:'QA filter',template:'bounded_change'},'Ana'),change=jest.fn();
 const view=render(<MemoryRouter><DossierDashboard dossier={d} actor="Ana" onChange={change} initialApplicabilityFilter/></MemoryRouter>);
 expect(screen.queryByRole('region',{name:'Alcance y autorización del cambio'})).toBeNull();
 view.rerender(<MemoryRouter><DossierDashboard dossier={d} actor="Ana" onChange={change} initialApplicabilityFilter={false}/></MemoryRouter>);
 expect(screen.getByRole('region',{name:'Alcance y autorización del cambio'})).toBeTruthy();expect(change).not.toHaveBeenCalled();
});


test('pending async applicability commit cannot be double-clicked or retargeted',async()=>{
 const d=createDossier({id:'qa-double',name:'QA double',template:'bounded_change'},'Ana');let resolve;
 const change=jest.fn(next=>new Promise(r=>{resolve=()=>r(next);}));
 render(<MemoryRouter><DossierDashboard dossier={d} actor="Ana" onChange={change}/></MemoryRouter>);
 fireEvent.click(within(screen.getByRole('region',{name:'Expediente exacto del cambio'})).getByRole('button',{name:'Decidir aplicabilidad'}));
 const modal=screen.getByRole('dialog'),select=within(modal).getByLabelText('Decisión de aplicabilidad'),confirm=within(modal).getByRole('button',{name:'Confirmar registro'});
 fireEvent.change(select,{target:{value:'applicable'}});fireEvent.change(within(modal).getByLabelText('Justificación de aplicabilidad'),{target:{value:'applies'}});fireEvent.click(confirm);
 expect(confirm.disabled).toBe(true);expect(select.disabled).toBe(true);expect(within(modal).getByRole('button',{name:'Cancelar'}).disabled).toBe(true);
 fireEvent.click(confirm);expect(change).toHaveBeenCalledTimes(1);
 await act(async()=>resolve());expect(screen.queryByRole('dialog')).toBeNull();
});
