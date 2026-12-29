import {createDossier,editItem,attachEvidence,transition,editable,requiresRouteConfirmation,TEMPLATES,addDiscipline,validateDossier} from './dossierModel';
import {deriveProject} from './dossierReportModel';
const actor='Coordinadora sintética';
const make=()=>createDossier({template:'bounded_change',id:'change-1',name:'Cambio acotado'},actor);
const report=d=>deriveProject(d,'2026-12-29').summary;
test('optional six-row template starts with explicit pending applicability; no default authorization or review',()=>{
 const d=make();
 expect(createDossier({id:'old'}).project.template).toBe('technical_delivery');
 expect(TEMPLATES.bounded_change.label).toBe('Cambio documental acotado');
 expect(requiresRouteConfirmation('bounded_change')).toBe(false);
 expect(d.items.map(i=>i.id)).toEqual(['change_scope','source_register','tabular_closure','title_gate','change_dossier','content_review']);
 expect(d.items.every(i=>i.required&&i.status==='missing'&&!i.evidence.length&&i.review===null&&i.applicabilityDecision===null)).toBe(true);
 expect(report(d)).toMatchObject({required:6,present:0,reviewed:0,pendingApplicability:3,blockers:6});
 expect(validateDossier(addDiscipline(d,'architecture',actor)).items).toHaveLength(10);
});
test('received exact ledger is not reviewed, not automatically applicable, and does not satisfy content review',()=>{
 let d=make(),i=d.items.find(x=>x.id==='change_dossier');
 d=editItem(d,i.id,{...Object.fromEntries(editable.map(k=>[k,i[k]])),owner:actor,revision:'A'},actor,'Vigencia');
 d=attachEvidence(d,i.id,{name:'expediente-cambio.json',sha256:'a'.repeat(64),bytes:20,mime:'application/json',revision:'A',at:'2026-12-29T12:00:00.000Z'},actor);
 i=d.items.find(x=>x.id==='change_dossier');expect(i).toMatchObject({status:'received',review:null,submission:null,applicabilityDecision:null});
 expect(()=>transition(d,i.id,'reviewed',actor,'Lectura')).toThrow(/aplicabilidad/i);
 expect(d.items.find(x=>x.id==='content_review').status).toBe('missing');
 expect(report(d)).toMatchObject({required:6,present:1,reviewed:0,pendingApplicability:3});
 d=transition(d,i.id,'applicable',actor,'Cambio combinado declarado');
 expect(d.items.find(x=>x.id===i.id)).toMatchObject({status:'received',review:null,submission:null});
 expect(report(d)).toMatchObject({required:6,present:1,reviewed:0,pendingApplicability:2});
});
test('table-only project may exclude drawing-dependent rows through explicit justifications; human review remains required',()=>{
 let d=make();
 d=transition(d,'title_gate','not_applicable',actor,'No afecta láminas en este supuesto sintético');
 d=transition(d,'change_dossier','not_applicable',actor,'Sin vínculo combinado de láminas');
 expect(report(d)).toMatchObject({required:4,notApplicable:2,pendingApplicability:1,reviewed:0});
 expect(d.items.find(x=>x.id==='content_review')).toMatchObject({required:true,status:'missing'});
});
