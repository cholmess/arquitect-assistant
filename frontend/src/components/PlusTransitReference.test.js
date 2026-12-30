import React from 'react';
import {act,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextDecoder as NodeDecoder,TextEncoder as NodeEncoder} from 'util';
import fs from 'fs';
import path from 'path';
import PlusTransitReference from './PlusTransitReference';
import {readTransitResponse,transitRequest} from './plusTransitModel';
import {TRANSIT_SAMPLE_CSV} from './plusTransitSample';

const raw=name=>fs.readFileSync(path.join(__dirname,'__fixtures__','plus-transit-'+name+'.json'),'utf8');
const SHA=v=>createHash('sha256').update(v).digest('hex');
function response(text,header=SHA(text)){
 const bytes=Uint8Array.from(Buffer.from(text,'utf8'));
 return {ok:true,status:200,headers:{get:k=>k.toLowerCase()==='x-plus-report-sha256'?header:k.toLowerCase()==='content-length'?String(bytes.byteLength):null},arrayBuffer:async()=>bytes.buffer};
}
const props={latitude:'-33.425',longitude:'-70.61',sourceStatus:'operator_declared'};
const request=transitRequest(props.latitude,props.longitude,props.sourceStatus);
const sha=SHA(JSON.stringify(request));
const button=()=>screen.getByRole('button',{name:'Consultar referencia de Metro'});
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeEncoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:NodeDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
beforeEach(()=>{global.fetch=jest.fn();});

test('exact published sample and actual Python transit reference pins and top-three distances match',async()=>{
 expect(Buffer.byteLength(TRANSIT_SAMPLE_CSV)).toBe(3892);
 expect(SHA(TRANSIT_SAMPLE_CSV)).toBe('76a026f712841b099277b8fed0e38544b2ff10bcaa5804cb3eacbc105e99b94b');
 expect(sha).toBe(JSON.parse(raw('within')).request_sha256);
 const r=await readTransitResponse(response(raw('within')),request,sha);
 expect(r.rawSha).toBe(SHA(raw('within')));
 expect(r.reference.references.map(x=>[x.name,x.approx_distance_km])).toEqual([['Pedro de Valdivia',0.4],['Los Leones',0.4],['Manuel Montt',1]]);
 expect(transitRequest('-33','',props.sourceStatus)).toBeNull();
 expect(transitRequest('1e-999','0',props.sourceStatus)).toBeNull();
 expect(transitRequest('91','2',props.sourceStatus)).toBeNull();
 expect(transitRequest(-33.425,-70.61,'synthetic')).toBeNull();
});

test('queries only on explicit click with own coordinates, local privacy settings and exact source attribution',async()=>{
 global.fetch=jest.fn(async()=>response(raw('within')));
 render(<PlusTransitReference {...props}/>);
 expect(global.fetch).not.toHaveBeenCalled();expect(button().disabled).toBe(false);
 fireEvent.click(button());
 const section=await screen.findByRole('region',{name:'Referencia territorial verificada contra la muestra'});
 expect(global.fetch).toHaveBeenCalledTimes(1);
 const [url,options]=global.fetch.mock.calls[0];expect(url).toBe('/api/v1/plus-feasibility/transit');
 expect(options).toMatchObject({method:'POST',body:JSON.stringify(request),credentials:'omit',cache:'no-store',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer',headers:{'Content-Type':'application/json'}});
 expect(within(section).getByText('Pedro de Valdivia')).toBeTruthy();expect(within(section).getByText('Los Leones')).toBeTruthy();expect(within(section).getByText('Manuel Montt')).toBeTruthy();
 expect(within(section).getByText(/No es el transporte más cercano real/)).toBeTruthy();
 expect(within(section).getByText(/muestra fija de 36 nodos/)).toBeTruthy();
 expect(within(section).getByRole('link',{name:'Derechos y atribución de OpenStreetMap'}).getAttribute('href')).toBe('https://www.openstreetmap.org/copyright');
 expect(within(section).getByRole('link',{name:'Licencia ODbL 1.0'}).getAttribute('href')).toBe('https://opendatacommons.org/licenses/odbl/1-0/');
 const history=within(section).getAllByRole('link',{name:'Historial del nodo en OpenStreetMap'});
 expect(history.map(x=>x.getAttribute('href'))).toEqual(JSON.parse(raw('within')).reference.references.map(x=>x.source_url));
 expect(history.every(x=>x.getAttribute('rel')==='noopener noreferrer')).toBe(true);
 expect(localStorage.length).toBe(0);
});

test('synthetic and incomplete coordinates never trigger lookup, valid outside sample explicitly abstains',async()=>{
 global.fetch=jest.fn(async()=>response(raw('outside')));
 const view=render(<PlusTransitReference {...props} sourceStatus="synthetic"/>);
 expect(button().disabled).toBe(true);fireEvent.click(button());expect(global.fetch).not.toHaveBeenCalled();
 view.rerender(<PlusTransitReference {...props} longitude=""/>);expect(button().disabled).toBe(true);expect(global.fetch).not.toHaveBeenCalled();
 view.rerender(<PlusTransitReference latitude="-33.5" longitude="-70.7" sourceStatus="operator_declared"/>);
 expect(button().disabled).toBe(false);expect(global.fetch).not.toHaveBeenCalled();fireEvent.click(button());
 const result=await screen.findByRole('region',{name:'Referencia territorial verificada contra la muestra'});
 expect(within(result).getByText('Fuera de la muestra · sin referencias')).toBeTruthy();
 expect(within(result).queryAllByRole('link',{name:'Historial del nodo en OpenStreetMap'})).toHaveLength(0);
 expect(global.fetch).toHaveBeenCalledTimes(1);
});

test('coordinate/source edits immediately hide and abort a stale result; no automatic subsequent query',async()=>{
 let settle;global.fetch=jest.fn(()=>new Promise(resolve=>{settle=resolve;}));
 const view=render(<PlusTransitReference {...props}/>);fireEvent.click(button());
 await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(1));
 const old=global.fetch.mock.calls[0][1].signal;
 view.rerender(<PlusTransitReference {...props} longitude="-70.62"/>);
 expect(old.aborted).toBe(true);
 await act(async()=>settle(response(raw('within'))));
 expect(screen.queryByRole('region',{name:'Referencia territorial verificada contra la muestra'})).toBeNull();
 expect(global.fetch).toHaveBeenCalledTimes(1);
 view.rerender(<PlusTransitReference {...props}/>);
 global.fetch=jest.fn(async()=>response(raw('within')));fireEvent.click(button());
 await screen.findByText('Pedro de Valdivia');
 view.rerender(<PlusTransitReference {...props} sourceStatus="synthetic"/>);
 expect(screen.queryByText('Pedro de Valdivia')).toBeNull();expect(button().disabled).toBe(true);
 expect(global.fetch).toHaveBeenCalledTimes(1);
});

test('disabled experimental endpoint shows explicit explanation',async()=>{
 global.fetch=jest.fn(async()=>({ok:false,status:404}));
 render(<PlusTransitReference {...props}/>);fireEvent.click(button());
 await screen.findByText(/experimental no está habilitada/);
 expect(screen.queryByRole('region',{name:'Referencia territorial verificada contra la muestra'})).toBeNull();
});

test.each([
 r=>{r.reference.source.sample_sha256='f'.repeat(64);},
 r=>{r.reference.source.snapshot_utc='2027-01-01T00:00:00Z';},
 r=>{r.reference.references[0].name='Otra estación';},
 r=>{r.reference.references[0].latitude_wgs84+=0.0001;},
 r=>{r.reference.references[0].approx_distance_km=0.5;},
 r=>{[r.reference.references[0],r.reference.references[1]]=[r.reference.references[1],r.reference.references[0]];},
 r=>{r.reference.references[1]=r.reference.references[0];},
 r=>{r.reference.references[0].source_url='https://example.com/fake';},
 r=>{r.reference.complete_transit_inventory=true;},
 r=>{r.reference.site_recommendation='buy';},
 r=>{r.reference.scope='Nearest actual station';},
 r=>{r.request_sha256='0'.repeat(64);}
])('coherently rehashed contradictory report still fails exact local sample/coordinate binding',async mutate=>{
 const r=JSON.parse(raw('within'));mutate(r);
 await expect(readTransitResponse(response(JSON.stringify(r)),request,sha)).rejects.toThrow();
});

test('a genuine but farther sampled node cannot replace an exact ranked reference',async()=>{
 const r=JSON.parse(raw('within'));
 const [node,ver,stamp,name,lat,lon]=TRANSIT_SAMPLE_CSV.split(/\r?\n/)[1].split(',');
 const rad=x=>x*Math.PI/180,a=rad(request.latitude),b=rad(Number(lat)),d=b-a,l=rad(Number(lon)-request.longitude);
 const distance=2*6371.0088*Math.asin(Math.sqrt(Math.sin(d/2)**2+Math.cos(a)*Math.cos(b)*Math.sin(l/2)**2));
 r.reference.references[2]={osm_node_id:Number(node),osm_version:Number(ver),osm_edit_timestamp:stamp,name,latitude_wgs84:Number(lat),longitude_wgs84:Number(lon),source_url:'https://www.openstreetmap.org/node/'+node+'/history',approx_distance_km:Math.round(distance*10)/10};
 await expect(readTransitResponse(response(JSON.stringify(r)),request,sha)).rejects.toThrow(/puntos, su orden/);
});
test('raw hash mismatch, duplicate JSON keys and outside references are refused',async()=>{
 await expect(readTransitResponse(response(raw('within'),'0'.repeat(64)),request,sha)).rejects.toThrow(/huella de los bytes/);
 const duplicate=raw('within').replace('"complete_transit_inventory":false','"complete_transit_inventory":true,"complete_transit_inventory":false');
 await expect(readTransitResponse(response(duplicate),request,sha)).rejects.toThrow(/Clave JSON duplicada/);
 const outside=transitRequest('-33.5','-70.7','operator_declared'),r=JSON.parse(raw('outside'));
 r.reference.references=JSON.parse(raw('within')).reference.references;
 await expect(readTransitResponse(response(JSON.stringify(r)),outside,SHA(JSON.stringify(outside)))).rejects.toThrow();
});
