import {addItem,createDossier,editItem,editable} from './dossierModel';

export const plusEnabled=()=>process.env.REACT_APP_ENABLE_EDIVETRA_PLUS==='true';
export function validatePlusDraft(value){
 if(!value||Object.getPrototypeOf(value)!==Object.prototype||Object.keys(value).sort().join(',')!=='code,name,report_sha256,schema,source_status'||
    value.schema!=='edivetra-plus-project-draft/v1'||!['synthetic','operator_declared'].includes(value.source_status)||value.code!==''||typeof value.name!=='string'||!value.name||
    value.name.length>120||value.name!==value.name.trim()||/[\p{Cc}\p{Cf}\p{Cs}\u2028\u2029]/u.test(value.name)||
    typeof value.report_sha256!=='string'||!(/^[a-f0-9]{64}$/).test(value.report_sha256))return null;
 return {schema:value.schema,name:value.name,code:'',report_sha256:value.report_sha256,source_status:value.source_status};
}
export function createFromPlus(draft,actor,plusDraft){
 const dossier=createDossier(draft,actor),initial=validatePlusDraft(plusDraft);
 if(!initial)return dossier;
 const values={title:'Informe de factibilidad experimental · por revisar',
  description:(initial.source_status==='synthetic'?'Ejemplo ficticio, no corresponde a terreno real. ':'Datos declarados sin verificación externa. ')+'Referencia declarada del escenario Plus (SHA-256 del JSON: '+initial.report_sha256+'). Adjuntar el original descargado, confirmar si corresponde a este proyecto y solicitar revisión profesional. No acredita cabida, viabilidad, disponibilidad ni cumplimiento. No se ha recibido ni revisado evidencia.',
  phase:'scope',discipline:'costs',required:true,owner:'',role:'',revision:'',dueDate:''};
 if(dossier.project.template==='prospect_feasibility'){const report=dossier.items.find(i=>i.id==='prospect_report');return editItem(dossier,report.id,{...Object.fromEntries(editable.map(k=>[k,report[k]])),description:values.description},actor,'Registrar referencia declarada del informe Plus pendiente de recibir');}
 return addItem(dossier,values,actor);
}
