import {createHash} from 'crypto';
import {TextEncoder as Encoder,TextDecoder as Decoder} from 'util';
import {createDossier,emptyWorkspace,saveProject,editProject} from './dossierModel';
import {optInWorkspaceV2,updateWorkspaceV2Base,V2_LOCAL_KEY,deleteWorkspaceV2Project} from './workspaceExtensionsModel';
import {V2_LOCK} from './workspaceV2Storage';
import {createServerWorkspaceV2Client,v2Envelope} from './serverWorkspaceV2Client';
import {classifyRemoteV2,assertRemoteBasis,saveRemoteFromLocal} from './workspaceV2RemoteModel';
const ID='office-a',TOKEN='A'.repeat(43),LOCATION={protocol:'https:',origin:'https://workspace.test'},PATH='/api/v2/server-workspaces/'+ID;
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:Encoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:Decoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
async function local(body){return {body,...await v2Envelope(body)};}
async function remote(body,version=1){const r=await local(body);return {kind:'snapshot',workspaceId:ID,version,snapshot:body,raw:r.raw,digest:r.digest};}
function response(status,value,{raw,url=LOCATION.origin+PATH,type='application/json'}={}){
 let done=false;const bytes=Uint8Array.from(new TextEncoder().encode(raw??JSON.stringify(value)));
 return {status,url,redirected:false,headers:{get:k=>k==='content-type'?type:null},body:{getReader:()=>({read:async()=>{if(done)return {done:true};done=true;return {done:false,value:bytes};},cancel:async()=>{},releaseLock:()=>{}})}};
}
async function pair(){
 const d=createDossier({name:'Oficina',id:'p1'}),w=saveProject(emptyWorkspace(),d),base=optInWorkspaceV2(w,{acknowledged:true}),next=await updateWorkspaceV2Base(base,saveProject(w,editProject(d,{name:'Oficina revisada',owner:'Ana',code:'',dueDate:''},'Ana','actualización')));
 return {base,next};
}
test('exact server V2 body and full hash checked without mixing V1 API',async()=>{
 const {base}=await pair(),r=await remote(base),record={workspace_id:ID,version:r.version,snapshot_sha256:r.digest,updated_at:'2026-12-29T12:00:00.000Z',snapshot:base};
 const fetchImpl=jest.fn(async()=>response(200,record)),client=createServerWorkspaceV2Client({fetchImpl,location:LOCATION});
 const result=await client.get(ID,TOKEN);expect(result.raw).toBe(r.raw);expect(result.digest).toBe(r.digest);
 expect(fetchImpl).toHaveBeenCalledWith(PATH,expect.objectContaining({method:'GET',credentials:'omit',mode:'same-origin',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',headers:{Accept:'application/json',Authorization:'Bearer '+TOKEN}}));
 fetchImpl.mockResolvedValueOnce(response(200,{...record,version:2}));const guard=jest.fn();
 await client.put(ID,TOKEN,1,base,undefined,guard);expect(guard).toHaveBeenCalledTimes(1);
 expect(JSON.parse(fetchImpl.mock.calls[1][1].body)).toEqual({expected_version:1,snapshot:base});
 fetchImpl.mockResolvedValueOnce(response(200,{...record,snapshot_sha256:'a'.repeat(64)}));
 await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
 fetchImpl.mockResolvedValueOnce(response(200,record,{raw:JSON.stringify(record).replace('"version":1','"version":1,"version":1')}));
 await expect(client.get(ID,TOKEN)).rejects.toMatchObject({code:'invalid'});
});
test('exact forward directions, same snapshot, divergence and explicit deletion never overwrite',async()=>{
 const {base,next}=await pair(),l=await local(base),n=await local(next),r=await remote(base),rr=await remote(next,2);
 expect(await classifyRemoteV2(l,r)).toMatchObject({kind:'same',canLoad:false,canSave:false});
 expect(await classifyRemoteV2(l,rr)).toMatchObject({kind:'remote_forward',canLoad:true,canSave:false});
 expect(await classifyRemoteV2(n,r)).toMatchObject({kind:'local_forward',canLoad:false,canSave:true});
 const deleted=await deleteWorkspaceV2Project(next,'p1','Oficina revisada');
 expect(await classifyRemoteV2(await local(deleted),rr)).toMatchObject({canSave:false});
 const independent=await local(optInWorkspaceV2(saveProject(emptyWorkspace(),createDossier({id:'p2'})),{acknowledged:true}));
 expect(await classifyRemoteV2(independent,rr)).toMatchObject({kind:'divergent',canLoad:false,canSave:false});
 expect(()=>assertRemoteBasis(r,rr)).toThrow(/versión remota cambió/);
});
test('save starts only after obtaining local V2 lock and comparing exact current raw, no writes to local',async()=>{
 const {base,next}=await pair(),l=await local(next),r=await remote(base),storage={getItem:jest.fn(()=>l.raw),setItem:jest.fn()},current=()=>l,put=jest.fn(async(_body,_version,beforeSend)=>{beforeSend();return 'ok';});
 let release;const locks={request:jest.fn((_name,_options,fn)=>new Promise(resolve=>{release=()=>resolve(fn());}))};
 const promise=saveRemoteFromLocal(l,r,{current,storage,locks,put});expect(put).not.toHaveBeenCalled();
 expect(locks.request).toHaveBeenCalledWith(V2_LOCK,{mode:'exclusive'},expect.any(Function));
 storage.getItem.mockReturnValue('changed');release();await expect(promise).rejects.toMatchObject({code:'local_changed'});expect(put).not.toHaveBeenCalled();
 storage.getItem.mockReturnValue(l.raw);
 const success=saveRemoteFromLocal(l,r,{current,storage,locks,put});release();expect(await success).toBe('ok');
 expect(put).toHaveBeenCalledWith(next,1,expect.any(Function));expect(storage.setItem).not.toHaveBeenCalled();
});
