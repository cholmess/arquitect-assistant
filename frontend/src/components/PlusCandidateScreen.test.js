import React from 'react';
import {act,fireEvent,render,screen,within} from '@testing-library/react';
import {TextEncoder,TextDecoder} from 'util';
import {createHash,webcrypto} from 'crypto';
import PlusCandidateScreen,{verifyScreen,verifyContext,declaredScreenRequest} from './PlusCandidateScreen';
import fixture from './plusCandidateScreen.fixture.json';
beforeAll(()=>{global.TextEncoder=TextEncoder;global.TextDecoder=TextDecoder;Object.defineProperty(global,'crypto',{value:webcrypto,configurable:true});});
const hash=b=>createHash('sha256').update(b).digest('hex');
const bytes=s=>Uint8Array.from(new TextEncoder().encode(s));
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const reseal=(raw,change)=>{const r=JSON.parse(raw);change(r);delete r.report_sha256;r.report_sha256=hash(bytes(canon(r)));return canon(r);};
function response(raw,headers={}){
 const b=bytes(raw);let done=false;return {ok:true,headers:{get:k=>({'Content-Type':'application/json','Content-Length':String(b.length),'X-Plus-Report-SHA256':hash(b),...headers})[k]??null},body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:b}),cancel:async()=>{},releaseLock:()=>{}}),cancel:async()=>{}}};
}
const req=JSON.parse(fixture.request);
afterEach(()=>{jest.restoreAllMocks();delete global.fetch;});

test('actual Python raw byte fixtures validate, including context exact aggregate source',async()=>{
 const r=await verifyScreen(response(fixture.screen),req,bytes(fixture.request));expect(r.report.status_counts).toEqual({passes_declared_filters:1,needs_information:1,blocked_by_declared_constraint:1});
 const ctx=await verifyContext(response(fixture.context));expect(ctx.report.communes).toHaveLength(6);
});
test.each([
 r=>{r.candidates[2].status='passes_declared_filters';r.status_counts.blocked_by_declared_constraint=0;r.status_counts.passes_declared_filters=2;},
 r=>{r.candidates.reverse();},
 r=>{r.candidates[0].candidate.asking_land_price_clp=1;},
 r=>{r.source_verified=true;},
 r=>{r.request_sha256='0'.repeat(64);},
 r=>{r.candidates[1].missing_required_information=[];},
 r=>{r.ranking=[1,2,3];}
])('coherently rehashed screen substitutions fail',async change=>{
 await expect(verifyScreen(response(reseal(fixture.screen,change)),req,bytes(fixture.request))).rejects.toThrow();
});
test('duplicate keys and wrong exact header rejected',async()=>{
 await expect(verifyScreen(response(fixture.screen,{'X-Plus-Report-SHA256':'0'.repeat(64)}),req,bytes(fixture.request))).rejects.toThrow();
 await expect(verifyScreen(response(fixture.screen.replace('"schema":','"schema":"plus-candidate-screen/v1","schema":')),req,bytes(fixture.request))).rejects.toThrow();
});
test.each([
 r=>{r.communes[0].resident_population_count++;},
 r=>{r.communes.reverse();},
 r=>{r.source.source_url='https://example.invalid';},
 r=>{r.source.extra='hidden source';},
 r=>{r.land_inventory=true;}
])('coherently rehashed public context substitution fails',async change=>{
 await expect(verifyContext(response(reseal(fixture.context,change)))).rejects.toThrow();
});
test('UI explicit sample and comparison; no auto fetch, blocked row cannot choose; context only explicit',async()=>{
 global.fetch=jest.fn(async(path)=>response(path.endsWith('/context')?fixture.context:fixture.screen));
 const choose=jest.fn();render(<PlusCandidateScreen onChoose={choose}/>);
 expect(fetch).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:/Cargar 3 ejemplos/}));expect(fetch).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Comparar candidatos declarados'}));
 const output=await screen.findByLabelText('Resultado de comparación declarado');
 expect(fetch).toHaveBeenCalledTimes(1);const [path,options]=fetch.mock.calls[0];
 expect(path).toBe('/api/v1/plus-feasibility/screen');expect(options).toMatchObject({method:'POST',credentials:'omit',cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
 expect(new TextDecoder().decode(options.body)).toBe(fixture.request);
 expect(within(output).getByText(/Bloqueado por restricción declarada$/,{})).toBeTruthy();
 const actions=within(output).getAllByRole('button',{name:'Evaluar escenario de este sitio'});expect(actions).toHaveLength(2);
 expect(choose).not.toHaveBeenCalled();fireEvent.click(actions[0]);expect(choose).toHaveBeenCalledWith(req.candidates[0]);
 fireEvent.click(screen.getByRole('button',{name:'Ver contexto público INE'}));await screen.findByText(/Las Condes:.*residentes censados/);
 expect(fetch).toHaveBeenCalledTimes(2);expect(fetch.mock.calls[1][0]).toBe('/api/v1/plus-feasibility/context');expect(choose).toHaveBeenCalledTimes(1);
 fireEvent.change(screen.getByLabelText('Mínima superficie m²'),{target:{value:'2000'}});
 expect(screen.queryByLabelText('Resultado de comparación declarado')).toBeNull();expect(fetch).toHaveBeenCalledTimes(2);
});
test('editing during held response invalidates result and prevents stale choose',async()=>{
 let release;global.fetch=jest.fn(()=>new Promise(r=>release=r));const choose=jest.fn();
 render(<PlusCandidateScreen onChoose={choose}/>);fireEvent.click(screen.getByRole('button',{name:/Cargar 3 ejemplos/}));fireEvent.click(screen.getByRole('button',{name:'Comparar candidatos declarados'}));
 expect(fetch).toHaveBeenCalledTimes(1);
 fireEvent.change(screen.getByLabelText('Nombre sitio 1'),{target:{value:'Cambio de nombre'}});
 expect(fetch.mock.calls[0][1].signal.aborted).toBe(true);await act(async()=>release(response(fixture.screen)));
 expect(screen.queryByLabelText('Resultado de comparación declarado')).toBeNull();expect(choose).not.toHaveBeenCalled();
});
test('switching synthetic to operator-declared wipes invented values and requires fresh fields',async()=>{
 global.fetch=jest.fn();render(<PlusCandidateScreen/>);fireEvent.click(screen.getByRole('button',{name:/Cargar 3 ejemplos/}));
 fireEvent.mouseDown(screen.getByRole('combobox',{name:'Origen del candidato 1'}));
 fireEvent.click(screen.getByRole('option',{name:'Datos declarados sin verificar'}));
 expect(screen.getByLabelText('Nombre sitio 1').value).toBe('');expect(screen.getByLabelText('Superficie m² 1').value).toBe('');expect(screen.getByLabelText('Precio pedido CLP 1').value).toBe('');expect(screen.getByLabelText('Fuente declarada 1').value).toBe('');
 fireEvent.click(screen.getByRole('button',{name:'Comparar candidatos declarados'}));await screen.findByText(/Completa textos declarados/);expect(fetch).not.toHaveBeenCalled();
});
test('blank values remain null, explicit zero CLP stays zero, invalid partial coordinates reject',()=>{
 const c={...req.candidates[1],latitude:'',longitude:'',area_m2:'',asking_land_price_clp:'0',source_date:'',commune:''};
 const f={commune:'',max_land_price_clp:'',min_area_m2:'',require_declared_available:false,require_declared_zoning_reviewed:false};
 const r=declaredScreenRequest([c],f);expect(r.candidates[0]).toMatchObject({latitude:null,longitude:null,area_m2:null,asking_land_price_clp:0,commune:null,source_date:null});
 expect(()=>declaredScreenRequest([{...c,latitude:'-33'}],f)).toThrow();
 expect(()=>declaredScreenRequest([{...c,asking_land_price_clp:'1e5'}],f)).toThrow();
});
