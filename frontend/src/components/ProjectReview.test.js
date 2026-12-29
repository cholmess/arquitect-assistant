import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import ProjectReview from './ProjectReview';
const items=[{id:'block',priority:'corregir',category:'blocked',title:'Colocaciones bloqueadas',level:'N1',discipline:'electricidad',source:'a.ifc',source_sha256:'a'.repeat(64),reason:'offset_outside_room',count:2,examples:[{guid:'ROOM-1',reason:'offset_outside_room'}],action:'Corregir reglas',evidence_sha256:'1'},
 {id:'sheet',priority:'revisar',category:'sheet',title:'Revisar par documental',level:'N1',discipline:'arquitectura',reason:'initial_or_uncompared',count:1,examples:[{level:'N1',discipline:'arquitectura',files:{'planos/arquitectura.pdf':'sha'},revision_impact:'initial_or_uncompared'}],action:'Revisar',evidence_sha256:'2'}];
const queue={archive_sha256:'a'.repeat(64),queue_sha256:'b'.repeat(64),project:'Prueba',revision:'A',package_type:'compiler',sheets:1,evidence_count:3,item_count:2,priority_counts:{corregir:1,revisar:1},items};
beforeEach(()=>{global.fetch=jest.fn(async(url)=>({ok:true,json:async()=>url.endsWith('/detail')?{item_id:'block',total:2,offset:0,records:[{guid:'ROOM-1'},{guid:'ROOM-2'}]}:queue,blob:async()=>new Blob(['zip'])}));});
async function loaded(){render(<ProjectReview/>);fireEvent.change(screen.getByLabelText('ZIP de producción para revisión'),{target:{files:[new File(['x'],'issue.zip')]}});fireEvent.click(screen.getByRole('button',{name:'Analizar evidencia'}));await screen.findByText('Prueba · A');}
test('loads real queue and blocks dismissing source blocker or saving without notes',async()=>{
 await loaded();expect(screen.getByRole('button',{name:'Registrar nota'}).disabled).toBe(true);
 fireEvent.mouseDown(screen.getByLabelText('Decisión documental'));expect(screen.queryByRole('option',{name:'Revisión documental anotada'})).toBeNull();
 fireEvent.click(screen.getByRole('option',{name:'Corrección solicitada'}));
 fireEvent.change(screen.getByLabelText('Nota y próxima acción'),{target:{value:'Revisar ubicación'}});
 fireEvent.change(screen.getByLabelText('Responsable de corrección o seguimiento'),{target:{value:'Especialista'}});
 fireEvent.click(screen.getByLabelText('La nota aplica a los 2 registros del grupo. He consultado la evidencia pertinente.'));
 expect(screen.getByRole('button',{name:'Registrar nota'}).disabled).toBe(false);fireEvent.click(screen.getByRole('button',{name:'Registrar nota'}));
 expect(screen.getByText(/Nota registrada en esta sesión/)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Consultar evidencia completa'}));await screen.findByText('ROOM-2');
 fireEvent.change(screen.getByLabelText('Nombre del revisor (autodeclarado)'),{target:{value:'QA'}});
 expect(screen.getByRole('button',{name:'Exportar checklist y evidencia'}).disabled).toBe(false);
});
test('changing archive invalidates prior notes',async()=>{
 await loaded();fireEvent.change(screen.getByLabelText('ZIP de producción para revisión'),{target:{files:[new File(['y'],'other.zip')]}});await waitFor(()=>expect(screen.queryByText('Prueba · A')).toBeNull());
});
