// In-memory, explicit comparison of already verified experimental reports.
// No source authentication, market evidence, ranking, persistence or network.
import {sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {REQUEST_SCHEMA,MAX_REPORT,SITE_FIELDS,GEOMETRY_FIELDS,SCENARIO_FIELDS,SITE_CHOICES,validatePlusReport} from './plusFeasibilityModel';

export const MAX_FROZEN_SCENARIOS=6;
const verifiedSnapshots=new WeakSet();
const need=(value,msg='El escenario no coincide con los bytes exactos del informe actual.')=>{if(!value)throw new Error(msg);};
const hex=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const eq=(a,b)=>Object.is(a,b)||a!==null&&b!==null&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&eq(a[k],b[k]));
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const ordered=(object,fields)=>Object.fromEntries(fields.map(k=>[k,object[k]]));
const encode=s=>new TextEncoder().encode(s);
const validText=(v,max)=>typeof v==='string'&&v.length>=1&&v.length<=max&&v.trim()===v&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v);
const finiteRange=(v,min,max)=>typeof v==='number'&&Number.isFinite(v)&&v>=min&&v<=max;
const deepFreeze=x=>{if(x&&typeof x==='object'){Object.values(x).forEach(deepFreeze);Object.freeze(x);}return x;};

export function selectableRows(currentResult){
 const r=currentResult?.report;
 if(!hex(currentResult?.rawSha)||r?.status!=='scenario_ready'||!Array.isArray(r.economics?.scenarios)||r.economics.scenarios.length>3)return [];
 return r.economics.scenarios.flatMap((row,index)=>row?.status==='evaluated'&&validText(row.label,80)?[{index,label:row.label}]:[]);
}

export async function freezeScenario(currentResult,rowIndex,csvImportId=null,current=()=>true){
 need(current()&&Number.isInteger(rowIndex)&&rowIndex>=0&&rowIndex<3,'Selecciona explícitamente una alternativa evaluada vigente.');
 need(currentResult&&hex(currentResult.rawSha)&&currentResult.bytes instanceof Uint8Array&&currentResult.bytes.byteLength>0&&currentResult.bytes.byteLength<=MAX_REPORT);
 need(csvImportId===null||hex(csvImportId),'Identidad de importación CSV inválida.');
 const bytes=Uint8Array.from(currentResult.bytes),rawSha=currentResult.rawSha;
 const stable=()=>current()&&currentResult.rawSha===rawSha&&currentResult.bytes instanceof Uint8Array&&currentResult.bytes.length===bytes.length&&bytes.every((v,i)=>currentResult.bytes[i]===v);
 need(await sha256Bytes(bytes)===rawSha&&stable());
 const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes),r=parseReleaseJSON(raw,MAX_REPORT);
 need(eq(r,currentResult.report)&&r.status==='scenario_ready','El informe no está vigente o está bloqueado.');
 const field='"report_sha256":"'+r.report_sha256+'",';
 need(hex(r.report_sha256)&&raw.indexOf(field)>=0&&raw.indexOf(field)===raw.lastIndexOf(field));
 need(await sha256Bytes(encode(raw.replace(field,'')))===r.report_sha256&&stable());
 const site=r.site,geometry=r.geometry?.assumptions,rows=r.economics?.scenarios;
 need(exact(site,SITE_FIELDS)&&exact(geometry,GEOMETRY_FIELDS)&&Array.isArray(rows)&&rows.length>=1&&rows.length<=3);
 need(validText(site.label,120)&&validText(site.source_note,500)&&(site.lot_reference===null||validText(site.lot_reference,120))&&((site.latitude===null&&site.longitude===null)||(finiteRange(site.latitude,-90,90)&&finiteRange(site.longitude,-180,180))));
 for(const [k,options] of Object.entries(SITE_CHOICES))need(options.some(([v])=>v===site[k]));
 need(csvImportId===null||site.source_status==='operator_declared','Un ejemplo ficticio no puede provenir de una lista propia importada.');
 const scenarios=rows.map(row=>{need(validText(row.label,80)&&exact(row.assumptions,SCENARIO_FIELDS.filter(k=>k!=='label')));return ordered({label:row.label,...row.assumptions},SCENARIO_FIELDS);});
 // Current parent sent exactly this ordered JSON request. Rebind the echoed
 // assumptions to its raw request SHA, not a convenient reserialized report.
 const request={schema:REQUEST_SCHEMA,site:ordered(site,SITE_FIELDS),geometry:ordered(geometry,GEOMETRY_FIELDS),financial_scenarios:scenarios};
 need(hex(r.request_sha256)&&await sha256Bytes(encode(JSON.stringify(request)))===r.request_sha256&&stable());
 validatePlusReport(r,request,r.request_sha256);
 const row=rows[rowIndex];need(row?.status==='evaluated'&&stable()&&eq(r,currentResult.report),'Sólo se puede congelar una alternativa evaluada del informe vigente.');
 // Copy only the selected declared assumptions and metrics, not raw report
 // bytes or other alternatives. Raw/report/row identity can be compared later.
 const snapshot=deepFreeze({id:rawSha+':'+rowIndex,rawSha,rowIndex,csvImportId,sourceStatus:site.source_status,siteLabel:site.label,sourceNote:site.source_note,
  plannedUse:site.planned_use,geometryAssumptions:{...geometry},row:{...row,assumptions:{...row.assumptions},reasons:[...row.reasons]}});
 verifiedSnapshots.add(snapshot);return snapshot;
}

export function addFrozenScenario(entries,entry){
 need(verifiedSnapshots.has(entry),'Sólo se admiten filas congeladas desde un informe exacto verificado.');
 need(Array.isArray(entries)&&entries.length<MAX_FROZEN_SCENARIOS,'Máximo seis alternativas congeladas. Quita alguna antes de agregar otra.');
 need(!entries.some(e=>e.id===entry.id),'Esta alternativa del informe exacto ya está en la comparación.');
 return [...entries,entry];
}

export function withdrawFrozenScenarios(entries,csvImportId){
 if(!hex(csvImportId))return entries;
 return entries.filter(e=>e.csvImportId!==csvImportId);
}
