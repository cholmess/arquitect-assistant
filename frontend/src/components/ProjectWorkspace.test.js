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
