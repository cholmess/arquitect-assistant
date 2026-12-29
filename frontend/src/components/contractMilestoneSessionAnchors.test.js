import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import {createDossier,editItem,editable,evidenceMetadata,attachEvidence,transition} from './dossierModel';
import {createMilestoneRegister,addMilestone,appendMilestoneEvent,deriveMilestone,deriveMilestonesWithSessionAnchors,milestoneSessionAnchor,exportMilestoneRegister,importMilestoneRegister,declaredReceipt} from './contractMilestoneModel';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
test('same-ms reopened/re-reviewed and re-submitted exact metadata cannot resurrect accepted v1 session; legacy import stays historical',async()=>{
 const RealDate=Date,fixed='2026-12-29T12:00:00.000Z';
 globalThis.Date=class extends RealDate{constructor(...a){super(...(a.length?a:[fixed]));}static now(){return RealDate.parse(fixed);}};
 try{
  const actor='Ana',itemId='register';let d=createDossier({id:'cursor'});
  const row=d.items.find(i=>i.id===itemId);
  d=editItem(d,itemId,{...Object.fromEntries(editable.map(k=>[k,row[k]])),revision:'A',owner:actor},actor,'Asignación');
  d=attachEvidence(d,itemId,await evidenceMetadata(new File(['a'],'registro.pdf'),'A'),actor);
  d=transition(d,itemId,'reviewed',actor,'Cotejo');
  let r=await addMilestone(createMilestoneRegister(d),d,{id:'m1',name:'Hito',dueDate:'2027-01-15',contractRef:'Contrato',itemIds:[itemId],actor,recordedAt:fixed,note:'Alcance'});
  const anchors={};async function declare(kind,rest){
   r=await appendMilestoneEvent(r,d,'m1',{kind,actor,recordedAt:fixed,note:'Declarado',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null,...rest});
   const a=await milestoneSessionAnchor(d,'m1',r.milestones[0].events.at(-1));anchors[a.key]={seq:a.seq,historySha256:a.historySha256};
  }
  await declare('readiness',{});d=transition(d,itemId,'submitted',actor,'Ingreso');
  await declare('submission',{declaredDate:'2026-12-29',externalParty:'Mandante',reference:'Ingreso'});
  await declare('decision',{declaredDate:'2026-12-29',externalParty:'Mandante',reference:'Acta',receipt:declaredReceipt('a'.repeat(64)),decision:'accepted'});
  const before=(await deriveMilestonesWithSessionAnchors(r,d,'2026-12-29',anchors))[0];expect(before.externallyAcceptedDeclaredCurrent).toBe(true);
  const raw=JSON.stringify(await exportMilestoneRegister(r)),imported=await importMilestoneRegister(raw,d);
  const legacy=(await deriveMilestonesWithSessionAnchors(imported,d,'2026-12-29'))[0];expect(legacy.externallyAcceptedDeclaredCurrent).toBe(false);expect(legacy.staleExternalDecision).toBe(true);
  d=transition(d,itemId,'reopen',actor,'Reapertura');d=transition(d,itemId,'reviewed',actor,'Cotejo');d=transition(d,itemId,'submitted',actor,'Ingreso');
  // Reproduce the old snapshot-only false positive: all item metadata and timestamps are identical.
  expect((await deriveMilestone(r.milestones[0],d,'2026-12-29')).externallyAcceptedDeclaredCurrent).toBe(true);
  const after=(await deriveMilestonesWithSessionAnchors(r,d,'2026-12-29',anchors))[0];
  expect(after.externallyAcceptedDeclaredCurrent).toBe(false);expect(after.staleReadiness).toBe(true);expect(after.staleSubmission).toBe(true);expect(after.staleExternalDecision).toBe(true);
  expect(after.history.every(e=>!e.stageMatches)).toBe(true);
 }finally{globalThis.Date=RealDate;}
});
