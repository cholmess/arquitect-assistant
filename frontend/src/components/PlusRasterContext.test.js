import React from 'react';
import {act,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as NodeEncoder,TextDecoder as NodeDecoder} from 'util';
import fs from 'fs';
import path from 'path';
import PlusRasterContext from './PlusRasterContext';
import {decodeAuthorizedRaster,rasterHeader} from './plusRasterFile';

const bytes=ext=>Uint8Array.from(fs.readFileSync(path.join(__dirname,'__fixtures__','plus-raster-synthetic.'+ext)));
const file=(ext='png',type=ext==='png'?'image/png':'image/jpeg',data=bytes(ext))=>new File([data], 'synthetic.'+ext,{type});
const parent={sourceStatus:'operator_declared',scenarioKey:'a'.repeat(64),scenarioEnvelope:{status:'scenario_ready',rectangles:{parcel:{x:0,y:0,width:40,depth:50},footprint:{x:5,y:5,width:25,depth:30}}}};
const permission=()=>fireEvent.click(screen.getByRole('checkbox'));
const select=f=>fireEvent.change(screen.getByLabelText('Seleccionar una imagen autorizada'),{target:{files:[f]}});
const load=()=>fireEvent.click(screen.getByRole('button',{name:'Leer imagen autorizada localmente'}));
const sha=b=>createHash('sha256').update(b).digest('hex');
const bm=()=>({width:200,height:240,close:jest.fn()});
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeEncoder});Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:NodeDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});
});
beforeEach(()=>{global.createImageBitmap=jest.fn(async()=>bm());jest.spyOn(HTMLCanvasElement.prototype,'getContext').mockImplementation(()=>({drawImage:jest.fn(),clearRect:jest.fn()}));global.fetch=jest.fn();});
afterEach(()=>jest.restoreAllMocks());
test('actual selected PNG and JPEG header dimensions; disguised/oversize or animation rejected before decode',async()=>{
 expect(rasterHeader(bytes('png'),'image/png')).toEqual({width:200,height:240,mime:'image/png'});expect(rasterHeader(bytes('jpg'),'image/jpeg')).toEqual({width:200,height:240,mime:'image/jpeg'});
 const oversized=bytes('png');new DataView(oversized.buffer).setUint32(16,4097);expect(()=>rasterHeader(oversized,'image/png')).toThrow(/4096/);
 const animated=bytes('png');animated.set(Buffer.from('acTL'),37);expect(()=>rasterHeader(animated,'image/png')).toThrow();
 expect(()=>rasterHeader(bytes('jpg'),'image/png')).toThrow();
 const spy=jest.spyOn(FileReader.prototype,'readAsArrayBuffer');await expect(decodeAuthorizedRaster(file(),()=>false)).rejects.toThrow(/permiso/);expect(spy).not.toHaveBeenCalled();
 await expect(decodeAuthorizedRaster(file('png','image/png',oversized),()=>true)).rejects.toThrow();expect(global.createImageBitmap).not.toHaveBeenCalled();
});
test('image dimensions independently checked after actual browser decode boundary; mismatch releases bitmap',async()=>{
 const wrong={width:201,height:240,close:jest.fn()};global.createImageBitmap.mockResolvedValueOnce(wrong);
 await expect(decodeAuthorizedRaster(file(),()=>true)).rejects.toThrow(/decodificada/);expect(wrong.close).toHaveBeenCalledTimes(1);
 const result=await decodeAuthorizedRaster(file('jpg'),()=>true);expect(result.sha).toBe(sha(bytes('jpg')));expect(result.width).toBe(200);
});
test('synthetic and blocked parent omit input and never access any image',()=>{
 const spy=jest.spyOn(FileReader.prototype,'readAsArrayBuffer');const v=render(<PlusRasterContext {...parent} sourceStatus="synthetic"/>);
 expect(screen.queryByRole('checkbox')).toBeNull();v.rerender(<PlusRasterContext {...parent} scenarioEnvelope={{...parent.scenarioEnvelope,status:'blocked'}}/>);expect(screen.queryByRole('checkbox')).toBeNull();expect(spy).not.toHaveBeenCalled();expect(global.fetch).not.toHaveBeenCalled();
});
function controls(rows){
 for(let i=0;i<rows.length;i++)for(const [j,name] of ['X píxel','Y píxel','X local (m)','Y local (m)'].entries())fireEvent.change(screen.getByLabelText(name+' · control '+(i+1)),{target:{value:String(rows[i][j])}});
 fireEvent.change(screen.getByLabelText('Tolerancia explícita del tercer control (px)'),{target:{value:'1'}});
}
const good=[[20,20,0,0],[180,20,40,0],[20,220,0,50]];
test('explicit permission then select then read, manual three controls, independent third residual rejection, no network',async()=>{
 const spy=jest.spyOn(FileReader.prototype,'readAsArrayBuffer');render(<PlusRasterContext {...parent}/>);
 expect(screen.queryByLabelText('Seleccionar una imagen autorizada')).toBeNull();permission();select(file());expect(spy).not.toHaveBeenCalled();load();
 await screen.findByRole('img',{name:'Imagen local autorizada, sin ubicación comprobada'});expect(global.createImageBitmap).toHaveBeenCalledTimes(1);
 expect(screen.queryByRole('img',{name:'Superposición conceptual aproximada, no georreferenciada'})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Comprobar registro manual'}));await screen.findByText(/Completa los tres pares/);
 controls(good);fireEvent.click(screen.getByRole('button',{name:'Comprobar registro manual'}));await screen.findByRole('img',{name:'Superposición conceptual aproximada, no georreferenciada'});
 fireEvent.change(screen.getByLabelText('Y píxel · control 3'),{target:{value:'205'}});expect(screen.queryByRole('img',{name:'Superposición conceptual aproximada, no georreferenciada'})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Comprobar registro manual'}));await screen.findByText(/tercer control excede/);expect(screen.queryByRole('img',{name:'Superposición conceptual aproximada, no georreferenciada'})).toBeNull();expect(global.fetch).not.toHaveBeenCalled();
});
test('withdraw, new parent, new selection, or delayed bitmap never retain pixels/fit',async()=>{
 let resolve;const delayed=bm();global.createImageBitmap.mockImplementationOnce(()=>new Promise(r=>{resolve=r;}));
 const v=render(<PlusRasterContext {...parent}/>);permission();select(file());load();await waitFor(()=>expect(resolve).toBeDefined());
 fireEvent.click(screen.getByRole('button',{name:'Retirar permiso y eliminar imagen'}));await act(async()=>resolve(delayed));expect(delayed.close).toHaveBeenCalledTimes(1);expect(screen.queryByRole('img')).toBeNull();
 const live=bm();global.createImageBitmap.mockResolvedValueOnce(live);permission();select(file());load();await screen.findByRole('img',{name:'Imagen local autorizada, sin ubicación comprobada'});
 controls(good);fireEvent.click(screen.getByRole('button',{name:'Comprobar registro manual'}));await screen.findByRole('img',{name:'Superposición conceptual aproximada, no georreferenciada'});
 select(file('jpg'));expect(live.close).toHaveBeenCalledTimes(1);expect(screen.queryByRole('img')).toBeNull();
 load();await screen.findByRole('img',{name:'Imagen local autorizada, sin ubicación comprobada'});
 v.rerender(<PlusRasterContext {...parent} scenarioKey={'b'.repeat(64)}/>);expect(screen.queryByRole('img')).toBeNull();expect(screen.getByRole('checkbox').checked).toBe(false);expect(global.fetch).not.toHaveBeenCalled();
});

const polygonReportText=fs.readFileSync(path.join(__dirname,'__fixtures__','plus-polygon-ready.json'),'utf8');
const polygonParent={sourceStatus:'operator_declared',scenarioKey:sha(polygonReportText),scenarioEnvelope:JSON.parse(polygonReportText).geometry};
const polygonGood=[[20,20,0,0],[170,20,60,0],[20,107.5,0,35]];
test('verified polygon parent: local exact fit uses parcel and accepted footprint vertices, no crop or concavity heuristics',async()=>{
 const v=render(<PlusRasterContext {...polygonParent}/>);permission();select(file());load();
 await screen.findByRole('img',{name:'Imagen local autorizada, sin ubicación comprobada'});
 expect(screen.getByText(/parcela poligonal declarada/)).toBeTruthy();
 controls(polygonGood);fireEvent.click(screen.getByRole('button',{name:'Comprobar registro manual'}));
 const svg=await screen.findByRole('img',{name:'Superposición conceptual aproximada, no georreferenciada'});
 const shapes=svg.querySelectorAll('polygon'),g=polygonParent.scenarioEnvelope.polygons;
 const points=vertices=>vertices.map(([x,y])=>[x*2.5+20,y*2.5+20].join(',')).join(' ');
 expect(shapes).toHaveLength(2);expect(shapes[0].getAttribute('points')).toBe(points(g.parcel));
 expect(shapes[1].getAttribute('points')).toBe(points(g.accepted_footprint));
 // Explicit third point in the outside notch, matching the same transform.
 controls([[20,20,0,0],[170,20,60,0],[45,120,10,40]]);
 fireEvent.click(screen.getByRole('button',{name:'Comprobar registro manual'}));
 await screen.findByText(/controles fuera/);expect(screen.queryByRole('img',{name:/Superposición conceptual/})).toBeNull();
 controls(polygonGood);fireEvent.change(screen.getByLabelText('Y local (m) · control 3'),{target:{value:'35.0000000000000000001'}});
 fireEvent.click(screen.getByRole('button',{name:'Comprobar registro manual'}));await screen.findByText(/precisión del control/);
 expect(screen.queryByRole('img',{name:/Superposición conceptual/})).toBeNull();
 controls(polygonGood);fireEvent.click(screen.getByRole('button',{name:'Comprobar registro manual'}));await screen.findByRole('img',{name:/Superposición conceptual/});
 v.rerender(<PlusRasterContext {...polygonParent} scenarioKey={'f'.repeat(64)}/>);expect(screen.queryByRole('img')).toBeNull();expect(screen.getByRole('checkbox').checked).toBe(false);
 expect(global.fetch).not.toHaveBeenCalled();
});
test('polygon unverified/blocked/synthetic/changed accepted geometry never permits raster read',()=>{
 const changed=JSON.parse(JSON.stringify(polygonParent.scenarioEnvelope));changed.polygons.accepted_footprint[0][0]+=1;
 const v=render(<PlusRasterContext {...polygonParent} scenarioEnvelope={changed}/>);expect(screen.queryByRole('checkbox')).toBeNull();
 v.rerender(<PlusRasterContext {...polygonParent} sourceStatus="synthetic"/>);expect(screen.queryByRole('checkbox')).toBeNull();
 v.rerender(<PlusRasterContext {...polygonParent} scenarioEnvelope={{...polygonParent.scenarioEnvelope,status:'blocked'}}/>);expect(screen.queryByRole('checkbox')).toBeNull();
 v.rerender(<PlusRasterContext {...polygonParent} scenarioKey="invalid"/>);expect(screen.queryByRole('checkbox')).toBeNull();expect(global.createImageBitmap).not.toHaveBeenCalled();
});
test('polygon scope change during asynchronous decode releases bitmap and does not carry permission',async()=>{
 let resolve;const delayed=bm();global.createImageBitmap.mockImplementationOnce(()=>new Promise(r=>{resolve=r;}));
 const v=render(<PlusRasterContext {...polygonParent}/>);permission();select(file());load();await waitFor(()=>expect(resolve).toBeDefined());
 v.rerender(<PlusRasterContext {...polygonParent} scenarioKey={'c'.repeat(64)}/>);
 await act(async()=>resolve(delayed));expect(delayed.close).toHaveBeenCalledTimes(1);
 expect(screen.queryByRole('img')).toBeNull();expect(screen.getByRole('checkbox').checked).toBe(false);expect(global.fetch).not.toHaveBeenCalled();
});
