import React from 'react';
import {act,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as NodeEncoder,TextDecoder as NodeDecoder} from 'util';
import {inflateRawSync} from 'zlib';
import fs from 'fs';
import path from 'path';
import PlusRetailConceptExport from './PlusRetailConceptExport';
import {exportScope,verifyConceptResponse,readConceptZip} from './plusRetailConceptExportModel';
import {readFile} from './dossierModel';

const sha=v=>createHash('sha256').update(v).digest('hex');
const fixture=(name,ext)=>Uint8Array.from(fs.readFileSync(path.join(__dirname,'__fixtures__','plus-concept-'+name+'.'+ext)));
function props(name='ready'){const layoutBytes=fixture(name,'json'),r=JSON.parse(Buffer.from(layoutBytes).toString());return {layoutBytes,scopeKey:sha(layoutBytes),layout:r.layout,geometry:r.layout.site_envelope.assumptions,program:r.layout.program};}
const bytes=fixture('ready','zip'),p=props();
function response(b,q,h=sha(b)){let done=false;return {ok:true,status:200,headers:{get:k=>({'x-plus-report-sha256':h,'x-plus-request-sha256':q,'content-length':String(b.length),'content-type':'application/zip'})[k.toLowerCase()]||null},body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:b}),cancel:async()=>{},releaseLock:()=>{}})}};}
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeEncoder});Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:NodeDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});
 // JSDOM lacks browser streams: preserve genuine DEFLATE bytes, independently
 // inflate with Node zlib, and exercise the production bounded reader.
 global.DecompressionStream=function(type){if(type!=='deflate-raw')throw Error('wrong compression');};
 Object.defineProperty(Blob.prototype,'stream',{configurable:true,value:function(){const blob=this;return {pipeThrough:()=>({getReader:()=>{let done=false;return {read:async()=>{if(done)return {done:true};done=true;return {done:false,value:Uint8Array.from(inflateRawSync(Buffer.from(await readFile(blob))))};},cancel:async()=>{},releaseLock:()=>{}};}})};}});
});
beforeEach(()=>{global.fetch=jest.fn();});
afterEach(()=>jest.restoreAllMocks());
async function proof(b=bytes,pp=p){const scope=await exportScope(pp),q=sha(JSON.stringify(scope.request));return verifyConceptResponse(response(b,q),scope,pp.layout,q);}
test('real Python synthetic and operator-declared native ZIP exact bytes, lexical layout digest and provenance',async()=>{
 for(const name of ['ready','half-even-declared','max-units']){
  const b=fixture(name,'zip'),pp=props(name),r=await proof(b,pp);
  expect(r.rawSha).toBe(sha(b));expect(r.bytes).toEqual(b);expect(r.manifest.counts.units).toBe(pp.program.unit_count);
  expect(r.manifest.source_status).toBe(name==='half-even-declared'?'operator_declared':'synthetic');
 }
});
test('wrong scope or exact layout bytes rejected before request',async()=>{
 await expect(exportScope({...p,scopeKey:'a'.repeat(64)})).rejects.toThrow();
 await expect(exportScope({...p,program:{...p.program,unit_count:5}})).rejects.toThrow();
 await expect(exportScope({...p,layout:{...p.layout,status:'blocked'}})).rejects.toThrow();
 await expect(proof(bytes,props('half-even-declared'))).rejects.toThrow();
});
const crc=b=>{let n=0xffffffff;for(const x of b){n^=x;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;}return(n^0xffffffff)>>>0;};
function stored(entries){
 const locals=[],central=[];let pos=0;
 for(const [name,value] of entries){const n=Buffer.from(name),b=Buffer.from(value),sum=crc(b),l=Buffer.alloc(30),c=Buffer.alloc(46);
  l.writeUInt32LE(0x04034b50);l.writeUInt16LE(20,4);l.writeUInt32LE(sum,14);l.writeUInt32LE(b.length,18);l.writeUInt32LE(b.length,22);l.writeUInt16LE(n.length,26);
  c.writeUInt32LE(0x02014b50);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt32LE(sum,16);c.writeUInt32LE(b.length,20);c.writeUInt32LE(b.length,24);c.writeUInt16LE(n.length,28);c.writeUInt32LE(pos,42);
  locals.push(l,n,b);central.push(c,n);pos+=l.length+n.length+b.length;
 }
 const dir=Buffer.concat(central),e=Buffer.alloc(22);e.writeUInt32LE(0x06054b50);e.writeUInt16LE(entries.length,8);e.writeUInt16LE(entries.length,10);e.writeUInt32LE(dir.length,12);e.writeUInt32LE(pos,16);return Uint8Array.from(Buffer.concat([...locals,dir,e]));
}
function selfHash(text){const re=/"manifest_sha256":"[a-f0-9]{64}",/;expect(re.test(text)).toBe(true);return text.replace(re,'"manifest_sha256":"'+sha(text.replace(re,''))+'",');}
test('rehashed false authority, scope, layout, counts, units, layers and transform fail closed',async()=>{
 const m=await readConceptZip(bytes),raw=Buffer.from(m['manifest.json']).toString();
 for(const [a,b] of [
 ['"professional_approval":false','"professional_approval":true'],['"source_status":"synthetic"','"source_status":"operator_declared"'],
 [/"parent_scenario_sha256":"[a-f0-9]{64}"/,'"parent_scenario_sha256":"'+'a'.repeat(64)+'"'],
 [/"layout_sha256":"[a-f0-9]{64}"/,'"layout_sha256":"'+'a'.repeat(64)+'"'],
 ['"rectangles":9','"rectangles":10'],['"coordinate_units":"m"','"coordinate_units":"mm"'],
 ['"annotation_layer":"PLUS_ANNOTATION"','"annotation_layer":"ARCH"'],
 [/"origin_x_pt":[0-9.]+/,'"origin_x_pt":0'],
 ['"source_cad_bim_read":false','"source_cad_bim_read":true']
 ]){const changed=raw.replace(a,b);expect(changed).not.toBe(raw);await expect(proof(stored(Object.entries({...m,'manifest.json':Buffer.from(selfHash(changed))})))).rejects.toThrow();}
 await expect(proof(stored(Object.entries({...m,'retail-concept.pdf':Buffer.from('%PDF-1.7\n%%EOF\n')})))).rejects.toThrow();
 await expect(proof(stored([...Object.entries(m),['../other',Buffer.from('x')]]))).rejects.toThrow();
 await expect(proof(stored([['manifest.json',m['manifest.json']],['retail-concept.pdf',m['retail-concept.pdf']],['retail-concept.pdf',m['retail-concept.pdf']]]))).rejects.toThrow();
});
test('raw archive and exact request digest mismatch are rejected',async()=>{
 const s=await exportScope(p),q=sha(JSON.stringify(s.request));await expect(verifyConceptResponse(response(bytes,'a'.repeat(64)),s,p.layout,q)).rejects.toThrow();await expect(verifyConceptResponse(response(bytes,q,'a'.repeat(64)),s,p.layout,q)).rejects.toThrow();
});
test('explicit generation only, exact separate download and source label, edits revoke old ZIP',async()=>{
 global.fetch=jest.fn(async(_,o)=>response(bytes,sha(o.body)));const view=render(<PlusRetailConceptExport {...p}/>);
 expect(global.fetch).not.toHaveBeenCalled();const click=jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 const object=jest.fn(()=> 'blob:test');global.URL.createObjectURL=object;global.URL.revokeObjectURL=jest.fn();
 fireEvent.click(screen.getByRole('button',{name:'Generar ZIP del esquema vigente'}));await screen.findByText(/FICTICIO · NO TERRENO REAL/);
 expect(click).not.toHaveBeenCalled();expect(global.fetch.mock.calls[0][1]).toMatchObject({credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});
 fireEvent.click(screen.getByRole('button',{name:'Descargar ZIP conceptual exacto'}));expect(click).toHaveBeenCalledTimes(1);expect(Uint8Array.from(new Uint8Array(await readFile(object.mock.calls[0][0])))).toEqual(bytes);
 view.rerender(<PlusRetailConceptExport {...props('half-even-declared')}/>);expect(screen.queryByRole('button',{name:'Descargar ZIP conceptual exacto'})).toBeNull();
});
test('held response scope change never produces download or approval',async()=>{
 let resolve;global.fetch=jest.fn((_,o)=>new Promise(r=>{resolve=()=>r(response(bytes,sha(o.body)));}));const view=render(<PlusRetailConceptExport {...p}/>);
 fireEvent.click(screen.getByRole('button',{name:'Generar ZIP del esquema vigente'}));await waitFor(()=>expect(resolve).toBeDefined());
 view.rerender(<PlusRetailConceptExport {...props('half-even-declared')}/>);await act(async()=>{resolve();});expect(screen.queryByRole('button',{name:'Descargar ZIP conceptual exacto'})).toBeNull();
});

test('cancel pending generation and 404 never expose an archive',async()=>{
 let resolve;global.fetch=jest.fn((_,o)=>new Promise(r=>{resolve=()=>r(response(bytes,sha(o.body)));}));render(<PlusRetailConceptExport {...p}/>);
 fireEvent.click(screen.getByRole('button',{name:'Generar ZIP del esquema vigente'}));await waitFor(()=>expect(resolve).toBeDefined());
 fireEvent.click(screen.getByRole('button',{name:'Cancelar exportación conceptual'}));await act(async()=>{resolve();});
 expect(screen.queryByRole('button',{name:'Descargar ZIP conceptual exacto'})).toBeNull();
 global.fetch=jest.fn(async()=>({status:404,ok:false}));fireEvent.click(screen.getByRole('button',{name:'Generar ZIP del esquema vigente'}));
 await screen.findByText(/no está habilitada/);expect(screen.queryByRole('button',{name:'Descargar ZIP conceptual exacto'})).toBeNull();
});

function resealArtifact(m,name,replacement){
 const original=Buffer.from(m['manifest.json']).toString(),prior=JSON.parse(original).artifacts[name];
 const artifact='"'+name+'":{"bytes":'+prior.bytes+',"sha256":"'+prior.sha256+'"}';
 const patched='"'+name+'":{"bytes":'+replacement.length+',"sha256":"'+sha(replacement)+'"}';
 expect(original).toContain(artifact);
 return stored(Object.entries({...m,[name]:replacement,'manifest.json':Buffer.from(selfHash(original.replace(artifact,patched)))}));
}
test('fully resealed bogus native containers, missing source warning and shifted DXF endpoint reject',async()=>{
 const m=await readConceptZip(bytes),d=Buffer.from(m['retail-concept.dxf']).toString();
 for(const [name,b] of [
  ['retail-concept.pdf',Buffer.from('%PDF-1.7\n%%EOF\n')],
  ['retail-concept.dxf',Buffer.from('  0\nSECTION\n  2\nENTITIES\n  0\nENDSEC\n  0\nEOF\n')],
  ['retail-concept.dxf',Buffer.from(d.replace('ORIGEN DECLARADO: SINTETICO / NO TERRENO REAL','ORIGEN DECLARADO: DATOS DECLARADOS / NO VERIFICADOS'))],
  ['retail-concept.dxf',Buffer.from(d.replace(/(  8\nPLUS_UNIT\n100\nAcDbPolyline\n 90\n4\n 70\n1\n 10\n)[^\n]+/,(_,prefix)=>prefix+'999.0'))],
  ['retail-concept.pdf',Buffer.from(Buffer.from(m['retail-concept.pdf']).toString('latin1').replace(/startxref\n\d+/,'startxref\n1'),'latin1')]
 ]){
  expect(b.equals(Buffer.from(m[name]))).toBe(false);
  await expect(proof(resealArtifact(m,name,b))).rejects.toThrow();
 }
});
test('archive streaming MIME/length/fallback and stale read fail before decompression',async()=>{
 const s=await exportScope(p),q=sha(JSON.stringify(s.request));
 for(const change of [r=>{r.body=null;r.arrayBuffer=()=>{throw Error('unbounded path');};},r=>{const get=r.headers.get;r.headers.get=k=>k==='content-type'?'text/plain':get(k);},r=>{const get=r.headers.get;r.headers.get=k=>k==='content-length'?'1':get(k);},r=>{const get=r.headers.get;r.headers.get=k=>k==='content-length'?String(bytes.length+1):get(k);}]){
  const r=response(bytes,q);change(r);await expect(verifyConceptResponse(r,s,p.layout,q)).rejects.toThrow();
 }
 let current=true;const r=response(bytes,q);r.body.getReader=()=>({read:async()=>{current=false;return {done:false,value:bytes};},cancel:async()=>{},releaseLock:()=>{}});
 await expect(verifyConceptResponse(r,s,p.layout,q,()=>current)).rejects.toThrow();
});
test('resealed DXF line table rejects before decoder at exact LF/CRLF physical boundary',async()=>{
 const members=await readConceptZip(bytes),max=100000;
 // A fully resealed archive still has to pass the independent bound before allocating strings.
 async function exercise(raw,reachesDecoder){
  const b=resealArtifact(members,'retail-concept.dxf',raw);
  const spy=jest.spyOn(NodeDecoder.prototype,'decode');
  try{
   await expect(proof(b)).rejects.toThrow();
   expect(spy.mock.calls.some(([v])=>v?.byteLength===raw.length&&v[0]===raw[0]&&v[raw.length-1]===raw[raw.length-1])).toBe(reachesDecoder);
  }finally{spy.mockRestore();}
 }
 await exercise(Buffer.alloc(1024*1024,10),false);
 await exercise(Buffer.alloc(max+1,10),false);
 await exercise(Buffer.alloc(max,10),true); // final LF is not an additional line
 const noFinal=Buffer.alloc(max,10);noFinal[max-1]=65;await exercise(noFinal,true);
 const overNoFinal=Buffer.alloc(max+1,10);overNoFinal[max]=65;await exercise(overNoFinal,false);
 const crlf=Buffer.from('\r\n'.repeat(max));await exercise(crlf,true);
 await exercise(Buffer.concat([crlf,Buffer.from('\r\n')]),false);
});
test('genuine native DXF member readback retains LF/CRLF and optional final terminator',async()=>{
 const members=await readConceptZip(bytes),d=Buffer.from(members['retail-concept.dxf']).toString('utf8').replace(/\r?\n/g,'\n').replace(/\n$/,'');
 for(const nl of ['\n','\r\n'])for(const final of [false,true]){
  const revised=Buffer.from(d.replace(/\n/g,nl)+(final?nl:''));
  const zip=resealArtifact(members,'retail-concept.dxf',revised),r=await proof(zip);
  expect(r.rawSha).toBe(sha(zip));expect(r.manifest.artifacts['retail-concept.dxf'].sha256).toBe(sha(revised));
 }
});
