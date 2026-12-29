import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import {createDossier,editItem,editable,attachEvidence,transition,addDiscipline} from './dossierModel';
import {createMilestoneRegister,addMilestone,appendMilestoneEvent,deriveMilestone,exportMilestoneRegister,importMilestoneRegister,declaredReceipt,receiptFromFile,milestoneReportHTML} from './contractMilestoneModel';

beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const H='a'.repeat(64),J='b'.repeat(64),asOf='2026-12-29';
const values=(d,id,patch)=>({...Object.fromEntries(editable.map(k=>[k,d.items.find(i=>i.id===id)[k]])),...patch});
const stamp='2026-12-29T15:00:00.000Z';
const definition=(ids=['register'])=>({id:'m1',name:'Entrega 1',dueDate:'2026-12-30',contractRef:'Contrato / anexo 2',itemIds:ids,actor:'Coordinador',recordedAt:stamp,note:'Entregables acordados explícitamente'});
const event=(kind,patch={})=>({kind,recordedAt:stamp,actor:'Coordinador',note:'Declaración manual',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null,...patch});
const submission=(patch={})=>event('submission',{declaredDate:'2026-12-29',externalParty:'Mandante',reference:'Transmittal 01',...patch});
const decision=(patch={})=>event('decision',{declaredDate:'2026-12-30',externalParty:'Mandante',reference:'Acta 01',receipt:declaredReceipt(J),decision:'accepted',...patch});
function evidence(rev='A',sha256=H){return {name:'registro.csv',sha256,bytes:1,mime:'text/csv',revision:rev,at:stamp};}
function setup(){
 let d=createDossier({id:'p1',name:'Contrato demo'},'PM');
 d=editItem(d,'register',values(d,'register',{owner:'PM',revision:'A'}),'PM','Revisión inicial');
 return d;
}
function lifecycle(d,id='register'){
 d=attachEvidence(d,id,evidence(),'PM');
 d=transition(d,id,'reviewed','PM','Revisión documental');
 return d;
}
test('actual dossier lifecycle: present, ready, submitted and accepted separately; revision stale without history rewrite',async()=>{
 let d=setup();let register=await addMilestone(createMilestoneRegister(d),d,definition());
 let m=register.milestones[0],r=await deriveMilestone(m,d,asOf);
 expect(r.counts).toMatchObject({total:1,present:0,reviewReady:0,submitted:0});
 await expect(appendMilestoneEvent(register,d,'m1',event('readiness'))).rejects.toThrow(/Preparación/);
 await expect(appendMilestoneEvent(register,d,'m1',decision())).rejects.toThrow(/Decisión externa/);
 d=attachEvidence(d,'register',evidence(),'PM');
 r=await deriveMilestone(m,d,asOf);expect(r.counts.present).toBe(1);expect(r.readyNow).toBe(false);
 d=transition(d,'register','reviewed','PM','Revisión documental');
 r=await deriveMilestone(m,d,asOf);expect(r.readyNow).toBe(true);expect(r.readinessRecordedCurrent).toBe(false);
 register=await appendMilestoneEvent(register,d,'m1',event('readiness'));
 await expect(appendMilestoneEvent(register,d,'m1',submission())).rejects.toThrow(/Presentación/);
 d=transition(d,'register','submitted','PM','Transmittal de registro');
 r=await deriveMilestone(register.milestones[0],d,asOf);expect(r.readinessRecordedCurrent).toBe(true);expect(r.itemsSubmittedNow).toBe(true);expect(r.submissionDeclaredCurrent).toBe(false);
 register=await appendMilestoneEvent(register,d,'m1',submission());
 await expect(appendMilestoneEvent(register,d,'m1',decision({receipt:null}))).rejects.toThrow(/recibo/);
 register=await appendMilestoneEvent(register,d,'m1',decision());
 m=register.milestones[0];r=await deriveMilestone(m,d,asOf);
 expect(r.status).toBe('accepted_declared');expect(r.externallyAcceptedDeclaredCurrent).toBe(true);
 const history=JSON.stringify(m.events),oldHash=m.events[2].eventSha256;
 d=editItem(d,'register',values(d,'register',{revision:'B'}),'PM','Nueva revisión contractual');
 r=await deriveMilestone(m,d,asOf);expect(r.staleReadiness).toBe(true);expect(r.staleSubmission).toBe(true);expect(r.staleExternalDecision).toBe(true);expect(r.externallyAcceptedDeclaredCurrent).toBe(false);
 expect(JSON.stringify(m.events)).toBe(history);expect(m.events[2].eventSha256).toBe(oldHash);
 d=attachEvidence(d,'register',evidence('B',J),'PM');d=transition(d,'register','reviewed','PM','Revisión B');
 register=await appendMilestoneEvent(register,d,'m1',event('readiness'));
 d=transition(d,'register','submitted','PM','Transmittal B');register=await appendMilestoneEvent(register,d,'m1',submission({reference:'Transmittal B'}));
 expect((await deriveMilestone(register.milestones[0],d,asOf)).staleExternalDecision).toBe(true);
 register=await appendMilestoneEvent(register,d,'m1',decision({reference:'Acta B',decision:'conditional'}));
 r=await deriveMilestone(register.milestones[0],d,asOf);expect(r.status).toBe('external_decision_not_accepted');expect(r.externallyAcceptedDeclaredCurrent).toBe(false);
 expect(register.milestones[0].events.slice(0,3)).toEqual(m.events);
});
test('conditional applicability and selected required scope are explicit; N/A never silently shrinks milestone',async()=>{
 let d=addDiscipline(setup(),'electricity','PM');
 const id='electricity-plans';d=editItem(d,id,values(d,id,{owner:'PM',revision:'A'}),'PM','Asignación');
 let reg=await addMilestone(createMilestoneRegister(d),d,definition([id,'register']));
 d=attachEvidence(d,id,evidence(),'PM');d=lifecycle(d);
 let r=await deriveMilestone(reg.milestones[0],d,asOf);
 expect(r.counts).toMatchObject({total:2,present:2,reviewReady:1});
 await expect(appendMilestoneEvent(reg,d,'m1',event('readiness'))).rejects.toThrow(/Preparación/);
 d=transition(d,id,'not_applicable','PM','Cambio de alcance');
 r=await deriveMilestone(reg.milestones[0],d,asOf);expect(r.counts.total).toBe(2);expect(r.counts.unavailable).toBe(1);expect(r.readyNow).toBe(false);
 await expect(addMilestone(createMilestoneRegister(d),d,definition([id]))).rejects.toThrow(/requeridos/);
 await expect(addMilestone(createMilestoneRegister(d),d,definition(['costs']))).rejects.toThrow(/requeridos/);
});
test('portable metadata register hash, project identity, immutable prefix import and receipt hashing',async()=>{
 let d=lifecycle(setup());let reg=await addMilestone(createMilestoneRegister(d),d,definition());
 const old=await exportMilestoneRegister(reg);
 reg=await appendMilestoneEvent(reg,d,'m1',event('readiness'));
 const current=await exportMilestoneRegister(reg);
 expect(await importMilestoneRegister(JSON.stringify(current),d,old.register)).toEqual(reg);
 await expect(importMilestoneRegister(JSON.stringify(old),d,reg)).rejects.toThrow(/antigua/);
 const wrong=createDossier({id:'another',name:'Otro'},'PM');
 await expect(importMilestoneRegister(JSON.stringify(current),wrong)).rejects.toThrow(/expediente/);
 const modified=JSON.parse(JSON.stringify(current));modified.register.milestones[0].name='Alterado';
 await expect(importMilestoneRegister(JSON.stringify(modified),d)).rejects.toThrow(/Hash/);
 const receipt=await receiptFromFile({name:'acta.pdf',size:3,arrayBuffer:async()=>Uint8Array.from([97,98,99]).buffer});
 expect(receipt).toEqual({source:'file_hashed_in_browser',name:'acta.pdf',bytes:3,sha256:'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'});
 expect(JSON.stringify(current)).not.toContain('data:');
});
test('new current evidence invalidates acceptance even without a revision code change',async()=>{
 let d=lifecycle(setup());let reg=await addMilestone(createMilestoneRegister(d),d,definition());
 reg=await appendMilestoneEvent(reg,d,'m1',event('readiness'));d=transition(d,'register','submitted','PM','Envío');
 reg=await appendMilestoneEvent(reg,d,'m1',submission());reg=await appendMilestoneEvent(reg,d,'m1',decision());
 d=attachEvidence(d,'register',evidence('A',J),'PM');
 const r=await deriveMilestone(reg.milestones[0],d,asOf);
 expect(r.staleExternalDecision).toBe(true);expect(r.externallyAcceptedDeclaredCurrent).toBe(false);expect(r.counts.present).toBe(1);expect(r.counts.reviewReady).toBe(0);
});


test('milestone printable report escapes declared names and distinguishes payment and approval limitations',async()=>{
 const d=lifecycle(setup());const reg=await addMilestone(createMilestoneRegister(d),d,{...definition(),name:'<img onerror=bad>'});
 const r=await deriveMilestone(reg.milestones[0],d,asOf);
 const html=milestoneReportHTML(reg,[r],asOf,'<unsafe>');
 expect(html).toContain('&lt;img');expect(html).toContain('&lt;unsafe&gt;');
 expect(html).not.toContain('<img');expect(html).toContain('No acredita aceptación externa');expect(html).toContain('pago');
});
