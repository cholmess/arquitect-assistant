import {deriveWorkPlan} from './projectWorkPlan';
import {createDossier,editItem,transition,attachEvidence,setProjectArchived,editable,archiveItem,addItem} from './dossierModel';

const actor='DEMO coordinador',asOf='2027-01-05';
const make=()=>createDossier({id:'bounded-demo',name:'Cambio DEMO',template:'bounded_change'});
const item=(d,id)=>d.items.find(i=>i.id===id);
function edit(d,id,patch){
 const i=item(d,id);
 return editItem(d,id,{...Object.fromEntries(editable.map(k=>[k,i[k]])),...patch},actor,'Declaración ficticia');
}
const metadata=(id,revision='R1')=>({name:id+'.json',bytes:10,sha256:'a'.repeat(64),mime:'application/json',revision,at:'2027-01-05T00:00:00.000Z'});
function review(d,id,meta=metadata(id)){
 d=edit(d,id,{owner:actor,revision:meta.revision});
 if(item(d,id).applicability==='conditional')d=transition(d,id,'applicable',actor,'Aplica según alcance declarado');
 d=attachEvidence(d,id,meta,actor);
 return transition(d,id,'reviewed',actor,'Revisión documental declarada');
}
const session=(d,entries={})=>({session:{kind:'project',key:d.project.id+'|'+d.project.createdAt},entries});
const row=(p,id)=>p.rows.find(r=>r.id===id);

test('template plan names exact human scope, then applicability, then supported tool; never changes dossier',()=>{
 let d=make();const initial=JSON.stringify(d);
 let p=deriveWorkPlan(d,asOf);expect(p.next.itemId).toBe('change_scope');expect(p.next.action.kind).toBe('item');
 expect(p.summary.blockers).toBe(6);expect(p.summary.pendingRequiredApplicability).toBe(3);expect(JSON.stringify(d)).toBe(initial);
 d=review(d,'change_scope');expect(deriveWorkPlan(d,asOf).next.itemId).toBe('source_register');
 d=review(d,'source_register');expect(deriveWorkPlan(d,asOf).next.itemId).toBe('tabular_closure');
 expect(deriveWorkPlan(d,asOf).next.status).toBe('Aplicabilidad pendiente');
 for(const id of ['tabular_closure','title_gate','change_dossier'])d=transition(d,id,'applicable',actor,'Alcance ficticio');
 p=deriveWorkPlan(d,asOf);expect(p.next.action.path).toBe('/cierre-cambios');expect(p.next.state).toBe('tool');expect(p.inSession).toBe(false);
 expect(item(d,'tabular_closure').status).toBe('missing');
});

test('exact session receipt is evidence only; stale identity, revision, demo, archive or read-only cannot transfer it',()=>{
 let d=make();const meta=metadata('closure');
 d=edit(d,'tabular_closure',{owner:actor,revision:'R1'});
 d=transition(d,'tabular_closure','applicable',actor,'Aplica');
 const entry={name:meta.name,sha256:meta.sha256,bytes:meta.bytes},s=session(d,{closure:entry});
 let p=deriveWorkPlan(d,asOf,s);expect(p.inSession).toBe(true);expect(row(p,'tabular_closure').state).toBe('human');expect(row(p,'tabular_closure').sessionEvidence).toMatch(/no está vinculado/);
 d=attachEvidence(d,'tabular_closure',meta,actor);
 p=deriveWorkPlan(d,asOf,s);expect(row(p,'tabular_closure').sessionEvidence).toMatch(/Coincide/);expect(row(p,'tabular_closure').state).toBe('human');
 expect(item(d,'tabular_closure').review).toBeNull();
 d=edit(d,'tabular_closure',{revision:'R2'});p=deriveWorkPlan(d,asOf,s);expect(row(p,'tabular_closure').sessionEvidence).toMatch(/no está vinculado/);
 for(const state of [{...s,session:{...s.session,key:'otro|'+d.project.createdAt}},{...s,session:{...s.session,kind:'demo'}}])expect(deriveWorkPlan(d,asOf,state).entriesCount).toBe(0);
 const archived=setProjectArchived(d,true,actor,'Archivo ficticio');expect(deriveWorkPlan(archived,asOf,s)).toMatchObject({inSession:false,entriesCount:0,next:null,archived:true});
 expect(deriveWorkPlan(d,asOf,s,{readOnly:true})).toMatchObject({inSession:false,entriesCount:0,next:null,readOnly:true});
});

test('modified scope, explicit N/A, incompatible ledger and blocked receipt never imply plan completion',()=>{
 let d=make();d=transition(d,'change_scope','not_applicable',actor,'Declaración de alcance');
 let p=deriveWorkPlan(d,asOf);expect(p.scopeChanged).toBe(true);expect(p.next.itemId).toBe('change_scope');
 d=make();d=edit(d,'source_register',{description:'Otro alcance explícitamente declarado'});p=deriveWorkPlan(d,asOf);expect(p.next.itemId).toBe('source_register');expect(p.next.state).toBe('scope_changed');
 d=make();d=transition(d,'tabular_closure','not_applicable',actor,'No hay cuadros');
 d=transition(d,'change_dossier','applicable',actor,'Aplicabilidad declarada');
 p=deriveWorkPlan(d,asOf);expect(row(p,'tabular_closure').state).toBe('na');expect(row(p,'change_dossier').status).toBe('Alcance por comprobar');
 d=make();for(const id of ['tabular_closure','title_gate','change_dossier'])d=review(d,id);const s=session(d,{closure:{},gate:{},register:{},mapping:{},ledger:{...metadata('change_dossier'),declaredStatus:'blocked'}});
 expect(row(deriveWorkPlan(d,asOf,s),'change_dossier').status).toBe('Expediente con bloqueos');
 expect(deriveWorkPlan(createDossier({name:'Otra plantilla'}),asOf)).toBeNull();
});

test('a reviewed combined ledger cannot override a subsequently excluded required input',()=>{
 let d=make();
 for(const id of ['change_scope','source_register','tabular_closure','title_gate','change_dossier','content_review'])d=review(d,id);
 expect(deriveWorkPlan(d,asOf).next).toBeNull();
 d=transition(d,'tabular_closure','not_applicable',actor,'El alcance cambió; no hay registros afectados');
 expect(item(d,'change_dossier').status).toBe('reviewed');
 const snapshot=JSON.stringify(d),p=deriveWorkPlan(d,asOf);
 expect(row(p,'change_dossier').status).toBe('Alcance por comprobar');
 expect(p.scopeChanged).toBe(true);expect(p.next.itemId).toBe('change_dossier');
 expect(p.next.action.kind).toBe('item');expect(JSON.stringify(d)).toBe(snapshot);
});


test.each(['missing','optional','modified','reclassified'])(
 'combined ledger cannot bypass a %s prerequisite with generic evidence or prior review',kind=>{
  let d=make();for(const id of ['change_scope','source_register','tabular_closure','title_gate','change_dossier','content_review'])d=review(d,id);
  // Defensive missing-row case: replay-valid dossiers do not allow base row deletion.
  if(kind==='missing')d={...d,items:d.items.filter(i=>i.id!=='title_gate')};
  if(kind==='optional')d=edit(d,'title_gate',{required:false});
  if(kind==='modified')d=edit(d,'title_gate',{description:'Otro alcance explícito'});
  if(kind==='reclassified')d=edit(d,'title_gate',{discipline:'electricity'});
  let p=deriveWorkPlan(d,asOf);expect(row(p,'change_dossier').status).toBe('Alcance por comprobar');expect(p.scopeChanged).toBe(true);
  // Even a current typed blocked ledger stays evidence, not a route past
  // an incompatible human prerequisite.
  const entries={closure:{},gate:{},register:{},mapping:{},ledger:{...metadata('change_dossier'),declaredStatus:'blocked'}};
  p=deriveWorkPlan(d,asOf,session(d,entries));expect(row(p,'change_dossier').action.kind).toBe('item');
 });

test('required additional custom work remains a human checklist action after base scope is reviewed',()=>{
 let d=make();for(const id of ['change_scope','source_register','tabular_closure','title_gate','change_dossier','content_review'])d=review(d,id);
 d=addItem(d,{title:'Requisito adicional',description:'Entregable declarado',phase:'issue',discipline:'coordination',required:true,owner:'',role:'',revision:'',dueDate:''},actor);
 const p=deriveWorkPlan(d,asOf);expect(p.next.itemTitle).toBe('Requisito adicional');expect(p.next.action.kind).toBe('item');
 d=archiveItem(d,p.next.itemId,actor,'Se excluye requisito adicional');expect(deriveWorkPlan(d,asOf).next).toBeNull();
});


test('received ledger evidence without compatible required sources cannot be a completion shortcut',()=>{
 let d=make();d=review(d,'tabular_closure');d=review(d,'title_gate');
 d=edit(d,'change_dossier',{owner:actor,revision:'R1'});d=transition(d,'change_dossier','applicable',actor,'Aplica');
 d=attachEvidence(d,'change_dossier',metadata('arbitrary-document'),actor);
 d=transition(d,'title_gate','not_applicable',actor,'No hay láminas');
 const p=deriveWorkPlan(d,asOf);expect(item(d,'change_dossier').status).toBe('received');
 expect(row(p,'change_dossier').state).toBe('scope_changed');expect(row(p,'change_dossier').status).toBe('Alcance por comprobar');
});
