import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import {createDossier,editProject,editItem,editable,evidenceMetadata,attachEvidence,transition,emptyWorkspace,saveProject,exportWorkspace,setProjectArchived} from './dossierModel';
import {createGraph,addDependency,confirmDependencies,deriveDependencies} from './dependencyGraphModel';
import {createMilestoneRegister,addMilestone,appendMilestoneEvent} from './contractMilestoneModel';
import {optInWorkspaceV2,appendWorkspaceExtension,validateWorkspaceV2,exportWorkspaceV2,importWorkspaceVersioned,updateWorkspaceV2Base,deleteWorkspaceV2Project,assertWorkspaceV2Forward,writeWorkspaceV2,V2_LOCAL_KEY} from './workspaceExtensionsModel';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const digest=v=>createHash('sha256').update(canonical(v)).digest('hex');
const now=()=>new Date().toISOString();
const act=(kind,payload)=>({kind,payload,actor:'Ana',note:'Declaración de prueba',at:now()});
const clone=v=>JSON.parse(JSON.stringify(v));
function fixture(d){
 const recorded=new Map([[d.history.length,d]]);
 return {remember(next){recorded.set(next.history.length,next);return next;},replayAt:(target,seq)=>recorded.get(seq)};
}
async function reviewed(d,id,remember){
 const item=d.items.find(i=>i.id===id);d=remember(editItem(d,id,{...Object.fromEntries(editable.map(k=>[k,item[k]])),revision:'A',owner:'Ana'},'Ana','Asignación'));
 d=remember(attachEvidence(d,id,await evidenceMetadata(new File([id],'archivo.pdf'),'A'),'Ana'));
 return remember(transition(d,id,'reviewed','Ana','Revisado'));
}
async function base(){
 let d=createDossier({id:'p1'});const f=fixture(d);d=await reviewed(d,'scope',f.remember);d=await reviewed(d,'register',f.remember);
 const w=saveProject(emptyWorkspace(),d);return {d,w,...f,options:{replayAt:f.replayAt}};
}
test('opt-in leaves v1 exactly unchanged; old portable import works; v2 does not silently strip extensions',async()=>{
 const {w}=await base();expect(()=>optInWorkspaceV2(w)).toThrow(/explícitamente/);
 const body=optInWorkspaceV2(w,{acknowledged:true});expect(body.workspace).toEqual(w);
 const old=await importWorkspaceVersioned(JSON.stringify(await exportWorkspace(w)));expect(old).toEqual({version:1,workspace:w});
 const raw=await exportWorkspaceV2(body);await expect(importWorkspaceVersioned(raw)).rejects.toThrow(/activación/);
 expect((await importWorkspaceVersioned(raw,{enableV2:true})).body).toEqual(body);
 await expect(importWorkspaceVersioned(raw.replace('"schema":','"schema":"wrong","schema":'),{enableV2:true})).rejects.toThrow();
});
test('graph replays with exact historical evidence and revokes downstream after source update; tampered anchor rejected',async()=>{
 let {d,w,remember,options}=await base();let body=optInWorkspaceV2(w,{acknowledged:true});
 body=await appendWorkspaceExtension(body,'p1',act('graph_add',{downstream:'register',prerequisite:'scope'}),options);
 body=await appendWorkspaceExtension(body,'p1',act('graph_confirm',{itemId:'register'}),options);
 let derived=(await validateWorkspaceV2(body,options)).derived[0].graph;
 expect((await deriveDependencies(derived,d)).ready).toBe(2);
 const before=clone(body);
 d=remember(attachEvidence(d,'scope',await evidenceMetadata(new File(['new'],'nuevo.pdf'),'A'),'Ana'));
 body=await updateWorkspaceV2Base(body,saveProject(body.workspace,d),options);
 derived=(await validateWorkspaceV2(body,options)).derived[0].graph;
 expect((await deriveDependencies(derived,d)).ready).toBe(0);
 expect(d.items.find(i=>i.id==='register').status).toBe('reviewed');
 expect((await validateWorkspaceV2(body)).derived).toEqual((await validateWorkspaceV2(body,options)).derived);
 const bad=clone(body),entry=bad.extensions[0],e=entry.events[1];e.dossierHistorySha256='a'.repeat(64);delete e.eventSha256;e.eventSha256=digest(e);entry.headSha256=e.eventSha256;
 await expect(validateWorkspaceV2(bad,options)).rejects.toThrow(/historial documental/);
 await expect(assertWorkspaceV2Forward(body,before,options)).rejects.toThrow(/divergente/);
});
test('legacy graph migration keeps original declaration as historical evidence only; no auto-ready',async()=>{
 const {d,w,options}=await base();let g=addDependency(createGraph(d),d,'register','scope','Ana','Relación');
 g=await confirmDependencies(g,d,'register','Ana','Revisión');
 let body=optInWorkspaceV2(w,{acknowledged:true});
 body=await appendWorkspaceExtension(body,'p1',act('graph_migrate',{legacyGraph:g}),options);
 const current=(await validateWorkspaceV2(body,options)).derived[0].graph;
 expect(body.extensions[0].events[0].payload.legacyGraph.confirmations).toHaveLength(1);expect(current.confirmations).toHaveLength(0);
 expect((await deriveDependencies(current,d)).ready).toBe(1);
});
test('milestone migration verifies every witness against actual base history and rejects rehashed unrelated snapshot',async()=>{
 const {d,w,options}=await base();let r=createMilestoneRegister(d);
 r=await addMilestone(r,d,{id:'m1',name:'Hito',dueDate:'2027-01-15',contractRef:'Contrato',itemIds:['register'],actor:'Ana',recordedAt:now(),note:'Alcance'});
 r=await appendMilestoneEvent(r,d,'m1',{kind:'readiness',actor:'Ana',recordedAt:now(),note:'Listo',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null});
 let body=optInWorkspaceV2(w,{acknowledged:true});const seq=d.history.length;
 await expect(appendWorkspaceExtension(body,'p1',act('milestones_migrate',{legacyRegister:r,witnesses:[{id:'m1',initialSeq:1,eventSeqs:[seq]}]}),options)).rejects.toThrow();
 body=await appendWorkspaceExtension(body,'p1',act('milestones_migrate',{legacyRegister:r,witnesses:[{id:'m1',initialSeq:seq,eventSeqs:[seq]}]}),options);
 expect((await validateWorkspaceV2(body,options)).derived[0].milestones).toEqual(r);
});
test('append milestones, reject divergent extension replacement; archive/restore preserve, deletion prunes; CAS checks exact prior',async()=>{
 let {d,w,remember,options}=await base(),body=optInWorkspaceV2(w,{acknowledged:true});
 const definition={id:'m2',name:'Hito',dueDate:'2027-01-15',contractRef:'Contrato',itemIds:['register']};
 body=await appendWorkspaceExtension(body,'p1',act('milestone_add',definition),options);
 const prior=body;
 body=await appendWorkspaceExtension(body,'p1',act('milestone_append',{id:'m2',kind:'readiness',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null}),options);
 expect((await validateWorkspaceV2(body,options)).derived[0].milestones.milestones[0].events).toHaveLength(1);
 await expect(assertWorkspaceV2Forward(body,prior,options)).rejects.toThrow(/extensión/);
 d=remember(setProjectArchived(d,true,'Ana','Archivo'));body=await updateWorkspaceV2Base(body,saveProject(body.workspace,d),options);
 await expect(appendWorkspaceExtension(body,'p1',act('milestone_add',{...definition,id:'m3'}),options)).rejects.toThrow(/archivado/);
 d=remember(setProjectArchived(d,false,'Ana','Reapertura'));body=await updateWorkspaceV2Base(body,saveProject(body.workspace,d),options);
 expect(body.extensions).toHaveLength(1);
 const store=new Map(),storage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v)};
 const raw=await writeWorkspaceV2(body,storage,null,options);expect(store.get(V2_LOCAL_KEY)).toBe(raw);
 await expect(writeWorkspaceV2(body,storage,null,options)).rejects.toThrow(/cambió/);
 const deleted=await deleteWorkspaceV2Project(body,'p1',d.project.name,options);
 expect(deleted.extensions).toEqual([]);expect(deleted.workspace.projects).toEqual([]);
 await expect(writeWorkspaceV2(deleted,storage,raw,options)).rejects.toThrow();
 await writeWorkspaceV2(deleted,storage,raw,{...options,deletedProject:{id:'p1',typedName:d.project.name}});
 expect((await importWorkspaceVersioned(store.get(V2_LOCAL_KEY),{...options,enableV2:true})).body).toEqual(deleted);
 const orphan={...body,workspace:deleted.workspace};await expect(validateWorkspaceV2(orphan,options)).rejects.toThrow();
});
test('same-time reopen/re-review cannot resurrect prior milestone readiness or authorize a new submission',async()=>{
 const RealDate=Date,fixed='2026-12-29T12:00:00.000Z';
 globalThis.Date=class extends RealDate{constructor(...args){super(...(args.length?args:[fixed]));}static now(){return RealDate.parse(fixed);}};
 try{
  let {d,w,remember,options}=await base(),v=optInWorkspaceV2(w,{acknowledged:true});
  v=await appendWorkspaceExtension(v,'p1',act('milestone_add',{id:'m3',name:'Hito',dueDate:'2027-01-15',contractRef:'Contrato',itemIds:['register']}),options);
  v=await appendWorkspaceExtension(v,'p1',act('milestone_append',{id:'m3',kind:'readiness',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null}),options);
  d=remember(transition(d,'register','reopen','Ana','Nueva revisión'));
  d=remember(transition(d,'register','reviewed','Ana','Revisado'));
  d=remember(transition(d,'register','submitted','Ana','Ingreso'));
  v=await updateWorkspaceV2Base(v,saveProject(v.workspace,d),options);
  const derived=(await validateWorkspaceV2(v)).derived[0];
  expect(derived.milestoneFreshness[0].readiness.historyCurrent).toBe(false);
  await expect(appendWorkspaceExtension(v,'p1',act('milestone_append',{id:'m3',kind:'submission',declaredDate:'2026-12-29',externalParty:'Mandante',reference:'Ingreso',receipt:null,decision:null}),options)).rejects.toThrow(/historia documental/);
 }finally{globalThis.Date=RealDate;}
});
test('metadata-only v2 rejects opaque URI data, reserved milestone IDs and unknown discard despite valid rehash',async()=>{
 const {w}=await base(),v=optInWorkspaceV2(w,{acknowledged:true});
 const def={id:'constructor',name:'Hito',dueDate:'2027-01-15',contractRef:'Contrato',itemIds:['register']};
 await expect(appendWorkspaceExtension(v,'p1',act('milestone_add',def))).rejects.toThrow();
 await expect(appendWorkspaceExtension(v,'p1',act('graph_discard',{itemId:'unknown'}))).rejects.toThrow(/archivado/);
 await expect(appendWorkspaceExtension(v,'p1',{...act('graph_add',{downstream:'register',prerequisite:'scope'}),note:'édata:text/plain,hello'})).rejects.toThrow();
 await expect(appendWorkspaceExtension(v,'p1',act('milestone_add',{...def,id:'m4',contractRef:'a'.repeat(260)}))).rejects.toThrow();
});
test('rehashed valid graph changes across excessive distinct history anchors fail closed before unbounded replay',async()=>{
 let d=createDossier({id:'budget',name:'Historial largo'}),events=[],previousEventSha256=null;
 for(let i=0;i<129;i++){
  d=editProject(d,{name:'Historial '+i,code:'',owner:'',dueDate:''},'Ana','Cambio');
  const e={seq:i+1,dossierSeq:d.history.length,dossierHistorySha256:digest(d.history),kind:i%2===0?'graph_add':'graph_remove',actor:'Ana',at:now(),note:'Relación',payload:{downstream:'register',prerequisite:'scope'},previousEventSha256};
  e.eventSha256=digest(e);previousEventSha256=e.eventSha256;events.push(e);
 }
 const body={...optInWorkspaceV2(saveProject(emptyWorkspace(),d),{acknowledged:true}),extensions:[{project:{id:d.project.id,createdAt:d.project.createdAt},events,headSha256:previousEventSha256}]};
 await expect(validateWorkspaceV2(body)).rejects.toThrow(/Presupuesto de replay histórico/);
});
test('identical inner event hash on different milestones cannot overwrite earlier stale history anchor',async()=>{
 const RealDate=Date,fixed='2026-12-29T12:00:00.000Z';
 globalThis.Date=class extends RealDate{constructor(...args){super(...(args.length?args:[fixed]));}static now(){return RealDate.parse(fixed);}};
 try{
  let {d,w,remember,options}=await base(),v=optInWorkspaceV2(w,{acknowledged:true});
  const def={name:'Hito',dueDate:'2027-01-15',contractRef:'Contrato',itemIds:['register']},readiness={kind:'readiness',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null};
  v=await appendWorkspaceExtension(v,'p1',act('milestone_add',{id:'first',...def}),options);
  v=await appendWorkspaceExtension(v,'p1',act('milestone_append',{id:'first',...readiness}),options);
  const firstSeq=d.history.length;
  d=remember(transition(d,'register','reopen','Ana','Reapertura'));
  d=remember(transition(d,'register','reviewed','Ana','Revisado'));
  v=await updateWorkspaceV2Base(v,saveProject(v.workspace,d),options);
  v=await appendWorkspaceExtension(v,'p1',act('milestone_add',{id:'second',...def}),options);
  v=await appendWorkspaceExtension(v,'p1',act('milestone_append',{id:'second',...readiness}),options);
  const result=(await validateWorkspaceV2(v)).derived[0],a=result.milestones.milestones[0],b=result.milestones.milestones[1];
  expect(a.events[0].eventSha256).toBe(b.events[0].eventSha256);
  expect(result.milestoneFreshness).toEqual([{id:'first',readiness:{anchorSeq:firstSeq,historyCurrent:false},submission:null,decision:null},{id:'second',readiness:{anchorSeq:d.history.length,historyCurrent:true},submission:null,decision:null}]);
 }finally{globalThis.Date=RealDate;}
});

test('imported delta receipt exact raw metadata replays identically in V1 and V2 as received only',async()=>{
 const {raw,inspection}=require('./__fixtures__/imported-order-delta-receipt.json');
 let d=createDossier({id:'imported-delta-test',template:'bounded_change'}),i=d.items.find(x=>x.applicability==='conditional');
 d=editItem(d,i.id,{...Object.fromEntries(editable.map(k=>[k,i[k]])),revision:'R-user-chosen',owner:'Ana'},'Ana','Revisión elegida explícitamente');
 const w=saveProject(emptyWorkspace(),d),v2=optInWorkspaceV2(w,{acknowledged:true});
 const meta=await evidenceMetadata(new File([raw],'recibo-delta-orden-importada.json',{type:'application/json'}),'R-user-chosen');expect(meta.sha256).toBe(inspection.file_sha256);
 const next=attachEvidence(d,i.id,meta,'Ana'),nextW=saveProject(w,next),nextV2=await updateWorkspaceV2Base(v2,nextW);
 const old=await importWorkspaceVersioned(JSON.stringify(await exportWorkspace(nextW))),latest=await importWorkspaceVersioned(await exportWorkspaceV2(nextV2),{enableV2:true});
 expect(old.workspace).toEqual(latest.body.workspace);const attached=latest.body.workspace.projects[0].items.find(x=>x.id===i.id);
 expect(attached.status).toBe('received');expect(attached.applicabilityDecision).toBeNull();expect(attached.review).toBeNull();expect(attached.submission).toBeNull();expect(attached.evidence).toEqual([meta]);expect(latest.body.workspace.projects[0].history.at(-1).type).toBe('evidence_attached');
 expect(JSON.stringify(latest.body)).not.toContain('imported-draft-order-delta-receipt/v1');
 // A changed revision never migrates the old evidence; a new explicit
 // attachment after destination acknowledgement remains metadata-only.
 const moved=editItem(next,i.id,{...Object.fromEntries(editable.map(k=>[k,attached[k]])),revision:'C'},'Ana','Nueva revisión elegida');
 expect(()=>attachEvidence(moved,i.id,meta,'Ana')).toThrow(/Revisión cambió/);
 const currentMeta=await evidenceMetadata(new File([raw],'recibo-delta-orden-importada.json',{type:'application/json'}),'C');
 const again=attachEvidence(moved,i.id,currentMeta,'Ana'),againW=saveProject(nextW,again),againV2=await updateWorkspaceV2Base(nextV2,againW);
 const final1=await importWorkspaceVersioned(JSON.stringify(await exportWorkspace(againW))),final2=await importWorkspaceVersioned(await exportWorkspaceV2(againV2),{enableV2:true});
 expect(final2.body.workspace).toEqual(final1.workspace);const result=final2.body.workspace.projects[0].items.find(x=>x.id===i.id);
 expect(result.evidence).toEqual([meta,currentMeta]);expect(result.status).toBe('received');expect(result.applicabilityDecision).toBeNull();expect(result.review).toBeNull();expect(result.submission).toBeNull();expect(result.evidence[0].revision).toBe('R-user-chosen');expect(result.evidence[1].revision).toBe('C');
 expect(JSON.stringify(final2.body)).not.toContain('imported-draft-order-delta-receipt/v1');
});

test('mixed historical review receipt exact metadata V1/V2 replay never promotes scope or approval',async()=>{
 const {raw,inspection}=require('./__fixtures__/mixed-historical-current-review-receipt.json');let d=createDossier({id:'mixed-historical-review-test',template:'bounded_change'}),i=d.items.find(x=>x.applicability==='conditional');
 d=editItem(d,i.id,{...Object.fromEntries(editable.map(k=>[k,i[k]])),revision:'R-chosen',owner:'Ana'},'Ana','Revisión declarada');const w=saveProject(emptyWorkspace(),d),v2=optInWorkspaceV2(w,{acknowledged:true});
 const meta=await evidenceMetadata(new File([raw],'review-receipt.json',{type:'application/json'}),'R-chosen');expect(meta.sha256).toBe(inspection.file_sha256);const next=attachEvidence(d,i.id,meta,'Ana'),nextW=saveProject(w,next),nextV2=await updateWorkspaceV2Base(v2,nextW);
 const old=await importWorkspaceVersioned(JSON.stringify(await exportWorkspace(nextW))),latest=await importWorkspaceVersioned(await exportWorkspaceV2(nextV2),{enableV2:true});expect(old.workspace).toEqual(latest.body.workspace);const result=latest.body.workspace.projects[0].items.find(x=>x.id===i.id);expect(result.status).toBe('received');expect(result.applicabilityDecision).toBeNull();expect(result.review).toBeNull();expect(result.submission).toBeNull();expect(result.evidence).toEqual([meta]);expect(JSON.stringify(latest.body)).not.toContain('mixed-native-historical-current-review-receipt/v1');
});
