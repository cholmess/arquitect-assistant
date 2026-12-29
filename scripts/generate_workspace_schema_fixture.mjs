// Generate synthetic native frontend schema fixture for optional server snapshots.
// Usage: node scripts/generate_workspace_schema_fixture.mjs /path/to/dossierModel.js
// Redirect output to backend/tests/fixtures/workspace_model_v1.json when reviewed.
import fs from 'node:fs';
if (process.argv.length !== 3) throw new Error('Provide reviewed dossierModel.js path');
const RealDate=Date;
const fixed='2026-12-29T12:00:00.000Z';
globalThis.Date=class FixedDate extends RealDate {
  constructor(...a){super(...(a.length?a:[fixed]));}
  static now(){return RealDate.parse(fixed);}
};
const moduleSource=fs.readFileSync(process.argv[2],'utf8');
const { createDossier,editProject,addDiscipline,addItem,editItem,attachEvidence,transition,archiveItem,setProjectArchived,emptyWorkspace,saveProject,editable,exportWorkspace }=await import('data:text/javascript;base64,'+Buffer.from(moduleSource).toString('base64'));
const actor='Revisor declarado';
let d=createDossier({id:'project-fixture-a',name:'Proyecto de prueba ñ',code:'FIX-1',owner:'Responsable inicial',dueDate:'2027-01-20'},actor);
d=editProject(d,{name:'Proyecto de prueba ñ',code:'FIX-2',owner:'Responsable declarado',dueDate:'2027-02-01'},actor,'Cambio documental de alcance');
d=addDiscipline(d,'electricity',actor);
d=addItem(d,{title:'Anexo personalizado',description:'Nota de referencia',phase:'design',discipline:'architecture',required:false,owner:'',role:'',revision:'',dueDate:''},actor);
const custom=d.items.find(x=>x.custom).id;
d=archiveItem(d,custom,actor,'Fuera del alcance declarado');
const i=d.items.find(x=>x.id==='scope');
const fields=Object.fromEntries(editable.map(k=>[k,i[k]]));
d=editItem(d,'scope',{...fields,owner:'Arquitecta declarada',revision:'A'},actor,'Preparar revisión A');
d=attachEvidence(d,'scope',{name:'alcance-rev-A.pdf',sha256:'a'.repeat(64),bytes:12345,mime:'application/pdf',revision:'A',at:new Date().toISOString()},actor);
d=transition(d,'scope','reviewed',actor,'Revisión documental anotada');
d=transition(d,'scope','submitted',actor,'Ingreso declarado C-001');
d=transition(d,'costs','applicable',actor,'Aplica al contrato de prueba');
d=setProjectArchived(d,true,actor,'Archivo de prueba');
d=setProjectArchived(d,false,actor,'Restauración de prueba');
let w=saveProject(emptyWorkspace(),d);
w=saveProject(w,createDossier({id:'project-fixture-b',name:'Segundo proyecto',template:'application_dossier'},actor));
console.log(JSON.stringify(await exportWorkspace(w),null,2));
