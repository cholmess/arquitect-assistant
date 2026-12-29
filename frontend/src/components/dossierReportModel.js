// Read-only documentary reporting. Caller supplies an explicit civil date;
// never compare deadline strings with UTC timestamps or infer approval.
export const STATUSES = ['missing','received','review_required','reviewed','submitted','not_applicable'];
export const STATUS_LABELS = {
  missing:'Faltante',received:'Recibido',review_required:'Revisión requerida',reviewed:'Revisado documentalmente',
  submitted:'Entrega registrada',not_applicable:'No aplica'
};
export const DAY_MS=86400000;
const PHASE_LABELS={scope:'Alcance',design:'Diseño',coordination:'Coordinación',issue:'Emisión',submission:'Presentación',pre_grant:'Antes de otorgamiento'};
const DISCIPLINE_LABELS={coordination:'Coordinación',administrative:'Administración',urbanism:'Urbanismo',architecture:'Arquitectura',structure:'Estructura',electricity:'Electricidad',telecommunications:'Telecomunicaciones',water:'Agua potable',sewer:'Alcantarillado',stormwater:'Aguas lluvias',hvac:'Climatización',fire:'Protección contra incendio',waste:'Residuos',gas:'Gas',vertical_transport:'Transporte vertical',mobility:'Movilidad',costs:'Costos',authority:'Autoridad / mandante',other:'Otra especialidad'};
const lex=(a,b)=>String(a)<String(b)?-1:String(a)>String(b)?1:0;
const sorted=(values)=>[...values].sort(lex);
const nonempty=v=>typeof v==='string'&&v.trim().length>0;
const counts=()=>Object.fromEntries(STATUSES.map(s=>[s,0]));
const complete = s=>s==='reviewed'||s==='submitted';

export function civilDay(date){
  if(typeof date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(date))return null;
  const [year,month,day]=date.split('-').map(Number);
  if(year<1||month<1||month>12||day<1||day>31)return null;
  const t=new Date(0);t.setUTCFullYear(year,month-1,day);t.setUTCHours(0,0,0,0);
  return t.getUTCFullYear()===year&&t.getUTCMonth()===month-1&&t.getUTCDate()===day?t.getTime()/DAY_MS:null;
}
export function localCivilDate(now=new Date()){
  const p=n=>String(n).padStart(2,'0');
  return String(now.getFullYear()).padStart(4,'0')+'-'+p(now.getMonth()+1)+'-'+p(now.getDate());
}
export function deadline(date,asOf,window=7){
  const today=civilDay(asOf);
  if(today===null)throw new Error('Fecha de corte válida requerida.');
  const due=civilDay(date);
  if(due===null)return {state:nonempty(date)?'invalid':'unscheduled',days:null};
  const days=due-today;
  return {state:days<0?'overdue':days===0?'today':days<=window?'upcoming':'later',days};
}
export function shiftMonth(month,step){
  if(typeof month!=='string'||!/^\d{4}-\d{2}$/.test(month)||civilDay(month+'-01')===null||!Number.isInteger(step))throw new Error('Mes inválido.');
  const [y,m]=month.split('-').map(Number),index=y*12+m-1+step;
  const year=Math.floor(index/12),part=index%12+1;
  if(year<1||year>9999)throw new Error('Mes fuera de alcance.');
  return String(year).padStart(4,'0')+'-'+String(part).padStart(2,'0');
}
const fromDay=n=>new Date(n*DAY_MS).toISOString().slice(0,10);
export function calendarMonth(month,events){
  const start=civilDay(month+'-01');
  if(start===null)throw new Error('Mes inválido.');
  const end=month==='9999-12'?civilDay('9999-12-31')+1:civilDay(shiftMonth(month,1)+'-01');
  const firstWeekday=(new Date(start*DAY_MS).getUTCDay()+6)%7; // Monday first.
  const length=Math.ceil((firstWeekday+end-start)/7)*7;
  const byDate=new Map();
  for(const event of events){if(!byDate.has(event.date))byDate.set(event.date,[]);byDate.get(event.date).push(event);}
  return Array.from({length},(_,i)=>{
    const day=start-firstWeekday+i;
    if(day<start||day>=end)return {key:'blank-'+i,date:null,events:[]};
    const date=fromDay(day);
    return {key:date,date,day:Number(date.slice(-2)),events:byDate.get(date)||[]};
  });
}

const isHash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const sameHashes=(a,b)=>{if(!Array.isArray(a)||!a.every(isHash)||a.length!==b.length)return false;const x=sorted(a),y=sorted(b);return x.every((v,i)=>v===y[i]);};
function recordMatches(record,revision,hashes,detail){
  return Boolean(nonempty(revision)&&record&&nonempty(record.actor)&&nonempty(record.at)&&nonempty(record[detail])&&record.revision===revision&&hashes.length&&sameHashes(record.hashes,hashes));
}
export function itemState(item,asOf,window=7){
  const declared=STATUSES.includes(item.status)?item.status:'missing';
  const evidence=Array.isArray(item.evidence)?item.evidence:[];
  const current=evidence.filter(e=>nonempty(item.revision)&&e.revision===item.revision&&isHash(e.sha256));
  const currentHashes=current.map(e=>e.sha256);
  const freshness=evidence.length===0?'none':current.length===evidence.length?'current':current.length?'mixed':'stale';
  const reviewCurrent=nonempty(item.owner)&&recordMatches(item.review,item.revision,currentHashes,'note');
  const submissionCurrent=recordMatches(item.submission,item.revision,currentHashes,'reference');
  const validNA=declared==='not_applicable'&&nonempty(item.na?.reason)&&nonempty(item.na?.actor)&&nonempty(item.na?.at);
  const confirmedApplicability=Boolean(item.applicabilityDecision&&nonempty(item.applicabilityDecision.actor)&&nonempty(item.applicabilityDecision.at)&&nonempty(item.applicabilityDecision.reason));
  const pendingApplicability=item.applicability==='conditional'&&!validNA&&!confirmedApplicability;
  const archived=Boolean(item.archived);
  let status=declared,reason='';
  if(!STATUSES.includes(item.status)){status='missing';reason='Estado no reconocido.';}
  if(declared==='not_applicable'&&!validNA){status='review_required';reason='No aplica sin declaración completa.';}
  if(declared==='received'&&!current.length){status='missing';reason='Sin evidencia vigente para esta revisión.';}
  if(declared==='reviewed'&&!reviewCurrent){status='review_required';reason='Revisión sin coincidencia de revisión y hashes vigentes.';}
  if(declared==='submitted'&&(!reviewCurrent||!submissionCurrent)){status='review_required';reason='Entrega o revisión previa sin coincidencia de revisión y hashes vigentes.';}
  if(complete(status)&&pendingApplicability){status='review_required';reason='Revisión o entrega sin confirmación de aplicabilidad condicional.';}
  const counted=Boolean(item.required&&!archived&&!validNA);
  const due=deadline(item.dueDate,asOf,window);
  return {id:item.id,title:item.title,description:item.description||'',phase:PHASE_LABELS[item.phase]||item.phase||'Sin fase',discipline:DISCIPLINE_LABELS[item.discipline]||item.discipline||'Sin especialidad',
    required:Boolean(item.required),counted,archived,validNA,pendingApplicability,confirmedApplicability,declaredStatus:declared,status,reason,owner:item.owner||'',role:item.role||'',
    revision:item.revision||'',freshness,currentEvidence:current.length,totalEvidence:evidence.length,reviewCurrent,submissionCurrent,currentEvidenceRefs:current.map(e=>({name:e.name||'',sha256:e.sha256,revision:e.revision,at:e.at||''})),
    reviewDeclaration:reviewCurrent?{actor:item.review.actor,at:item.review.at,note:item.review.note}:null,submissionDeclaration:submissionCurrent?{actor:item.submission.actor,at:item.submission.at,reference:item.submission.reference}:null,
    reviewed:complete(status),blocker:counted&&(status==='missing'||status==='review_required'||pendingApplicability),
    dueDate:item.dueDate||'',due,overdue:counted&&!complete(status)&&due.state==='overdue',
    dueToday:counted&&!complete(status)&&due.state==='today',dueUpcoming:counted&&!complete(status)&&due.state==='upcoming',
    sourceRef:item.sourceRef||'',applicability:item.applicability||'',nextAction:pendingApplicability?'Confirmar aplicabilidad con responsable o justificar N/A':status==='missing'?'Solicitar evidencia de la revisión vigente':status==='review_required'?'Resolver revisión documental / consistencia':status==='received'?'Revisar evidencia recibida':status==='reviewed'?'Registrar entrega si corresponde':'—'};
}
function summarize(rows){
  const active=rows.filter(r=>!r.archived),required=active.filter(r=>r.counted);
  const byStatus=counts(),requiredByStatus=counts();
  active.forEach(r=>byStatus[r.status]++);
  required.forEach(r=>requiredByStatus[r.status]++);
  const reviewed=required.filter(r=>r.reviewed).length;
  const cohort=rows=>({planned:rows.length,present:rows.filter(r=>r.currentEvidence>0).length,reviewed:rows.filter(r=>r.reviewed).length,submitted:rows.filter(r=>r.status==='submitted').length});
  const dueThroughCutoff=cohort(required.filter(r=>['overdue','today'].includes(r.due.state)));
  const dueThroughHorizon=cohort(required.filter(r=>['overdue','today','upcoming'].includes(r.due.state)));
  return {active:active.length,required:required.length,present:required.filter(r=>r.currentEvidence>0).length,reviewed,submitted:requiredByStatus.submitted,dueThroughCutoff,dueThroughHorizon,
    progress:required.length?Math.round(reviewed*100/required.length):null,
    byStatus,requiredByStatus,archived:rows.length-active.length,
    optional:active.filter(r=>!r.required&&!r.validNA).length,
    notApplicable:active.filter(r=>r.validNA).length,pendingApplicability:active.filter(r=>r.pendingApplicability).length,pendingRequiredApplicability:required.filter(r=>r.pendingApplicability).length,
    blockers:required.filter(r=>r.blocker).length,overdue:required.filter(r=>r.overdue).length,
    dueToday:required.filter(r=>r.dueToday).length,dueUpcoming:required.filter(r=>r.dueUpcoming).length,
    openWithoutDate:required.filter(r=>!r.reviewed&&r.due.state==='unscheduled').length,
    invalidDates:active.filter(r=>r.due.state==='invalid').length,
    staleEvidence:active.filter(r=>r.freshness==='stale').length,mixedEvidence:active.filter(r=>r.freshness==='mixed').length,
    inconsistentRecords:active.filter(r=>r.reason).length};
}
function group(rows,field){
  const groups=new Map();
  rows.filter(r=>!r.archived).forEach(r=>{
    const name=r[field];if(!groups.has(name))groups.set(name,[]);groups.get(name).push(r);
  });
  return [...groups.entries()].sort(([a],[b])=>lex(a,b)).map(([name,items])=>({name,...summarize(items)}));
}
function milestoneSort(a,b){return lex(a.date,b.date)||lex(a.kind,b.kind)||lex(a.id,b.id);}
function rowSort(a,b){return lex(a.dueDate||'9999-99-99',b.dueDate||'9999-99-99')||lex(a.title,b.title)||lex(a.id,b.id);}
export function deriveProject(dossier,asOf,window=7){
  if(civilDay(asOf)===null||!Number.isInteger(window)||window<0||window>90)throw new Error('Fecha de corte o horizonte inválido.');
  const project=dossier.project;
  const items=(dossier.items||[]).map(item=>itemState(item,asOf,window));
  const summary=summarize(items),active=items.filter(r=>!r.archived);
  const calendar=active.filter(r=>!r.validNA&&civilDay(r.dueDate)!==null).map(r=>({
    id:r.id,kind:'item',title:r.title,date:r.dueDate,status:r.status,required:r.counted,owner:r.owner,revision:r.revision,pendingApplicability:r.pendingApplicability,
    complete:r.reviewed,deadline:r.due.state
  }));
  const target=deadline(project.dueDate,asOf,window);
  if(civilDay(project.dueDate)!==null)calendar.push({id:project.id,kind:'project',title:'Fecha objetivo del proyecto',date:project.dueDate,
    status:'target',required:false,owner:'',complete:summary.required>0&&summary.reviewed===summary.required,deadline:target.state});
  calendar.sort(milestoneSort);
  const openMilestones=calendar.filter(e=>!e.complete&&(e.kind==='project'||e.required));
  const upcoming=openMilestones.filter(e=>e.deadline!=='overdue');
  return {asOf,horizonDays:window,project:{...project},summary,items,disciplines:group(items,'discipline'),phases:group(items,'phase'),
    kanban:Object.fromEntries(STATUSES.map(s=>[s,active.filter(r=>r.status===s).sort(rowSort)])),
    calendar,openMilestones,nextMilestone:upcoming[0]||null,overdueMilestones:openMilestones.filter(e=>e.deadline==='overdue'),
    target,blockers:active.filter(r=>r.blocker).sort(rowSort),overdueItems:active.filter(r=>r.overdue).sort(rowSort)};
}
export function derivePortfolio(dossiers,asOf,window=7){
  if(civilDay(asOf)===null||!Number.isInteger(window)||window<0||window>90)throw new Error('Fecha de corte o horizonte inválido.');
  const projects=dossiers.map(d=>deriveProject(d,asOf,window)).sort((a,b)=>lex(a.project.name,b.project.name)||lex(a.project.id,b.project.id));
  const active=projects.filter(p=>!p.project.archivedAt);
  const sum=summarize(active.flatMap(p=>p.items));
  const milestones=active.flatMap(p=>p.openMilestones.map(m=>({...m,projectId:p.project.id,projectName:p.project.name}))).sort(milestoneSort);
  return {asOf,horizonDays:window,projects,activeProjects:active.length,archivedProjects:projects.length-active.length,summary:sum,
    projectsWithBlockers:active.filter(p=>p.summary.blockers>0).length,projectsWithOverdue:active.filter(p=>p.summary.overdue>0).length,
    projectsWithoutRequirements:active.filter(p=>p.summary.required===0).length,
    overdueProjects:active.filter(p=>p.target.state==='overdue'&&!(p.summary.required>0&&p.summary.reviewed===p.summary.required)).length,
    milestones,nextMilestone:milestones.find(m=>m.deadline!=='overdue')||null};
}
export const FRESHNESS_LABELS={none:'Sin evidencia',current:'Vigente',mixed:'Vigente + histórica',stale:'Sin evidencia vigente'};
export const DEADLINE_LABELS={overdue:'Vencido',today:'Hoy',upcoming:'Próximos días',later:'Posterior',unscheduled:'Sin fecha',invalid:'Fecha inválida'};

const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const cells=values=>'<tr>'+values.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
const table=(headers,rows)=>'<table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(cells).join('')+'</tbody></table>';
function html(title,report,body){
  return '<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+'</title>'+
  '<style>body{font:14px system-ui,sans-serif;color:#182b38;margin:32px}h1{margin-bottom:4px}h2{margin-top:28px}table{width:100%;border-collapse:collapse;font-size:12px;margin:8px 0 20px}th,td{border:1px solid #cbd5e1;padding:7px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#edf2f7}p{line-height:1.5}small{color:#4b5563}@media print{body{margin:10mm}thead{display:table-header-group}tr{break-inside:avoid}h2{break-after:avoid}}</style><body><h1>'+esc(title)+'</h1><p>Fecha de corte: '+esc(report.asOf)+' · próximos '+report.horizonDays+' días</p><p><strong>Seguimiento documental interno.</strong> No prueba ingeniería, aprobación profesional, permiso, validez de planos ni autenticación. Progreso: requeridos revisados o con entrega registrada, con evidencia de revisión vigente; se excluyen archivados y N/A declarado.</p>'+body+'</body></html>';
}
const metrics=s=>table(['Requeridos','Con evidencia vigente','Revisión vigente','Entrega registrada','Progreso documental','Bloqueos','Vencidos','Hoy','Próximos','Sin fecha'],[[s.required,s.present,s.reviewed,s.submitted,s.progress===null?'Sin requisitos':s.progress+'%',s.blockers,s.overdue,s.dueToday,s.dueUpcoming,s.openWithoutDate]])+
  '<h2>Plan por fecha declarada vs estado vigente al corte</h2>'+table(['Cohorte','Plan requeridos','Evidencia vigente','Revisión vigente','Entrega registrada'],[['Hasta corte',s.dueThroughCutoff.planned,s.dueThroughCutoff.present,s.dueThroughCutoff.reviewed,s.dueThroughCutoff.submitted],['Hasta horizonte',s.dueThroughHorizon.planned,s.dueThroughHorizon.present,s.dueThroughHorizon.reviewed,s.dueThroughHorizon.submitted]])+
  '<small>Esta comparación usa el estado vigente del expediente respecto de la fecha de corte elegida; no reconstruye estados históricos ni prueba que se cumplió el plazo.</small><p>Aplicabilidad pendiente: '+s.pendingApplicability+' ('+s.pendingRequiredApplicability+' requeridos que permanecen en el denominador hasta justificarse N/A).</p>';
export function projectReportHTML(report){
  const p=report.project;
  const body='<p>Proyecto: '+esc(p.code||p.id)+' · '+esc(p.name)+' · Responsable '+esc(p.owner||'sin asignar')+' · actualización declarada '+esc(p.updatedAt||'sin fecha')+' · objetivo '+esc(p.dueDate||'sin fecha')+(p.archivedAt?' · Archivado':'')+'</p>'+metrics(report.summary)+
    '<h2>Por especialidad</h2>'+table(['Especialidad','Requeridos','Revisados','Bloqueos','Vencidos'],report.disciplines.map(d=>[d.name,d.required,d.reviewed,d.blockers,d.overdue]))+
    '<h2>Por fase</h2>'+table(['Fase','Requeridos','Revisados','Bloqueos','Vencidos'],report.phases.map(d=>[d.name,d.required,d.reviewed,d.blockers,d.overdue]))+
    '<h2>Calendario</h2>'+table(['Fecha','Hito / documento','Estado','Responsable'],report.calendar.map(m=>[m.date,m.title+(m.kind==='item'&&m.revision?' · Rev. '+m.revision:''),m.kind==='project'?'Objetivo declarado':STATUS_LABELS[m.status]+(m.pendingApplicability?' · Aplicabilidad pendiente':''),m.owner||'No asignado']))+
    '<h2>Bloqueos: responsable y acción documental</h2>'+table(['Documento','Responsable','Fecha declarada','Acción de seguimiento'],report.blockers.map(r=>[r.title,r.owner||'Sin asignar',r.dueDate||'Sin fecha',r.nextAction]))+ '<h2>Aplicabilidad pendiente</h2>'+table(['Documento','Responsable','Requerido','Fuente declarada','Acción'],report.items.filter(r=>!r.archived&&r.pendingApplicability).map(r=>[r.title,r.owner||'Sin asignar',r.counted?'Sí':'No',r.sourceRef||'—',r.nextAction]))+'<h2>Registro de entregables</h2>'+table(['ID / título','Fase / especialidad','Requerido','Estado documental','Revisión / evidencia','Responsable','Vence','Aplicabilidad','Fuente declarada','Nota de consistencia'],
      report.items.slice().sort(rowSort).map(r=>[r.id+' · '+r.title,r.phase+' / '+r.discipline,r.counted?'Sí':r.archived?'Archivado':r.validNA?'N/A':'Opcional',
        r.archived?'Archivado':STATUS_LABELS[r.status],(r.revision||'Sin revisión')+' · '+FRESHNESS_LABELS[r.freshness]+' ('+r.currentEvidence+'/'+r.totalEvidence+')',r.owner||'No asignado',
        r.dueDate||'Sin fecha',r.pendingApplicability?'Pendiente de confirmar':r.validNA?'N/A justificado':r.applicability||'—',r.sourceRef||'—',r.reason]))+
    '<h2>Evidencia vigente declarada</h2>'+table(['Documento','Archivo','Revisión','SHA-256','Registro de evidencia'],report.items.filter(r=>!r.archived).flatMap(r=>r.currentEvidenceRefs.map(e=>[r.id+' · '+r.title,e.name,e.revision,e.sha256,e.at])))+
    '<h2>Declaraciones vinculadas a revisión vigente</h2>'+table(['Documento','Revisor declarado','Fecha / nota','Entrega declarada','Fecha / referencia'],report.items.filter(r=>!r.archived&&(r.reviewDeclaration||r.submissionDeclaration)).map(r=>[r.id+' · '+r.title,r.reviewDeclaration?.actor||'—',
      r.reviewDeclaration?(r.reviewDeclaration.at+' · '+r.reviewDeclaration.note):'—',r.submissionDeclaration?.actor||'—',r.submissionDeclaration?(r.submissionDeclaration.at+' · '+r.submissionDeclaration.reference):'—']));
  return html('Informe documental · '+p.name,report,body);
}
export function portfolioReportHTML(report){
  const body='<p>Activos: '+report.activeProjects+' · Archivados: '+report.archivedProjects+' · Activos con bloqueos: '+report.projectsWithBlockers+' · Objetivos vencidos: '+report.overdueProjects+'</p>'+metrics(report.summary)+
    '<h2>Portafolio</h2>'+table(['Proyecto','Estado','Responsable','Objetivo','Requeridos','Evidencia vigente','Revisión vigente','Entrega registrada','Progreso','Bloqueos','Vencidos'],report.projects.map(p=>[p.project.code+' · '+p.project.name,p.project.archivedAt?'Archivado':'Activo',p.project.owner||'Sin asignar',p.project.dueDate||'Sin fecha',
      p.summary.required,p.summary.present,p.summary.reviewed,p.summary.submitted,p.summary.progress===null?'Sin requisitos':p.summary.progress+'%',p.summary.blockers,p.summary.overdue]))+
    '<h2>Hitos y vencimientos abiertos</h2>'+table(['Fecha','Proyecto','Hito / documento','Estado'],report.milestones.map(m=>[m.date,m.projectName,m.title,DEADLINE_LABELS[m.deadline]]));
  return html('Informe de portafolio documental',report,body);
}
