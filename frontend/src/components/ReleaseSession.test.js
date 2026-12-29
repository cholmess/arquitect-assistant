import React from 'react';
import {act,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import ProjectWorkspace from './ProjectWorkspace';
import fs from 'fs';
import path from 'path';
import {ReleaseSessionProvider,ReleaseSessionBanner,useReleaseSession,DEMO_PINS} from './ReleaseSession';
import ReleaseLedger from './ReleaseLedger';
import {readFile,createDossier} from './dossierModel';

const sha=x=>createHash('sha256').update(Buffer.from(x)).digest('hex');
const project=createDossier({id:'p1',name:'Proyecto uno'},'QA');
const closure=new File(['ZIP bytes'],'cierre.zip');
const register=new File(['sheet_id,discipline,sheet_revision\nA101,arquitectura,B\n'],'registro.csv');
const registerText='sheet_id,discipline,sheet_revision\nA101,arquitectura,B\n';
const gateRaw='\ufeff{"marker":400.0,"pdf_identity_policy":"strict-native-literal/v2","register_sha256":"'+sha(registerText)+'"}\n';
const gate=new File([gateRaw],'control.json');
const mapping=new File(['canonical_id,field,sheet_id,sheet_revision\nFX-01,modelo,A101,B\n'],'mapeo.csv');
let ctx;
function Capture(){ctx=useReleaseSession();return null;}
function mount(children=null){return render(<MemoryRouter><ReleaseSessionProvider><Capture/>{children}</ReleaseSessionProvider></MemoryRouter>);}
async function setup(){
 await act(async()=>ctx.startProject(project,{persisted:false}));
 await act(async()=>{await ctx.storeClosure(closure,ctx.capture());});
 await act(async()=>{await ctx.storeGate(gate,register,sha(registerText),ctx.capture());});
}
beforeEach(()=>localStorage.clear());
beforeAll(()=>{Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});});

test('exact immutable files, raw JSON bytes, atomic register pairing and mapping lineage',async()=>{
 const storage=jest.spyOn(Storage.prototype,'setItem');
 mount(<ReleaseSessionBanner/>);
 await setup();
 const e=ctx.state.entries;
 expect(e.closure.file).toBe(closure);expect(e.gate.file).toBe(gate);expect(e.register.file).toBe(register);
 expect(e.gate.sha256).toBe(sha(gateRaw));expect(Buffer.from(await readFile(e.gate.file)).equals(Buffer.from(gateRaw))).toBe(true);
 await act(async()=>{await ctx.storeMapping(mapping,{closure,gate,register},ctx.capture());});
 expect(ctx.state.entries.mapping.file).toBe(mapping);
 expect(ctx.state.entries.mapping.upstream).toEqual({closure:e.closure.sha256,gate:e.gate.sha256,register:e.register.sha256});
 const previous=ctx.state.entries;
 await act(async()=>{await expect(ctx.storeGate(gate,register,'0'.repeat(64),ctx.capture())).rejects.toThrow(/registro no coincide/);});
 expect(ctx.state.entries).toBe(previous);
 act(()=>ctx.invalidate('gate'));
 expect(ctx.state.entries).toEqual({closure:e.closure});
 expect(storage).not.toHaveBeenCalled();storage.mockRestore();
});

test('late hash cannot publish after invalidation, project change or clear; no reload persistence',async()=>{
 const view=mount();await act(async()=>ctx.startProject(project,{persisted:false}));
 let resolve;
 const original=globalThis.crypto.subtle.digest;
 globalThis.crypto.subtle.digest=jest.fn(()=>new Promise(r=>{resolve=r;}));
 try{
  let pending;
  act(()=>{pending=ctx.storeClosure(closure,ctx.capture());});
  await waitFor(()=>expect(resolve).toBeDefined());
  act(()=>ctx.invalidate('closure'));
  resolve(new Uint8Array(32).buffer);
  await expect(pending).rejects.toThrow(/sesión o sus fuentes cambiaron/);
  expect(ctx.state.entries).toEqual({});
 }finally{globalThis.crypto.subtle.digest=original;}
 await setup();
 act(()=>ctx.projectSelection(createDossier({id:'p2',name:'Proyecto dos'}),{persisted:false}));
 expect(ctx.state.session).toBeNull();expect(ctx.state.entries).toEqual({});
 await setup();view.unmount();mount();expect(ctx.state.session).toBeNull();
});

test('demo verifies actual pinned bytes and fails closed for corrupt/oversized content',async()=>{
 mount();
 const basedir=path.join(process.cwd(),'public/examples/retail-mep-pilot');
 function response(bytes){let done=false;return {ok:true,headers:{get:()=>''},body:{getReader:()=>({
  read:async()=>done?{done:true}:(done=true,{done:false,value:Uint8Array.from(bytes)}),cancel:async()=>{},releaseLock:()=>{}
 })}};}
 global.fetch=jest.fn(async url=>response(fs.readFileSync(path.join(basedir,url.split('/').pop()))));
 await act(async()=>{await ctx.startDemo();});
 expect(Object.keys(ctx.state.demoInputs)).toEqual(Object.keys(DEMO_PINS));
 expect(ctx.state.entries).toEqual({});
 expect(ctx.state.session.kind).toBe('demo');
 const first=Object.keys(DEMO_PINS)[0],bytes=fs.readFileSync(path.join(basedir,first));bytes[0]^=1;
 global.fetch=jest.fn(async()=>response(bytes));
 await act(async()=>{await expect(ctx.startDemo()).rejects.toThrow(/difiere/);});
 expect(ctx.state.demoInputs).toBeNull();expect(ctx.state.entries).toEqual({});
 global.fetch=jest.fn(async()=>response(Buffer.alloc(DEMO_PINS[first][0]+1)));
 await act(async()=>{await expect(ctx.startDemo()).rejects.toThrow(/supera/);});
 expect(ctx.state.demoInputs).toBeNull();
});

test('ledger never submits automatically, explicitly attaches exact files and drops stale upstream',async()=>{
 mount(<ReleaseLedger/>);await setup();await act(async()=>{await ctx.storeMapping(mapping,{closure,gate,register},ctx.capture());});
 global.fetch=jest.fn(async()=>({ok:false,json:async()=>({detail:'test-only'})}));
 const build=screen.getByRole('button',{name:'Preparar expediente de cambio'});
 expect(build.disabled).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:/Usar archivos de esta sesión/}));
 expect(build.disabled).toBe(false);expect(global.fetch).not.toHaveBeenCalled();
 fireEvent.click(build);await screen.findByText('test-only');
 const form=global.fetch.mock.calls[0][1].body;
 for(const [k,f] of Object.entries({closure,gate,register,mapping}))expect(form.get(k)).toBe(f);
 act(()=>ctx.invalidate('gate'));
 expect(build.disabled).toBe(true);expect(screen.queryByText('test-only')).toBeNull();
 expect(screen.getByText(/La sesión o sus fuentes cambiaron/)).toBeTruthy();
});

test('manual input replacing session register discards mapping and cannot republish it against different upstream',async()=>{
 mount(<ReleaseLedger/>);await setup();await act(async()=>{await ctx.storeMapping(mapping,{closure,gate,register},ctx.capture());});
 fireEvent.click(screen.getByRole('button',{name:/Usar archivos de esta sesión/}));
 fireEvent.change(screen.getByLabelText('Registro actual de láminas'),{target:{files:[new File(['otra'],'otro.csv')]}});
 expect(screen.getByRole('button',{name:'Preparar expediente de cambio'}).disabled).toBe(true);
 expect(ctx.state.entries.mapping).toBeUndefined();
 fireEvent.change(screen.getByLabelText('Vínculos cambio a lámina'),{target:{files:[mapping]}});
 expect(screen.getByRole('button',{name:'Conservar mapeo exacto en sesión'}).disabled).toBe(true);
});

test('selected project explicitly starts named session and returning to portfolio clears it',async()=>{
 localStorage.clear();mount(<ProjectWorkspace/>);
 fireEvent.click(screen.getByRole('button',{name:'Crear primer proyecto'}));
 fireEvent.change(screen.getByLabelText('Nombre del proyecto'),{target:{value:'Proyecto sesión'}});
 fireEvent.change(screen.getByLabelText('Responsable del proyecto'),{target:{value:'Ana'}});
 fireEvent.click(screen.getByRole('button',{name:'Crear proyecto'}));
 await screen.findByRole('heading',{name:'Proyecto sesión'});
 expect(ctx.state.session).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Iniciar sesión de entrega de este proyecto'}));
 expect(ctx.state.session.kind).toBe('project');expect(ctx.state.session.name).toBe('Proyecto sesión');
 await act(async()=>{await ctx.storeClosure(closure,ctx.capture());});
 fireEvent.click(screen.getByRole('button',{name:'Volver a cartera'}));
 await waitFor(()=>expect(ctx.state.session).toBeNull());expect(ctx.state.entries).toEqual({});
 expect(Object.values(localStorage).join('')).not.toContain('ZIP bytes');
 localStorage.clear();
});

test('historical raw gate cannot become a current session receipt',async()=>{
 mount();await setup();
 const old=new File([JSON.stringify({register_sha256:sha(registerText)})],'control-historico.json');
 await act(async()=>{await expect(ctx.storeGate(old,register,sha(registerText),ctx.capture())).rejects.toThrow(/recibos históricos/);});
 expect(ctx.state.entries.gate.file).toBe(gate);
});

test('downloaded closure recovery requires current project, missing closure, exact gate/register identities and replay SHA',async()=>{
 mount();
 await act(async()=>ctx.startProject(project,{persisted:false}));
 await act(async()=>{await ctx.storeGate(gate,register,sha(registerText),ctx.capture());});
 const e=ctx.state.entries,proof={closure:sha('ZIP bytes'),gate:e.gate.sha256,register:e.register.sha256,receiptSha:'a'.repeat(64)};
 const upstream={gate,register},ticket=ctx.capture();
 await act(async()=>{await expect(ctx.recoverClosure(closure,{gate:new File([gateRaw],'control.json'),register},proof,ticket)).rejects.toThrow(/sesión o sus fuentes cambiaron/);});
 await act(async()=>{await expect(ctx.recoverClosure(closure,upstream,{...proof,closure:'f'.repeat(64)},ticket)).rejects.toThrow(/sesión o sus fuentes cambiaron/);});
 expect(ctx.state.entries.closure).toBeUndefined();
 await act(async()=>{await ctx.recoverClosure(closure,upstream,proof,ticket);});
 expect(ctx.state.entries.closure.file).toBe(closure);
 expect(ctx.state.entries.gate.file).toBe(gate);
 expect(ctx.state.entries.mapping).toBeUndefined();
 const retained=ctx.state.entries;
 await act(async()=>{await expect(ctx.recoverClosure(closure,upstream,proof,ctx.capture())).rejects.toThrow(/sesión o sus fuentes cambiaron/);});
 expect(ctx.state.entries).toBe(retained);
 act(()=>ctx.projectSelection(createDossier({id:'p-other',name:'Proyecto distinto'},'QA'),{persisted:false}));
 await act(async()=>{await expect(ctx.recoverClosure(closure,upstream,proof,ticket)).rejects.toThrow(/sesión o sus fuentes cambiaron/);});
 expect(ctx.state.entries).toEqual({});
});


test('recovery races cannot replace another retained ZIP or repopulate a cleared project',async()=>{
 mount();await act(async()=>ctx.startProject(project,{persisted:false}));
 await act(async()=>ctx.storeGate(gate,register,sha(registerText),ctx.capture()));
 const proof={closure:sha('ZIP bytes'),gate:ctx.state.entries.gate.sha256,register:ctx.state.entries.register.sha256,receiptSha:'a'.repeat(64)},upstream={gate,register};
 const ticket=ctx.capture();
 await act(async()=>{
  const results=await Promise.allSettled([ctx.recoverClosure(closure,upstream,proof,ticket),ctx.recoverClosure(new File(['ZIP bytes'],'same.zip'),upstream,proof,ticket)]);
  expect(results.map(r=>r.status).sort()).toEqual(['fulfilled','rejected']);
 });
 expect(ctx.state.entries.closure).toBeDefined();
 act(()=>ctx.invalidate('closure'));
 await act(async()=>{
  const pending=ctx.recoverClosure(closure,upstream,proof,ctx.capture());
  ctx.clear();await expect(pending).rejects.toThrow(/sesión o sus fuentes cambiaron/);
 });
 expect(ctx.state.entries).toEqual({});expect(ctx.state.session).toBeNull();
});
