// Deterministic synthetic cross-language v2 replay fixture. No customer data.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {webcrypto,createHash} from 'node:crypto';
const dir=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../frontend/src/components');
const urls=new Map();
function moduleUrl(name){
 if(urls.has(name))return urls.get(name);
 let source=fs.readFileSync(path.join(dir,name+'.js'),'utf8');
 source=source.replace(/from\s+['"]\.\/([A-Za-z0-9_-]+)['"]/g,(_,dep)=>"from '"+moduleUrl(dep)+"'");
 const url='data:text/javascript;base64,'+Buffer.from(source).toString('base64');urls.set(name,url);return url;
}
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto});
const RealDate=Date,fixed='2026-12-29T12:00:00.000Z';
globalThis.Date=class extends RealDate{constructor(...args){super(...(args.length?args:[fixed]));}static now(){return RealDate.parse(fixed);}};
const m=await import(moduleUrl('dossierModel')),g=await import(moduleUrl('dependencyGraphModel')),h=await import(moduleUrl('contractMilestoneModel')),v=await import(moduleUrl('workspaceExtensionsModel'));
const actor='Arquitecta Núñez',at=()=>new Date().toISOString();
const sha=s=>createHash('sha256').update(s).digest('hex');
const act=(kind,payload,note='Declaración ñ: cotejo documental')=>({kind,payload,actor,note,at:at()});
const fields=(i,change)=>({...Object.fromEntries(m.editable.map(k=>[k,i[k]])),...change});
function review(d,id){
 const row=d.items.find(i=>i.id===id);d=m.editItem(d,id,fields(row,{owner:actor,revision:'A'}),actor,'Asignación');
 if(row.applicability==='conditional')d=m.transition(d,id,'applicable',actor,'Aplica');
 const data='Evidencia sintética '+id;d=m.attachEvidence(d,id,{name:id+'-ñ.pdf',sha256:sha(data),bytes:Buffer.byteLength(data),mime:'application/pdf',revision:'A',at:at()},actor);
 return m.transition(d,id,'reviewed',actor,'Cotejado');
}
let old=m.createDossier({id:'v2-legacy-project',name:'Proyecto Ñ antiguo'},actor);
old=review(review(old,'scope'),'register');
let retail=m.createDossier({id:'v2-retail-project',name:'Local Ñ nuevo',template:'cl_retail_exempt_5121',routeConfirmation:{confirmed:true,professional:actor,reference:'Acta DEMO ñ'}},'Registrador DEMO');
const [ra,rb]=retail.items.slice(0,2).map(i=>i.id);retail=review(review(retail,ra),rb);
let w=m.saveProject(m.saveProject(m.emptyWorkspace(),old),retail),body=v.optInWorkspaceV2(w,{acknowledged:true});
const append=(projectId,kind,payload)=>v.appendWorkspaceExtension(body,projectId,act(kind,payload));
body=await append(old.project.id,'graph_add',{downstream:'register',prerequisite:'scope'});
body=await append(old.project.id,'graph_confirm',{itemId:'register'});
body=await append(old.project.id,'milestone_add',{id:'m-old',name:'Hito emisión ñ',dueDate:'2027-01-15',contractRef:'Contrato DEMO ñ',itemIds:['register']});
body=await append(old.project.id,'milestone_append',{id:'m-old',kind:'readiness',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null});
old=m.transition(old,'register','submitted',actor,'Ingreso Ñ');w=m.saveProject(w,old);body=await v.updateWorkspaceV2Base(body,w);
body=await append(old.project.id,'milestone_append',{id:'m-old',kind:'submission',declaredDate:'2026-12-29',externalParty:'Mandante Ñ',reference:'Ingreso Ñ',receipt:null,decision:null});
const receiptBytes=Buffer.from('Acta Ñ sintética');
const receipt={sha256:sha(receiptBytes),name:'acta-Ñ.txt',bytes:receiptBytes.length,source:'file_hashed_in_browser'};
body=await append(old.project.id,'milestone_append',{id:'m-old',kind:'decision',declaredDate:'2026-12-29',externalParty:'Mandante Ñ',reference:'Acta Ñ',receipt,decision:'accepted'});
let legacyGraph=g.addDependency(g.createGraph(retail),retail,rb,ra,actor,'Dependencia declarada');
legacyGraph=await g.confirmDependencies(legacyGraph,retail,rb,actor,'Cotejo');
body=await append(retail.project.id,'graph_migrate',{legacyGraph});
let legacyRegister=h.createMilestoneRegister(retail);
legacyRegister=await h.addMilestone(legacyRegister,retail,{id:'m-retail',name:'Hito retail ñ',dueDate:'2027-02-01',contractRef:'Contrato retail',itemIds:[rb],actor,recordedAt:at(),note:'Alcance'});
legacyRegister=await h.appendMilestoneEvent(legacyRegister,retail,'m-retail',{kind:'readiness',actor,recordedAt:at(),note:'Cotejo',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null});
body=await append(retail.project.id,'milestones_migrate',{legacyRegister,witnesses:[{id:'m-retail',initialSeq:retail.history.length,eventSeqs:[retail.history.length]}]});
retail=m.editItem(retail,ra,fields(retail.items.find(i=>i.id===ra),{revision:'B'}),actor,'Nueva versión');w=m.saveProject(w,retail);body=await v.updateWorkspaceV2Base(body,w);
const raw=await v.exportWorkspaceV2(body),validated=await v.importWorkspaceVersioned(raw,{enableV2:true});
const historyChecks=[];
for(const d of body.workspace.projects)for(let seq=1;seq<=d.history.length;seq++){
 const state=m.dossierAtHistory(d,seq);historyChecks.push({projectId:d.project.id,seq,sha256:(await m.exportEnvelope(state)).sha256});
}
const readiness=[];
for(const x of validated.derived){
 const d=body.workspace.projects.find(d=>d.project.id===x.project.id);
 const rows=x.graph?(await g.deriveDependencies(x.graph,d,'2026-12-29')).rows.map(row=>({id:row.id,ready:row.ready,fingerprint:row.fingerprint,rootBlockers:row.rootBlockers})):[];
 readiness.push({project:x.project,graphRows:rows,milestoneFreshness:x.milestoneFreshness});
}
console.log(JSON.stringify({portableJson:raw,derived:validated.derived,historyChecks,readiness},null,2));
