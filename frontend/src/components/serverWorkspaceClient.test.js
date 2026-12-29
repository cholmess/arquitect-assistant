import {createHash} from 'crypto';
import {TextDecoder as NodeDecoder,TextEncoder as NodeEncoder} from 'util';
import {createServerWorkspaceClient,workspaceDigest,validWorkspaceCredential,validWorkspaceId} from './serverWorkspaceClient';
import {emptyWorkspace,createDossier,saveProject} from './dossierModel';

const TOKEN='A'.repeat(43),LOCATION={protocol:'https:',origin:'https://workspace.test'},ID='office-a',PATH='/api/v1/server-workspaces/office-a';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeEncoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:NodeDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
function workspace(){return saveProject(emptyWorkspace(),createDossier({id:'example',name:'Proyecto de prueba'}));}
function response(status,value,{url=LOCATION.origin+PATH,redirected=false,type='application/json',text,declared,parts}={}){
 const bytes=Uint8Array.from(new TextEncoder().encode(text??JSON.stringify(value)));let i=0;
 const chunks=parts??[bytes];return {status,url,redirected,headers:{get:k=>k==='content-type'?type:k==='content-length'?declared??null:null},body:{getReader:()=>({read:async()=>i<chunks.length?{done:false,value:chunks[i++]}:{done:true},cancel:async()=>{},releaseLock:()=>{}})}};
}
async function record(w,version=1){return {workspace_id:ID,version,snapshot_sha256:await workspaceDigest(w),updated_at:'2026-12-29T12:00:00.000Z',snapshot:w};}
function canonical(x){if(Array.isArray(x))return '['+x.map(canonical).join(',')+']';if(x&&typeof x==='object')return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';return JSON.stringify(x);}

test('fixed HTTPS same-origin request, no cookies or redirects, exact digest and replay',async()=>{
 const w=workspace(),r=await record(w),fetchImpl=jest.fn(async()=>response(200,r));
 const client=createServerWorkspaceClient({fetchImpl,location:LOCATION});
 expect(client.available()).toBe(true);const got=await client.get(ID,TOKEN);
 expect(got).toMatchObject({kind:'snapshot',workspaceId:ID,version:1,digest:r.snapshot_sha256,snapshot:w});
 expect(fetchImpl).toHaveBeenCalledWith(PATH,expect.objectContaining({method:'GET',headers:{Accept:'application/json',Authorization:'Bearer '+TOKEN},mode:'same-origin',credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer'}));
});
test('reject insecure page, cross-domain IDs, invalid canonical tokens and redirects without following',async()=>{
 const fetchImpl=jest.fn();const insecure=createServerWorkspaceClient({fetchImpl,location:{protocol:'http:',origin:'http://workspace.test'}});
 await expect(insecure.get(ID,TOKEN)).rejects.toMatchObject({code:'disabled'});
 const client=createServerWorkspaceClient({fetchImpl,location:LOCATION});
 expect(validWorkspaceId('https://evil.test')).toBe(false);expect(validWorkspaceId('office-a\n')).toBe(false);expect(validWorkspaceCredential('A'.repeat(42)+'B')).toBe(false);expect(validWorkspaceCredential(TOKEN+'\n')).toBe(false);
 await expect(client.get('https://evil.test',TOKEN)).rejects.toMatchObject({code:'credential'});
 await expect(client.get(ID,'A'.repeat(42)+'B')).rejects.toMatchObject({code:'credential'});expect(fetchImpl).not.toHaveBeenCalled();
 fetchImpl.mockResolvedValueOnce(response(200,await record(workspace()),{url:'https://evil.test/anything'}));
 await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});expect(fetchImpl).toHaveBeenCalledTimes(1);
 fetchImpl.mockResolvedValueOnce(response(200,await record(workspace()),{redirected:true}));
 await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
});
test('reject digest mismatches, wrong workspace, forged documentary state even with its recalculated hash',async()=>{
 const w=workspace(),r=await record(w),fetchImpl=jest.fn(),client=createServerWorkspaceClient({fetchImpl,location:LOCATION});
 fetchImpl.mockResolvedValueOnce(response(200,{...r,snapshot_sha256:'0'.repeat(64)}));await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
 fetchImpl.mockResolvedValueOnce(response(200,{...r,workspace_id:'other'}));await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
 const forged=JSON.parse(JSON.stringify(w));forged.projects[0].items.pop();
 const fakeDigest=createHash('sha256').update(canonical(forged)).digest('hex');
 fetchImpl.mockResolvedValueOnce(response(200,{...r,snapshot:forged,snapshot_sha256:fakeDigest}));await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
 fetchImpl.mockResolvedValueOnce(response(200,r,{text:JSON.stringify(r).replace('"version":1','"version":1,"version":1')}));await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
});
test('bounded actual response stream and content type, header length checks before decoding',async()=>{
 const fetchImpl=jest.fn(),client=createServerWorkspaceClient({fetchImpl,location:LOCATION}),r=await record(workspace());
 fetchImpl.mockResolvedValueOnce(response(200,r,{type:'text/html'}));await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
 fetchImpl.mockResolvedValueOnce(response(200,r,{declared:String(5*1024*1024)}));await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
 fetchImpl.mockResolvedValueOnce(response(200,r,{parts:[new Uint8Array(5*1024*1024)]}));await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
});
test('404 is ambiguous, save CAS explicitly uses version, conflict is returned without retry',async()=>{
 const w=workspace(),fetchImpl=jest.fn(),client=createServerWorkspaceClient({fetchImpl,location:LOCATION});
 fetchImpl.mockResolvedValueOnce(response(404,{detail:'Espacio no disponible.'}));expect(await client.get(ID,TOKEN)).toEqual({kind:'unavailable',workspaceId:ID,version:0});
 fetchImpl.mockResolvedValueOnce(response(200,await record(w,1)));expect((await client.put(ID,TOKEN,0,w)).version).toBe(1);
 expect(JSON.parse(fetchImpl.mock.calls[1][1].body)).toEqual({expected_version:0,snapshot:w});
 expect(fetchImpl.mock.calls[1][1].headers['Content-Type']).toBe('application/json');
 fetchImpl.mockResolvedValueOnce(response(409,{detail:{message:'conflicto',current_version:3}}));await expect(client.put(ID,TOKEN,1,w)).rejects.toMatchObject({code:'conflict'});expect(fetchImpl).toHaveBeenCalledTimes(3);
 fetchImpl.mockResolvedValueOnce(response(200,await record(w,7)));await expect(client.put(ID,TOKEN,1,w)).rejects.toMatchObject({code:'invalid'});
});

test('actual Python SQLite server response fixture matches JavaScript digest and real replay',async()=>{
 const fixture=require('./__fixtures__/serverWorkspaceResponse.json');
 const fetchImpl=jest.fn(async()=>response(200,fixture));const client=createServerWorkspaceClient({fetchImpl,location:LOCATION});
 const verified=await client.get(ID,TOKEN);
 expect(verified.version).toBe(1);expect(verified.snapshot.projects).toHaveLength(2);expect(verified.digest).toBe(fixture.snapshot_sha256);
});
test('v2 activation guard executes after async PUT digest and before any network request',async()=>{
 const fetchImpl=jest.fn(),guard=jest.fn(()=>false),client=createServerWorkspaceClient({fetchImpl,location:LOCATION,beforeRequest:guard});
 await expect(client.put(ID,TOKEN,0,workspace())).rejects.toMatchObject({code:'local_changed'});
 await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'local_changed'});
 expect(guard).toHaveBeenCalledTimes(2);expect(fetchImpl).not.toHaveBeenCalled();
});
