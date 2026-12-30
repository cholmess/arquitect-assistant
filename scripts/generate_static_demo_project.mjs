// Explicit synthetic example of the real project model's received-only lifecycle.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {webcrypto,createHash} from 'node:crypto';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),dir=path.join(root,'frontend/src/components'),assets=path.join(root,'frontend/public/demo/assets'),urls=new Map();
function moduleUrl(name){if(urls.has(name))return urls.get(name);let s=fs.readFileSync(path.join(dir,name+'.js'),'utf8');s=s.replace(/from\s+['"]\.\/([A-Za-z0-9_-]+)['"]/g,(_,dep)=>"from '"+moduleUrl(dep)+"'");const u='data:text/javascript;base64,'+Buffer.from(s).toString('base64');urls.set(name,u);return u;}
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto});
const m=await import(moduleUrl('dossierModel')),real=Date,fixed='2026-12-29T12:00:00.000Z';globalThis.Date=class extends real{constructor(...args){super(...(args.length?args:[fixed]));}static now(){return real.parse(fixed);}};
const actor='Coordinación ficticia LUMEN',file='expediente-cambio.json',bytes=fs.readFileSync(path.join(assets,'documentary',file)),sha256=createHash('sha256').update(bytes).digest('hex');
let d=m.createDossier({template:'bounded_change',id:'demo-lumen-12',name:'LUMEN 12 · demostración ficticia',code:'LUMEN-DEMO'},actor);
const requirement=d.items.find(i=>i.id==='change_dossier');
d=m.editItem(d,requirement.id,{...Object.fromEntries(m.editable.map(k=>[k,requirement[k]])),owner:actor,revision:'DEMO-1'},actor,'Definir destino documental ficticio');
d=m.attachEvidence(d,requirement.id,{name:file,sha256,bytes:bytes.length,mime:'application/json',revision:'DEMO-1',at:fixed},actor);
const item=d.items.find(i=>i.id===requirement.id);
if(item.status!=='received'||item.review||item.submission||item.applicabilityDecision!==null||d.items.some(i=>i.status==='reviewed'||i.status==='submitted'))throw Error('Unexpected state');
fs.writeFileSync(path.join(assets,'documentary','proyecto-recibido.json'),JSON.stringify(await m.exportEnvelope(d)));
console.log('Exact received-only synthetic project',sha256);
