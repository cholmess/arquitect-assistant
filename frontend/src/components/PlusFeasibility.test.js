import React from 'react';
import {act,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {MemoryRouter,Routes,Route,useLocation,Link} from 'react-router-dom';
import {createHash} from 'crypto';
import {TextDecoder as NodeDecoder,TextEncoder as NodeEncoder} from 'util';
import fs from 'fs';
import path from 'path';
import PlusFeasibility from './PlusFeasibility';
import candidateFixture from './plusCandidateScreen.fixture.json';
import {fictionalPlusForm,plusRequest,readPlusResponse,emptyPlusForm} from './plusFeasibilityModel';
import {readFile} from './dossierModel';

// Raw response fixtures from the actual pure experimental backend
// evaluator, using only the explicitly fictional UI example.
const raw=name=>fs.readFileSync(path.join(__dirname,'__fixtures__','plus-'+name+'-report.json'),'utf8');
const SHA=v=>createHash('sha256').update(v).digest('hex');
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const reseal=r=>{delete r.report_sha256;r.report_sha256=SHA(canonical(r));return canonical(r);};
function response(text,header=SHA(text)){
 const bytes=Uint8Array.from(Buffer.from(text,'utf8'));
 let done=false;
 return {ok:true,status:200,headers:{get:k=>k.toLowerCase()==='x-plus-report-sha256'?header:k.toLowerCase()==='content-length'?String(bytes.byteLength):k.toLowerCase()==='content-type'?'application/json':null},body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:bytes}),cancel:async()=>{},releaseLock:()=>{}})}};
}
function Destination(){const loc=useLocation();return <pre data-testid="destination">{JSON.stringify(loc.state)}</pre>;}
function setup(){return render(<MemoryRouter initialEntries={['/plus']}><Link to="/proyectos">Cartera</Link><Link to="/plus">Volver a Plus</Link><Routes><Route path="/plus" element={<PlusFeasibility/>}/><Route path="/proyectos" element={<Destination/>}/></Routes></MemoryRouter>);}
const demo=()=>fireEvent.click(screen.getByRole('button',{name:'Cargar ejemplo ficticio'}));
const evaluate=()=>fireEvent.click(screen.getByRole('button',{name:'Evaluar supuestos declarados'}));
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeEncoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:NodeDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
beforeEach(()=>{global.fetch=jest.fn();});
afterEach(()=>{jest.restoreAllMocks();window.history.replaceState(null,'','/');});

test('real fictional request has exact backend raw hash, and valid negative reference coordinates remain explicit',async()=>{
 const f=fictionalPlusForm(),request=plusRequest(f);
 expect(SHA(JSON.stringify(request))).toBe(JSON.parse(raw('ready')).request_sha256);
 expect(request.site.latitude).toBeNull();expect(request.site.longitude).toBeNull();
 expect(request.financial_scenarios).toHaveLength(3);
 f.site.latitude='-33.4';f.site.longitude='-70.6';expect(plusRequest(f).site).toMatchObject({latitude:-33.4,longitude:-70.6,source_status:'synthetic'});
 f.site.longitude='';expect(()=>plusRequest(f)).toThrow(/latitud y longitud juntas/);
 expect(()=>plusRequest(emptyPlusForm())).toThrow();
 f.site.longitude='-70.6';f.geometry.width_m='1e-999';expect(()=>plusRequest(f)).toThrow(/ancho/);
 const verified=await readPlusResponse(response(raw('ready')),request,SHA(JSON.stringify(request)));
 expect(verified.rawSha).toBe(SHA(raw('ready')));
});

test('empty form does not fetch; fictional example explicit evaluation shows plan, mass, CLP comparison and exact manual project handoff',async()=>{
 global.fetch=jest.fn(async()=>response(raw('ready')));setup();
 expect(screen.getByRole('heading',{name:'Hipótesis de terreno y viabilidad inicial'})).toBeTruthy();
 expect(global.fetch).not.toHaveBeenCalled();evaluate();await screen.findByText(/Completa nombre del escenario/);expect(global.fetch).not.toHaveBeenCalled();
 demo();expect(global.fetch).not.toHaveBeenCalled();
 expect(screen.getByLabelText(/Nombre del escenario/).value).toBe('Strip center ficticio');
 expect(screen.getAllByText(/EJEMPLO FICTICIO/).length).toBeGreaterThan(0);
 expect(screen.getByRole('button',{name:'Agregar alternativa'}).disabled).toBe(true);
 evaluate();const result=await screen.findByRole('region',{name:'Resultado del escenario'});
 expect(global.fetch).toHaveBeenCalledTimes(1);
 const [url,opts]=global.fetch.mock.calls[0];expect(url).toBe('/api/v1/plus-feasibility/evaluate');expect(opts.method).toBe('POST');
 expect(SHA(opts.body)).toBe(JSON.parse(raw('ready')).request_sha256);
 expect(JSON.parse(opts.body).site.source_status).toBe('synthetic');
 expect(within(result).getByRole('img',{name:/Rectángulos conceptuales/})).toBeTruthy();
 expect(within(result).getByRole('img',{name:/Volumen rectangular conceptual de 2 pisos/})).toBeTruthy();
 expect(within(result).getAllByText('Rendimiento sobre costo')).toHaveLength(3);
 expect(within(result).getByText(/No equivale a ROI o TIR/)).toBeTruthy();
 expect(screen.queryByTestId('destination')).toBeNull();
 // Exact Python lexical response bytes are downloaded, not JSON reserialized.
 const create=jest.fn(()=> 'blob:plus-test'),revoke=jest.fn();
 Object.defineProperty(URL,'createObjectURL',{configurable:true,value:create});Object.defineProperty(URL,'revokeObjectURL',{configurable:true,value:revoke});
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 expect(within(result).getByRole('button',{name:'Preparar proyecto'}).disabled).toBe(true);
 const ack=within(result).getByRole('checkbox',{name:/Confirmo que guardé el JSON exacto/});expect(ack.disabled).toBe(true);
 fireEvent.click(within(result).getByRole('button',{name:'Descargar informe JSON exacto'}));
 const blob=create.mock.calls[0][0];const bytes=await readFile(blob);
 expect(Buffer.from(bytes).toString('utf8')).toBe(raw('ready'));
 expect(within(result).getByRole('button',{name:'Preparar proyecto'}).disabled).toBe(true);
 fireEvent.click(ack);expect(within(result).getByRole('button',{name:'Preparar proyecto'}).disabled).toBe(false);
 fireEvent.click(within(result).getByRole('button',{name:'Preparar proyecto'}));
 expect(JSON.parse(screen.getByTestId('destination').textContent)).toEqual({plusDraft:{schema:'edivetra-plus-project-draft/v1',name:'Strip center ficticio',code:'',report_sha256:SHA(raw('ready')),source_status:'synthetic'}});
});

test('geometry blocked and declared unavailable are visible and never prepare a project',async()=>{
 global.fetch=jest.fn(async()=>response(raw('blocked')));setup();demo();
 fireEvent.change(screen.getByLabelText(/Altura máxima supuesta/),{target:{value:'1'}});
 evaluate();let result=await screen.findByRole('region',{name:'Resultado del escenario'});
 expect(within(result).getByText('Geometría bloqueada')).toBeTruthy();expect(within(result).getByText(/No hay huella calculable/)).toBeTruthy();
 expect(within(result).getByRole('button',{name:'Preparar proyecto'}).disabled).toBe(true);
 expect(within(result).getByRole('button',{name:'Descargar informe JSON exacto'}).disabled).toBe(false);
 demo();expect(screen.queryByRole('region',{name:'Resultado del escenario'})).toBeNull();
 fireEvent.change(screen.getByLabelText(/Disponibilidad declarada/),{target:{value:'operator_declared_unavailable'}});
 global.fetch=jest.fn(async()=>response(raw('unavailable')));evaluate();result=await screen.findByRole('region',{name:'Resultado del escenario'});
 expect(within(result).getByText(/operador declaró el terreno no disponible/i)).toBeTruthy();
 expect(within(result).getByRole('button',{name:'Preparar proyecto'}).disabled).toBe(true);
 expect(screen.queryByTestId('destination')).toBeNull();
});

test('switching source from fictitious to operator-declared discards prior figures',()=>{
 setup();demo();
 fireEvent.change(screen.getByLabelText(/Origen de los datos/),{target:{value:'operator_declared'}});
 expect(screen.getByLabelText(/Nombre del escenario/).value).toBe('');
 expect(screen.getByLabelText(/Ancho del rectángulo supuesto/).value).toBe('');
 expect(screen.getByLabelText(/Renta supuesta.*1/).value).toBe('');
 expect(screen.getByText(/no convertir un ejemplo ficticio en datos reales/)).toBeTruthy();
 expect(global.fetch).not.toHaveBeenCalled();
});

test('editing while evaluation is in flight aborts and refuses a late exact result; disabled endpoint is explicit',async()=>{
 let settle;global.fetch=jest.fn(()=>new Promise(resolve=>{settle=resolve;}));setup();demo();evaluate();
 await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(1));
 const signal=global.fetch.mock.calls[0][1].signal;
 fireEvent.change(screen.getByLabelText(/Nombre del escenario/),{target:{value:'Otro escenario ficticio'}});
 expect(signal.aborted).toBe(true);
 await act(async()=>settle(response(raw('ready'))));
 expect(screen.queryByRole('region',{name:'Resultado del escenario'})).toBeNull();
 demo();global.fetch=jest.fn(async()=>({ok:false,status:404}));evaluate();
 await screen.findByText(/experimental no está habilitado/);
 expect(screen.queryByRole('region',{name:'Resultado del escenario'})).toBeNull();
});

test.each([
 r=>{r.professional_approval=true;},
 r=>{r.site.source_status='operator_declared';},
 r=>{r.request_sha256='0'.repeat(64);},
 r=>{r.geometry.rectangles.footprint.x=100000;},
 r=>{r.economics.scenarios[0].assumptions.occupancy_ratio=0.99;},
 r=>{r.investment_recommendation=true;}
])('rejects a contradictory report even with a matching raw response hash',async mutate=>{
 const request=plusRequest(fictionalPlusForm()),r=JSON.parse(raw('ready'));mutate(r);
 await expect(readPlusResponse(response(reseal(r)),request,SHA(JSON.stringify(request)))).rejects.toThrow(/informe no corresponde|cifras o límites/);
});

test('refuses raw response hash mismatch and duplicate JSON keys',async()=>{
 const request=plusRequest(fictionalPlusForm()),requestSha=SHA(JSON.stringify(request));
 await expect(readPlusResponse(response(raw('ready'),'0'.repeat(64)),request,requestSha)).rejects.toThrow(/huella de los bytes/);
 const duplicate=raw('ready').replace('"professional_approval":false','"professional_approval":true,"professional_approval":false');
 await expect(readPlusResponse(response(duplicate),request,requestSha)).rejects.toThrow(/JSON inválido o ambiguo/);
});

test.each([
 r=>{r.economics.scenarios[0].noi_clp_annual=1;},
 r=>{r.economics.scenarios[0].yield_on_cost_ratio=0.99;},
 r=>{r.economics.scenarios[0].total_investment_clp=1;r.economics.scenarios[0].hard_cost_clp=1;},
 r=>{r.economics.scenarios[0].occupancy_hurdle_ratio=0.1;r.economics.scenarios[0].occupancy_hurdle_status='feasible';r.economics.scenarios[0].reasons=[];},
 r=>{r.geometry.parcel_area_m2*=2;r.geometry.coverage_limit_m2*=2;r.geometry.max_gross_floor_area_m2*=2;},
 r=>{r.geometry.building_height_m=1;},
 r=>{r.geometry.rectangles.footprint.x+=1;},
 r=>{r.geometry.footprint_area_m2*=2;},
 r=>{r.geometry.rectangles.envelope.x+=1;r.geometry.rectangles.envelope.width-=1;},
 r=>{r.economics.scenarios[0].reasons=['invented permitted conclusion'];},
])('rejects coherent resealed arithmetic substitution',async mutate=>{
 const request=plusRequest(fictionalPlusForm()),r=JSON.parse(raw('ready'));mutate(r);
 await expect(readPlusResponse(response(reseal(r)),request,SHA(JSON.stringify(request)))).rejects.toThrow();
});
test('raw header alone cannot validate overwritten report digest',async()=>{
 const request=plusRequest(fictionalPlusForm()),r=JSON.parse(raw('ready'));r.report_sha256='0'.repeat(64);
 await expect(readPlusResponse(response(canonical(r)),request,SHA(JSON.stringify(request)))).rejects.toThrow(/Huella interna/);
});
test('actual Python decimal edge-case corpus remains verified',async()=>{
 const fixtures=JSON.parse(fs.readFileSync(path.join(__dirname,'__fixtures__','plus-arithmetic-corpus.json'),'utf8'));
 for(const {name,request,report} of fixtures){
  try{expect((await readPlusResponse(response(report),JSON.parse(request),SHA(request))).rawSha).toBe(SHA(report));}
  catch(e){throw new Error(name+': '+e.message);}
 }
});

test('candidate facts remain declared comparisons and never populate geometry or costs, reset on identity edits',async()=>{
 global.fetch=jest.fn(async()=>response(candidateFixture.screen));setup();
 fireEvent.click(screen.getByRole('button',{name:/Cargar 3 ejemplos sintéticos/}));
 fireEvent.click(screen.getByRole('button',{name:'Comparar candidatos declarados'}));
 const choose=await screen.findAllByRole('button',{name:'Evaluar escenario de este sitio'});
 fireEvent.click(choose[0]);
 expect(screen.getByText('Referencia del candidato elegido · comparación manual')).toBeTruthy();
 expect(screen.getByText('950 m²')).toBeTruthy();
 expect(screen.getByLabelText(/Ancho del rectángulo supuesto/).value).toBe('');
 expect(screen.getByLabelText(/Costo terreno supuesto.*1/).value).toBe('');
 fireEvent.change(screen.getByLabelText(/Ancho del rectángulo supuesto/),{target:{value:'20'}});
 fireEvent.change(screen.getByLabelText(/Fondo del rectángulo supuesto/),{target:{value:'30'}});
 expect(screen.getByText('600 m²')).toBeTruthy();
 fireEvent.change(screen.getByLabelText(/Nombre del escenario/),{target:{value:'Otra identidad'}});
 expect(screen.queryByText('Referencia del candidato elegido · comparación manual')).toBeNull();
 expect(global.fetch).toHaveBeenCalledTimes(1);
 fireEvent.click(choose[0]);expect(screen.getByText('Referencia del candidato elegido · comparación manual')).toBeTruthy();
 fireEvent.change(screen.getByLabelText('Superficie m² 1'),{target:{value:'999'}});
 expect(screen.queryByText('Referencia del candidato elegido · comparación manual')).toBeNull();
});
test('new evaluation of the same bytes never inherits download or acknowledgment',async()=>{
 global.fetch=jest.fn(async()=>response(raw('ready')));setup();demo();evaluate();
 let result=await screen.findByRole('region',{name:'Resultado del escenario'});
 Object.defineProperty(URL,'createObjectURL',{configurable:true,value:jest.fn(()=> 'blob:plus-test')});Object.defineProperty(URL,'revokeObjectURL',{configurable:true,value:jest.fn()});
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 fireEvent.click(within(result).getByRole('button',{name:'Descargar informe JSON exacto'}));
 fireEvent.click(within(result).getByRole('checkbox',{name:/Confirmo que guardé el JSON exacto/}));
 expect(within(result).getByRole('button',{name:'Preparar proyecto'}).disabled).toBe(false);
 evaluate();result=await screen.findByRole('region',{name:'Resultado del escenario'});
 expect(within(result).getByRole('button',{name:'Preparar proyecto'}).disabled).toBe(true);
 expect(within(result).getByRole('checkbox',{name:/Confirmo que guardé el JSON exacto/}).checked).toBe(false);
});

test('global Cartera navigation cancels without losing exact current report, then accepted exit clears it on return',async()=>{
 window.history.replaceState(null,'','/plus');
 const confirm=jest.spyOn(window,'confirm').mockReturnValue(false);
 global.fetch=jest.fn(async()=>response(raw('ready')));setup();demo();evaluate();
 const result=await screen.findByRole('region',{name:'Resultado del escenario'});
 const unload=new Event('beforeunload',{cancelable:true});window.dispatchEvent(unload);expect(unload.defaultPrevented).toBe(true);
 fireEvent.click(screen.getByRole('link',{name:'Cartera'}),{button:0,detail:0});
 expect(confirm).toHaveBeenCalledTimes(1);expect(screen.queryByTestId('destination')).toBeNull();
 expect(screen.getByLabelText(/Nombre del escenario/).value).toBe('Strip center ficticio');
 Object.defineProperty(URL,'createObjectURL',{configurable:true,value:jest.fn(()=> 'blob:plus-test')});Object.defineProperty(URL,'revokeObjectURL',{configurable:true,value:jest.fn()});
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 fireEvent.click(within(result).getByRole('button',{name:'Descargar informe JSON exacto'}));
 expect(Buffer.from(await readFile(URL.createObjectURL.mock.calls[0][0])).toString('utf8')).toBe(raw('ready'));
 // A download request alone is not acknowledgment.
 confirm.mockReturnValue(true);fireEvent.click(screen.getByRole('link',{name:'Cartera'}));
 expect(confirm).toHaveBeenCalledTimes(2);expect(screen.getByTestId('destination')).toBeTruthy();
 fireEvent.click(screen.getByRole('link',{name:'Volver a Plus'}));
 expect(screen.getByLabelText(/Nombre del escenario/).value).toBe('');expect(screen.queryByRole('region',{name:'Resultado del escenario'})).toBeNull();
});
test('frozen-only comparison survives resetting scenario and still warns; mutation revokes previous acknowledgment',async()=>{
 window.history.replaceState(null,'','/plus');const confirm=jest.spyOn(window,'confirm').mockReturnValue(false);
 global.fetch=jest.fn(async()=>response(raw('ready')));setup();demo();evaluate();
 const result=await screen.findByRole('region',{name:'Resultado del escenario'});
 Object.defineProperty(URL,'createObjectURL',{configurable:true,value:jest.fn(()=> 'blob:plus-test')});Object.defineProperty(URL,'revokeObjectURL',{configurable:true,value:jest.fn()});
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 fireEvent.click(within(result).getByRole('button',{name:'Descargar informe JSON exacto'}));
 const ack=within(result).getByRole('checkbox',{name:/Confirmo que guardé el JSON exacto/});fireEvent.click(ack);expect(ack.checked).toBe(true);
 let unload=new Event('beforeunload',{cancelable:true});window.dispatchEvent(unload);expect(unload.defaultPrevented).toBe(false);
 fireEvent.change(screen.getByLabelText('Alternativa del informe actual'),{target:{value:'0'}});
 fireEvent.click(screen.getByRole('button',{name:'Agregar alternativa congelada'}));
 await screen.findByRole('table',{name:/Comparación congelada: Ejemplos ficticios/});
 await waitFor(()=>expect(ack.checked).toBe(false));
 expect(within(result).getByRole('button',{name:'Preparar proyecto'}).disabled).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:'Nuevo escenario vacío'}));
 expect(screen.getByLabelText(/Nombre del escenario/).value).toBe('');
 fireEvent.click(screen.getByRole('link',{name:'Cartera'}));
 expect(confirm).toHaveBeenCalledTimes(1);expect(screen.getByRole('table',{name:/Comparación congelada: Ejemplos ficticios/})).toBeTruthy();
 confirm.mockReturnValue(true);fireEvent.click(screen.getByRole('link',{name:'Cartera'}));fireEvent.click(screen.getByRole('link',{name:'Volver a Plus'}));
 expect(screen.queryByRole('table',{name:/Comparación congelada: Ejemplos ficticios/})).toBeNull();
});
test('empty and explicitly acknowledged scenario have no global link warning, contextual Prepare remains separate',async()=>{
 window.history.replaceState(null,'','/plus');const confirm=jest.spyOn(window,'confirm').mockReturnValue(false);
 global.fetch=jest.fn(async()=>response(raw('ready')));setup();
 fireEvent.click(screen.getByRole('link',{name:'Cartera'}));expect(confirm).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('link',{name:'Volver a Plus'}));demo();evaluate();
 const result=await screen.findByRole('region',{name:'Resultado del escenario'});
 Object.defineProperty(URL,'createObjectURL',{configurable:true,value:jest.fn(()=> 'blob:plus-test')});Object.defineProperty(URL,'revokeObjectURL',{configurable:true,value:jest.fn()});
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 fireEvent.click(within(result).getByRole('button',{name:'Descargar informe JSON exacto'}));fireEvent.click(within(result).getByRole('checkbox',{name:/Confirmo que guardé el JSON exacto/}));
 fireEvent.click(screen.getByRole('link',{name:'Cartera'}));expect(confirm).not.toHaveBeenCalled();expect(screen.getByTestId('destination').textContent).toBe('null');
});
