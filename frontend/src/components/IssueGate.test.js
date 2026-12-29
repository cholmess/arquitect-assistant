import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import IssueGate from './IssueGate';
import {MemoryRouter} from 'react-router-dom';

const baseReport={status:'document_metadata_verified',pdf_identity_policy:'strict-native-literal/v2',counts:{metadata_verified:1,review_required:0,unmapped_pages_layouts:0,unsupported_files:0},sheets:[{expected:{sheet_id:'A101',discipline:'arquitectura',revision:'B'},status:'metadata_verified',issues:[],evidence:{pdf:{filename:'a.pdf',page:1,code:{status:'observed',value:'A101',visibility:'strict_native_literal_glyph_font_paint_raster_checks_not_render_proof'},revision:{status:'observed',value:'B',visibility:'strict_native_literal_glyph_font_paint_raster_checks_not_render_proof'}}}}],unmapped:[],unsupported:[],limitations:['Metadata only']};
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
 global.fetch=jest.fn(async()=>({ok:true,blob:async()=>new Blob([JSON.stringify(baseReport)])}));
 fireEvent.click(configure());
 await screen.findByText('Paquete: campos documentales coinciden');
 expect(screen.getByText('1 coincidencias')).toBeTruthy();
 expect(global.fetch.mock.calls[0][1].body.get('register').name).toBe('reg.csv');
});

test('a matching sheet cannot hide an unsupported package artifact',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,blob:async()=>new Blob([JSON.stringify({...baseReport,status:'document_metadata_review_required',counts:{...baseReport.counts,unsupported_files:1},unsupported:[{filename:'extra.pdf'}]})])}));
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
 resolve({ok:true,blob:async()=>new Blob([JSON.stringify(baseReport)])});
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
 resolve({ok:true,blob:async()=>new Blob([JSON.stringify(baseReport)])});
 await waitFor(()=>expect(verify.disabled).toBe(false));
 expect(screen.queryByText('Paquete: campos documentales coinciden')).toBeNull();
});
test('changing representative preview page clears earlier package result',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,blob:async()=>new Blob([JSON.stringify(baseReport)])}));
 fireEvent.click(configure());
 await screen.findByText('Paquete: campos documentales coinciden');
 fireEvent.change(screen.getByLabelText('Página de ejemplo'),{target:{value:'2'}});
 expect(screen.queryByText('Paquete: campos documentales coinciden')).toBeNull();
});

test('download preserves exact backend JSON numeric lexemes and digest payload',async()=>{
 const raw=JSON.stringify({...baseReport,marker:400}).replace('"marker":400','"marker":400.0');
 global.fetch=jest.fn(async()=>({ok:true,blob:async()=>new Blob([raw])}));
 const oldCreate=URL.createObjectURL,oldRevoke=URL.revokeObjectURL;let captured;
 URL.createObjectURL=jest.fn(blob=>{captured=blob;return 'blob:mock';});URL.revokeObjectURL=jest.fn();
 const click=jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 try{
  fireEvent.click(configure());await screen.findByText('Paquete: campos documentales coinciden');
  fireEvent.click(screen.getByRole('button',{name:'Descargar reporte con evidencia y hashes'}));
  const downloaded=await new Promise(resolve=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.readAsText(captured);});
  expect(downloaded).toBe(raw);expect(downloaded).toContain('"marker":400.0');
  // Keep the URL revocation mock until the scheduled real timer has fired.
  await new Promise(r=>setTimeout(r,1050));
 }finally{click.mockRestore();URL.createObjectURL=oldCreate;URL.revokeObjectURL=oldRevoke;}
});


test('legacy or marker-only response cannot show a current match',async()=>{
 const old={...baseReport};delete old.pdf_identity_policy;
 global.fetch=jest.fn(async()=>({ok:true,blob:async()=>new Blob([JSON.stringify(old)])}));
 const button=configure();fireEvent.click(button);
 await screen.findByText(/Control de identidad PDF anterior o incompleto/);
 expect(screen.queryByText('Paquete: campos documentales coinciden')).toBeNull();
 global.fetch=jest.fn(async()=>({ok:true,blob:async()=>new Blob([JSON.stringify({...baseReport,sheets:[{...baseReport.sheets[0],evidence:{pdf:{code:{status:'observed',visibility:'native_text_trace_no_detected_obstruction_not_render_proof'},revision:{status:'observed',visibility:'native_text_trace_no_detected_obstruction_not_render_proof'}}}}]})])}));
 fireEvent.click(button);
 await screen.findByText(/Control de identidad PDF anterior o incompleto/);
 expect(screen.queryByText('Paquete: campos documentales coinciden')).toBeNull();
});

test('same-name source replacement during guided register hashing cannot activate stale generated CSV',async()=>{
 const {TextEncoder}=require('util');const oldEncoder=globalThis.TextEncoder,cryptoDescriptor=Object.getOwnPropertyDescriptor(globalThis,'crypto');
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:TextEncoder});
 let resolveHash;const digest=jest.fn(()=>new Promise(r=>{resolveHash=r;}));
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest}}});
 try{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({register_sha256:'a'.repeat(64),sheets:[{sheet_id:'A101',revision:'B',discipline:'arquitectura'}],binding_template_csv:'unused'})}));
  render(<MemoryRouter><IssueGate/></MemoryRouter>);
  fireEvent.change(screen.getByLabelText('Registro externo de láminas'),{target:{files:[new File(['registry'],'reg.csv')]}});
  fireEvent.click(screen.getByRole('button',{name:'Leer códigos esperados'}));
  await screen.findByText(/1 láminas esperadas/);
  const source=screen.getByLabelText('Planos externos PDF DXF');
  fireEvent.change(source,{target:{files:[new File(['first'],'a.pdf'),new File(['cad'],'a.dxf')]}});
  fireEvent.click(screen.getByRole('button',{name:'Abrir tabla guiada de vínculos'}));
  fireEvent.click(screen.getByRole('checkbox',{name:'Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.'}));
  fireEvent.click(screen.getByRole('button',{name:'Usar tabla guiada en el control'}));
  await waitFor(()=>expect(digest).toHaveBeenCalledTimes(1));
  expect(source.disabled).toBe(true);
  fireEvent.change(source,{target:{files:[new File(['different'],'a.pdf'),new File(['cad'],'a.dxf')]}});
  resolveHash(new Uint8Array(32).fill(0xaa).buffer);
  await waitFor(()=>expect(source.disabled).toBe(false));
  expect(screen.queryByText(/CSV generado activo/)).toBeNull();
  expect(screen.queryByText('vinculos-laminas-guiados.csv')).toBeNull();
  expect(screen.getByRole('button',{name:'Verificar coherencia de código y revisión'}).disabled).toBe(true);
 }finally{
  Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:oldEncoder});
  if(cryptoDescriptor)Object.defineProperty(globalThis,'crypto',cryptoDescriptor);else delete globalThis.crypto;
 }
});

test('explicit box syntax and overlap errors block final verification; input is never silently rewritten',()=>{
 global.fetch=jest.fn();
 const verify=configure(),code=screen.getByLabelText('Caja de código PDF [x0,y0,x1,y1]'),rev=screen.getByLabelText('Caja de revisión PDF [x0,y0,x1,y1]');
 expect(screen.getAllByText(/Ejemplo de sintaxis/)).toHaveLength(2);
 for(const bad of ['0.1,0.1,0.2,0.2','[0.2,0.1,0.1,0.2]','[0.1,0.1,1.2,0.2]','[0.1,0.1,0.2]','[0.1,0.1,"0.2",0.2]',' ']){
  fireEvent.change(code,{target:{value:bad}});
  expect(code.value).toBe(bad);expect(code.getAttribute('aria-invalid')).toBe('true');expect(verify.disabled).toBe(true);
  expect(screen.getByText(/Caja inválida/)).toBeTruthy();
 }
 fireEvent.change(code,{target:{value:'[0.1,0.1,0.2,0.2]'}});
 fireEvent.change(rev,{target:{value:'[0.15,0.15,0.3,0.3]'}});
 expect(verify.disabled).toBe(true);expect(screen.getAllByText(/no deben solaparse/)).toHaveLength(2);
 expect(code.getAttribute('aria-invalid')).toBe('true');expect(rev.getAttribute('aria-invalid')).toBe('true');
 fireEvent.change(rev,{target:{value:'[0.3,0.3,0.4,0.4]'}});
 expect(verify.disabled).toBe(false);expect(code.getAttribute('aria-invalid')).toBe('false');expect(rev.getAttribute('aria-invalid')).toBe('false');
 expect(global.fetch).not.toHaveBeenCalled();
});

test('manual verify refuses invalid CAD tags and prefix; touching boxes are allowed',()=>{
 global.fetch=jest.fn();const verify=configure(),revTag=screen.getByLabelText('Tag de revisión CAD');
 fireEvent.change(revTag,{target:{value:'sheet'}});expect(verify.disabled).toBe(true);
 expect(screen.getByText('Los tags CAD de código y revisión deben ser distintos.')).toBeTruthy();
 fireEvent.change(revTag,{target:{value:'REV'}});expect(verify.disabled).toBe(false);
 const prefix=screen.getByLabelText('Prefijo exacto de código PDF');
 for(const value of [' CODE','x'.repeat(41),'CODE\u202e']){
  fireEvent.change(prefix,{target:{value}});expect(verify.disabled).toBe(true);
 }
 fireEvent.change(prefix,{target:{value:''}});
 fireEvent.change(screen.getByLabelText('Caja de revisión PDF [x0,y0,x1,y1]'),{target:{value:'[0.2,0.1,0.4,0.2]'}});
 expect(verify.disabled).toBe(false);expect(global.fetch).not.toHaveBeenCalled();
});

test('starting a visual edit invalidates old result and blocks request until second corner or explicit cancellation',async()=>{
 global.fetch=jest.fn(async url=>url.endsWith('/pdf-preview')?{ok:true,json:async()=>({png_base64:'AA=='})}:{ok:true,blob:async()=>new Blob([JSON.stringify(baseReport)])});
 const verify=configure();fireEvent.click(verify);await screen.findByText('Paquete: campos documentales coinciden');
 fireEvent.click(screen.getByRole('button',{name:'Vista de página'}));const img=await screen.findByAltText('Vista de viñeta PDF');
 const frame=img.parentElement;frame.getBoundingClientRect=()=>({left:0,top:0,width:100,height:100});
 fireEvent.click(img,{clientX:10,clientY:10});
 expect(screen.queryByText('Paquete: campos documentales coinciden')).toBeNull();
 expect(screen.getByText('Selecciona la segunda esquina. El control está pendiente.')).toBeTruthy();
 expect(verify.disabled).toBe(true);expect(global.fetch).toHaveBeenCalledTimes(2);
 fireEvent.click(img,{clientX:20,clientY:20});
 expect(verify.disabled).toBe(false);expect(screen.getByLabelText('Caja de código PDF [x0,y0,x1,y1]').value).toBe('[0.1,0.1,0.2,0.2]');
 fireEvent.click(img,{clientX:10,clientY:10});
 expect(verify.disabled).toBe(true);fireEvent.click(screen.getByRole('button',{name:'Cancelar selección'}));
 expect(verify.disabled).toBe(false);expect(global.fetch).toHaveBeenCalledTimes(2);
});
