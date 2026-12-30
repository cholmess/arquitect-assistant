import React from 'react';
import {act,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as NodeEncoder,TextDecoder as NodeDecoder} from 'util';
import fs from 'fs';
import path from 'path';
import PlusRetailLayout from './PlusRetailLayout';
import {fictionalRetailProgram,emptyRetailProgram,retailRequest,readRetailResponse,RETAIL_REQUEST} from './plusRetailLayoutModel';
import {readFile} from './dossierModel';

const fixture=name=>fs.readFileSync(path.join(__dirname,'__fixtures__','plus-retail-'+name+'.json'),'utf8');
const SHA=v=>createHash('sha256').update(v).digest('hex');
function response(text,header=SHA(text)){
 const bytes=Uint8Array.from(Buffer.from(text,'utf8'));
 let done=false;
 return {ok:true,status:200,headers:{get:k=>k.toLowerCase()==='x-plus-report-sha256'?header:k.toLowerCase()==='content-length'?String(bytes.byteLength):k.toLowerCase()==='content-type'?'application/json':null},body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:bytes}),cancel:async()=>{},releaseLock:()=>{}})}};
}
const ready=JSON.parse(fixture('ready')).layout;
const parentProps={geometry:ready.site_envelope.assumptions,scenarioEnvelope:ready.site_envelope,sourceStatus:'synthetic',scenarioKey:SHA('verified parent raw report')};
const request=retailRequest(fictionalRetailProgram(),parentProps.geometry,parentProps.scenarioEnvelope,parentProps.sourceStatus,parentProps.scenarioKey);
const sha=SHA(JSON.stringify(request));
const example=()=>fireEvent.click(screen.getByRole('button',{name:'Cargar programa ficticio de ejemplo'}));
const evaluate=()=>fireEvent.click(screen.getByRole('button',{name:'Evaluar programa declarado'}));
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeEncoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:NodeDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
beforeEach(()=>{global.fetch=jest.fn();});
afterEach(()=>jest.restoreAllMocks());

test('exact Python fixture request hash, mm grid arithmetic, half-even center, fractional parent footprint',async()=>{
 expect(sha).toBe(JSON.parse(fixture('ready')).request_sha256);
 for(const name of ['ready','width-blocked','parking-blocked','half-even','fractional']){
  const r=JSON.parse(fixture(name)),l=r.layout,q={schema:RETAIL_REQUEST,source_status:'synthetic',parent_scenario_sha256:parentProps.scenarioKey,geometry:l.site_envelope.assumptions,
   program:Object.fromEntries(['unit_count','unit_frontage_m','unit_depth_m','aisle_depth_m','parking_rectangle'].map(k=>[k,k==='parking_rectangle'&&l.program[k]?Object.fromEntries(['x_m','y_m','width_m','depth_m'].map(j=>[j,l.program[k][j]])):l.program[k]]))};
  expect(SHA(JSON.stringify(q))).toBe(r.request_sha256);
  const checked=await readRetailResponse(response(fixture(name)),q,r.request_sha256,l.site_envelope);
  expect(checked.layout).toEqual(l);expect(checked.rawSha).toBe(SHA(fixture(name)));
 }
 const half=JSON.parse(fixture('half-even')).layout;
 expect(half.rectangles.units[0].x).toBe(22.312);
 expect(JSON.parse(fixture('fractional')).layout.metrics.ground_footprint_area_m2).toBe(899.5614999999998);
 const f=fictionalRetailProgram();f.unit_frontage_m='6.0000000000000001';
 expect(()=>retailRequest(f,parentProps.geometry,parentProps.scenarioEnvelope,parentProps.sourceStatus,parentProps.scenarioKey)).toThrow(/malla de 1 mm/);
 expect(()=>retailRequest(emptyRetailProgram(),parentProps.geometry,parentProps.scenarioEnvelope,parentProps.sourceStatus,parentProps.scenarioKey)).toThrow();
});

test('fictional program explicit fill and click only, exact conceptual SVG and downloadable raw report',async()=>{
 global.fetch=jest.fn(async()=>response(fixture('ready')));
 render(<PlusRetailLayout {...parentProps}/>);
 expect(global.fetch).not.toHaveBeenCalled();expect(screen.getByLabelText(/Cantidad explícita/).value).toBe('');
 evaluate();await screen.findByText(/Declara entre 1 y 100/);expect(global.fetch).not.toHaveBeenCalled();
 example();expect(global.fetch).not.toHaveBeenCalled();
 expect(screen.getByLabelText(/Cantidad explícita/).value).toBe('4');
 evaluate();const result=await screen.findByRole('region',{name:'Resultado del programa conceptual'});
 expect(global.fetch).toHaveBeenCalledTimes(1);const [url,opts]=global.fetch.mock.calls[0];
 expect(url).toBe('/api/v1/plus-feasibility/retail-layout');
 expect(opts).toMatchObject({method:'POST',body:JSON.stringify(request),credentials:'omit',cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer',headers:{'Content-Type':'application/json'}});
 expect(within(result).getByRole('img',{name:/4 recintos idénticos.*rectángulo de estacionamiento/})).toBeTruthy();
 expect(within(result).getByText('Programa rectangular calculado')).toBeTruthy();
 expect(within(result).getByText('FICTICIO · supuestos inventados')).toBeTruthy();
 expect(within(result).getByText(/no se representan plazas/i)).toBeTruthy();
 expect(within(result).getByText('Rectángulo de estacionamiento declarado')).toBeTruthy();
 const create=jest.fn(()=> 'blob:retail-test'),revoke=jest.fn();Object.defineProperty(URL,'createObjectURL',{configurable:true,value:create});Object.defineProperty(URL,'revokeObjectURL',{configurable:true,value:revoke});
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 fireEvent.click(within(result).getByRole('button',{name:'Descargar informe conceptual JSON exacto'}));
 const bytes=await readFile(create.mock.calls[0][0]);expect(Buffer.from(bytes).toString('utf8')).toBe(fixture('ready'));
 fireEvent.change(screen.getByLabelText(/Frente por recinto/),{target:{value:'7'}});
 expect(screen.queryByRole('region',{name:'Resultado del programa conceptual'})).toBeNull();expect(global.fetch).toHaveBeenCalledTimes(1);
});

test('valid real-declared parent keeps fields blank and requires explicit parking none; no fictional example',async()=>{
 global.fetch=jest.fn(async()=>response(fixture('half-even-declared')));
 render(<PlusRetailLayout {...parentProps} sourceStatus="operator_declared"/>);
 expect(screen.queryByRole('button',{name:'Cargar programa ficticio de ejemplo'})).toBeNull();
 expect(screen.getByLabelText(/Cantidad explícita/).value).toBe('');
 for(const [label,value] of [[/Cantidad explícita/,'3'],[/Frente por recinto/,'5.125'],[/Fondo por recinto/,'12.345'],[/Fondo de banda/,'2.001']])fireEvent.change(screen.getByLabelText(label),{target:{value}});
 evaluate();await screen.findByText(/Declara si incluyes un rectángulo/);expect(global.fetch).not.toHaveBeenCalled();
 fireEvent.change(screen.getByLabelText(/Rectángulo de estacionamiento/),{target:{value:'none'}});
 evaluate();const result=await screen.findByRole('region',{name:'Resultado del programa conceptual'});
 expect(JSON.parse(global.fetch.mock.calls[0][1].body).program.parking_rectangle).toBeNull();
 expect(within(result).getByRole('img',{name:/3 recintos idénticos/})).toBeTruthy();
 expect(within(result).queryByText('Rectángulo de estacionamiento declarado')).toBeNull();
 expect(within(result).getByText('Área del rectángulo declarado de estacionamiento')).toBeTruthy();expect(within(result).getByText('No declarado')).toBeTruthy();
});

test('oversized program or parking overlap blocks all layout rectangles without partial or adjusted design',async()=>{
 global.fetch=jest.fn(async()=>response(fixture('width-blocked')));render(<PlusRetailLayout {...parentProps}/>);example();
 fireEvent.change(screen.getByLabelText(/Cantidad explícita/),{target:{value:'100'}});evaluate();let result=await screen.findByRole('region',{name:'Resultado del programa conceptual'});
 expect(within(result).getByText('Programa bloqueado')).toBeTruthy();expect(within(result).getByText('La fila de recintos excede el ancho de la huella.')).toBeTruthy();expect(within(result).queryByRole('img')).toBeNull();
 expect(screen.getByLabelText(/Cantidad explícita/).value).toBe('100');
 example();global.fetch=jest.fn(async()=>response(fixture('parking-blocked')));
 for(const [label,value] of [[/X desde izquierda/,'20'],[/Y desde frente/,'20'],[/Ancho del rectángulo/,'5'],[/Fondo del rectángulo/,'5']])fireEvent.change(screen.getByLabelText(label),{target:{value}});
 evaluate();result=await screen.findByRole('region',{name:'Resultado del programa conceptual'});
 expect(within(result).getByText(/estacionamiento se solapa con la huella completa/)).toBeTruthy();expect(within(result).queryByRole('img')).toBeNull();
});

test('parent must be current ready; parent edits abort and discard program and late report, no automatic lookup',async()=>{
 let settle;global.fetch=jest.fn(()=>new Promise(resolve=>{settle=resolve;}));
 const view=render(<PlusRetailLayout {...parentProps} scenarioKey={null}/>);
 expect(screen.queryByRole('button',{name:'Evaluar programa declarado'})).toBeNull();
 view.rerender(<PlusRetailLayout {...parentProps}/>);example();evaluate();await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(1));
 const old=global.fetch.mock.calls[0][1].signal;
 view.rerender(<PlusRetailLayout {...parentProps} scenarioKey={SHA('another verified parent')}/>);
 expect(old.aborted).toBe(true);await act(async()=>settle(response(fixture('ready'))));
 expect(screen.queryByRole('region',{name:'Resultado del programa conceptual'})).toBeNull();expect(screen.getByLabelText(/Cantidad explícita/).value).toBe('');
 expect(global.fetch).toHaveBeenCalledTimes(1);
 global.fetch=jest.fn(async()=>({ok:false,status:404}));example();evaluate();await screen.findByText(/experimental no está habilitado/);
 expect(screen.queryByRole('region',{name:'Resultado del programa conceptual'})).toBeNull();
});

test.each([
 r=>{r.layout.site_envelope.rectangles.footprint.x+=0.1;},
 r=>{r.layout.program.unit_count=5;},
 r=>{r.layout.rectangles.units[0].x+=0.001;},
 r=>{r.layout.rectangles.units[0].width-=0.001;},
 r=>{r.layout.rectangles.units[1].x=r.layout.rectangles.units[0].x;},
 r=>{r.layout.rectangles.parking.x=20;},
 r=>{r.layout.rectangles.aisle.depth=2;},
 r=>{r.layout.metrics.required_program_area_m2+=0.01;},
 r=>{r.layout.metrics.ground_footprint_area_m2+=1;},
 r=>{r.layout.metrics.unassigned_ground_footprint_area_m2-=1;},
 r=>{r.layout.professional_approval=true;},
 r=>{r.request_sha256='f'.repeat(64);},
 r=>{r.source_status='operator_declared';},
 r=>{r.parent_scenario_sha256='f'.repeat(64);},
 r=>{r.source_verified=true;},
 r=>{r.parent_scenario_verified=true;}
])('coherently rehashed false program, rectangle, metric, parent scope or authority rejects',async mutate=>{
 const r=JSON.parse(fixture('ready'));mutate(r);
 await expect(readRetailResponse(response(JSON.stringify(r)),request,sha,parentProps.scenarioEnvelope)).rejects.toThrow();
});
test('blocked cannot carry partial unit, aisle or parking, fake ready reason, raw hash mismatch or duplicate JSON',async()=>{
 const r=JSON.parse(fixture('width-blocked')),l=r.layout;
 const q={schema:RETAIL_REQUEST,source_status:'synthetic',parent_scenario_sha256:parentProps.scenarioKey,geometry:parentProps.geometry,program:{...request.program,unit_count:100}};
 const h=SHA(JSON.stringify(q));expect(h).toBe(r.request_sha256);
 r.layout.rectangles.units=[ready.rectangles.units[0]];
 await expect(readRetailResponse(response(JSON.stringify(r)),q,h,parentProps.scenarioEnvelope)).rejects.toThrow();
 r.layout.rectangles.units=[];r.layout.reasons=['unit_row_exceeds_footprint_width'];
 await expect(readRetailResponse(response(JSON.stringify(r)),q,h,parentProps.scenarioEnvelope)).rejects.toThrow();
 await expect(readRetailResponse(response(fixture('ready'),'0'.repeat(64)),request,sha,parentProps.scenarioEnvelope)).rejects.toThrow(/huella de los bytes/);
 const duplicate=fixture('ready').replace('"status":"layout_ready"','"status":"blocked","status":"layout_ready"');
 await expect(readRetailResponse(response(duplicate),request,sha,parentProps.scenarioEnvelope)).rejects.toThrow(/JSON inválido o ambiguo/);
});

test('retail transport rejects malformed media type, length and unbounded fallback',async()=>{
 for(const change of [r=>{r.body=null;r.arrayBuffer=()=>{throw Error('unbounded path');};},r=>{const get=r.headers.get;r.headers.get=k=>k==='content-type'?'text/plain':get(k);},r=>{const get=r.headers.get;r.headers.get=k=>k==='content-length'?'NaN':get(k);},r=>{const get=r.headers.get;r.headers.get=k=>k==='content-length'?'1':get(k);}]){
  const r=response(fixture('ready'));change(r);await expect(readRetailResponse(r,request,sha,parentProps.scenarioEnvelope)).rejects.toThrow();
 }
});
