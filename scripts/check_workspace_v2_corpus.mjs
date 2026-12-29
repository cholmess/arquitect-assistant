import fs from 'node:fs';
import path from 'node:path';
import {webcrypto} from 'node:crypto';
const dir=process.argv[2];
const urls=new Map();
function moduleUrl(name){
 if(urls.has(name))return urls.get(name);
 let source=fs.readFileSync(path.join(dir,name+'.js'),'utf8');
 source=source.replace(/from\s+['"]\.\/([A-Za-z0-9_-]+)['"]/g,(_,dep)=>"from '"+moduleUrl(dep)+"'");
 const url='data:text/javascript;base64,'+Buffer.from(source).toString('base64');urls.set(name,url);return url;
}
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto});
const v=await import(moduleUrl('workspaceExtensionsModel'));
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const cases=JSON.parse(fs.readFileSync(0,'utf8'));let failed=0;
for(const c of cases){
 let actual;
 try{const r=await v.importWorkspaceVersioned(c.raw,{enableV2:true});actual={accepted:true,derived:r.derived};}
 catch(error){actual={accepted:false};}
 const equal=canonical(actual)===canonical(c.expected);
 if(!equal){failed++;console.log('MISMATCH',c.name,'expected',c.expected.accepted,'actual',actual.accepted);if(actual.accepted&&c.expected.accepted){console.log(JSON.stringify(actual.derived[0].milestoneFreshness),JSON.stringify(c.expected.derived[0].milestoneFreshness));}}
 else console.log('PASS',c.name);
}
console.log(cases.length-failed+'/'+cases.length,'matched');
if(failed)process.exitCode=1;
