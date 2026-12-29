// Real JS model fixture for Python V1/V2 seed, exact replay and extension parity.
import fs from 'node:fs';import path from 'node:path';import {fileURLToPath} from 'node:url';import {webcrypto,createHash} from 'node:crypto';
const dir=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../frontend/src/components'),urls=new Map();
function moduleUrl(name){if(urls.has(name))return urls.get(name);let s=fs.readFileSync(path.join(dir,name+'.js'),'utf8');s=s.replace(/from\s+['"]\.\/([A-Za-z0-9_-]+)['"]/g,(_,dep)=>"from '"+moduleUrl(dep)+"'");const u='data:text/javascript;base64,'+Buffer.from(s).toString('base64');urls.set(name,u);return u;}
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto});
const RealDate=Date,fixed='2026-12-29T12:00:00.000Z';globalThis.Date=class extends RealDate{constructor(...a){super(...(a.length?a:[fixed]));}static now(){return RealDate.parse(fixed);}};
const m=await import(moduleUrl('dossierModel')),v=await import(moduleUrl('workspaceExtensionsModel'));
const actor='Profesional sintético',template='bounded_change',data=Buffer.from('Evidencia documental sintética');
let d=m.createDossier({template,id:'bounded-fixture',name:'Cambio demo'},actor);
const i=d.items.find(x=>x.id==='change_dossier');
d=m.editItem(d,i.id,{...Object.fromEntries(m.editable.map(k=>[k,i[k]])),owner:actor,revision:'A'},actor,'Definir revisión');
d=m.attachEvidence(d,i.id,{name:'expediente.json',sha256:createHash('sha256').update(data).digest('hex'),bytes:data.length,mime:'application/json',revision:'A',at:fixed},actor);
let w=m.saveProject(m.emptyWorkspace(),d),body=v.optInWorkspaceV2(w,{acknowledged:true});
body=await v.appendWorkspaceExtension(body,d.project.id,{kind:'graph_add',actor,at:fixed,note:'Revisión humana posterior al expediente',payload:{downstream:'content_review',prerequisite:'change_dossier'}});
d=m.transition(d,i.id,'applicable',actor,'Cambio combinado aplicable');
d=m.addDiscipline(d,'architecture',actor);
d=m.setProjectArchived(d,true,actor,'Archivo de prueba');
w=m.saveProject(w,d);body=await v.updateWorkspaceV2Base(body,w);
const raw=await v.exportWorkspaceV2(body),parsed=await v.importWorkspaceVersioned(raw,{enableV2:true});
const historyChecks=[];for(let seq=1;seq<=d.history.length;seq++)historyChecks.push({seq,sha256:(await m.exportEnvelope(m.dossierAtHistory(d,seq))).sha256});
console.log(JSON.stringify({workspace:w,portableJson:raw,derived:parsed.derived,historyChecks}));
