import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import ReleaseCase from './ReleaseCase';

function setup(){return render(<MemoryRouter><ReleaseCase/></MemoryRouter>);}
test('full workflow declares only preparation, never approval, and links evidence through human QA',()=>{
 setup();
 expect(screen.getByRole('heading',{name:'De un cambio aprobado a una entrega revisable'})).toBeTruthy();
 expect(screen.getByText('0 de 3 entregables marcados como preparados (declaración personal)')).toBeTruthy();
 expect(screen.getByRole('link',{name:'Comparar revisiones IFC'}).getAttribute('href')).toBe('/productos-ifc-revision');
 expect(screen.getByRole('link',{name:'Abrir cierre de cambios'}).getAttribute('href')).toBe('/cierre-cambios');
 expect(screen.getByRole('link',{name:'Abrir control de entrega'}).getAttribute('href')).toBe('/control-entrega');
 expect(screen.getByRole('link',{name:'Abrir expediente'}).getAttribute('href')).toBe('/expediente-cambio');
 ['Tengo el ZIP de cierre documental','Tengo el reporte JSON del control','Tengo el expediente y la lista de revisión'].forEach(n=>fireEvent.click(screen.getByRole('checkbox',{name:n})));
 expect(screen.getByText('3 de 3 entregables marcados como preparados (declaración personal)')).toBeTruthy();
 expect(screen.getByText('Contenido: revisión humana pendiente')).toBeTruthy();
 expect(screen.getByText('Los archivos están marcados como preparados. Verifica sus estados en las herramientas; la revisión profesional sigue pendiente.')).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Limpiar marcas de preparación'}));
 expect(screen.getByText('0 de 3 entregables marcados como preparados (declaración personal)')).toBeTruthy();
});
test('selected workflows hide irrelevant production stages and keep QA scope distinct',()=>{
 setup();
 fireEvent.click(screen.getByRole('radio',{name:/Solo evidencia IFC/}));
 expect(screen.getByRole('link',{name:'Inventario IFC'})).toBeTruthy();
 expect(screen.queryByRole('link',{name:'Abrir cierre de cambios'})).toBeNull();
 fireEvent.click(screen.getByRole('radio',{name:/Ya tengo ambos recibos/}));
 expect(screen.getByRole('link',{name:'Abrir expediente'})).toBeTruthy();
 expect(screen.queryByRole('link',{name:'Abrir control de entrega'})).toBeNull();
 expect(screen.getByText('Contenido: revisión humana pendiente')).toBeTruthy();
 fireEvent.click(screen.getByRole('radio',{name:/QA de emisión interna/}));
 expect(screen.getByRole('link',{name:'Abrir QA de proyecto'}).getAttribute('href')).toBe('/revision-proyecto');
 expect(screen.getByText('ZIP de emisión interna compilada/anclada/ensamblada. No es el expediente de cambio externo.')).toBeTruthy();
 expect(screen.queryByRole('link',{name:'Abrir expediente'})).toBeNull();
});
test('demo has actual route handoffs and all synthetic inputs, with stale drawing callout explicit',()=>{
 setup();
 fireEvent.click(screen.getByRole('button',{name:'Abrir archivos e instrucciones del ejemplo'}));
 expect(screen.getByRole('link',{name:'Descargar paquete completo del ejemplo'}).getAttribute('href')).toBe('/examples/retail-mep-pilot/retail-mep-pilot.zip');
 for(const file of ['closure-config.json','local017-equipos.xlsx','local017-boq.csv','local017-eett.docx','sheet-register.csv','sheet-bindings.csv','local-017-planos.pdf','local-017-planos.dxf','gate-config.json','change-sheet-mapping.csv']){
  const link=screen.getByRole('link',{name:'Descargar '+file});
  expect(link.getAttribute('href')).toBe('/examples/retail-mep-pilot/'+file);
  expect(link.hasAttribute('download')).toBe(true);
 }
 expect(screen.getByText('Resultado esperado del ejemplo: cierre tabular verificado, metadatos coincidentes, expediente con revisión humana pendiente. La llamada vieja en el plano no se corrige por cambiar los registros ni por coincidir sus títulos. No es una validación comercial ni profesional.')).toBeTruthy();
});
test('preparation is volatile, not persisted to storage or private file upload',()=>{
 const storage=jest.spyOn(Storage.prototype,'setItem');
 const view=setup();
 fireEvent.click(screen.getByRole('checkbox',{name:'Tengo el ZIP de cierre documental'}));
 expect(screen.getByText('1 de 3 entregables marcados como preparados (declaración personal)')).toBeTruthy();
 expect(view.container.querySelector('input[type=file]')).toBeNull();
 view.unmount();setup();
 expect(screen.getByText('0 de 3 entregables marcados como preparados (declaración personal)')).toBeTruthy();
 expect(storage).not.toHaveBeenCalled();storage.mockRestore();
});
test('literal DXF and partial editable IFC are distinct explicit scopes',()=>{
 setup();
 fireEvent.click(screen.getByRole('radio',{name:/Solo cambios literales/}));
 expect(screen.getByRole('link',{name:'Abrir cierre de cambios'})).toBeTruthy();
 expect(screen.getAllByText(/ATTRIB DXF|atributos DXF existentes/).length).toBeGreaterThan(0);
 fireEvent.click(screen.getByRole('radio',{name:/Borrador IFC parcial editable/}));
 expect(screen.getByRole('heading',{name:'De un IFC a un borrador parcial revisable'})).toBeTruthy();
 expect(screen.getByText(/scripts\/large_selected_ifc_portal.py/)).toBeTruthy();
 expect(screen.queryByRole('link',{name:'Abrir cierre de cambios'})).toBeNull();
 expect(screen.queryByRole('checkbox')).toBeNull();
 expect(screen.getByRole('link',{name:'Volver a la cartera y localizar el proyecto'}).getAttribute('href')).toBe('/proyectos');
});
