import {LOCAL_KEY,readLocalWorkspace} from './dossierModel';
import {V2_LOCAL_KEY,V2_SCHEMA} from './workspaceExtensionsModel';
import {readLocalV2} from './workspaceV2Storage';
import {deriveProject,localCivilDate} from './dossierReportModel';

export const origin=d=>d.project.id+'|'+d.project.createdAt;
// The body of a shared project: the same portfolio format, with one project.
export const alone=(dossier,extensions=[])=>({schema:V2_SCHEMA,workspace:{schema:'project-workspace/v1',projects:[dossier],selectedId:null,updatedAt:dossier.project.updatedAt},extensions});
// What the office kept when the project moved tells whether this copy is still that one.
export const sameCopy=(d,extensions,kept)=>{
 const entries=[...d.history,...extensions.flatMap(e=>e.events)];
 return entries.length===kept.origin_events&&d.history[d.history.length-1].at===kept.origin_last;
};
// Reads the portfolio of this browser and never writes it.
export async function readPortfolio(storage=globalThis.localStorage){
 let workspace,extensions=[];
 if(storage.getItem(V2_LOCAL_KEY)!==null)({workspace,extensions}=(await readLocalV2(storage)).body);
 else if(storage.getItem(LOCAL_KEY)!==null)workspace=readLocalWorkspace(storage);
 else return [];
 return workspace.projects.map(d=>{
  const own=extensions.filter(e=>e.project.id===d.project.id),s=deriveProject(d,localCivilDate());
  return {origin:origin(d),id:d.project.id,name:d.project.name,owner:d.project.owner,due:d.project.dueDate,archived:!!d.project.archivedAt,
   required:s.summary.required,reviewed:s.summary.reviewed,entries:d.history.length+own.reduce((n,e)=>n+e.events.length,0),dossier:d,extensions:own,body:alone(d,own)};
 });
}
