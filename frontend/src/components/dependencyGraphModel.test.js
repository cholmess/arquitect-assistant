import {createDossier,editItem,editable,addItem,archiveItem,evidenceMetadata,attachEvidence,transition} from './dossierModel';
import {createGraph,addDependency,removeDependency,deriveDependencies,confirmDependencies,exportGraph,importGraph} from './dependencyGraphModel';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const fields=(i,override={})=>({...Object.fromEntries(editable.map(k=>[k,i[k]])),...override});
const get=(r,id)=>r.rows.find(x=>x.id===id);
const edge=(g,d,to,from)=>addDependency(g,d,to,from,'Ana','Dependencia declarada');
const confirm=(g,d,i)=>confirmDependencies(g,d,i,'Ana','Revisé versiones vigentes');
async function reviewed(d,i,due=''){
 const item=d.items.find(x=>x.id===i);
 d=editItem(d,i,fields(item,{revision:'A',owner:'Ana',dueDate:due}),'Ana','Asignación');
 if(item.applicability==='conditional')d=transition(d,i,'applicable','Ana','Corresponde');
 const e=await evidenceMetadata(new File([i],'archivo.pdf',{type:'application/pdf'}),'A');
 return transition(attachEvidence(d,i,e,'Ana'),i,'reviewed','Ana','Revisado');
}
test('transitive dependencies revoke readiness without modifying historical dossier review',async()=>{
 let d=createDossier({id:'p1',name:'Proyecto'});
 const ids=d.items.slice(0,3).map(i=>i.id);const [a,b,c]=ids;
 for(const i of ids)d=await reviewed(d,i,i===a?'2027-01-03':'2027-01-02');
 let g=edge(edge(createGraph(d),d,b,a),d,c,b);
 let r=await deriveDependencies(g,d,'2027-01-01');
 expect(get(r,a).ready).toBe(true);expect(get(r,b).canConfirm).toBe(true);expect(get(r,c).upstreamBlockers).toEqual([b]);expect(r.dateConflicts).toHaveLength(1);
 await expect(confirm(g,d,c)).rejects.toThrow();
 g=await confirm(g,d,b);g=await confirm(g,d,c);expect((await deriveDependencies(g,d)).ready).toBe(3);
 const prior=d.items.find(i=>i.id===c).review;
 d=attachEvidence(d,a,await evidenceMetadata(new File(['changed'],'nuevo.pdf'),'A'),'Ana');
 r=await deriveDependencies(g,d);expect(get(r,a).ready).toBe(false);expect(get(r,c).rootBlockers).toEqual([a]);expect(get(r,c).confirmationCurrent).toBe(false);expect(d.items.find(i=>i.id===c).review).toEqual(prior);
 d=transition(d,a,'reviewed','Ana','Nueva evidencia');r=await deriveDependencies(g,d);expect(get(r,b).canConfirm).toBe(true);expect(get(r,c).ready).toBe(false);
 g=await confirm(g,d,b);g=await confirm(g,d,c);expect((await deriveDependencies(g,d)).ready).toBe(3);
});
test('cycle, self, duplicate and unknown rejected; graph scope reversion cannot revive declaration',async()=>{
 let d=createDossier({id:'p2'});const [a,b,c]=d.items.slice(0,3).map(i=>i.id);
 for(const i of [a,b,c])d=await reviewed(d,i);
 let g=edge(createGraph(d),d,b,a);
 expect(()=>edge(g,d,a,a)).toThrow();expect(()=>edge(g,d,b,a)).toThrow();expect(()=>edge(g,d,a,b)).toThrow();expect(()=>edge(g,d,b,'unknown')).toThrow();
 g=await confirm(g,d,b);g=edge(g,d,b,c);g=removeDependency(g,d,b,c,'Ana','Retiro explícito');
 expect(get(await deriveDependencies(g,d),b).confirmationCurrent).toBe(false);
 g=removeDependency(g,d,b,a,'Ana','Retiro final');expect(get(await deriveDependencies(g,d),b).canConfirm).toBe(true);
});
test('project binding, canonical import integrity and stale snapshot still historical',async()=>{
 let d=createDossier({id:'p3'});const [a,b]=d.items.slice(0,2).map(i=>i.id);
 d=await reviewed(await reviewed(d,a),b);
 let g=await confirm(edge(createGraph(d),d,b,a),d,b);
 const text=await exportGraph(g,d);expect(await importGraph(text,d)).toEqual(g);
 await expect(importGraph(text,createDossier({id:'other'}))).rejects.toThrow();
 await expect(importGraph(text.replace('"schema":','"schema":"wrong","schema":'),d)).rejects.toThrow();
 d=transition(d,a,'reopen','Ana','Revisión posterior');
 g=await importGraph(text,d);expect(get(await deriveDependencies(g,d),b).ready).toBe(false);
});
test('pending applicability and archived prerequisites block, N/A requires explicit rationale',async()=>{
 let d=createDossier({id:'p4'});const conditional=d.items.find(i=>i.applicability==='conditional').id,child=d.items[0].id;
 d=await reviewed(d,child);let g=edge(createGraph(d),d,child,conditional);
 expect(get(await deriveDependencies(g,d),conditional).ownBlock).toMatch(/Aplicabilidad/);
 d=transition(d,conditional,'not_applicable','Ana','Fuera de alcance');
 expect(get(await deriveDependencies(g,d),child).canConfirm).toBe(true);
 g=await confirm(g,d,child);expect(get(await deriveDependencies(g,d),child).ready).toBe(true);
 d=addItem(d,fields(d.items[0],{title:'Custom'}),'Ana');const custom=d.items[d.items.length-1].id;
 g=edge(g,d,child,custom);d=archiveItem(d,custom,'Ana','Fuera del registro');
 expect(get(await deriveDependencies(g,d),child).upstreamBlockers).toContain(custom);
 const text=await exportGraph(g,d);await expect(importGraph(text,d)).rejects.toThrow(/archivado/);
});
