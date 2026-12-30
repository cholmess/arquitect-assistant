import React from 'react';
import {act,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as Encoder,TextDecoder as Decoder} from 'util';
import fs from 'fs';
import path from 'path';
import PlusPolygonScenario from './PlusPolygonScenario';
import {fictionalPolygonForm,polygonRequest,serializePolygonRequest,parseVertexText,verifyPolygonGeometry,validatePolygonReport,readPolygonResponse} from './plusPolygonScenarioModel';
import {readFile} from './dossierModel';

const raw=(name,request=false)=>fs.readFileSync(path.join(__dirname,'__fixtures__','plus-polygon-'+name+(request?'-request':'')+'.json'),'utf8');
const sha=v=>createHash('sha256').update(v).digest('hex');
const request=name=>JSON.parse(raw(name,true));
function response(text,digest=sha(text),length=null){
 const b=Uint8Array.from(Buffer.from(text));let at=0;
 return {ok:true,status:200,headers:{get:k=>({'x-plus-report-sha256':digest,'content-type':'application/json','content-length':length??String(b.length)})[k.toLowerCase()]||null},body:{getReader:()=>({read:async()=>at===b.length?{done:true}:{done:false,value:b.slice(at,at=Math.min(b.length,at+197))},cancel:async()=>{},releaseLock:()=>{}})}};
}
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:Encoder});Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:Decoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});
});
beforeEach(()=>{global.fetch=jest.fn();});
afterEach(()=>jest.restoreAllMocks());
const evaluate=()=>fireEvent.click(screen.getByRole('button',{name:'Evaluar polígonos y supuestos declarados'}));
const open=()=>fireEvent.click(screen.getByText('Opcional · hipótesis poligonal local experimental',{exact:true}));
const example=()=>fireEvent.click(screen.getByRole('button',{name:'Cargar ejemplo poligonal ficticio'}));
test('actual Python canonical reports: exact concave area, reversed cyclical order, three block reasons, split inset, unavailable site',async()=>{
 expect(serializePolygonRequest(polygonRequest(fictionalPolygonForm()))).toBe(raw('ready',true));
 for(const name of ['ready','reverse','setback-blocked','limits-blocked','site-blocked','split']){
  const q=request(name),r=await readPolygonResponse(response(raw(name)),q,sha(raw(name,true)));
  expect(r.report.status).toBe(['ready','reverse'].includes(name)?'scenario_ready':'scenario_blocked');
  expect(r.rawSha).toBe(sha(raw(name)));expect(r.report.geometry.proposed_footprint_area_m2).toBeGreaterThan(0);
 }
 const ready=JSON.parse(raw('ready')),reverse=JSON.parse(raw('reverse'));
 expect(ready.geometry.polygons).toEqual(reverse.geometry.polygons);
 expect(ready.geometry.exact_twice_area_mm2.proposed_gross).toBe('2448000000');
});
test('input mm grid, crossing, duplicate close, near-degenerate, negative coordinates and exact decimal range',()=>{
 expect(parseVertexText('-10.001,-2\n0,-2\n0,5','P')).toEqual([[-10.001,-2],[0,-2],[0,5]]);
 for(const s of ['0,0\n1.0001,0\n0,1','0,0\n1,1\n0,1\n1,0','0,0\n2,0\n2,2\n0,0','0,0\n2,0\n1,0\n1,1'])expect(()=>parseVertexText(s,'P')).toThrow();
 const f=fictionalPolygonForm();f.geometry.setback_m='5.0001';expect(()=>polygonRequest(f)).toThrow(/cuadrícula/);
 const g=fictionalPolygonForm();g.geometry.max_coverage_ratio='55.00000000000000001';expect(()=>polygonRequest(g)).toThrow(/precisión/);
});
test('independent geometry proof rejects coherent altered proposed/accepted/inset, coverage/gross, reason and false precision',()=>{
 const q=request('ready'),base=JSON.parse(raw('ready')).geometry;
 const attacks=[
  g=>g.polygons.accepted_footprint[0][0]+=1,
  g=>g.polygons.proposed_footprint[1][1]+=1,
  g=>g.polygons.parcel.reverse(),
  g=>g.assumptions.footprint_vertices_m.reverse(),
  g=>g.exact_twice_area_mm2.parcel='1',
  g=>g.gross_floor_area_m2+=1,
  g=>g.coverage_limit_m2+=1,
  g=>g.floor_count++,
  g=>g.geometry_precision.strict_boundary_guard_m=0,
  g=>{g.polygons.conservative_envelope=g.polygons.parcel;g.conservative_envelope_area_m2=g.parcel_area_m2;},
  g=>{g.polygons.conservative_envelope.reverse();},
  g=>g.conservative_envelope_area_m2+=100,
  g=>{g.polygons.conservative_envelope=null;g.conservative_envelope_area_m2=null;},
  g=>{g.status='blocked';g.reasons=['declared_footprint_exceeds_coverage'];g.polygons.accepted_footprint=null;g.gross_floor_area_m2=null;g.footprint_area_m2=null;}
 ];
 for(const change of attacks){const g=JSON.parse(JSON.stringify(base));change(g);expect(()=>verifyPolygonGeometry(g,q.geometry)).toThrow();}
 const r=JSON.parse(raw('ready'));r.economics.scenarios[0].noi_clp_annual++;expect(()=>validatePolygonReport(r,q,sha(raw('ready',true)))).toThrow();
});
function reseal(text){
 const re=/"report_sha256":"[a-f0-9]{64}",/;expect(re.test(text)).toBe(true);return text.replace(re,'"report_sha256":"'+sha(text.replace(re,''))+'",');
}
test('rehashed false authority, wrong request, exact geometry and duplicate/raw digest faults fail closed',async()=>{
 const q=request('ready'),s=raw('ready'),h=sha(raw('ready',true));
 for(const [a,b] of [['"professional_approval":false','"professional_approval":true'],['"site_geometry_georeferenced":false','"site_geometry_georeferenced":true'],['"proposed_gross":"2448000000"','"proposed_gross":"2448000001"'],['"accepted_footprint":[[8.0,8.0]','"accepted_footprint":[[8.0000000000000001,8.0]'],[/"request_sha256":"[a-f0-9]{64}"/,'"request_sha256":"'+'a'.repeat(64)+'"']]){
  const changed=s.replace(a,b);expect(changed).not.toBe(s);await expect(readPolygonResponse(response(reseal(changed)),q,h)).rejects.toThrow();
 }
 await expect(readPolygonResponse(response(s,'a'.repeat(64)),q,h)).rejects.toThrow();
 await expect(readPolygonResponse(response(s,sha(s),'524289'),q,h)).rejects.toThrow();
 await expect(readPolygonResponse(response(s.replace('"professional_approval":false','"professional_approval":false,"professional_approval":false')),q,h)).rejects.toThrow();
});
test('explicit fictitious example, verified conceptual diagram and exact manual download, form edits revoke',async()=>{
 global.fetch=jest.fn(async()=>response(raw('ready')));render(<PlusPolygonScenario/>);open();
 expect(global.fetch).not.toHaveBeenCalled();expect(screen.getByLabelText(/Nombre\ del\ escenario\ poligonal/).value).toBe('');
 evaluate();await screen.findByText(/Completa nombre del escenario/);expect(global.fetch).not.toHaveBeenCalled();
 example();expect(global.fetch).not.toHaveBeenCalled();evaluate();
 await screen.findByRole('region',{name:'Resultado poligonal verificado'});expect(screen.getByRole('img',{name:/Polígonos locales declarados: parcela y huella con encaje/})).toBeTruthy();
 const options=global.fetch.mock.calls[0][1];expect(options.body).toBe(raw('ready',true));expect(options).toMatchObject({credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});
 const click=jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{}),obj=jest.fn(()=> 'blob:polygon');global.URL.createObjectURL=obj;global.URL.revokeObjectURL=jest.fn();
 fireEvent.click(screen.getByRole('button',{name:'Descargar informe poligonal JSON exacto'}));expect(click).toHaveBeenCalledTimes(1);expect(Buffer.from(await readFile(obj.mock.calls[0][0])).toString()).toBe(raw('ready'));
 fireEvent.change(screen.getByLabelText(/Retiro\ uniforme\ declarado\ \(m\)/),{target:{value:'6'}});expect(screen.queryByRole('region',{name:'Resultado poligonal verificado'})).toBeNull();
 fireEvent.change(screen.getByLabelText(/Origen\ de\ datos\ poligonales/),{target:{value:'operator_declared'}});expect(screen.getByLabelText(/Nombre\ del\ escenario\ poligonal/).value).toBe('');expect(screen.getByLabelText(/Vértices\ de\ parcela\ \(X,Y\ locales\ en\ m\)/).value).toBe('');
 expect(screen.queryByRole('button',{name:'Preparar proyecto'})).toBeNull();
});
test('blocked report never draws accepted geometry; no hidden auto-request',async()=>{
 global.fetch=jest.fn(async()=>response(raw('setback-blocked')));render(<PlusPolygonScenario/>);open();example();fireEvent.change(screen.getByLabelText(/Retiro\ uniforme\ declarado\ \(m\)/),{target:{value:'10'}});evaluate();
 await screen.findByRole('region',{name:'Resultado poligonal verificado'});expect(screen.getByRole('img',{name:/propuesta no aceptada/})).toBeTruthy();expect(screen.queryByRole('img',{name:/encaje geométrico conceptual/})).toBeNull();
});
test('held request after edit or cancellation and 404 remain no result',async()=>{
 let resolve;global.fetch=jest.fn(()=>new Promise(r=>{resolve=r;}));render(<PlusPolygonScenario/>);open();example();evaluate();await waitFor(()=>expect(resolve).toBeDefined());
 fireEvent.change(screen.getByLabelText(/Retiro\ uniforme\ declarado\ \(m\)/),{target:{value:'6'}});await act(async()=>resolve(response(raw('ready'))));expect(screen.queryByRole('region',{name:'Resultado poligonal verificado'})).toBeNull();
 global.fetch=jest.fn(async()=>({ok:false,status:404}));evaluate();await screen.findByText(/no está habilitado/);
});

test('collapsed standalone scenario registers no competing fields or requests and keeps unsubmitted local draft only upon reopening',()=>{
 global.fetch=jest.fn();render(<PlusPolygonScenario/>);
 expect(screen.queryByLabelText(/Nombre del escenario poligonal/)).toBeNull();
 open();expect(screen.getByLabelText(/Nombre del escenario poligonal/).value).toBe('');
 example();const label=screen.getByLabelText(/Nombre del escenario poligonal/).value;
 open();expect(screen.queryByLabelText(/Nombre del escenario poligonal/)).toBeNull();
 open();expect(screen.getByLabelText(/Nombre del escenario poligonal/).value).toBe(label);expect(global.fetch).not.toHaveBeenCalled();
});
