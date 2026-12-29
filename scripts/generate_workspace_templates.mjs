// Generate reviewed immutable template seed data used by Python replay.
// Usage: node scripts/generate_workspace_templates.mjs path/to/dossierModel.js
import fs from 'node:fs';
if(process.argv.length!==3)throw new Error('Provide reviewed dossierModel.js');
const source=fs.readFileSync(process.argv[2],'utf8');
const {createDossier,addDiscipline,TEMPLATES,DISCIPLINES,requiresRouteConfirmation}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const templates={},disciplineItems={};
for(const name of Object.keys(TEMPLATES)){
 const d=createDossier({id:'qa-'+name,template:name,name:'Synthetic template',...(requiresRouteConfirmation(name)?{routeConfirmation:{confirmed:true,professional:'QA synthetic professional',reference:'Synthetic seed only'}}:{})},'QA');
 templates[name]={items:d.items,activeDisciplines:d.activeDisciplines};
 for(const discipline of Object.keys(DISCIPLINES).filter(x=>!d.activeDisciplines.includes(x))){
  const extended=addDiscipline(d,discipline,'QA');
  const added=extended.items.slice(d.items.length);
  if(disciplineItems[discipline]&&JSON.stringify(disciplineItems[discipline])!==JSON.stringify(added))throw new Error('Discipline seed differs by template: '+discipline);
  disciplineItems[discipline]=added;
 }
}
console.log(JSON.stringify({schema:'project-workspace/v1',templates,disciplineItems},null,2));
