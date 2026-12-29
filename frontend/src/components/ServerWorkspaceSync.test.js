import React from 'react';
import {render,screen,fireEvent,within,waitFor,act} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextDecoder as NodeDecoder,TextEncoder as NodeEncoder} from 'util';
import ServerWorkspaceSync from './ServerWorkspaceSync';
import {createServerWorkspaceClient,workspaceDigest} from './serverWorkspaceClient';
import {emptyWorkspace,createDossier,saveProject,exportWorkspace} from './dossierModel';

const ID='office-a',TOKEN='A'.repeat(43),ORIGIN='https://workspace.test',PATH='/api/v1/server-workspaces/office-a';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeEncoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:NodeDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
beforeEach(()=>{localStorage.clear();sessionStorage.clear();});
function portfolio(id='local',name='Proyecto local'){return saveProject(emptyWorkspace(),createDossier({id,name}));}
function response(status,value){const bytes=Uint8Array.from(new TextEncoder().encode(JSON.stringify(value)));let read=false;return {status,url:ORIGIN+PATH,redirected:false,headers:{get:k=>k==='content-type'?'application/json':null},body:{getReader:()=>({read:async()=>read?{done:true}:(read=true,{done:false,value:bytes}),cancel:async()=>{},releaseLock:()=>{}})}};}
async function record(w,version=1){return {workspace_id:ID,version,snapshot_sha256:await workspaceDigest(w),updated_at:'2026-12-29T12:00:00.000Z',snapshot:w};}
function setup({workspace=portfolio(),enabled=true,fetchImpl=jest.fn(),onLoad=jest.fn(),download=jest.fn(),protocol='https:'}={}){
 const client=createServerWorkspaceClient({fetchImpl,location:{protocol,origin:ORIGIN}}),props={workspace,enabled,client,onLoad,download};
 return {...render(<ServerWorkspaceSync {...props}/>),props,fetchImpl,onLoad,download,workspace};
}
function button(name){return screen.getByRole('button',{name});}
function enter(){
 fireEvent.change(screen.getByLabelText('Identificador de espacio remoto'),{target:{value:ID}});
 fireEvent.change(screen.getByLabelText('Credencial de espacio'),{target:{value:TOKEN}});
 fireEvent.click(screen.getByRole('checkbox',{name:/Quiero consultar/}));
}
async function connect(){enter();fireEvent.click(button('Conectar y consultar copia remota'));await waitFor(()=>expect(button('Volver a consultar').disabled).toBe(false));}
async function openConfirm(name,dialogName){fireEvent.click(button(name));return screen.findByRole('dialog',{name:dialogName});}

test('disabled by default or insecure context cannot expose credential fields or issue any request',()=>{
 const disabled=setup({enabled:false});expect(screen.getByText(/Almacenamiento remoto deshabilitado/)).toBeTruthy();expect(screen.queryByLabelText('Credencial de espacio')).toBeNull();expect(disabled.fetchImpl).not.toHaveBeenCalled();disabled.unmount();
 const insecure=setup({protocol:'http:'});expect(screen.getByText(/sólo está disponible por HTTPS/)).toBeTruthy();expect(screen.queryByLabelText('Credencial de espacio')).toBeNull();expect(insecure.fetchImpl).not.toHaveBeenCalled();
});

test('explicit consultation only, in-memory credential cleared and no persistent storage',async()=>{
 const remote=portfolio('remote','Proyecto remoto'),r=await record(remote,3),fetchImpl=jest.fn(async()=>response(200,r));const view=setup({fetchImpl});
 enter();expect(fetchImpl).not.toHaveBeenCalled();fireEvent.click(button('Conectar y consultar copia remota'));
 await screen.findByText('Versión 3 · 1 proyectos');expect(fetchImpl).toHaveBeenCalledTimes(1);expect(fetchImpl.mock.calls[0][1].method).toBe('GET');
 expect(screen.queryByLabelText('Credencial de espacio')).toBeNull();expect(localStorage.length).toBe(0);expect(sessionStorage.length).toBe(0);expect(view.onLoad).not.toHaveBeenCalled();
 fireEvent.click(button('Desconectar'));expect(screen.getByLabelText('Credencial de espacio').value).toBe('');expect(screen.getByLabelText('Identificador de espacio remoto').value).toBe('');expect(button('Conectar y consultar copia remota').disabled).toBe(true);expect(fetchImpl).toHaveBeenCalledTimes(1);
});

test('remote 404 is not claimed empty or authorized; creation CAS0 requires another confirmation',async()=>{
 const w=portfolio(),fetchImpl=jest.fn().mockResolvedValueOnce(response(404,{})).mockResolvedValueOnce(response(200,await record(w,1)));
 const view=setup({workspace:w,fetchImpl});await connect();await screen.findByText(/No existe una copia accesible o la credencial no está autorizada/);
 const d=await openConfirm('Solicitar creación de copia remota','Confirmar guardado remoto');expect(fetchImpl).toHaveBeenCalledTimes(1);
 fireEvent.click(within(d).getByRole('button',{name:'Confirmar guardado'}));await screen.findByText(/Copia remota guardada en versión 1/);
 expect(fetchImpl.mock.calls[1][1].method).toBe('PUT');expect(JSON.parse(fetchImpl.mock.calls[1][1].body)).toEqual({expected_version:0,snapshot:w});expect(view.onLoad).not.toHaveBeenCalled();
});

test('remote load explicitly confirms exact local basis and never writes browser storage; backups are portable',async()=>{
 const w=portfolio(),remote=portfolio('remote','Proyecto remoto'),r=await record(remote,8),fetchImpl=jest.fn(async()=>response(200,r));const view=setup({workspace:w,fetchImpl});await connect();
 fireEvent.click(button('Respaldo remoto JSON'));await waitFor(()=>expect(view.download).toHaveBeenCalledTimes(1));expect(view.download.mock.calls[0]).toEqual([await exportWorkspace(remote),'cartera-remota-office-a-v8.json']);expect(fetchImpl).toHaveBeenCalledTimes(1);
 const first=await openConfirm('Aplicar copia remota a local','Confirmar reemplazo de cartera local');fireEvent.click(within(first).getByRole('button',{name:'Cancelar'}));expect(view.onLoad).not.toHaveBeenCalled();
 const second=await openConfirm('Aplicar copia remota a local','Confirmar reemplazo de cartera local');fireEvent.click(within(second).getByRole('button',{name:'Confirmar reemplazo local'}));await screen.findByText(/Copia remota aplicada tras confirmación/);
 expect(view.onLoad).toHaveBeenCalledWith(remote,w,{workspaceId:ID,version:8,digest:r.snapshot_sha256});expect(localStorage.length).toBe(0);expect(sessionStorage.length).toBe(0);expect(fetchImpl).toHaveBeenCalledTimes(1);
});

test('local edit while confirmation is open aborts load/save without overwrite or network',async()=>{
 const w=portfolio(),remote=portfolio('remote','Proyecto remoto'),fetchImpl=jest.fn(async()=>response(200,await record(remote,2))),view=setup({workspace:w,fetchImpl});await connect();
 const d=await openConfirm('Guardar copia local en servidor','Confirmar guardado remoto');const newLocal=portfolio('changed','Cambio local');
 view.rerender(<ServerWorkspaceSync {...view.props} workspace={newLocal}/>);fireEvent.click(within(d).getByRole('button',{name:'Confirmar guardado'}));await screen.findByText(/La cartera local cambió mientras/);
 expect(fetchImpl).toHaveBeenCalledTimes(1);expect(view.onLoad).not.toHaveBeenCalled();
});

test('409 preserves local and blocks repeat save/load until explicit re-read; no auto retry',async()=>{
 const w=portfolio(),remote=portfolio('remote','Proyecto remoto');const fetchImpl=jest.fn().mockResolvedValueOnce(response(200,await record(remote,2))).mockResolvedValueOnce(response(409,{detail:{current_version:3}})).mockResolvedValueOnce(response(200,await record(remote,3)));
 const view=setup({workspace:w,fetchImpl});await connect();const d=await openConfirm('Guardar copia local en servidor','Confirmar guardado remoto');fireEvent.click(within(d).getByRole('button',{name:'Confirmar guardado'}));
 await screen.findByText(/La versión remota cambió/);expect(JSON.parse(fetchImpl.mock.calls[1][1].body).expected_version).toBe(2);expect(button('Guardar copia local en servidor').disabled).toBe(true);expect(button('Aplicar copia remota a local').disabled).toBe(true);expect(view.onLoad).not.toHaveBeenCalled();expect(fetchImpl).toHaveBeenCalledTimes(2);
 fireEvent.click(button('Volver a consultar'));await screen.findByText('Versión 3 · 1 proyectos');expect(fetchImpl).toHaveBeenCalledTimes(3);expect(button('Guardar copia local en servidor').disabled).toBe(false);expect(localStorage.length).toBe(0);
});

test('disconnect aborts pending request and late response cannot restore remote state; unmount aborts too',async()=>{
 let settle;const fetchImpl=jest.fn(()=>new Promise(resolve=>{settle=resolve;})),view=setup({fetchImpl});enter();fireEvent.click(button('Conectar y consultar copia remota'));
 await waitFor(()=>expect(fetchImpl).toHaveBeenCalledTimes(1));const signal=fetchImpl.mock.calls[0][1].signal;fireEvent.click(button('Desconectar'));expect(signal.aborted).toBe(true);
 await act(async()=>{settle(response(200,await record(portfolio('remote','Remoto'),1)));});expect(screen.queryByText('Versión 1 · 1 proyectos')).toBeNull();expect(screen.getByLabelText('Credencial de espacio').value).toBe('');
 enter();fireEvent.click(button('Conectar y consultar copia remota'));await waitFor(()=>expect(fetchImpl).toHaveBeenCalledTimes(2));const second=fetchImpl.mock.calls[1][1].signal;view.unmount();expect(second.aborted).toBe(true);expect(localStorage.length).toBe(0);expect(sessionStorage.length).toBe(0);
});

test('local edit while replacement confirmation is open does not invoke onLoad',async()=>{
 const w=portfolio(),remote=portfolio('remote','Proyecto remoto'),fetchImpl=jest.fn(async()=>response(200,await record(remote,2))),view=setup({workspace:w,fetchImpl});await connect();
 const d=await openConfirm('Aplicar copia remota a local','Confirmar reemplazo de cartera local');
 view.rerender(<ServerWorkspaceSync {...view.props} workspace={portfolio('changed','Cambio local')}/>);fireEvent.click(within(d).getByRole('button',{name:'Confirmar reemplazo local'}));await screen.findByText(/La cartera local cambió mientras/);
 expect(view.onLoad).not.toHaveBeenCalled();expect(fetchImpl).toHaveBeenCalledTimes(1);
});

test('read-only save rejection preserves local state and ambiguous write failure is not retried',async()=>{
 const w=portfolio(),remote=portfolio('remote','Proyecto remoto'),r=await record(remote,2);
 const fetchImpl=jest.fn().mockResolvedValueOnce(response(200,r)).mockResolvedValueOnce(response(403,{detail:'read only'})).mockResolvedValueOnce(response(200,r)).mockRejectedValueOnce(new Error('network failure'));
 const view=setup({workspace:w,fetchImpl});await connect();let d=await openConfirm('Guardar copia local en servidor','Confirmar guardado remoto');fireEvent.click(within(d).getByRole('button',{name:'Confirmar guardado'}));await screen.findByText(/La credencial no permite guardar/);
 expect(button('Guardar copia local en servidor').disabled).toBe(true);expect(view.onLoad).not.toHaveBeenCalled();
 fireEvent.click(button('Volver a consultar'));await screen.findByText('Versión 2 · 1 proyectos');d=await openConfirm('Guardar copia local en servidor','Confirmar guardado remoto');fireEvent.click(within(d).getByRole('button',{name:'Confirmar guardado'}));await screen.findByText(/No se pudo contactar el almacenamiento remoto/);
 expect(button('Guardar copia local en servidor').disabled).toBe(true);expect(view.onLoad).not.toHaveBeenCalled();expect(fetchImpl).toHaveBeenCalledTimes(4);expect(localStorage.length).toBe(0);
});

test('revoking UI opt-in while consultation is pending clears session and requires fresh credential',async()=>{
 let settle;const fetchImpl=jest.fn(()=>new Promise(resolve=>{settle=resolve;})),view=setup({fetchImpl});enter();fireEvent.click(button('Conectar y consultar copia remota'));await waitFor(()=>expect(fetchImpl).toHaveBeenCalledTimes(1));
 const signal=fetchImpl.mock.calls[0][1].signal;view.rerender(<ServerWorkspaceSync {...view.props} enabled={false}/>);expect(signal.aborted).toBe(true);
 await act(async()=>{settle(response(200,await record(portfolio('remote','Remoto'),1)));});
 view.rerender(<ServerWorkspaceSync {...view.props} enabled/>);expect(screen.getByLabelText('Credencial de espacio').value).toBe('');expect(button('Conectar y consultar copia remota').disabled).toBe(true);expect(fetchImpl).toHaveBeenCalledTimes(1);
});
