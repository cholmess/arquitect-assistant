import {webcrypto} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import * as model from './dossierModel';

beforeAll(()=>{
 Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
 Object.defineProperty(globalThis,'TextEncoder',{value:NodeTextEncoder,configurable:true});
});
const base=()=>model.createDossier({id:'project-a',name:'Demo',owner:'Architect',dueDate:'2027-01-01'},'actor');
const clone=value=>JSON.parse(JSON.stringify(value));
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
async function forge(d){
 const body={schema:model.SCHEMA,dossier:d};
 const sha256=await model.sha256Bytes(new TextEncoder().encode(canonical(body)));
 return JSON.stringify({...body,sha256});
}
function itemFields(d,id,overrides={}){
 const i=d.items.find(v=>v.id===id);
 return {...Object.fromEntries(model.editable.map(k=>[k,i[k]])),...overrides};
}
function evidence(revision='A',bytes=20,sha256='a'.repeat(64)){
 return {name:'plan.pdf',sha256,bytes,mime:'application/pdf',revision,at:new Date().toISOString()};
}
function storage(){
 let raw=null;
 return {getItem:()=>raw,setItem:(_,v)=>{raw=v;},removeItem:()=>{raw=null;}};
}

test.each([
 ['omit template row',d=>{d.items=d.items.filter(i=>i.id!=='register');}],
 ['relabel template archived',d=>{const i=d.items.find(i=>i.id==='register');i.custom=true;i.archived={actor:'fake',at:d.project.createdAt,reason:'hide'};}],
 ['unrecorded N/A',d=>{const i=d.items.find(i=>i.id==='register');i.status='not_applicable';i.na={actor:'fake',at:d.project.createdAt,reason:'exclude'};}],
 ['unrecorded owner',d=>{d.project.owner='different';}],
 ['active discipline omitted',d=>{d.activeDisciplines=[];}],
 ['history retyped',d=>{d.history[0].type='project_edited';}],
])('rejects rehashed %s',async(_,tamper)=>{
 const d=clone(base());tamper(d);
 await expect(model.importEnvelope(await forge(d))).rejects.toThrow(/Historial|plantilla|Proyecto/);
});

test('legitimate event lifecycle replays, export preserves state and decisions',async()=>{
 let d=base();
 d=model.editProject(d,{name:'Updated',code:'P01',owner:'Architect',dueDate:'2027-01-02'},'actor','new title');
 d=model.addDiscipline(d,'electricity','actor');
 d=model.editItem(d,'scope',itemFields(d,'scope',{owner:'Architect',role:'Lead',revision:'A'}),'actor','assigned');
 d=model.attachEvidence(d,'scope',evidence(),'actor');
 d=model.transition(d,'scope','reviewed','actor','document read');
 d=model.transition(d,'scope','submitted','actor','submission reference');
 d=model.transition(d,'scope','reopen','actor','reopened');
 d=model.transition(d,'scope','review_required','actor','pending correction');
 d=model.transition(d,'scope','not_applicable','actor','scope changed');
 d=model.addItem(d,itemFields(d,'scope',{title:'Custom'}),'actor');
 const id=d.items.at(-1).id;
 d=model.archiveItem(d,id,'actor','withdrawn custom item');
 d=model.setProjectArchived(d,true,'actor','retired');
 expect(()=>model.editItem(d,'scope',itemFields(d,'scope'),'actor','bad')).toThrow(/archivado/);
 d=model.setProjectArchived(d,false,'actor','restored');
 expect(await model.importEnvelope(JSON.stringify(await model.exportEnvelope(d)))).toEqual(d);
 let w=model.saveProject(model.emptyWorkspace(),d);
 w=model.saveProject(w,model.createDossier({id:'project-b',name:'Second'}));
 expect(await model.importWorkspace(JSON.stringify(await model.exportWorkspace(w)))).toEqual(w);
});

test('rejects unrecorded decision even with matching current evidence hashes',async()=>{
 let d=base();
 d=model.editItem(d,'scope',itemFields(d,'scope',{owner:'Architect',revision:'A'}),'actor','assigned');
 d=model.attachEvidence(d,'scope',evidence(),'actor');
 const altered=clone(d),i=altered.items[0];
 i.status='reviewed';i.review={actor:'fake',at:d.project.updatedAt,note:'forged',revision:'A',hashes:['a'.repeat(64)]};
 await expect(model.importEnvelope(await forge(altered))).rejects.toThrow(/Historial/);
});

test('strict duplicate keys, reserved identifiers and hidden text rejected',async()=>{
 const d=base(),text=await forge(d);
 await expect(model.importEnvelope(text.replace('{"schema":','{"schema":"wrong","schema":'))).rejects.toThrow(/duplicada/);
 await expect(model.importEnvelope(text.replace('{"schema":','{"s\\u0063hema":"wrong","schema":'))).rejects.toThrow(/duplicada/);
 await expect(model.importEnvelope('{"__proto__":{},"schema":"x"}')).rejects.toThrow(/Clave JSON/);
 expect(()=>model.createDossier({id:'__proto__',name:'Demo'})).toThrow();
 expect(()=>model.createDossier({id:'constructor',name:'Demo'})).toThrow();
 expect(()=>model.createDossier({id:'safe',name:'Demo\u202Ehidden'})).toThrow();
 expect(()=>model.createDossier({id:'safe',name:'\uFEFFhidden'})).toThrow();
 await expect(model.importEnvelope('['.repeat(50)+']'.repeat(50))).rejects.toThrow(/profunda/);
});

test('empty or dishonest file evidence cannot support review',async()=>{
 let d=base();d=model.editItem(d,'scope',itemFields(d,'scope',{owner:'Architect',revision:'A'}),'actor','assigned');
 expect(()=>model.attachEvidence(d,'scope',evidence('A',0),'actor')).toThrow(/Evidencia/);
 expect(()=>model.attachEvidence(d,'scope',evidence('A',10,'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),'actor')).toThrow(/Evidencia/);
 await expect(model.evidenceMetadata({size:1,name:'x.pdf',type:'application/pdf',arrayBuffer:async()=>new ArrayBuffer(0)},'A')).rejects.toThrow(/tamaño/);
 expect(()=>model.transition(d,'scope','reviewed','actor','bad')).toThrow(/evidencia/);
});

test('stale project snapshots and local tab writes fail without mutating stored workspace',()=>{
 const d=base(),empty=model.emptyWorkspace(),w=model.saveProject(empty,d),s=storage();
 model.writeLocalWorkspace(w,s,empty);
 const updated=model.editProject(d,{name:'New',code:'',owner:'Architect',dueDate:''},'actor','update');
 const w2=model.saveProject(w,updated);
 model.writeLocalWorkspace(w2,s,w);
 expect(()=>model.writeLocalWorkspace(w,s,w)).toThrow(/cambió/);
 expect(()=>model.writeLocalWorkspace(w,s)).toThrow(/ya existe/);
 expect(model.readLocalWorkspace(s)).toEqual(w2);
 expect(()=>model.saveProject(w2,d)).toThrow(/más reciente/);
 expect(model.saveProject(w2,d,{replaceExisting:true}).projects[0]).toEqual(d);
 s.removeItem();
 expect(()=>model.writeLocalWorkspace(w2,s,w)).toThrow(/eliminada/);
});

test('archive/delete confirmation and N/A counts partition active denominator',()=>{
 let d=base();
 const required=d.items.filter(i=>i.required),optional=d.items.filter(i=>!i.required);
 for(const i of [...required,...optional])d=model.transition(d,i.id,'not_applicable','actor','excluded after review');
 let s=model.stats(d.items);
 expect(s.required).toBe(0);expect(s.reviewed).toBe(0);expect(s.submitted).toBe(0);
 expect(s.total).toBe(s.required+s.optional+s.notApplicable);
 let w=model.saveProject(model.emptyWorkspace(),d);
 expect(()=>model.deleteProject(w,d.project.id,'wrong')).toThrow(/nombre exacto/);
 expect(model.deleteProject(w,d.project.id,d.project.name).projects).toHaveLength(0);
 expect(()=>model.archiveItem(d,'scope','actor','hide')).toThrow(/plantilla/);
});

test('conditional applicability is explicit, not inferred from files or status, and reopens pending',async()=>{
 let d=model.createDossier({id:'dom1',name:'Permit',template:'cl_dom_obra_nueva'});
 const id='structural';
 expect(d.items.find(i=>i.id===id).applicabilityDecision).toBeNull();
 const initial=model.stats(d.items);
 d=model.editItem(d,id,itemFields(d,id,{owner:'Professional',revision:'A'}),'actor','assign');
 d=model.attachEvidence(d,id,evidence(),'actor');
 expect(model.stats(d.items).required).toBe(initial.required);
 expect(model.stats(d.items).pendingApplicability).toBe(initial.pendingApplicability);
 expect(model.stats(d.items).blocked).toBe(initial.blocked); // received but applicability is still a blocker
 expect(()=>model.transition(d,id,'reviewed','actor','not confirmed')).toThrow(/aplicabilidad/);
 d=model.transition(d,id,'applicable','actor','confirmed scope');
 expect(model.stats(d.items).pendingApplicability).toBe(initial.pendingApplicability-1);
 expect(model.stats(d.items).blocked).toBe(initial.blocked-1);
 d=model.transition(d,id,'reviewed','actor','checked');
 d=model.transition(d,id,'submitted','actor','receipt');
 d=model.transition(d,id,'not_applicable','actor','scope changed');
 expect(model.stats(d.items).required).toBe(initial.required-1);
 expect(()=>model.attachEvidence(d,id,evidence('A',30,'b'.repeat(64)),'actor')).toThrow(/Reabre/);
 d=model.transition(d,id,'reopen','actor','scope reconsidered');
 expect(model.stats(d.items).required).toBe(initial.required);
 expect(model.stats(d.items).pendingApplicability).toBe(initial.pendingApplicability);
 expect(()=>model.transition(d,id,'reviewed','actor','old confirmation invalid')).toThrow(/aplicabilidad/);
 d=model.transition(d,id,'applicable','actor','confirmed again');
 const forged=clone(d);forged.items.find(i=>i.id===id).applicabilityDecision.reason='silently changed';
 await expect(model.importEnvelope(await forge(forged))).rejects.toThrow(/Historial/);
 expect(await model.importEnvelope(JSON.stringify(await model.exportEnvelope(d)))).toEqual(d);
});
