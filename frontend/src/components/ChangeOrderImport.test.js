import {fireEvent,render,screen,waitFor,act} from '@testing-library/react';
import {TextEncoder,TextDecoder} from 'util';
import {webcrypto} from 'crypto';
import ChangeOrder from './ChangeOrder';
import fixture from './fixtures/importedChangeOrder.json';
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
 const [url,opts]=fetch.mock.calls[0];expect(url).toContain('/order/import-preview');expect(opts.body.get('baseline')).toBe(base);expect(opts.body.get('order_file')).toBe(order);expect(opts.body.get('commands')).toBeNull();expect(opts.credentials).toBe('omit');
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
