// Synthetic newly created retail profiles; no customer data. Existing fixture generator is unchanged.
import fs from 'node:fs';
const RealDate=Date,fixed='2026-12-29T12:00:00.000Z';
globalThis.Date=class extends RealDate{constructor(...args){super(...(args.length?args:[fixed]));}static now(){return RealDate.parse(fixed);}};
const source=fs.readFileSync(process.argv[2],'utf8');
const {createDossier,requiresRouteConfirmation,TEMPLATES,emptyWorkspace,saveProject,exportWorkspace,importWorkspace}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
let workspace=emptyWorkspace();
for(const template of Object.keys(TEMPLATES).filter(requiresRouteConfirmation)){
 const dossier=createDossier({id:'qa-'+template,template,name:'Synthetic retail fixture',routeConfirmation:{confirmed:true,professional:'Profesional DEMO',reference:'Solo prueba: ruta declarada y revisada 29-12-2026'}},'Registrador DEMO');
 workspace=saveProject(workspace,dossier);
}
const envelope=await exportWorkspace(workspace);
await importWorkspace(JSON.stringify(envelope));
console.log(JSON.stringify(envelope));
