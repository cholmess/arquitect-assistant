import React from 'react';
import {act,render,screen,fireEvent,within} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import ReleaseCase from './ReleaseCase';
import {ReleaseSessionProvider,useReleaseSession} from './ReleaseSession';
import {createDossier} from './dossierModel';
import {createHash} from 'crypto';

function setup(){return render(<MemoryRouter><ReleaseCase/></MemoryRouter>);}
test('full workflow declares only preparation, never approval, and links evidence through human QA',()=>{
 setup();
 expect(screen.getByRole('heading',{name:'De una decisión declarada a un expediente revisable'})).toBeTruthy();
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


test('active project primary action and receipt progress follow the selected scope without altering retained evidence',async()=>{
 const sha=x=>createHash('sha256').update(Buffer.from(x)).digest('hex');
 const oldCrypto=Object.getOwnPropertyDescriptor(globalThis,'crypto');
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});
 let ctx;function Capture(){ctx=useReleaseSession();return null;}
 localStorage.clear();
 const view=render(<MemoryRouter><ReleaseSessionProvider><Capture/><ReleaseCase/></ReleaseSessionProvider></MemoryRouter>);
 try{
  await act(async()=>ctx.startProject(createDossier({id:'scoped-project',name:'Proyecto de prueba'},'QA'),{persisted:false}));
  const hero=within(view.container.querySelector('#inicio-flujo'));
  const choose=(name)=>fireEvent.click(screen.getByRole('radio',{name}));
  const primary=(label,path)=>expect(hero.getByRole('link',{name:label}).getAttribute('href')).toBe(path);
  primary('Conservar cierre','/cierre-cambios');
  expect(screen.getByText('0 de 3 recibos exactos conservados en esta sesión')).toBeTruthy();
  choose(/Solo control de entrega/);primary('Conservar control y registro','/control-entrega');
  expect(screen.getByText('0 de 1 recibos exactos conservados del alcance elegido')).toBeTruthy();
  expect(screen.queryByText('Cierre pendiente')).toBeNull();
  choose(/Ya tengo ambos recibos/);primary('Abrir expediente','/expediente-cambio');
  expect(screen.getByText('0 de 1 recibos exactos conservados del alcance elegido')).toBeTruthy();
  expect(screen.queryByText('Control y registro pendientes')).toBeNull();
  choose(/Solo evidencia IFC/);primary('Inventario IFC','/productos-ifc');
  expect(screen.queryByRole('progressbar',{name:/Recibos exactos/})).toBeNull();
  choose(/QA de emisión interna/);primary('Abrir QA de proyecto','/revision-proyecto');
  expect(screen.queryByRole('progressbar',{name:/Recibos exactos/})).toBeNull();
  choose(/Borrador IFC parcial editable/);primary('Ver operador IFC parcial','#operador-ifc-parcial');
  expect(screen.queryByRole('progressbar',{name:/Recibos exactos/})).toBeNull();
  const closure=new File(['ZIP bytes'],'cierre.zip');
  await act(async()=>ctx.storeClosure(closure,ctx.capture()));
  choose(/Solo cambios literales/);primary('Abrir cierre de cambios','/cierre-cambios');
  expect(hero.getByText('Cierre conservado · revisión profesional pendiente')).toBeTruthy();
  expect(screen.getByText('1 de 1 recibos exactos conservados del alcance elegido')).toBeTruthy();
  expect(screen.queryByText('Control y registro pendientes')).toBeNull();
  const registerText='sheet_id,discipline,sheet_revision\nA101,arquitectura,B\n';
  const register=new File([registerText],'registro.csv');
  const gate=new File([JSON.stringify({pdf_identity_policy:'strict-native-literal/v2',register_sha256:sha(registerText)})],'control.json');
  await act(async()=>ctx.storeGate(gate,register,sha(registerText),ctx.capture()));
  const entries=ctx.state.entries;
  choose(/Solo control de entrega/);primary('Abrir control de entrega','/control-entrega');
  expect(hero.getByText('Control y registro conservados · contenido pendiente')).toBeTruthy();
  expect(screen.getByText('1 de 1 recibos exactos conservados del alcance elegido')).toBeTruthy();
  choose(/Cambio y expediente de revisión/);primary('Declarar y conservar mapeo','/expediente-cambio');
  expect(screen.getByText('2 de 3 recibos exactos conservados en esta sesión')).toBeTruthy();
  expect(ctx.state.entries).toBe(entries);
 }finally{view.unmount();localStorage.clear();if(oldCrypto)Object.defineProperty(globalThis,'crypto',oldCrypto);else delete globalThis.crypto;}
},20000);
