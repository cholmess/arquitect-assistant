import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import {createDossier,emptyWorkspace,saveProject,writeLocalWorkspace,LOCAL_KEY,editProject,editItem,editable,attachEvidence,transition} from './dossierModel';
import {createMilestoneRegister,addMilestone,appendMilestoneEvent,milestoneSessionAnchor} from './contractMilestoneModel';
import {optInWorkspaceV2,V2_LOCAL_KEY,updateWorkspaceV2Base,deleteWorkspaceV2Project} from './workspaceExtensionsModel';
import {activateLocalV2,saveLocalV2,readLocalV2,resolveMilestoneWitnesses,prepareLocalV2Migration,V2_LOCK} from './workspaceV2Storage';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const fake=()=>{const map=new Map(),storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v)},locks={request:jest.fn((name,opt,fn)=>fn())};return {storage,locks,map};};
test('explicit v2 lock protects both migration bases, remains independent from v1 and fails closed without lock',async()=>{
 const {storage,locks}=fake(),d=createDossier({id:'p1'}),w=saveProject(emptyWorkspace(),d);writeLocalWorkspace(w,storage,null);
 const legacy=storage.getItem(LOCAL_KEY),body=optInWorkspaceV2(w,{acknowledged:true});
 await expect(activateLocalV2(body,legacy,{storage,locks:{}})).rejects.toThrow(/Web Locks/);
 expect(storage.getItem(V2_LOCAL_KEY)).toBeNull();
 storage.setItem(LOCAL_KEY,legacy+' ');
 await expect(activateLocalV2(body,legacy,{storage,locks})).rejects.toThrow(/v1 cambió/);
 storage.setItem(LOCAL_KEY,legacy);
 const saved=await activateLocalV2(body,legacy,{storage,locks});expect(locks.request).toHaveBeenCalledWith(V2_LOCK,{mode:'exclusive'},expect.any(Function));
 expect(storage.getItem(LOCAL_KEY)).toBe(legacy);expect((await readLocalV2(storage)).body).toEqual(body);
 const changed=editProject(d,{name:'Nuevo',code:'',owner:'',dueDate:''},'Ana','Cambio'),next=await updateWorkspaceV2Base(body,saveProject(w,changed));
 const after=await saveLocalV2(next,saved.raw,{storage,locks});expect(storage.getItem(LOCAL_KEY)).toBe(legacy);
 await expect(saveLocalV2(body,saved.raw,{storage,locks})).rejects.toThrow();expect(storage.getItem(V2_LOCAL_KEY)).toBe(after.raw);
 const deleted=await deleteWorkspaceV2Project(next,'p1',changed.project.name);await saveLocalV2(deleted,after.raw,{storage,locks,deletedProject:{id:'p1',typedName:changed.project.name}});
 expect((await readLocalV2(storage)).body.workspace.projects).toEqual([]);expect(storage.getItem(LOCAL_KEY)).toBe(legacy);
});
test('legacy milestone witness ambiguity is not silently promoted; full backup retains exact metadata',async()=>{
 const RealDate=Date,fixed='2026-12-29T12:00:00.000Z';
 globalThis.Date=class extends RealDate{constructor(...a){super(...(a.length?a:[fixed]));}static now(){return RealDate.parse(fixed);}};
 try{
  let d=createDossier({id:'p2'});const i=d.items.find(x=>x.id==='register');
  d=editItem(d,i.id,{...Object.fromEntries(editable.map(k=>[k,i[k]])),revision:'A',owner:'Ana'},'Ana','Asignación');
  d=attachEvidence(d,i.id,{name:'registro.csv',sha256:'a'.repeat(64),bytes:1,mime:'text/csv',revision:'A',at:fixed},'Ana');d=transition(d,i.id,'reviewed','Ana','Cotejo');
  let r=await addMilestone(createMilestoneRegister(d),d,{id:'m1',name:'Hito',dueDate:'2027-01-15',contractRef:'Contrato',itemIds:[i.id],actor:'Ana',recordedAt:fixed,note:'Alcance'});
  const initialAnchor=await milestoneSessionAnchor(d,'m1',{eventSha256:r.milestones[0].initialSnapshot.snapshotSha256,snapshot:r.milestones[0].initialSnapshot});
  r=await appendMilestoneEvent(r,d,'m1',{kind:'readiness',actor:'Ana',recordedAt:fixed,note:'Cotejo',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null});
  const eventAnchor=await milestoneSessionAnchor(d,'m1',r.milestones[0].events[0]);
  const known={'m1|initial':{seq:initialAnchor.seq,historySha256:initialAnchor.historySha256},[eventAnchor.key]:{seq:eventAnchor.seq,historySha256:eventAnchor.historySha256}};
  d=transition(d,i.id,'reopen','Ana','Reapertura');d=transition(d,i.id,'reviewed','Ana','Cotejo');
  await expect(resolveMilestoneWitnesses(r,d)).rejects.toThrow(/testigo único/);
  expect(await resolveMilestoneWitnesses(r,d,known)).toEqual([{id:'m1',initialSeq:initialAnchor.seq,eventSeqs:[eventAnchor.seq]}]);
  const w=saveProject(emptyWorkspace(),d),result=await prepareLocalV2Migration(w,new Map(),new Map([[d.project.id+'|'+d.project.createdAt,r]]),'Ana');
  expect(result.unmigrated).toHaveLength(1);expect(result.body.extensions).toEqual([]);expect(result.backup.milestones[0].envelope.register).toEqual(r);expect(result.backup.base.workspace).toEqual(w);
 }finally{globalThis.Date=RealDate;}
});
test('v2 read rejects corrupt raw while preserving both local keys',async()=>{
 const {storage}=fake();storage.setItem(V2_LOCAL_KEY,'bad');storage.setItem(LOCAL_KEY,'legacy');
 await expect(readLocalV2(storage)).rejects.toThrow();expect(storage.getItem(V2_LOCAL_KEY)).toBe('bad');expect(storage.getItem(LOCAL_KEY)).toBe('legacy');
});
test('activation rechecks exact v1 raw immediately before write and cancellation guard prevents stale publish',async()=>{
 const {storage,locks}=fake(),w=saveProject(emptyWorkspace(),createDossier({id:'race'}));writeLocalWorkspace(w,storage,null);
 const legacy=storage.getItem(LOCAL_KEY),body=optInWorkspaceV2(w,{acknowledged:true});let checks=0;
 await expect(activateLocalV2(body,legacy,{storage,locks,beforeWrite:()=>{if(++checks===2)storage.setItem(LOCAL_KEY,legacy+' ');}})).rejects.toThrow(/v1 cambió/);
 expect(storage.getItem(V2_LOCAL_KEY)).toBeNull();storage.setItem(LOCAL_KEY,legacy);
 const saved=await activateLocalV2(body,legacy,{storage,locks});
 await expect(saveLocalV2(body,saved.raw,{storage,locks,beforeWrite:()=>{throw new Error('cancelado');}})).rejects.toThrow(/cancelado/);
 expect(storage.getItem(V2_LOCAL_KEY)).toBe(saved.raw);
});
