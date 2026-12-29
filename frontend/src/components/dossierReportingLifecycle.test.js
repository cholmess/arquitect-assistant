import {createDossier,addDiscipline,editItem,editable,attachEvidence,transition,stats,setProjectArchived} from './dossierModel';
import {deriveProject,derivePortfolio} from './dossierReportModel';

function updatedValues(d,id,patch){
 const item=d.items.find(i=>i.id===id);
 return {...Object.fromEntries(editable.map(k=>[k,item[k]])),...patch};
}
test('actual validated dossier lifecycle and reporting remain consistent after review, submission and revision rollover',()=>{
 let d=createDossier({id:'retail',name:'Tienda demo',owner:'PM',dueDate:'2027-01-05'},'PM');
 d=addDiscipline(d,'electricity','PM');
 const id='electricity-plans',asOf='2026-12-29',H='a'.repeat(64);
 const compareCounts=()=>{
   const r=deriveProject(d,asOf),s=stats(d.items);
   expect(r.summary).toMatchObject({required:s.required,present:s.received,reviewed:s.reviewed,submitted:s.submitted,pendingApplicability:s.pendingApplicability,notApplicable:s.notApplicable,archived:s.archived});
   return r;
 };
 d=editItem(d,id,updatedValues(d,id,{owner:'PM',revision:'A',dueDate:'2026-12-28'}),'PM','Definir revisión');
 d=attachEvidence(d,id,{name:'electricidad.pdf',sha256:H,bytes:1,mime:'application/pdf',revision:'A',at:'2026-12-29T10:00:00.000Z'},'PM');
 let r=compareCounts();expect(r.items.find(i=>i.id===id)).toMatchObject({pendingApplicability:true,blocker:true,overdue:true,status:'received'});
 d=transition(d,id,'applicable','PM','Dentro del contrato');
 d=transition(d,id,'reviewed','PM','Revisión documental A');
 d=transition(d,id,'submitted','PM','Transmittal A');
 r=compareCounts();expect(r.items.find(i=>i.id===id)).toMatchObject({status:'submitted',reviewCurrent:true,submissionCurrent:true,overdue:false,blocker:false});
 d=editItem(d,id,updatedValues(d,id,{revision:'B'}),'PM','Nueva revisión');
 r=compareCounts();expect(r.items.find(i=>i.id===id)).toMatchObject({status:'missing',freshness:'stale',pendingApplicability:true,overdue:true,blocker:true});
 const required=r.summary.required;
 d=transition(d,id,'not_applicable','PM','Cambio de alcance');
 r=compareCounts();expect(r.summary.required).toBe(required-1);expect(r.items.find(i=>i.id===id).validNA).toBe(true);
 d=setProjectArchived(d,true,'PM','Archivado');
 const p=derivePortfolio([d],asOf);
 expect(p.activeProjects).toBe(0);expect(p.summary.progress).toBeNull();expect(p.archivedProjects).toBe(1);
});
