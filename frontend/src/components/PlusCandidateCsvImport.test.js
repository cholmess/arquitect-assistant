import React from 'react';
import {act,fireEvent,render,screen,within} from '@testing-library/react';
import {TextEncoder,TextDecoder} from 'util';
import {webcrypto,createHash} from 'crypto';
import fs from 'fs';
import path from 'path';
import PlusCandidateScreen from './PlusCandidateScreen';
import {CANDIDATE_CSV_TEMPLATE} from './plusCandidateCsv';
beforeAll(()=>{global.TextEncoder=TextEncoder;global.TextDecoder=TextDecoder;Object.defineProperty(global,'crypto',{value:webcrypto,configurable:true});});
afterEach(()=>{delete global.fetch;});
const raw=(label='Sitio propio')=>new TextEncoder().encode(CANDIDATE_CSV_TEMPLATE+`C-2,${label},Ñuñoa,-33.4,-70.5,950,unknown,unknown,0,operator_declared,Nota propia,2024-02-29\n`);
const file=(name,text=raw())=>({name,size:text.length,arrayBuffer:jest.fn(async()=>text.buffer)});
const permit=()=>fireEvent.click(screen.getByLabelText('Tengo autorización para leer el CSV seleccionado'));
const choose=f=>fireEvent.change(screen.getByLabelText('Seleccionar lista CSV propia'),{target:{files:[f]}});
const read=()=>fireEvent.click(screen.getByRole('button',{name:'Previsualizar CSV local'}));
const preview=()=>screen.findByLabelText('Vista previa de lista CSV propia');
const replace=()=>fireEvent.click(screen.getByRole('button',{name:'Reemplazar candidatos con estas filas declaradas'}));

test('local consent before bytes and explicit preview/replacement; no network/selection; preserves filters and collision-safe add',async()=>{
 global.fetch=jest.fn();const onChoose=jest.fn();render(<PlusCandidateScreen onChoose={onChoose}/>);
 const f=file('own.csv');expect(screen.getByLabelText('Seleccionar lista CSV propia').disabled).toBe(true);choose(f);read();expect(f.arrayBuffer).not.toHaveBeenCalled();
 fireEvent.change(screen.getByLabelText('Comuna requerida'),{target:{value:'Ñuñoa'}});
 permit();choose(f);expect(f.arrayBuffer).not.toHaveBeenCalled();read();const p=await preview();
 expect(f.arrayBuffer).toHaveBeenCalledTimes(1);expect(within(p).getByText('Sitio propio')).toBeTruthy();expect(screen.getByLabelText('Nombre sitio 1').value).toBe('');
 expect(fetch).not.toHaveBeenCalled();expect(onChoose).not.toHaveBeenCalled();replace();
 expect(screen.getByLabelText('Nombre sitio 1').value).toBe('Sitio propio');expect(screen.getByLabelText('Precio pedido CLP 1').value).toBe('0');expect(screen.getByLabelText('Comuna requerida').value).toBe('Ñuñoa');
 expect(screen.queryByLabelText('Vista previa de lista CSV propia')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Añadir candidato'}));expect(screen.getByLabelText('Nombre sitio 2').value).toBe('');expect(screen.getByLabelText('Nombre sitio 1').value).toBe('Sitio propio');
 expect(fetch).not.toHaveBeenCalled();expect(onChoose).not.toHaveBeenCalled();
 const template=screen.getByRole('link',{name:'Descargar plantilla CSV vacía'});expect(template.getAttribute('href')).toContain(encodeURIComponent(CANDIDATE_CSV_TEMPLATE));expect(template.getAttribute('href')).not.toContain('Sitio');
});
test('same named replacement invalidates held bytes, revoking consent clears preview and rejects hidden selection',async()=>{
 global.fetch=jest.fn();render(<PlusCandidateScreen/>);permit();
 const a=file('same.csv');let resolve;a.arrayBuffer.mockImplementation(()=>new Promise(r=>resolve=r));choose(a);read();
 const b=file('same.csv',raw('Sitio nuevo'));choose(b);await act(async()=>resolve(raw().buffer));expect(screen.queryByLabelText('Vista previa de lista CSV propia')).toBeNull();
 read();expect(within(await preview()).getByText('Sitio nuevo')).toBeTruthy();
 permit();expect(screen.queryByLabelText('Vista previa de lista CSV propia')).toBeNull();choose(a);read();expect(a.arrayBuffer).toHaveBeenCalledTimes(1);expect(fetch).not.toHaveBeenCalled();
});
test('existing candidate edit invalidates prior replacement; malformed source never applies',async()=>{
 global.fetch=jest.fn();render(<PlusCandidateScreen/>);permit();choose(file('own.csv'));read();await preview();
 fireEvent.change(screen.getByLabelText('Nombre sitio 1'),{target:{value:'Actual'}});expect(screen.queryByLabelText('Vista previa de lista CSV propia')).toBeNull();
 const bad=file('own.csv',new TextEncoder().encode(CANDIDATE_CSV_TEMPLATE+'broken'));choose(bad);read();await screen.findByText(/Fila 2/);
 expect(screen.getByLabelText('Nombre sitio 1').value).toBe('Actual');expect(fetch).not.toHaveBeenCalled();
});

test('apply ends file-reading consent; explicit withdrawal removes only imported scope and aborts comparison',async()=>{
 const withdraw=jest.fn();let release;global.fetch=jest.fn(()=>new Promise(r=>release=r));
 render(<PlusCandidateScreen onWithdrawImported={withdraw}/>);
 permit();choose(file('own.csv'));read();await preview();replace();
 expect(screen.getByLabelText('Tengo autorización para leer el CSV seleccionado').checked).toBe(false);
 expect(screen.getByLabelText('Seleccionar lista CSV propia').disabled).toBe(true);
 expect(screen.getByLabelText('Nombre sitio 1').value).toBe('Sitio propio');
 // A later read-grant change cannot erase explicitly applied declarations.
 permit();permit();expect(screen.getByLabelText('Nombre sitio 1').value).toBe('Sitio propio');
 fireEvent.click(screen.getByRole('button',{name:'Añadir candidato'}));
 fireEvent.change(screen.getByLabelText('Nombre sitio 2'),{target:{value:'Manual independiente'}});
 fireEvent.change(screen.getByLabelText('Fuente declarada 2'),{target:{value:'Declaración separada'}});
 fireEvent.change(screen.getByLabelText('Nombre sitio 1'),{target:{value:'Importado editado'}});
 fireEvent.click(screen.getByRole('button',{name:'Comparar candidatos declarados'}));expect(fetch).toHaveBeenCalledTimes(1);
 fireEvent.click(screen.getByRole('button',{name:'Retirar filas importadas y sus resultados'}));expect(fetch.mock.calls[0][1].signal.aborted).toBe(true);
 expect(withdraw).toHaveBeenCalledWith(expect.stringMatching(/^[a-f0-9]{64}$/));
 expect(screen.getByLabelText('Nombre sitio 1').value).toBe('Manual independiente');
 expect(screen.queryByLabelText('Nombre sitio 2')).toBeNull();expect(screen.queryByLabelText('Resultado de comparación declarado')).toBeNull();
 await act(async()=>release({body:{cancel:async()=>{}}}));expect(screen.queryByLabelText('Resultado de comparación declarado')).toBeNull();
});

test('explicit new sample withdraws prior import scope once, no automatic comparison',async()=>{
 const withdraw=jest.fn();global.fetch=jest.fn();render(<PlusCandidateScreen onWithdrawImported={withdraw}/>);
 permit();choose(file('own.csv'));read();await preview();replace();
 fireEvent.click(screen.getByRole('button',{name:/Cargar 3 ejemplos sintéticos/}));
 expect(withdraw).toHaveBeenCalledTimes(1);expect(screen.queryByRole('button',{name:'Retirar filas importadas y sus resultados'})).toBeNull();
 expect(fetch).not.toHaveBeenCalled();
});

test('only explicit choice of verified imported row conveys in-memory CSV scope; withdrawal signals that same scope',async()=>{
 const rawReport=fs.readFileSync(path.join(__dirname,'__fixtures__','plus-csv-operator-report.json'),'utf8');
 const bytes=Uint8Array.from(new TextEncoder().encode(rawReport)),hash=b=>createHash('sha256').update(b).digest('hex');
 let done=false;global.fetch=jest.fn(async()=>({ok:true,headers:{get:k=>({'Content-Type':'application/json','Content-Length':String(bytes.length),'X-Plus-Report-SHA256':hash(bytes)})[k]??null},body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:bytes}),cancel:async()=>{},releaseLock:()=>{}})}}));
 const chooseSite=jest.fn(),withdraw=jest.fn();render(<PlusCandidateScreen onChoose={chooseSite} onWithdrawImported={withdraw}/>);
 permit();choose(file('own.csv'));read();await preview();replace();
 fireEvent.click(screen.getByRole('button',{name:'Comparar candidatos declarados'}));
 const output=await screen.findByLabelText('Resultado de comparación declarado');
 expect(chooseSite).not.toHaveBeenCalled();
 const csvSha=hash(raw());const sent=new TextDecoder().decode(fetch.mock.calls[0][1].body);
 expect(sent).not.toContain(csvSha);expect(sent).not.toContain('own.csv');expect(hash(new TextEncoder().encode(sent))).toBe(JSON.parse(rawReport).request_sha256);
 fireEvent.click(within(output).getByRole('button',{name:'Evaluar escenario de este sitio'}));expect(chooseSite).toHaveBeenCalledWith(expect.objectContaining({id:'C-2',source_status:'operator_declared'}),{csvImportId:csvSha});
 fireEvent.click(screen.getByRole('button',{name:'Retirar filas importadas y sus resultados'}));expect(withdraw).toHaveBeenCalledWith(csvSha);expect(screen.queryByLabelText('Resultado de comparación declarado')).toBeNull();
});
