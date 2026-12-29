import React from 'react';
import {MemoryRouter} from 'react-router-dom';
import "@testing-library/jest-dom";
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import fs from 'fs';
import path from 'path';
import ExampleProjectOnboarding from './ExampleProjectOnboarding';
import {buildExampleWorkspace,EXAMPLE_FILES,EXAMPLE_ID} from './exampleDossierModel';
import {emptyWorkspace,createDossier,saveProject,exportWorkspace,importWorkspace,MAX_PROJECTS} from './dossierModel';

beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const today='2027-01-29';
function realFetch(alter){
 return jest.fn(async url=>{
  const file=url.split('/').pop();let bytes=Uint8Array.from(fs.readFileSync(path.resolve('public/examples/retail-mep-pilot',file)));
  if(alter)bytes=alter(bytes,file);
  let index=0;
  return {ok:true,redirected:false,body:{getReader:()=>({read:async()=>{
   if(index>=bytes.length)return {done:true};
   const value=bytes.slice(index,index+1000);index+=value.length;return {done:false,value};
  },cancel:async()=>{},releaseLock:()=>{}})}};
 });
}
test('example no network by default, dates across month boundaries and actual model replay',async()=>{
 const w=emptyWorkspace(),fetcher=jest.fn();
 const next=await buildExampleWorkspace(w,{today,fetcher});
 expect(w.projects).toHaveLength(0);expect(fetcher).not.toHaveBeenCalled();
 const d=next.projects[0];expect(next.selectedId).toBe(EXAMPLE_ID);
 expect(d.project.dueDate).toBe('2027-02-12');
 expect(d.items.every(i=>i.status==='missing'&&i.evidence.length===0&&i.applicabilityDecision===null)).toBe(true);
 expect(await importWorkspace(JSON.stringify(await exportWorkspace(next)))).toEqual(next);
 await expect(buildExampleWorkspace(next,{today})).rejects.toThrow(/ya existe/);
 await expect(buildExampleWorkspace(w,{today:'2027-02-30'})).rejects.toThrow(/Fecha/);
});
test('explicit attachment verifies all six actual bundled files; never promotes review or applicability',async()=>{
 const fetcher=realFetch();const w=await buildExampleWorkspace(emptyWorkspace(),{today,includeEvidence:true,fetcher});
 const d=w.projects[0],e=d.items.flatMap(i=>i.evidence);
 expect(e.map(x=>x.name).sort()).toEqual(EXAMPLE_FILES.map(x=>x.name).sort());
 expect(e.map(x=>x.sha256).sort()).toEqual(EXAMPLE_FILES.map(x=>x.sha256).sort());
 expect(d.items.filter(i=>i.status==='received')).toHaveLength(5);
 expect(d.items.every(i=>['received','missing'].includes(i.status)&&i.review===null&&i.submission===null&&i.applicabilityDecision===null)).toBe(true);
 expect(fetcher.mock.calls.every(([url,opts])=>url.startsWith('/examples/retail-mep-pilot/')&&opts.credentials==='omit'&&opts.redirect==='error')).toBe(true);
 expect(await importWorkspace(JSON.stringify(await exportWorkspace(w)))).toEqual(w);
 const register=fs.readFileSync(path.resolve('public/examples/retail-mep-pilot/sheet-register.csv'),'utf8');
 expect(register).toContain(EXAMPLE_FILES.find(f=>f.name.endsWith('.pdf')).sha256);
 expect(register).toContain(EXAMPLE_FILES.find(f=>f.name.endsWith('.dxf')).sha256);
});
test('same-sized corrupted asset and oversized response block atomically',async()=>{
 const w=emptyWorkspace();const corrupted=realFetch((bytes,file)=>{if(file.endsWith('.docx'))bytes[0]^=1;return bytes;});
 await expect(buildExampleWorkspace(w,{today,includeEvidence:true,fetcher:corrupted})).rejects.toThrow(/Hash inesperado/);
 expect(w.projects).toHaveLength(0);
 const oversized=realFetch(bytes=>new Uint8Array(bytes.length+1));
 await expect(buildExampleWorkspace(w,{today,includeEvidence:true,fetcher:oversized})).rejects.toThrow(/Tamaño inesperado/);
 expect(w.projects).toHaveLength(0);
});
test('does not replace project with reserved code or exceed capacity',async()=>{
 let w=saveProject(emptyWorkspace(),createDossier({id:'other',code:'DEMO-LOCAL017'}));
 await expect(buildExampleWorkspace(w,{today})).rejects.toThrow(/ya existe/);
 w=emptyWorkspace();
 for(let n=0;n<MAX_PROJECTS;n++)w=saveProject(w,createDossier({id:'capacity-'+n}));
 await expect(buildExampleWorkspace(w,{today})).rejects.toThrow(/máximo/);
 expect(w.projects).toHaveLength(MAX_PROJECTS);
});
test('UI only creates on explicit click; commit once with original snapshot; displays stale rejection',async()=>{
 const w=emptyWorkspace();const onCommit=jest.fn(()=>{throw new Error('Cartera cambió; vuelve a intentar.');});
 render(<MemoryRouter><ExampleProjectOnboarding workspace={w} today={today} onCommit={onCommit}/></MemoryRouter>);
 expect(screen.getByRole('link',{name:'Probar flujo guiado'}).getAttribute('href')).toBe('/caso-entrega');
 expect(onCommit).not.toHaveBeenCalled();
 expect(screen.getByRole('checkbox')).not.toBeChecked();
 fireEvent.click(screen.getByRole('button',{name:'Crear proyecto de ejemplo'}));
 await screen.findByText(/Cartera cambió/);
 expect(onCommit).toHaveBeenCalledTimes(1);
 expect(onCommit.mock.calls[0][1]).toBe(w);
 expect(w.projects).toHaveLength(0);
 await waitFor(()=>expect(screen.getByRole('button',{name:'Crear proyecto de ejemplo'})).toBeEnabled());
});
