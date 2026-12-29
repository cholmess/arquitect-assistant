import {civilDay,deadline,deriveProject,derivePortfolio,projectReportHTML,portfolioReportHTML,calendarMonth,shiftMonth} from './dossierReportModel';
const H='a'.repeat(64),J='b'.repeat(64);
const evidence=(revision='A',sha256=H)=>({name:'plano.pdf',sha256,bytes:1,mime:'application/pdf',revision,at:'2026-12-01T10:00:00Z'});
const review=(revision='A',hashes=[H])=>({actor:'R',at:'2026-12-02T10:00:00Z',note:'documental',revision,hashes});
const submission=(revision='A',hashes=[H])=>({actor:'R',at:'2026-12-03T10:00:00Z',reference:'mail',revision,hashes});
const item=(id,patch={})=>({id,title:'Plano '+id,phase:'EETT',discipline:'Arquitectura',required:true,owner:'PM',revision:'A',dueDate:'2026-12-30',status:'missing',evidence:[],review:null,submission:null,na:null,archived:null,...patch});
const project=(id,items,patch={})=>({project:{id,name:'Proyecto '+id,code:id,owner:'PM',dueDate:'2027-01-04',archivedAt:null,...patch},items});
test('civil dates avoid timezone and leap errors; horizons inclusive',()=>{
  expect(civilDay('2024-02-29')).not.toBeNull();expect(civilDay('2026-02-29')).toBeNull();expect(civilDay('2026-02-30')).toBeNull();expect(civilDay('2026-2-1')).toBeNull();
  expect(civilDay('2027-01-01')-civilDay('2026-12-31')).toBe(1);
  expect(deadline('2026-12-28','2026-12-29').state).toBe('overdue');
  expect(deadline('2026-12-29','2026-12-29').state).toBe('today');
  expect(deadline('2027-01-05','2026-12-29').state).toBe('upcoming');
  expect(deadline('2027-01-06','2026-12-29').state).toBe('later');
  expect(deadline('','2026-12-29').state).toBe('unscheduled');
  expect(deadline('2026-02-30','2026-12-29').state).toBe('invalid');
  expect(()=>deriveProject(project('A',[]),'')).toThrow();
});
test('required denominator, freshness, evidence hashes, blocker and calendar semantics',()=>{
  const d=project('A',[
    item('1',{status:'reviewed',evidence:[evidence()],review:review()}),
    item('2',{status:'submitted',evidence:[evidence(),evidence('prior',J)],review:review(),submission:submission()}),
    item('3',{status:'reviewed',revision:'B',evidence:[evidence()],review:review(),dueDate:'2026-12-28'}),
    item('4',{status:'received',evidence:[],dueDate:'2026-12-29'}),
    item('5',{status:'received',evidence:[evidence()],dueDate:'2027-01-05'}),
    item('6',{status:'not_applicable',na:{reason:'Fuera del alcance',actor:'PM',at:'2026-12-01T00:00:00Z'}}),
    item('7',{status:'not_applicable',na:null,dueDate:''}),
    item('8',{required:false,dueDate:'2026-12-20'}),
    item('9',{archived:{actor:'PM',at:'2026-12-01',reason:'Sustituido'}}),
    item('10',{status:'submitted',evidence:[evidence()],review:review(),submission:submission('A',[J]),discipline:'Eléctrico'}),
  ]);
  const original=JSON.stringify(d);
  const r=deriveProject(d,'2026-12-29');
  expect(JSON.stringify(d)).toBe(original);
  expect(r.summary).toMatchObject({required:7,reviewed:2,submitted:1,progress:29,blockers:4,overdue:1,dueToday:1,dueUpcoming:2,openWithoutDate:1,archived:1,notApplicable:1,optional:1,staleEvidence:1,mixedEvidence:1,inconsistentRecords:4});
  expect(r.items.find(x=>x.id==='3')).toMatchObject({freshness:'stale',status:'review_required',overdue:true});
  expect(r.items.find(x=>x.id==='2')).toMatchObject({freshness:'mixed',status:'submitted',reviewCurrent:true,submissionCurrent:true});
  expect(r.nextMilestone).toMatchObject({id:'4',date:'2026-12-29',deadline:'today'});
  expect(r.overdueMilestones.map(m=>m.id)).toEqual(['3']);
  expect(r.calendar.some(m=>m.id==='6'||m.id==='9')).toBe(false);
  expect(r.kanban.not_applicable.map(m=>m.id)).toEqual(['6']);
  expect(r.disciplines.find(d=>d.name==='Eléctrico')).toMatchObject({required:1,blockers:1});
});
test('portfolio uses weighted active required denominator, never average or zero percent',()=>{
  const a=project('A',[item('1',{status:'reviewed',evidence:[evidence()],review:review()})]);
  const b=project('B',[item('2'),item('3'),item('4')]);
  const c=project('C',[item('5')],{archivedAt:'2026-12-01'});
  const d=project('D',[]);
  const r=derivePortfolio([a,b,c,d],'2026-12-29');
  expect(r.activeProjects).toBe(3);expect(r.archivedProjects).toBe(1);expect(r.summary.progress).toBe(25);
  expect(r.summary.required).toBe(4);expect(r.projectsWithoutRequirements).toBe(1);expect(r.projectsWithBlockers).toBe(1);
  expect(r.projects.find(p=>p.project.id==='D').summary.progress).toBeNull();
  expect(derivePortfolio([],'2026-12-29').summary.progress).toBeNull();
});
test('printable HTML escapes project/user-provided content and reports explicit scope',()=>{
  const d=project('A',[item('1',{title:'<script>alert(1)</script>',owner:'<img onerror=x>'})],{name:'<unsafe>',owner:'&PM'});
  const r=deriveProject(d,'2026-12-29');
  const html=projectReportHTML(r);
  expect(html).toContain('&lt;script&gt;');expect(html).toContain('&lt;unsafe&gt;');expect(html).toContain('&amp;PM');
  expect(html).not.toContain('<script>');expect(html).not.toContain('<img onerror');
  expect(html).toContain('No prueba ingeniería');
  const p=portfolioReportHTML(derivePortfolio([d],'2026-12-29'));
  expect(p).toContain('&lt;unsafe&gt;');expect(p).toContain('Informe de portafolio documental');
});


test('calendar grid starts Monday, leap month and month navigation deterministic',()=>{
  const cells=calendarMonth('2024-02',[{date:'2024-02-29',title:'Fin'}]);
  expect(cells.length).toBe(35);
  expect(cells.slice(0,3).every(c=>c.date===null)).toBe(true);
  expect(cells[3].date).toBe('2024-02-01');
  expect(cells.find(c=>c.date==='2024-02-29').events).toEqual([{date:'2024-02-29',title:'Fin'}]);
  expect(shiftMonth('2026-12',1)).toBe('2027-01');expect(shiftMonth('2026-01',-1)).toBe('2025-12');
});


test('conditionals remain required until justified N/A; pending applicability never implies reviewed',()=>{
  const d=project('A',[item('1',{applicability:'conditional',applicabilityDecision:null,status:'received',evidence:[evidence()]}),
    item('2',{applicability:'conditional',required:false,status:'missing',applicabilityDecision:null}),
    item('3',{applicability:'conditional',status:'reviewed',evidence:[evidence()],review:review(),applicabilityDecision:null}),
    item('4',{applicability:'conditional',status:'reviewed',evidence:[evidence()],review:review(),applicabilityDecision:{actor:'PM',at:'2026-12-01',reason:'Aplica'}}),
    item('5',{applicability:'conditional',status:'not_applicable',na:{actor:'PM',at:'2026-12-01',reason:'No aplica'}})]);
  const r=deriveProject(d,'2026-12-29');
  expect(r.summary).toMatchObject({required:3,present:3,reviewed:1,pendingApplicability:3,pendingRequiredApplicability:2,blockers:2,notApplicable:1});
  expect(r.items.find(x=>x.id==='1')).toMatchObject({status:'received',blocker:true,pendingApplicability:true});
  expect(r.items.find(x=>x.id==='3')).toMatchObject({status:'review_required',blocker:true});
  expect(r.items.find(x=>x.id==='4')).toMatchObject({status:'reviewed',blocker:false});
});
