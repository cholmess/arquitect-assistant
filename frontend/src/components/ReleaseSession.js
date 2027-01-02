import {GATE_OUTLINE_POLICY} from './gateTitleProfileModel';
import React,{createContext,useContext,useEffect,useRef,useState} from 'react';
import {Alert,Button,Chip,Paper,Stack,Typography} from '@mui/material';
import {Link} from 'react-router-dom';
import {readFile,sha256Bytes,readLocalWorkspace,validateDossier,LOCAL_KEY} from './dossierModel';
import {ledgerReceiptFile,sessionLedgerFilesMatch,STRICT_PDF_POLICY} from './ledgerReceiptSource';

const MIB=1024*1024;
// Deliberately no import of the experimental v2 storage implementation.
const V2_LOCAL_KEY='arquitect-assistant:project-workspace:v2';
// A project of the shared office lives in the server: its session lasts while
// the same person is signed in on this browser.
const OFFICE_KEY='edivetra:oficina';
const KEYS={v2:V2_LOCAL_KEY,office:OFFICE_KEY};
const LIMITS={closure:16*MIB,gate:8*MIB,register:256*1024,mapping:256*1024,ledger:8*MIB};
const EXT={closure:'.zip',gate:'.json',register:'.csv',mapping:'.csv',ledger:'.json'};
const LABELS={closure:'ZIP de cierre',gate:'JSON de control',register:'Registro de láminas',mapping:'Mapeo cambio–lámina',ledger:'Expediente JSON'};
const SHA=/^[0-9a-f]{64}$/;
const DEMO_BASE='/examples/retail-mep-pilot/';
export const DEMO_PINS=Object.freeze({
 'closure-config.json':[1399,'e4f593354e7770cbcfa5cf49c9c379028e5ff876b7b62d949ee3a4012486df3a'],
 'gate-config.json':[275,'b1a123299003eaea24a007317b5bd51e8f1addd281d81ec9ccd86d5baf7a23bd'],
 'local-017-planos.dxf':[19866,'9e87c4f50f12a3dd2de507c10f12c813fb54db8956869618d801f5b26dca2340'],
 'local-017-planos.pdf':[3085,'8ecad939bcd47f963df52b1a4a753b57cfaa8d077faa039a3f46948d7529895c'],
 'local017-boq.csv':[160,'1ef686030c279295eb5c67065eec7f8d93210aea6a36817c738425fa11e96a50'],
 'local017-eett.docx':[36968,'1b94264c4c764a5f7a46b9c89a64eb0de6a6a532c723f1e17f2ff625a381b995'],
 'local017-equipos.xlsx':[5079,'1c0c1b6328440d81f1053793ed65c730bf16cb0a3c18b74a3bc31909d827b1d1'],
 'sheet-bindings.csv':[166,'7441d94c7c7b917ef91c94c42b68b90fa7c00b53b4ba8e121aec815e18bda263'],
 'sheet-register.csv':[363,'a0b112d98b7d90a135942036e956b76cdc124799db2ce0d94a381a4e325a8de4'],
 'change-sheet-mapping.csv':[97,'a6cdd2d5456d4453ef4f08473c12904e734d2b2003481fd20ecaf28a478093d9'],
});
const empty=()=>({session:null,version:0,entries:Object.freeze({}),demoInputs:null});
const invalid=()=>new Error('La sesión o sus fuentes cambiaron. Revisa y vuelve a elegir los archivos.');
const projectKey=p=>p&&p.id&&p.createdAt?p.id+'|'+p.createdAt:null;
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const same=(a,b)=>canonical(a)===canonical(b);
const extendsDossier=(next,prior)=>!!next&&!next.project.archivedAt&&projectKey(next.project)===projectKey(prior.project)&&
 next.history.length>=prior.history.length&&same(next.history.slice(0,prior.history.length),prior.history)&&
 !next.history.slice(prior.history.length).some(e=>e.type==='project_archived'||e.type==='project_restored');
const readBasis=(raw=globalThis.localStorage.getItem(LOCAL_KEY))=>{
 if(raw!==null&&!raw.trim())throw invalid();
 const workspace=raw===null?null:readLocalWorkspace({getItem:()=>raw});
 return {raw,workspace,dossier:workspace?.projects.find(d=>d.project.id===workspace.selectedId)||null};
};
async function metadata(role,file){
 if(!(file instanceof File)||!file.name.toLowerCase().endsWith(EXT[role])||!file.size||file.size>LIMITS[role])throw new Error('Archivo de sesión inválido o supera el límite del expediente.');
 const bytes=await readFile(file);
 if(bytes.byteLength!==file.size)throw new Error('Tamaño de archivo no coincide.');
 return Object.freeze({role,file,name:file.name,bytes:file.size,sha256:await sha256Bytes(bytes)});
}
async function loadDemoFiles(){
 const files={};
 for(const [name,[size,sha]] of Object.entries(DEMO_PINS)){
  const r=await fetch(DEMO_BASE+name,{cache:'no-store',redirect:'error'});
  if(!r.ok)throw new Error('No se pudo cargar el ejemplo sintético.');
  const reader=r.body?.getReader();if(!reader)throw new Error('Lectura segura de ejemplo no disponible.');
  const chunks=[];let received=0;
  try{
   while(true){const {done,value}=await reader.read();if(done)break;
    received+=value.byteLength;if(received>size)throw new Error('El ejemplo supera su tamaño verificado.');
    chunks.push(value);
   }
  }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
  const blob=new Blob(chunks,{type:r.headers?.get('content-type')||''});
  if(blob.size!==size||await sha256Bytes(await readFile(blob))!==sha)throw new Error('El ejemplo sintético difiere de los archivos verificados.');
  files[name]=new File([blob],name,{type:blob.type});
 }
 return Object.freeze(files);
}

const Context=createContext(null);
export function useReleaseSession(){return useContext(Context);}
export function ReleaseSessionProvider({children}){
 const [state,setState]=useState(empty),ref=useRef(state),counter=useRef(0),bound=useRef(null);
 const update=next=>{ref.current=next;setState(next);return next;};
 // Check synchronously even before a queued StorageEvent is delivered. No
 // state update here: callers also use these selectors during rendering.
 const refreshBinding=()=>{
  if(ref.current.session?.kind!=='project')return true;
  const basis=bound.current;if(!basis)return false;
  try{
   if(KEYS[basis.mode])return globalThis.localStorage.getItem(KEYS[basis.mode])===basis.raw;
   if(globalThis.localStorage.getItem(V2_LOCAL_KEY)!==null)return false;
   const raw=globalThis.localStorage.getItem(LOCAL_KEY);
   if(raw===basis.raw)return true;
   if(!basis.persisted)return false;
   const actual=readBasis(raw);
   if(!extendsDossier(actual.dossier,basis.dossier))return false;
   bound.current={...basis,raw:actual.raw,dossier:actual.dossier};return true;
  }catch{return false;}
 };
 const current=()=>refreshBinding()?ref.current:empty();
 const capture=()=>({id:refreshBinding()?ref.current.session?.id??null:null,version:ref.current.version});
 const matches=t=>!!t&&t.id!==null&&refreshBinding()&&ref.current.session?.id===t.id&&ref.current.version===t.version;
 const requireTicket=t=>{if(!matches(t))throw invalid();};
 const start=(kind,key,name,basis=null,home='/proyectos')=>{
  if(!key||!name)throw new Error('Selecciona un proyecto o el ejemplo sintético.');
  const s=Object.freeze({id:++counter.current,kind,key,name,home});
  bound.current=basis;update({...empty(),session:s});return capture();
 };
 const clear=()=>{bound.current=null;update(empty());};
 const startProject=(d,{mode='v1',raw,persisted=true,conflict=false,home}={})=>{
  validateDossier(d);
  if(conflict||d.project.archivedAt||typeof persisted!=='boolean'||!['v1','v2','office'].includes(mode))throw new Error('Selecciona un proyecto activo con una copia local sin conflicto.');
  if(KEYS[mode]){
   // Caller must be the v2 workspace controller with its fully replay-
   // validated selected snapshot. This synchronous handoff only accepts its
   // exact observed raw key; never use or modify the historical v1 copy.
   if(!persisted||typeof raw!=='string'||!raw||globalThis.localStorage.getItem(KEYS[mode])!==raw)throw invalid();
   return start('project',projectKey(d.project),d.project.name,{mode,persisted,raw,dossier:d},home);
  }
  if(globalThis.localStorage.getItem(V2_LOCAL_KEY)!==null)throw invalid();
  const actual=readBasis();
  if(persisted&&(!actual.dossier||!same(actual.dossier,d)))throw invalid();
  return start('project',projectKey(d.project),d.project.name,{mode,persisted,raw:actual.raw,dossier:d});
 };
 const rename=()=>{const s=ref.current.session,d=bound.current?.dossier;if(s?.kind==='project'&&d&&s.name!==d.project.name)
  update({...ref.current,session:Object.freeze({...s,name:d.project.name})});};
 const projectSelection=(d,{mode='v1',raw,persisted=true,conflict=false}={})=>{
  const s=ref.current.session;if(!s)return;
  if(s.kind==='demo'){if(d)clear();return;}
  const basis=bound.current;
  if(conflict||!basis||basis.mode!==mode||basis.persisted!==persisted||!extendsDossier(d,basis.dossier)){clear();return;}
  if(KEYS[mode]){
   // Refresh only from the same-tab validated CAS result; any raw change
   // without that explicit controller handoff invalidates pending tickets.
   try{if(!persisted||typeof raw!=='string'||!raw||globalThis.localStorage.getItem(KEYS[mode])!==raw){clear();return;}}
   catch{clear();return;}
   bound.current={...basis,raw,dossier:d};rename();return;
  }
  if(!refreshBinding()){clear();return;}
  // Persisted selection must equal the actual selected copy. Memory opt-out
  // deliberately retains no persisted identity claim, only the observed raw.
  if(persisted&&!same(d,bound.current.dossier)){const actual=readBasis();if(!actual.dossier||!same(actual.dossier,d)){clear();return;}}
  bound.current={...bound.current,dossier:d};rename();
 };
 useEffect(()=>{
  const listener=e=>{
   if(ref.current.session?.kind!=='project')return;
   const basis=bound.current;
   if(KEYS[basis?.mode]){
    if(e.key===null||e.key===KEYS[basis.mode]&&(e.newValue!==basis.raw||!refreshBinding()))clear();
    return;
   }
   if(e.key===V2_LOCAL_KEY&&e.newValue!==null){clear();return;}
   if(e.key===LOCAL_KEY||e.key===null){
    // Check the event's actual intermediate value as well as the current
    // storage. A rapid archive/delete/selection change followed by restore
    // must not resurrect an earlier project-scoped session.
    try{
     const basis=bound.current,changed=e.key===null?null:e.newValue;
     if(!basis||e.key===null||(!basis.persisted?changed!==basis.raw:!extendsDossier(readBasis(changed).dossier,basis.dossier))||!refreshBinding())clear();
     else rename();
    }catch{clear();}
   }
  };
  window.addEventListener('storage',listener);return()=>window.removeEventListener('storage',listener);
 },[]);
 const invalidate=role=>{
  const prev=ref.current;if(!prev.session)return;if(!refreshBinding()){clear();return;}
  const e={...prev.entries};
  if(role==='closure'){delete e.closure;delete e.mapping;delete e.ledger;}
  else if(role==='gate'){delete e.gate;delete e.register;delete e.mapping;delete e.ledger;}
  else if(role==='mapping'){delete e.mapping;delete e.ledger;}
  else if(role==='ledger'){delete e.ledger;}
  else throw new Error('Rol de sesión desconocido.');
  update({...prev,entries:Object.freeze(e),version:prev.version+1});
 };
 const put=(t,entries)=>{requireTicket(t);return update({...ref.current,entries:Object.freeze(entries),version:ref.current.version+1});};
 const storeClosure=async(file,t,receiptSha)=>{
  requireTicket(t);if(receiptSha!==undefined&&!SHA.test(receiptSha))throw invalid();
  const m=await metadata('closure',file);requireTicket(t);const entry=Object.freeze({...m,...(receiptSha?{receiptSha}:{})});
  const e={...ref.current.entries,closure:entry};delete e.mapping;delete e.ledger;put(t,e);return entry;
 };
 const recoverClosure=async(file,upstream,proof,t)=>{
  // A downloaded archive may enter a project session only after an explicit
  // recovery decision and a fresh, exact server replay of its receipt/copies.
  // This never replaces an existing closure or adopts into a synthetic demo.
  const check=()=>{
   requireTicket(t);const s=ref.current,e=s.entries;
   if(s.session?.kind!=='project'||e.closure||!SHA.test(proof?.receiptSha||'')||
      !SHA.test(proof?.closure||'')||!e.gate||!e.register||
      e.gate.pdfIdentityPolicy!==STRICT_PDF_POLICY||
      e.gate.file!==upstream.gate||e.register.file!==upstream.register||
      e.gate.sha256!==proof.gate||e.register.sha256!==proof.register)throw invalid();
  };
  check();const m=await metadata('closure',file);check();
  if(m.sha256!==proof.closure)throw invalid();const entry=Object.freeze({...m,receiptSha:proof.receiptSha});
  const e={...ref.current.entries,closure:entry};delete e.mapping;delete e.ledger;put(t,e);return entry;
 };
 const storeGate=async(gate,register,expectedRegisterSha,t)=>{
  requireTicket(t);
  if(!SHA.test(expectedRegisterSha||''))throw new Error('El control no declara el SHA-256 del registro.');
  const g=await metadata('gate',gate),r=await metadata('register',register);
  let receipt;
  try{receipt=JSON.parse(await readFile(gate,true));}catch{throw new Error('El control de entrega no contiene un recibo JSON válido.');}
  requireTicket(t);if(r.sha256!==expectedRegisterSha||receipt.register_sha256!==expectedRegisterSha)throw new Error('El registro no coincide con el control de entrega.');
  if(receipt.pdf_identity_policy===GATE_OUTLINE_POLICY)throw new Error('El control PDF v3 por contorno sólo se admite por API manual; no se convierte a v2.');
  if(receipt.pdf_identity_policy!==STRICT_PDF_POLICY)throw new Error('Repite el control con la política PDF nativa literal estricta actual. Los recibos históricos no son controles vigentes.');
  const e={...ref.current.entries,gate:Object.freeze({...g,pdfIdentityPolicy:STRICT_PDF_POLICY}),register:r};delete e.mapping;delete e.ledger;put(t,e);return [g,r];
 };
 const hasUpstream=files=>{
  const e=ref.current.entries;
  return !!ref.current.session&&refreshBinding()&&['closure','gate','register'].every(k=>e[k]&&e[k].file===files[k]);
 };
 const storeMapping=async(file,upstream,t)=>{
  requireTicket(t);if(!hasUpstream(upstream))throw invalid();
  const m=await metadata('mapping',file);requireTicket(t);if(!hasUpstream(upstream))throw invalid();
  const e=ref.current.entries;
  const bound=Object.freeze({...m,upstream:Object.freeze(Object.fromEntries(['closure','gate','register'].map(k=>[k,e[k].sha256])))});
  const next={...e,mapping:bound};delete next.ledger;put(t,next);return bound;
 };
 const hasLedgerFiles=files=>sessionLedgerFilesMatch(current(),files);
 const storeLedger=async(report,files,t)=>{
  requireTicket(t);const prepared=ledgerReceiptFile(report,current(),files);
  const m=await metadata('ledger',prepared.file);requireTicket(t);
  if(!hasLedgerFiles(files))throw invalid();
  const entry=Object.freeze({...m,manifestSha256:prepared.manifestSha256,declaredStatus:prepared.declaredStatus,upstream:prepared.upstream});
  put(t,{...ref.current.entries,ledger:entry});return entry;
 };
 const ledgerAttachments=()=>{
  const s=current(),e=s.entries.ledger,d=bound.current?.dossier;
  if(s.session?.kind!=='project'||!e||!d||projectKey(d.project)!==s.session.key)return [];
  return d.items.flatMap(i=>i.evidence.filter(v=>v.sha256===e.sha256&&v.bytes===e.bytes&&v.name===e.name).map(v=>({
   itemId:i.id,title:i.title,revision:v.revision,current:!i.archived&&i.status!=='not_applicable'&&i.revision===v.revision
  })));
 };
 const startDemo=async()=>{
  const t=start('demo','retail-mep-pilot','Ejemplo sintético · local comercial');
  const files=await loadDemoFiles();requireTicket(t);
  update({...ref.current,demoInputs:files,version:ref.current.version+1});
 };
 const value={state,current,capture,matches,clear,startProject,projectSelection,invalidate,storeClosure,recoverClosure,storeGate,storeMapping,hasUpstream,hasLedgerFiles,storeLedger,ledgerAttachments,startDemo};
 return <Context.Provider value={value}>{children}</Context.Provider>;
}

// Remount route-local tool state whenever the explicitly named session changes.
export function ReleaseSessionTool({Component}){
 const release=useReleaseSession();
 return <Component key={release?.state.session?.id??'no-session'}/>;
}

export function ReleaseSessionBanner({primaryAction}={}){
 const release=useReleaseSession();
 if(!release)return null;
 const {session,entries}=release.current();
 if(!session)return <Alert severity="info" action={<Button color="inherit" component={Link} to="/caso-entrega">Ver flujo</Button>}>Sin sesión de entrega. Puedes usar los archivos manualmente o iniciar una sesión desde un proyecto o ejemplo sintético.</Alert>;
 return <Paper variant="outlined" sx={{p:1.5,borderColor:'primary.main'}}><Stack spacing={1}>
  <Stack direction={{xs:'column',sm:'row'}} justifyContent="space-between" alignItems={{sm:'center'}}>
   <Typography fontWeight={700}>Sesión de entrega: {session.name}</Typography>
   <Button color="error" size="small" onClick={()=>release.clear()}>Cerrar sesión y borrar archivos</Button>
  </Stack>
  <Typography variant="caption" color="text.secondary">Sólo en la memoria de esta pestaña: se pierde al recargar o cambiar de proyecto. Elegir un archivo no lo vincula al checklist ni ejecuta ninguna verificación.</Typography>
  {primaryAction}
  <Stack direction="row" useFlexGap flexWrap="wrap" spacing={.7}>{Object.entries(LABELS).map(([k,label])=><Chip key={k} size="small" color={entries[k]?'success':'default'} label={label+(entries[k]?' · en sesión':' · pendiente')}/>)}</Stack>
  {Object.entries(entries).map(([k,e])=><Typography key={k} variant="caption" sx={{overflowWrap:'anywhere'}}>{LABELS[k]}: {e.name} · {e.bytes} B · SHA-256 {e.sha256}</Typography>)}
 </Stack></Paper>;
}
