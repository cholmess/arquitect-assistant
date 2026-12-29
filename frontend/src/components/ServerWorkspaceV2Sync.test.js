import React from 'react';
import {render,screen,fireEvent,within,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as Encoder,TextDecoder as Decoder} from 'util';
import {createDossier,emptyWorkspace,saveProject} from './dossierModel';
import {optInWorkspaceV2} from './workspaceExtensionsModel';
import {v2Envelope} from './serverWorkspaceV2Client';
import ServerWorkspaceV2Sync from './ServerWorkspaceV2Sync';

beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:Encoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:Decoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
beforeEach(()=>localStorage.clear());
const ID='office-a',TOKEN='A'.repeat(43),unavailable={kind:'unavailable',workspaceId:ID,version:0};
async function snapshot(){const body=optInWorkspaceV2(saveProject(emptyWorkspace(),createDossier({id:'p1',name:'Proyecto'})),{acknowledged:true});return {body,...await v2Envelope(body)};}
async function connect(client,s,props={}){
 const view=render(<ServerWorkspaceV2Sync snapshot={s} blocked={false} client={client} {...props}/>);
 expect(client.get).not.toHaveBeenCalled();
 fireEvent.change(screen.getByLabelText('Identificador de espacio remoto v2'),{target:{value:ID}});
 fireEvent.change(screen.getByLabelText('Credencial de espacio v2'),{target:{value:TOKEN}});
 expect(screen.getByRole('button',{name:'Conectar y consultar copia v2'}).disabled).toBe(true);
 fireEvent.click(screen.getByRole('checkbox'));
 fireEvent.click(screen.getByRole('button',{name:'Conectar y consultar copia v2'}));
 await waitFor(()=>expect(client.get).toHaveBeenCalledTimes(1));
 return view;
}
test('manual create requires exact local backup and acknowledgment; credential is memory only, no automatic put',async()=>{
 const s=await snapshot(),client={available:()=>true,get:jest.fn(async()=>unavailable),put:jest.fn()},download=jest.fn();
 const result={kind:'snapshot',workspaceId:ID,version:1,digest:s.digest,snapshot:s.body,raw:s.raw,updatedAt:'2026-12-29T12:00:00.000Z'};
 const onSave=jest.fn(async(expected,remote,put)=>{expect(expected).toBe(s);expect(remote).toBe(unavailable);return put(expected.body,0,()=>{});});
 client.put.mockResolvedValue(result);
 await connect(client,s,{onSave,download});
 const create=await screen.findByRole('button',{name:'Solicitar creación remota v2'});
 await waitFor(()=>expect(create.disabled).toBe(false));
 fireEvent.click(create);const dialog=screen.getByRole('dialog'),confirm=within(dialog).getByRole('button',{name:'Confirmar escritura v2'});
 expect(confirm.disabled).toBe(true);expect(client.put).not.toHaveBeenCalled();
 fireEvent.click(within(dialog).getByRole('button',{name:'Descargar respaldo local exacto'}));
 expect(download).toHaveBeenCalledWith(s.raw,'cartera-v2-local-respaldo.json');
 fireEvent.click(within(dialog).getByRole('checkbox'));fireEvent.click(confirm);
 await screen.findByText('Copia remota v2 guardada en versión 1. No se modificó la cartera local.');
 expect(client.put).toHaveBeenCalledWith(ID,TOKEN,0,s.body,expect.any(AbortSignal),expect.any(Function));
 expect(localStorage.length).toBe(0);expect(screen.queryByDisplayValue(TOKEN)).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Desconectar'}));
 expect(screen.getByLabelText('Credencial de espacio v2').value).toBe('');
});
test('changed local basis after backup prevents action and no further request',async()=>{
 const s=await snapshot(),next=await snapshot(),client={available:()=>true,get:jest.fn(async()=>unavailable),put:jest.fn()},onSave=jest.fn(),download=jest.fn();
 const view=await connect(client,s,{onSave,download});
 const create=await screen.findByRole('button',{name:'Solicitar creación remota v2'});await waitFor(()=>expect(create.disabled).toBe(false));fireEvent.click(create);
 const dialog=screen.getByRole('dialog');fireEvent.click(within(dialog).getByRole('button',{name:'Descargar respaldo local exacto'}));fireEvent.click(within(dialog).getByRole('checkbox'));
 view.rerender(<ServerWorkspaceV2Sync snapshot={next} blocked={false} client={client} onSave={onSave} download={download}/>);
 expect(within(dialog).getByRole('button',{name:'Confirmar escritura v2'}).disabled).toBe(true);
 expect(client.put).not.toHaveBeenCalled();expect(onSave).not.toHaveBeenCalled();
});
