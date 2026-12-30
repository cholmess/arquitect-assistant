import React from 'react';
import {act,fireEvent,render,screen,within,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder,TextDecoder} from 'util';
import fs from 'fs';
import path from 'path';
import PlusScenarioComparison from './PlusScenarioComparison';
import {freezeScenario,selectableRows,addFrozenScenario,withdrawFrozenScenarios} from './plusScenarioComparisonModel';
const SHA=b=>createHash('sha256').update(Buffer.from(b)).digest('hex');
const digest=async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer;
const enc=s=>Uint8Array.from(new TextEncoder().encode(s));
beforeAll(()=>{global.TextEncoder=TextEncoder;global.TextDecoder=TextDecoder;Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest}}});});
afterEach(()=>{delete global.fetch;jest.restoreAllMocks();});
const fixture=name=>{const raw=fs.readFileSync(path.join(__dirname,'__fixtures__','plus-'+name+'-report.json'),'utf8');const bytes=enc(raw);return {report:JSON.parse(raw),bytes,rawSha:SHA(bytes)};};
const IMPORT='a'.repeat(64),OTHER='b'.repeat(64);
const choose=index=>fireEvent.change(screen.getByLabelText('Alternativa del informe actual'),{target:{value:String(index)}});
const add=()=>fireEvent.click(screen.getByRole('button',{name:'Agregar alternativa congelada'}));
const syntheticGroup=()=>screen.getByRole('table',{name:/Comparación congelada: Ejemplos ficticios/});
const declaredGroup=()=>screen.getByRole('table',{name:/Comparación congelada: Datos declarados/});

// New declared-shaped and partial fixtures were created by the actual Python
// evaluate_raw from public fictional test assumptions, no real site or user data.
test('raw binding and exact assumptions, row identity, frozen copy, duplicate and limit',async()=>{
 const s=fixture('ready'),d=fixture('comparison-declared');
 const a=await freezeScenario(s,0),b=await freezeScenario(d,1,IMPORT);
 expect(a.id).toBe(s.rawSha+':0');expect(a.row).toEqual(s.report.economics.scenarios[0]);expect(a.sourceStatus).toBe('synthetic');expect(b.sourceStatus).toBe('operator_declared');expect(b.csvImportId).toBe(IMPORT);
 expect(Object.isFrozen(a.row.assumptions)).toBe(true);s.report.economics.scenarios[0].label='Cambió';expect(a.row.label).not.toBe('Cambió');
 let entries=addFrozenScenario([],a);expect(()=>addFrozenScenario(entries,a)).toThrow(/ya está/);expect(()=>addFrozenScenario([], {...a})).toThrow(/informe exacto verificado/);
 entries=addFrozenScenario(entries,b);expect(withdrawFrozenScenarios(entries,OTHER)).toEqual(entries);expect(withdrawFrozenScenarios(entries,IMPORT)).toEqual([a]);
 const full=[];for(const r of [fixture('ready'),d])for(let i=0;i<3;i++)full.push(await freezeScenario(r,i));
 expect(full).toHaveLength(6);expect(()=>addFrozenScenario(full,b)).toThrow(/Máximo seis/);
});
test('reject tampered report object, raw bytes, stale request, blocked/zero rows and invalid provenance',async()=>{
 const a=fixture('ready');a.report.economics.scenarios[0].noi_clp_annual++;
 await expect(freezeScenario(a,0)).rejects.toThrow();
 const b=fixture('ready');b.bytes[0]=0;await expect(freezeScenario(b,0)).rejects.toThrow();
 const c=fixture('ready');await expect(freezeScenario(c,0,IMPORT)).rejects.toThrow(/ficticio/);
 await expect(freezeScenario(c,0,'fake')).rejects.toThrow();await expect(freezeScenario(c,-1)).rejects.toThrow();await expect(freezeScenario(c,3)).rejects.toThrow();
 await expect(freezeScenario(c,0,null,()=>false)).rejects.toThrow();
 for(const name of ['blocked','unavailable']){const r=fixture(name);expect(selectableRows(r)).toEqual([]);await expect(freezeScenario(r,1)).rejects.toThrow();}
 const partial=fixture('comparison-partial');expect(partial.report.status).toBe('scenario_ready');expect(selectableRows(partial).map(x=>x.index)).toEqual([1,2]);await expect(freezeScenario(partial,0)).rejects.toThrow();
 expect((await freezeScenario(partial,1)).row.status).toBe('evaluated');
 // Fully rehash a changed metric while preserving other lexical bytes and
 // original request hash. Independent arithmetic verification must refuse it.
 const r=fixture('ready'),raw=new TextDecoder().decode(r.bytes),old=r.report.economics.scenarios[0].noi_clp_annual;
 let altered=raw.replace('"noi_clp_annual":'+old,'"noi_clp_annual":'+(old+1));const field='"report_sha256":"'+r.report.report_sha256+'",';
 altered=altered.replace(field,'"report_sha256":"'+SHA(enc(altered.replace(field,'')))+'",');const bytes=enc(altered);
 await expect(freezeScenario({bytes,rawSha:SHA(bytes),report:JSON.parse(altered)},0)).rejects.toThrow();
});
test('explicit add, groups separated, withdrawal removes only matching imported frozen rows; reimport permitted',async()=>{
 global.fetch=jest.fn();const declared=fixture('comparison-declared'),syn=fixture('ready');
 const {rerender}=render(<PlusScenarioComparison currentResult={declared} csvImportId={IMPORT}/>);
 expect(screen.getByRole('button',{name:'Agregar alternativa congelada'}).disabled).toBe(true);expect(screen.queryByRole('table')).toBeNull();
 choose(0);add();await screen.findByRole('table',{name:/Datos declarados/});expect(within(declaredGroup()).getByText('Sitio declarado de prueba (ficción)')).toBeTruthy();
 choose(0);expect(screen.getByRole('button',{name:'Agregar alternativa congelada'}).disabled).toBe(true);
 rerender(<PlusScenarioComparison currentResult={declared}/>);choose(1);add();await waitFor(()=>expect(within(declaredGroup()).getAllByText('Sitio declarado de prueba (ficción)')).toHaveLength(2));
 rerender(<PlusScenarioComparison currentResult={syn}/>);choose(0);add();await screen.findByRole('table',{name:/Ejemplos ficticios/});
 expect(within(syntheticGroup()).queryByText('Sitio declarado de prueba (ficción)')).toBeNull();expect(within(declaredGroup()).queryByText('Strip center ficticio')).toBeNull();
 rerender(<PlusScenarioComparison currentResult={syn} withdrawal={{csvImportId:IMPORT,sequence:1}}/>);await screen.findByText(/Se retiraron 1 alternativas/);
 expect(within(declaredGroup()).getAllByText('Sitio declarado de prueba (ficción)')).toHaveLength(1);expect(syntheticGroup()).toBeTruthy();
 rerender(<PlusScenarioComparison currentResult={declared} csvImportId={IMPORT} withdrawal={{csvImportId:IMPORT,sequence:1}}/>);choose(0);add();await waitFor(()=>expect(within(declaredGroup()).getAllByText('Sitio declarado de prueba (ficción)')).toHaveLength(2));
 rerender(<PlusScenarioComparison currentResult={null} withdrawal={{csvImportId:IMPORT,sequence:2}}/>);await waitFor(()=>expect(within(declaredGroup()).getAllByText('Sitio declarado de prueba (ficción)')).toHaveLength(1));
 fireEvent.click(within(declaredGroup()).getByRole('button',{name:/Quitar/}));expect(screen.queryByRole('table',{name:/Datos declarados/})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Vaciar comparación congelada'}));expect(screen.queryByRole('table')).toBeNull();expect(fetch).not.toHaveBeenCalled();
});
test('held verification cannot add after current result changes or matching withdrawal',async()=>{
 const d=fixture('comparison-declared');const {rerender}=render(<PlusScenarioComparison currentResult={d} csvImportId={IMPORT}/>);
 let release;const spy=jest.spyOn(globalThis.crypto.subtle,'digest').mockImplementationOnce((_,b)=>new Promise(resolve=>{release=()=>resolve(digest(_,b));}));
 choose(0);add();rerender(<PlusScenarioComparison currentResult={null} withdrawal={{csvImportId:IMPORT,sequence:1}}/>);
 await act(async()=>release());expect(screen.queryByRole('table')).toBeNull();
 rerender(<PlusScenarioComparison currentResult={d} csvImportId={IMPORT} withdrawal={{csvImportId:IMPORT,sequence:1}}/>);choose(1);add();await screen.findByRole('table',{name:/Datos declarados/});
 expect(spy).toHaveBeenCalled();
});


test('mutating the same current raw byte buffer during verification cannot freeze it',async()=>{
 const r=fixture('ready');let release;
 jest.spyOn(globalThis.crypto.subtle,'digest').mockImplementationOnce((_,bytes)=>new Promise(resolve=>{release=()=>resolve(digest(_,bytes));}));
 const pending=freezeScenario(r,0);r.bytes[0]=0;release();await expect(pending).rejects.toThrow();
});
test('explicit comparison export summarizes only verified selected rows; no original report or approval',async()=>{
 const r=fixture('ready');render(<PlusScenarioComparison currentResult={r}/>);
 expect(screen.queryByRole('button',{name:'Descargar resumen de comparación JSON'})).toBeNull();
 choose(1);add();await screen.findByRole('table',{name:/Ejemplos ficticios/});
 const create=jest.fn(()=> 'blob:summary'),revoke=jest.fn();
 Object.defineProperty(URL,'createObjectURL',{configurable:true,value:create});Object.defineProperty(URL,'revokeObjectURL',{configurable:true,value:revoke});
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 fireEvent.click(screen.getByRole('button',{name:'Descargar resumen de comparación JSON'}));
 const value=await new Promise((resolve,reject)=>{const f=new FileReader();f.onload=()=>resolve(JSON.parse(f.result));f.onerror=reject;f.readAsText(create.mock.calls[0][0]);});
 expect(value.schema).toBe('edivetra-plus-frozen-comparison-summary/v1');
 expect(value.professional_approval).toBe(false);expect(value.investment_recommendation).toBe(false);
 expect(value.rows).toHaveLength(1);expect(value.rows[0].row).toEqual(r.report.economics.scenarios[1]);expect(value.rows[0].rawSha).toBe(r.rawSha);
 expect(value.rows[0].bytes).toBeUndefined();expect(value.scope).toMatch(/no contiene informes originales/);
});
