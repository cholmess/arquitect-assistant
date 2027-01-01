import {fireEvent,render,screen,waitFor,act} from '@testing-library/react';
import {TextEncoder,TextDecoder} from 'util';
import {webcrypto} from 'crypto';
import {gunzipSync} from 'zlib';
import ChangeOrder from './ChangeOrder';
import fixture from './fixtures/importedChangeOrder.json';
import exportFixture from './fixtures/importedOrderExport.json';
const encoder=new TextEncoder();
const file=(s,name)=>new File([s],name,{type:'application/json'});
const mockResponse=(text=fixture.response,sha=fixture.sha256)=>{
 const b=Uint8Array.from(encoder.encode(text));let done=false;
 return {ok:true,headers:new Headers({'Content-Type':'application/json','Content-Length':String(b.length),'X-Order-Review-SHA256':sha}),body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:b}),cancel:async()=>{},releaseLock:()=>{}})}};
};
const pick=(order=file(fixture.order,'order.json'))=>{
 fireEvent.click(screen.getByRole('button',{name:'Importar orden JSON (solo revisión)'}));
 fireEvent.change(screen.getByLabelText('Orden JSON seleccionada'),{target:{files:[order]}});
};
const permit=()=>fireEvent.click(screen.getByRole('checkbox',{name:/Autorizo leer/}));
const preview=()=>fireEvent.click(screen.getByRole('button',{name:'Revisar orden JSON exacta'}));
beforeEach(()=>{Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});global.TextEncoder=TextEncoder;global.TextDecoder=TextDecoder;global.fetch=jest.fn(async()=>mockResponse());});
test('explicit consent, exact raw files, separate preview-only import, no export',async()=>{
 const base=file(fixture.baseline,'base.json'),order=file(fixture.order,'order.json');render(<ChangeOrder baseline={base}/>);pick(order);
 expect(screen.getByRole('button',{name:'Revisar orden JSON exacta'}).disabled).toBe(true);expect(fetch).not.toHaveBeenCalled();
 permit();expect(fetch).not.toHaveBeenCalled();preview();await screen.findByText('E-1 · translate');
 const [url,opts]=fetch.mock.calls[0];expect(url).toContain('/order/import-preview');expect(opts.body.get('baseline')).toBe(base);expect(opts.body.get('order_file')).toBe(order);expect(opts.body.get('commands')).toBeNull();expect(opts.credentials).toBe('same-origin');
 expect(screen.queryByRole('button',{name:/Exportar láminas/})).toBeNull();expect(screen.queryByRole('checkbox',{name:/Confirmo las operaciones/})).toBeNull();expect(screen.queryByRole('button',{name:'Ver borrador'})).toBeNull();
});
test('same-name replacement or baseline revision while response pending revokes review and permission',async()=>{
 let settle;fetch.mockImplementationOnce(()=>new Promise(r=>{settle=r;}));const base=file(fixture.baseline,'base.json');const {rerender}=render(<ChangeOrder baseline={base}/>);pick();permit();preview();await waitFor(()=>expect(fetch).toHaveBeenCalledTimes(1));
 fireEvent.change(screen.getByLabelText('Orden JSON seleccionada'),{target:{files:[file(fixture.order+' ','order.json')]}});expect(fetch.mock.calls[0][1].signal.aborted).toBe(true);
 await act(async()=>settle(mockResponse()));expect(screen.queryByText('E-1 · translate')).toBeNull();expect(screen.getByRole('button',{name:'Revisar orden JSON exacta'}).disabled).toBe(true);
 rerender(<ChangeOrder baseline={file(fixture.baseline+' ','base.json')}/>);expect(screen.getByText('Sin orden seleccionada')).toBeTruthy();
});
test('wrong optional raw handoff SHA and duplicate JSON never POST',async()=>{
 render(<ChangeOrder baseline={file(fixture.baseline,'base.json')}/>);pick();permit();fireEvent.change(screen.getByLabelText('SHA-256 de orden (opcional)'),{target:{value:'0'.repeat(64)}});preview();await screen.findByText(/no corresponde a la huella/);expect(fetch).not.toHaveBeenCalled();
 fireEvent.change(screen.getByLabelText('Orden JSON seleccionada'),{target:{files:[file(fixture.order.replace('"revision":"B"','"revision":"X","revision":"B"'),'order.json')]}});permit();preview();await screen.findByText(/Clave JSON duplicada/);expect(fetch).not.toHaveBeenCalled();
});
test('resealed wrong raw input pin or false approval cannot show review',async()=>{
 const value=JSON.parse(fixture.response);value.professional_approval=true;const text=JSON.stringify(value);const sha=Array.from(new Uint8Array(await webcrypto.subtle.digest('SHA-256',encoder.encode(text))),x=>x.toString(16).padStart(2,'0')).join('');fetch.mockResolvedValueOnce(mockResponse(text,sha));
 render(<ChangeOrder baseline={file(fixture.baseline,'base.json')}/>);pick();permit();preview();await screen.findByText(/Respuesta de revisión no corresponde/);expect(screen.queryByText('E-1 · translate')).toBeNull();
});


test('separate explicit confirmation generates only verified delta, downloads never automatic',async()=>{
 const bytes=Uint8Array.from(gunzipSync(Buffer.from(exportFixture.synthetic_frame_gzip_b64,'base64'))),sha=Array.from(new Uint8Array(await webcrypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');let done=false;
 fetch.mockResolvedValueOnce(mockResponse()).mockResolvedValueOnce({ok:true,headers:new Headers({'Content-Type':'application/octet-stream','Content-Length':String(bytes.length),'X-Order-Export-SHA256':sha}),body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:bytes}),cancel:async()=>{},releaseLock:()=>{}})}});
 const {rerender}=render(<ChangeOrder baseline={file(fixture.baseline,'base.json')}/>);pick();permit();preview();await screen.findByText('E-1 · translate');
 expect(screen.queryByRole('button',{name:'Generar delta nativo verificado'})).toBeNull();expect(fetch).toHaveBeenCalledTimes(1);
 fireEvent.click(screen.getByRole('button',{name:'Elegir generación de copia nativa revisada'}));const generate=screen.getByRole('button',{name:'Generar delta nativo verificado'});expect(generate.disabled).toBe(true);
 fireEvent.click(screen.getByRole('checkbox',{name:'Confirmo generar copia documental de esta revisión exacta'}));fireEvent.click(generate);await screen.findByRole('button',{name:'Descargar delta nativo ZIP'});
 expect(fetch).toHaveBeenCalledTimes(2);const [path,opts]=fetch.mock.calls[1];expect(path).toContain('/order/import-export');expect(opts.body.get('preview_sha256')).toBe(fixture.sha256);expect(opts.body.get('confirm_documentary_copy')).toBe('true');
 rerender(<ChangeOrder baseline={file(fixture.baseline+' ','base.json')}/>);expect(screen.queryByRole('button',{name:'Descargar delta nativo ZIP'})).toBeNull();
});

test('coherent resealed export frame cannot claim complete issue or enable downloads',async()=>{
 const b=Uint8Array.from(gunzipSync(Buffer.from(exportFixture.synthetic_frame_gzip_b64,'base64'))),n=new DataView(b.buffer).getUint32(0),r=JSON.parse(new TextDecoder().decode(b.subarray(4,4+n)));
 const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
 const digest=async x=>Array.from(new Uint8Array(await webcrypto.subtle.digest('SHA-256',x)),v=>v.toString(16).padStart(2,'0')).join('');r.complete_issue=true;delete r.receipt_sha256;r.receipt_sha256=await digest(encoder.encode(canonical(r)));const raw=encoder.encode(canonical(r)),zip=b.subarray(4+n),frame=new Uint8Array(4+raw.length+zip.length);new DataView(frame.buffer).setUint32(0,raw.length);frame.set(raw,4);frame.set(zip,4+raw.length);let done=false;
 fetch.mockResolvedValueOnce(mockResponse()).mockResolvedValueOnce({ok:true,headers:new Headers({'Content-Type':'application/octet-stream','Content-Length':String(frame.length),'X-Order-Export-SHA256':await digest(frame)}),body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:frame}),cancel:async()=>{},releaseLock:()=>{}})}});
 render(<ChangeOrder baseline={file(fixture.baseline,'base.json')}/>);pick();permit();preview();await screen.findByText('E-1 · translate');fireEvent.click(screen.getByRole('button',{name:'Elegir generación de copia nativa revisada'}));fireEvent.click(screen.getByRole('checkbox',{name:'Confirmo generar copia documental de esta revisión exacta'}));fireEvent.click(screen.getByRole('button',{name:'Generar delta nativo verificado'}));await screen.findByText(/Respuesta de revisión no corresponde/);expect(screen.queryByRole('button',{name:'Descargar delta nativo ZIP'})).toBeNull();
});
