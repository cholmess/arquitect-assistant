// Read-only coordination/contract reporting from the durable controller's
// already validated V2 snapshot. This never changes documentary percentages,
// stage declarations, project selection, dates or source metadata.
import {deriveDependencies} from './dependencyGraphModel';
import {deriveMilestones,applyMilestoneCursorFreshness} from './contractMilestoneModel';
import {civilDay,localCivilDate} from './dossierReportModel';
import {V2_SCHEMA} from './workspaceExtensionsModel';
const requireValue=(ok,msg)=>{if(!ok)throw new Error(msg);};
const key=p=>p.id+'|'+p.createdAt;
const lex=(a,b)=>a<b?-1:a>b?1:0;
const statusLabel={
 accepted_declared:'Aceptación externa declarada vigente',
 external_decision_not_accepted:'Decisión externa declarada no plena',
 submission_declared:'Presentación del hito declarada vigente',
 review_ready:'Preparado documentalmente; revisar declaración de preparación',
 not_ready:'No preparado documentalmente'
};
const labels={dependencies:'Dependencias',milestones:'Hitos contractuales'};
function milestoneAction(m){
 if(m.externallyAcceptedDeclaredCurrent)return null;
 const stale=m.staleExternalDecision||m.staleSubmission||m.staleReadiness;
 const prefix=stale?'Hay declaraciones históricas desactualizadas. ':'';
 if(!m.readyNow)return prefix+'Resolver '+(m.counts.total-m.counts.reviewReady)+' entregable(s) sin revisión vigente o fuera del alcance actual.';
 if(!m.readinessRecordedCurrent)return prefix+'Registrar preparación del hito sobre los entregables/versiones vigentes.';
 if(!m.itemsSubmittedNow)return prefix+'Registrar la presentación documental de los entregables que faltan.';
 if(!m.submissionDeclaredCurrent)return prefix+'Registrar la presentación del hito con referencia vigente.';
 if(!m.decisionCurrent)return prefix+'Registrar respuesta externa declarada cuando exista; conservar su recibo.';
 return 'Revisar decisión externa condicional/parcial o no aceptada; no se presume aceptación plena.';
}
function actionSort(a,b){
 // Real declared due dates first, then graph impact; absent dates remain
 // undated, not inferred. Equal due dates never imply physical priority.
 return Number(b.overdue)-Number(a.overdue)||lex(a.dueDate||'9999-99-99',b.dueDate||'9999-99-99')||b.impact-a.impact||lex(a.projectName,b.projectName)||lex(a.title,b.title)||lex(a.id,b.id);
}
export async function deriveV2Readiness(snapshot,asOf=localCivilDate(),scopeProjectId=null){
 requireValue(snapshot?.body?.schema===V2_SCHEMA&&Array.isArray(snapshot.body.workspace?.projects)&&Array.isArray(snapshot.body.extensions)&&Array.isArray(snapshot.derived)&&typeof snapshot.raw==='string','Se requiere una cartera v2 validada.');
 requireValue(civilDay(asOf)!==null,'Fecha de corte inválida.');
 const all=snapshot.body.workspace.projects,active=all.filter(d=>!d.project.archivedAt),selected=scopeProjectId===null?active:active.filter(d=>d.project.id===scopeProjectId);
 const derived=new Map(snapshot.derived.map(x=>[key(x.project),x]));
 const extensionKeys=new Set(snapshot.body.extensions.map(e=>key(e.project)));
 requireValue(derived.size===snapshot.derived.length&&derived.size===extensionKeys.size&&[...extensionKeys].every(k=>derived.has(k)),'Estado de extensiones no corresponde al diario validado.');
 const rows=[],actions=[];
 // Bound work by the validated project/journal limits. Sequential processing
 // avoids creating a burst of subtle.crypto tasks for all project graphs.
 for(const d of selected){
  const p=d.project,x=derived.get(key(p)),graph=x?.graph?await deriveDependencies(x.graph,d,asOf):null;
  const milestones=x?.milestones?(await deriveMilestones(x.milestones,d,asOf)).map(r=>applyMilestoneCursorFreshness(r,x.milestoneFreshness?.find(f=>f.id===r.id))):[];
  const g=graph?{declared:true,linked:graph.rows.length,ready:graph.ready,blocked:graph.rows.length-graph.ready,rootBlockers:graph.priorities.length,dateOrderConflicts:graph.dateConflicts.length}:{declared:false,linked:0,ready:0,blocked:0,rootBlockers:0,dateOrderConflicts:0};
  const ms=milestones.map(m=>{
   const overdue=m.dueDate&&civilDay(m.dueDate)<civilDay(asOf)&&!m.submissionDeclaredCurrent;
   const stale=Boolean(m.staleReadiness||m.staleSubmission||m.staleExternalDecision);
   return {id:m.id,name:m.name,dueDate:m.dueDate,contractRef:m.contractRef,status:m.status,statusLabel:statusLabel[m.status],
    readyNow:m.readyNow,readinessCurrent:m.readinessRecordedCurrent,submissionCurrent:m.submissionDeclaredCurrent,acceptedCurrent:m.externallyAcceptedDeclaredCurrent,decisionCurrent:m.decisionCurrent,
    stale,overdue,required:m.counts.total,reviewReady:m.counts.reviewReady,action:milestoneAction(m)};
  });
  const summary={projectId:p.id,projectCreatedAt:p.createdAt,projectName:p.name,projectCode:p.code,owner:p.owner,graph:g,
   milestones:{declared:!!x?.milestones,total:ms.length,readinessCurrent:ms.filter(m=>m.readinessCurrent).length,submissionCurrent:ms.filter(m=>m.submissionCurrent).length,acceptedCurrent:ms.filter(m=>m.acceptedCurrent).length,stale:ms.filter(m=>m.stale).length,overdue:ms.filter(m=>m.overdue).length,rows:ms}};
  rows.push(summary);
  for(const b of graph?.priorities||[])actions.push({id:p.id+'|graph|'+b.id,projectId:p.id,projectName:p.name,projectCreatedAt:p.createdAt,tab:'dependencies',targetId:b.id,title:b.title,owner:b.owner,ownerKind:'Responsable del entregable',reason:b.reason,dueDate:b.earliestDeclaredDue,impact:b.blocked.length,
   dueKind:'Fecha del documento o dependiente afectado',overdue:!!b.earliestDeclaredDue&&civilDay(b.earliestDeclaredDue)<civilDay(asOf)});
  for(const e of graph?.dateConflicts||[]){const upstream=graph.rows.find(r=>r.id===e.prerequisite),downstream=graph.rows.find(r=>r.id===e.downstream);actions.push({id:p.id+'|date|'+e.sequence,projectId:p.id,projectName:p.name,projectCreatedAt:p.createdAt,tab:'dependencies',targetId:e.downstream,title:downstream.title,owner:downstream.owner,ownerKind:'Responsable del entregable',reason:'Fecha declarada incompatible: '+upstream.title+' ('+upstream.dueDate+') vence después del dependiente ('+downstream.dueDate+'). Revisa el orden con los responsables.',dueDate:downstream.dueDate,dueKind:'Fecha dependiente declarada',impact:0,overdue:false});}
  for(const m of ms)if(m.action)actions.push({id:p.id+'|milestone|'+m.id,projectId:p.id,projectName:p.name,projectCreatedAt:p.createdAt,tab:'milestones',targetId:m.id,title:m.name,owner:p.owner,ownerKind:'Responsable del proyecto',reason:m.action,dueDate:m.dueDate||null,impact:0,dueKind:'Fecha contractual declarada',overdue:m.overdue});
 }
 const total=field=>rows.reduce((n,r)=>n+field(r),0);
 const summary={projects:rows.length,archivedExcluded:all.length-active.length,graphProjects:rows.filter(r=>r.graph.declared).length,
  linkedDocuments:total(r=>r.graph.linked),linkedReady:total(r=>r.graph.ready),linkedBlocked:total(r=>r.graph.blocked),
  graphRootBlockers:total(r=>r.graph.rootBlockers),dateOrderConflicts:total(r=>r.graph.dateOrderConflicts),
  milestoneProjects:rows.filter(r=>r.milestones.declared).length,milestones:total(r=>r.milestones.total),milestoneReadinessCurrent:total(r=>r.milestones.readinessCurrent),milestoneSubmissionCurrent:total(r=>r.milestones.submissionCurrent),milestoneAcceptedCurrent:total(r=>r.milestones.acceptedCurrent),milestoneStale:total(r=>r.milestones.stale),milestoneOverdue:total(r=>r.milestones.overdue),
  undatedActions:actions.filter(a=>!a.dueDate).length};
 return {asOf,scopeProjectId,summary,projects:rows.sort((a,b)=>lex(a.projectName,b.projectName)),actions:actions.sort(actionSort)};
}
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const table=(headers,rows)=>'<table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
export function v2ReadinessReportHTML(report){
 const s=report.summary;
 return '<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Coordinación documental V2</title><style>body{font:14px system-ui;color:#172b3e;margin:2em}table{border-collapse:collapse;width:100%;font-size:12px}td,th{border:1px solid #ccd6e0;padding:7px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#eef4f8}@media print{tr{break-inside:avoid}thead{display:table-header-group}}</style><h1>Coordinación documental V2 · '+(report.scopeProjectId?'proyecto':'portafolio')+'</h1><p>Corte calendario: '+esc(report.asOf)+' · estado vigente, no reconstrucción histórica. Proyectos activos: '+s.projects+' · archivados excluidos: '+s.archivedExcluded+'.</p><p>Resultados exclusivos de diarios V2 validados. No forman parte del porcentaje de revisión del checklist; no prueban avance físico, cumplimiento, autenticación, aceptación profesional ni un programa de obra. Las fechas y dependencias son declaradas, no inferidas.</p><h2>Estado vinculado</h2>'+
 table(['Proyecto / ID','Grafo · preparados / vinculados','Bloqueados','Hitos declarados','Preparación vigente','Presentación vigente','Aceptación externa declarada vigente','Declaraciones desactualizadas','Fecha vencida sin presentación vigente'],report.projects.map(r=>[r.projectName+' · '+r.projectId,r.graph.declared?r.graph.ready+'/'+r.graph.linked:'No declarado',r.graph.blocked,r.milestones.total,r.milestones.readinessCurrent,r.milestones.submissionCurrent,r.milestones.acceptedCurrent,r.milestones.stale,r.milestones.overdue]))+
 '<h2>Hitos contractuales</h2>'+table(['Proyecto / hito','Fecha contractual','Referencia','Estado documental','Acción'],report.projects.flatMap(r=>r.milestones.rows.map(m=>[r.projectName+' · '+m.name,m.dueDate,m.contractRef,m.statusLabel+(m.stale?' · Historial desactualizado':'')+(m.overdue?' · Fecha vencida sin presentación vigente':''),m.action||'Sin acción vigente declarada'])))+
 '<h2>Acciones priorizadas</h2><p>Orden por fecha vencida con acción documental, después fecha declarada más próxima e impacto del grafo; no es holgura ni ruta crítica física.</p>'+
 table(['Proyecto / ID','Sección y documento/hito','Acción pendiente','Responsable declarado','Fecha declarada','Dependientes bloqueados'],report.actions.map(a=>[a.projectName+' · '+a.projectId,labels[a.tab]+' · '+a.title+' · '+a.targetId,a.reason,(a.ownerKind||'Responsable')+': '+(a.owner||'Sin asignar'),a.dueDate?a.dueDate+' · '+a.dueKind:'Sin fecha',a.tab==='dependencies'?a.impact:'No aplicable']))+'</html>';
}
