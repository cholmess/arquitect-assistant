import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import IssueGate from './IssueGate';
import {MemoryRouter} from 'react-router-dom';

const baseReport={status:'document_metadata_verified',counts:{metadata_verified:1,review_required:0,unmapped_pages_layouts:0,unsupported_files:0},sheets:[{expected:{sheet_id:'A101',discipline:'arquitectura',revision:'B'},status:'metadata_verified',issues:[],evidence:{pdf:{filename:'a.pdf',page:1,code:{value:'A101'},revision:{value:'B'}}}}],unmapped:[],unsupported:[],limitations:['Metadata only']};
function configure(){
 render(<MemoryRouter><IssueGate/></MemoryRouter>);
 const verify=screen.getByRole('button',{name:'Verificar coherencia de código y revisión'});expect(verify.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('Registro externo de láminas'),{target:{files:[new File(['a'],'reg.csv')]}});
 fireEvent.change(screen.getByLabelText('Vínculos de páginas y layouts'),{target:{files:[new File(['b'],'bind.csv')]}});
 fireEvent.change(screen.getByLabelText('Planos externos PDF DXF'),{target:{files:[new File(['p'],'a.pdf'),new File(['d'],'a.dxf')]}});
 fireEvent.change(screen.getByLabelText('Caja de código PDF [x0,y0,x1,y1]'),{target:{value:'[0.1,0.1,0.2,0.2]'}});
 fireEvent.change(screen.getByLabelText('Caja de revisión PDF [x0,y0,x1,y1]'),{target:{value:'[0.3,0.3,0.4,0.4]'}});
 fireEvent.change(screen.getByLabelText('Nombre exacto de bloque CAD'),{target:{value:'TITLE'}});
 fireEvent.change(screen.getByLabelText('Tag de código CAD'),{target:{value:'SHEET'}});
 fireEvent.change(screen.getByLabelText('Tag de revisión CAD'),{target:{value:'REV'}});
 expect(verify.disabled).toBe(false);return verify;
}

test('external document gate needs expected register, explicit bindings and fields',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>baseReport}));
 fireEvent.click(configure());
 await screen.findByText('Paquete: campos documentales coinciden');
 expect(screen.getByText('1 coincidencias')).toBeTruthy();
 expect(global.fetch.mock.calls[0][1].body.get('register').name).toBe('reg.csv');
});

test('a matching sheet cannot hide an unsupported package artifact',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...baseReport,status:'document_metadata_review_required',counts:{...baseReport.counts,unsupported_files:1},unsupported:[{filename:'extra.pdf'}]})}));
 fireEvent.click(configure());
 await screen.findByText('Paquete: revisión requerida');
 expect(screen.getByText('1 archivos no verificables')).toBeTruthy();
 expect(screen.getByText('Archivo no verificable: extra.pdf')).toBeTruthy();
 expect(screen.queryByText('Paquete: campos documentales coinciden')).toBeNull();
});
test('configuration is locked during verification and unlocked afterwards',async()=>{
 let resolve;
 global.fetch=jest.fn(()=>new Promise(r=>{resolve=r;}));
 fireEvent.click(configure());
 expect(screen.getByLabelText('Prefijo exacto de código PDF').disabled).toBe(true);
 expect(screen.getByLabelText('Tag de revisión CAD').disabled).toBe(true);
 resolve({ok:true,json:async()=>baseReport});
 await screen.findByText('Paquete: campos documentales coinciden');
 expect(screen.getByLabelText('Tag de revisión CAD').disabled).toBe(false);
});

test('programmatic config edit during an in-flight request invalidates stale response',async()=>{
 let resolve;
 global.fetch=jest.fn(()=>new Promise(r=>{resolve=r;}));
 const verify=configure();fireEvent.click(verify);
 const prefix=screen.getByLabelText('Prefijo exacto de código PDF');
 expect(prefix.disabled).toBe(true);
 fireEvent.change(prefix,{target:{value:'CODE'}});
 resolve({ok:true,json:async()=>baseReport});
 await waitFor(()=>expect(verify.disabled).toBe(false));
 expect(screen.queryByText('Paquete: campos documentales coinciden')).toBeNull();
});
test('changing representative preview page clears earlier package result',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>baseReport}));
 fireEvent.click(configure());
 await screen.findByText('Paquete: campos documentales coinciden');
 fireEvent.change(screen.getByLabelText('Página de ejemplo'),{target:{value:'2'}});
 expect(screen.queryByText('Paquete: campos documentales coinciden')).toBeNull();
});
