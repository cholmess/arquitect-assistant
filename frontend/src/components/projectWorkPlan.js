// Deterministic guidance for the explicitly chosen single-change template.
// Never treat a status, source filename, or a tool result as technical approval.
import {deriveProject} from './dossierReportModel';
import {TEMPLATES} from './dossierModel';
const STEPS=[
 {id:'change_scope',kind:'human',title:'Delimitar y autorizar el cambio'},
 {id:'source_register',kind:'human',title:'Registrar las fuentes vigentes'},
 {id:'tabular_closure',kind:'tool',title:'Actualizar registros literales',path:'/cierre-cambios',receipt:'closure',boundary:'Relectura de los valores y unidades declarados; no modifica fórmulas dependientes ni geometría.'},
 {id:'title_gate',kind:'tool',title:'Contrastar títulos PDF/DXF',path:'/control-entrega',receipt:'gate',boundary:'Código y revisión exclusivamente; no verifica contenido de planos.'},
 {id:'change_dossier',kind:'tool',title:'Conciliar expediente exacto',path:'/expediente-cambio',receipt:'ledger',boundary:'Relectura tabular y consistencia de recibos; el contenido real de las láminas sigue pendiente.'},
 {id:'content_review',kind:'human',title:'Revisar contenido con un profesional'}
];
const scopeKey=d=>d.project.id+'|'+d.project.createdAt;
function sameTemplateScope(item){
 const template=TEMPLATES.bounded_change.rows.find(x=>x[0]===item?.id);
 return !!template&&!item.custom&&item.title===template[3]&&item.description===template[4]&&
  item.phase===template[1]&&item.discipline===template[2]&&item.applicability===template[5];
}
function matchingEvidence(i,receipt){
 return Boolean(receipt&&i.revision&&i.evidence.some(e=>e.revision===i.revision&&e.name===receipt.name&&e.sha256===receipt.sha256&&e.bytes===receipt.bytes));
}
export function deriveWorkPlan(dossier,asOf,current=null,{readOnly=false}={}){
 if(dossier?.project?.template!=='bounded_change')return null;
 const report=deriveProject(dossier,asOf),archived=!!dossier.project.archivedAt;
 const inSession=!readOnly&&!archived&&current?.session?.kind==='project'&&current.session.key===scopeKey(dossier);
 const entries=inSession?current.entries||{}:{};
 const entriesCount=['closure','gate','register','mapping','ledger'].filter(k=>!!entries[k]).length;
 const rows=STEPS.map(step=>{
  const r=report.items.find(i=>i.id===step.id),i=dossier.items.find(i=>i.id===step.id);
  // The base template may be customized, archived or marked N/A by the
  // operator; none is authority to execute a workflow or infer scope.
  if(!r||r.archived)return {...step,state:'scope_changed',status:'Fuera de la lista activa',reason:'El requisito de plantilla no está activo. Confirma el alcance antes de usar este plan.',action:null};
  const common={...step,itemId:r.id,itemTitle:r.title,owner:r.owner,revision:r.revision,required:r.required,pending:r.pendingApplicability,documentStatus:r.status};
  if(!sameTemplateScope(i))return {...common,state:'scope_changed',status:'Alcance modificado por el operador',reason:'No se infiere la relación entre el requisito modificado y una herramienta. Revisa su alcance.',action:{kind:'item',id:r.id,label:'Comprobar alcance del requisito'}};
  if(r.validNA)return {...common,state:'na',status:'No aplica declarado',reason:'Decisión registrada; no infiere que otras tareas sean innecesarias.',action:null};
  if(!r.required)return {...common,state:'optional',status:'Opcional declarado',reason:'El requisito no bloquea los requeridos; su aplicabilidad y revisión no se deducen.',action:{kind:'item',id:r.id,label:'Consultar requisito'}};
  const receipt=entries[step.receipt];
  // A gate report without its exact register, and a ledger without original
  // session dependencies, are never treated as current session artifacts.
  const available=!!receipt&&(step.receipt!=='gate'||!!entries.register)&&(step.receipt!=='ledger'||!!(entries.closure&&entries.gate&&entries.register&&entries.mapping));
  const matched=available&&matchingEvidence(i,receipt);
  const blockedLedger=available&&step.receipt==='ledger'&&receipt.declaredStatus==='blocked';
  const sessionEvidence=available?((blockedLedger?'El expediente conservado declara bloqueos. ':'')+(matched?'Coincide con evidencia de la revisión actual.':'Archivo exacto en memoria; no está vinculado a esta revisión.')):'Sin recibo en esta sesión.';
  const action={kind:'item',id:r.id,label:r.pendingApplicability?'Ir a decisión de aplicabilidad':r.reviewed?'Consultar requisito del plan':r.status==='missing'?'Ir a completar requisito':'Ir a revisar requisito'};
  if(r.pendingApplicability)return {...common,state:'human',status:'Aplicabilidad pendiente',reason:'Confirma si corresponde o justifica No aplica; ningún archivo decide esto.',sessionEvidence:step.kind==='tool'?sessionEvidence:null,action};
  // A blocked ledger may be a useful received evidence artifact, but it
  // cannot advance the work plan as if the package matched, even if another
  // revision/checklist evidence was declared reviewed.
  // Combined receipt scope is a prerequisite to *all* current guidance,
  // even if an earlier checklist review exists or arbitrary evidence was
  // attached. Do not revoke historical declarations or infer a new scope.
  if(step.receipt==='ledger'){
   const incompatible=['tabular_closure','title_gate'].some(id=>{
    const x=report.items.find(z=>z.id===id),original=dossier.items.find(z=>z.id===id);
    return !x||x.archived||x.validNA||x.pendingApplicability||!x.required||!sameTemplateScope(original);
   });
   if(incompatible)return {...common,state:'scope_changed',status:'Alcance por comprobar',reason:'El expediente conjunto requiere cierre y control compatibles con su alcance actual. Una revisión previa o un archivo no resuelve esta discrepancia. No se cambia ninguna aplicabilidad.',sessionEvidence,action:{kind:'item',id:r.id,label:'Comprobar alcance del requisito'}};
  }
  if(blockedLedger)return {...common,state:'tool',status:'Expediente con bloqueos',reason:'Abre el expediente para resolver las discrepancias; no equivale a aprobación ni a entrega.',sessionEvidence,action:{kind:'route',path:step.path,label:'Resolver bloqueos del expediente'}};
  if(r.reviewed)return {...common,state:'documented',status:'Revisión declarada vigente',reason:'Según revisión y hashes del checklist; no autentica ni verifica contenido técnico.',sessionEvidence:step.kind==='tool'?sessionEvidence:null,action:null};
  if(step.kind==='human')return {...common,state:'human',status:r.status==='missing'?'Falta evidencia':'Decisión o revisión humana',reason:r.nextAction,action};
  if(available||r.currentEvidence>0)return {...common,state:'human',status:available?'Recibo disponible · decisión humana':'Evidencia registrada · decisión humana',reason:available&&!matched?'Adjunta únicamente el recibo pertinente a la revisión explícita y revisa sus límites.':r.nextAction,sessionEvidence,action:{...action,label:available&&!matched?'Adjuntar y revisar requisito':action.label}};
  if(step.receipt==='ledger'){
   if(!(entries.closure&&entries.gate&&entries.register))return {...common,state:'tool',status:'Faltan recibos exactos',reason:'Selecciona el ZIP de cierre, control y registro actuales; confirma explícitamente los vínculos de cambio a lámina.',sessionEvidence,action:{kind:'route',path:step.path,label:'Preparar expediente con recibos exactos'}};
  }
  return {...common,state:'tool',status:'Herramienta disponible · requiere fuentes',reason:'Abre la herramienta, selecciona fuentes exactas y confirma explícitamente el alcance. No se ejecuta desde aquí.',sessionEvidence,action:{kind:'route',path:step.path,label:'Abrir '+step.title.toLowerCase()}};
 });
 // Guide the declared scope first, then the independent applicability
 // decisions, then the bounded tool/review stages. Do not reorder by guess.
 const blocking=rows.filter(r=>r.required&&r.action&&!['documented','na','optional'].includes(r.state));
 const next=blocking.find(r=>['change_scope','source_register'].includes(r.id))||blocking.find(r=>r.pending)||blocking[0]||null;
 const extra=report.items.filter(r=>!r.archived&&r.counted&&!r.reviewed&&!STEPS.some(s=>s.id===r.id));
 const fallback=extra[0]?{itemId:extra[0].id,itemTitle:extra[0].title,title:'Otro requisito requerido',status:extra[0].nextAction,reason:'Requisito adicional declarado por el operador.',action:{kind:'item',id:extra[0].id,label:'Consultar requisito adicional'}}:null;
 const scopeChanged=rows.some(r=>r.state==='scope_changed'||r.state==='optional'||(['change_scope','source_register','content_review'].includes(r.id)&&r.state==='na'));
 const excludedScope=rows.find(r=>['change_scope','source_register'].includes(r.id)&&['scope_changed','optional','na'].includes(r.state));
 const scopeAction=excludedScope?.itemId?{...excludedScope,status:'Comprobar el alcance declarado',reason:'Este prerrequisito de la plantilla está excluido o modificado. Revisa el encargo antes de seguir el plan.',action:{kind:'item',id:excludedScope.itemId,label:'Comprobar alcance del requisito'}}:null;
 return {archived,readOnly,inSession,entriesCount,rows,next:archived||readOnly||excludedScope&&!scopeAction?null:scopeAction||next||fallback,scopeChanged,summary:report.summary};
}
