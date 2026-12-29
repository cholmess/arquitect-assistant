import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import {importWorkspaceVersioned,updateWorkspaceV2Base,exportWorkspaceV2} from './workspaceExtensionsModel';
import {transition,setProjectArchived,editProject,editItem,editable,saveProject} from './dossierModel';
import {deriveV2Readiness,v2ReadinessReportHTML} from './workspaceV2ReadinessModel';
import {deriveMilestones,applyMilestoneCursorFreshness} from './contractMilestoneModel';
import fixture from '../../../backend/tests/fixtures/workspace_extensions_v2.json';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
async function snapshot(raw=fixture.portableJson){const v=await importWorkspaceVersioned(raw,{enableV2:true});return {raw,body:v.body,derived:v.derived};}
async function change(s,d){return snapshot(await exportWorkspaceV2(await updateWorkspaceV2Base(s.body,saveProject(s.body.workspace,d))));}
const date='2027-03-01';
test('real V2 fixture derives independent graph and milestone counts, dates, exact actions and never mutates source',async()=>{
 const s=await snapshot(),before=JSON.stringify(s),r=await deriveV2Readiness(s,date);
 expect(r.summary.projects).toBe(2);expect(r.summary.linkedDocuments).toBe(4);expect(r.summary.linkedBlocked).toBeGreaterThan(0);
 expect(r.summary.milestones).toBe(2);expect(r.summary.milestoneAcceptedCurrent).toBe(1);expect(r.summary.milestoneOverdue).toBe(1);
 expect(r.actions.some(a=>a.tab==='dependencies'&&a.dueDate===null)).toBe(true);
 expect(r.actions[0].dueDate).not.toBeNull();expect(r.actions.every(a=>a.projectCreatedAt&&a.targetId)).toBe(true);
 expect(JSON.stringify(s)).toBe(before);
 const retail=r.projects.find(p=>p.projectId==='v2-retail-project');expect(retail.graph.blocked).toBe(2);
 const one=await deriveV2Readiness(s,date,retail.projectId);expect(one.projects).toHaveLength(1);expect(one.actions.every(a=>a.projectId===retail.projectId)).toBe(true);
});
test('real dossier revision state revokes accepted milestone, archived projects excluded, HTML escaped and dated caveat',async()=>{
 let s=await snapshot();let d=s.body.workspace.projects.find(p=>p.project.id==='v2-legacy-project');
 d=transition(d,'register','reopen','Ana','Cambio de revisión');s=await change(s,d);
 let r=await deriveV2Readiness(s,date),m=r.projects.find(p=>p.projectId===d.project.id).milestones;
 expect(m.acceptedCurrent).toBe(0);expect(m.stale).toBe(1);expect(m.overdue).toBe(1);
 const action=r.actions.find(a=>a.tab==='milestones'&&a.projectId===d.project.id);expect(action.reason).toMatch(/históricas desactualizadas/);
 d=editProject(d,{name:'<script>alert(1)</script>',code:d.project.code,owner:d.project.owner,dueDate:d.project.dueDate},'Ana','Nombre');s=await change(s,d);
 const retail=s.body.workspace.projects.find(p=>p.project.id==='v2-retail-project');s=await change(s,setProjectArchived(retail,true,'Ana','Archivo'));
 r=await deriveV2Readiness(s,date);expect(r.summary.projects).toBe(1);expect(r.summary.archivedExcluded).toBe(1);expect(r.actions.every(a=>a.projectId!==retail.project.id)).toBe(true);
 const html=v2ReadinessReportHTML(r);expect(html).not.toContain('<script>alert(1)</script>');expect(html).toContain('&lt;script&gt;');expect(html).toContain('No forman parte del porcentaje');expect(html).toContain('Fecha vencida sin presentación vigente');
});
test('missing derived extension or missing milestone cursor fails closed rather than green acceptance',async()=>{
 const s=await snapshot();await expect(deriveV2Readiness({...s,derived:s.derived.slice(0,1)},date)).rejects.toThrow(/diario/);
 const d=s.body.workspace.projects[0],entry=s.derived.find(e=>e.project.id===d.project.id);
 const raw=(await deriveMilestones(entry.milestones,d,date))[0];expect(raw.externallyAcceptedDeclaredCurrent).toBe(true);
 const unsafe=applyMilestoneCursorFreshness(raw,null);expect(unsafe.externallyAcceptedDeclaredCurrent).toBe(false);expect(unsafe.staleExternalDecision).toBe(true);
});

test('declared date inversion generates exact graph action, not a fabricated schedule',async()=>{
 let s=await snapshot(),d=s.body.workspace.projects.find(p=>p.project.id==='v2-retail-project');
 for(const [id,due] of [['ex_plans','2027-02-15'],['ex_specs','2027-02-01']]){
  const i=d.items.find(x=>x.id===id);d=editItem(d,id,{...Object.fromEntries(editable.map(k=>[k,i[k]])),dueDate:due},'Ana','Fecha declarada');
 }
 s=await change(s,d);const r=await deriveV2Readiness(s,date);
 const conflict=r.actions.find(a=>a.reason.startsWith('Fecha declarada incompatible:'));
 expect(r.summary.dateOrderConflicts).toBe(1);expect(conflict.targetId).toBe('ex_specs');expect(conflict.dueDate).toBe('2027-02-01');expect(conflict.overdue).toBe(false);
 expect(conflict.reason).toContain('2027-02-15');
});
