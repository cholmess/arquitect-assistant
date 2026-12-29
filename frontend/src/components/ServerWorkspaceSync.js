import React,{useCallback,useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,Chip,Dialog,DialogActions,DialogContent,DialogTitle,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {exportWorkspace} from './dossierModel';
import {createServerWorkspaceClient,RemoteWorkspaceError,validWorkspaceId,validWorkspaceCredential,workspaceDigest} from './serverWorkspaceClient';

const clone=value=>JSON.parse(JSON.stringify(value));
const safeMessage=error=>error instanceof RemoteWorkspaceError?error.message:'No se pudo completar la operación. Revisa la cartera local y vuelve a intentarlo manualmente.';
const changed=()=>new RemoteWorkspaceError('local_changed','La cartera local cambió mientras se preparaba la operación. Revisa los cambios y confirma nuevamente; no se envió ni aplicó una copia.');
const sameBasis=(a,b)=>a===b;

export function downloadWorkspaceEnvelope(envelope,filename){
 const blob=new Blob([JSON.stringify(envelope,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob);
 const link=document.createElement('a');link.href=url;link.download=filename;
 try{document.body.appendChild(link);link.click();}finally{link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
}

/** Optional, explicit metadata sync. Parent retains ownership of the local
 * workspace: onLoad(next, expectedLocal, remoteInfo) must CAS-check the current
 * local basis and apply it explicitly, or throw / return false with no changes.
 * No local persistence or source file access is performed by this component.
 */
export default function ServerWorkspaceSync({enabled=false,workspace,onLoad,client:providedClient,download=downloadWorkspaceEnvelope,canOperate=null}){
 const guard=useRef(canOperate);guard.current=canOperate;
 const allowed=()=>!guard.current||guard.current()===true;
 const defaultClient=useRef(null);if(defaultClient.current===null)defaultClient.current=createServerWorkspaceClient({beforeRequest:allowed});
 const client=providedClient||defaultClient.current;
 const available=Boolean(enabled&&client.available());
 const [workspaceId,setWorkspaceId]=useState(''),[credentialReady,setCredentialReady]=useState(false),[consent,setConsent]=useState(false),
  [connected,setConnected]=useState(null),[remote,setRemote]=useState(null),[needsRead,setNeedsRead]=useState(false),
  [localInfo,setLocalInfo]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[confirmation,setConfirmation]=useState(null);
 const credentialInput=useRef(null),session=useRef(null),controllerRef=useRef(null),epoch=useRef(0),busyRef=useRef(false),remoteRef=useRef(null),staleRef=useRef(false),localRef=useRef(workspace);
 localRef.current=workspace;
 const setBasis=(value,stale=false)=>{remoteRef.current=value;staleRef.current=stale;setRemote(value);setNeedsRead(stale);};
 const disconnect=useCallback((render=true)=>{
  epoch.current+=1;controllerRef.current?.abort();controllerRef.current=null;session.current=null;busyRef.current=false;remoteRef.current=null;staleRef.current=false;
  if(credentialInput.current)credentialInput.current.value='';
  if(render){setConnected(null);setRemote(null);setNeedsRead(false);setWorkspaceId('');setCredentialReady(false);setConsent(false);setBusy('');setError('');setNotice('');setConfirmation(null);setLocalInfo(null);}
 },[]);
 useEffect(()=>()=>disconnect(false),[disconnect]);
 useEffect(()=>{if(!available)disconnect();},[available,disconnect]);
 useEffect(()=>{
  let current=true;
  if(!connected||!available){setLocalInfo(null);return ()=>{current=false;};}
  setLocalInfo({pending:true});
  workspaceDigest(workspace).then(digest=>{if(current)setLocalInfo({digest,count:workspace.projects.length});},()=>{if(current)setLocalInfo({invalid:true});});
  return ()=>{current=false;};
 },[workspace,connected,available]);

 async function operate(label,work,onSuccess,onFailure){
  const active=session.current;if(!available||!active||busyRef.current)return;
  const generation=epoch.current,controller=new AbortController();controllerRef.current=controller;busyRef.current=true;setBusy(label);setError('');setNotice('');
  const alive=()=>epoch.current===generation&&session.current===active&&!controller.signal.aborted;
  try{if(!allowed())throw changed();const value=await work(active,controller.signal,alive);if(alive())onSuccess?.(value);}
  catch(e){if(alive()&&e?.name!=='AbortError'){setError(safeMessage(e));onFailure?.(e);}}
  finally{if(epoch.current===generation&&controllerRef.current===controller){controllerRef.current=null;busyRef.current=false;setBusy('');}}
 }
 function readRemote(){
  if(!session.current||busyRef.current)return;
  setConfirmation(null);setBasis(null,true);
  return operate('Consultando copia remota…',(s,signal)=>client.get(s.id,s.token,signal),r=>{
   setBasis(r,false);
   if(r.kind==='unavailable')setNotice('No existe una copia accesible o la credencial no está autorizada. Puedes solicitar la creación explícita si tienes permiso de escritura; nunca se reemplazará una versión existente con la versión 0.');
   else setNotice('Copia remota consultada y verificada. Tu cartera local no cambió.');
  });
 }
 function connect(){
  if(!available||busyRef.current||session.current||!consent)return;
  const token=credentialInput.current?.value||'';
  if(!validWorkspaceId(workspaceId)||!validWorkspaceCredential(token)){setError('Identificador o credencial remota no compatible.');return;}
  epoch.current+=1;session.current={id:workspaceId,token};
  if(credentialInput.current)credentialInput.current.value='';setCredentialReady(false);setConnected(workspaceId);
  readRemote();
 }
 async function captureLocal(){
  const basis=localRef.current,current=clone(basis),digest=await workspaceDigest(current);
  if(localRef.current!==basis||JSON.stringify(localRef.current)!==JSON.stringify(current))throw changed();
  return {snapshot:current,digest};
 }
 function prepare(kind){
  const basis=remoteRef.current;if(!basis||staleRef.current||busyRef.current||(kind==='load'&&(basis.kind!=='snapshot'||typeof onLoad!=='function')))return;
  operate('Verificando cartera local…',async()=>({kind,basis,local:await captureLocal()}),pending=>{
   if(sameBasis(remoteRef.current,pending.basis)&&!staleRef.current)setConfirmation(pending);
  });
 }
 function confirm(){
  const pending=confirmation;if(!pending||busyRef.current)return;setConfirmation(null);
  operate(pending.kind==='save'?'Guardando copia remota…':'Aplicando copia remota…',async(s,signal,alive)=>{
   if(staleRef.current||!sameBasis(remoteRef.current,pending.basis))throw changed();
   const latest=await captureLocal();if(latest.digest!==pending.local.digest||!alive()||!allowed())throw changed();
   if(pending.kind==='save')return client.put(s.id,s.token,pending.basis.version,pending.local.snapshot,signal);
   if(typeof onLoad!=='function')throw changed();
   const info={workspaceId:s.id,version:pending.basis.version,digest:pending.basis.digest};
   const applied=await onLoad(clone(pending.basis.snapshot),clone(pending.local.snapshot),info);
   if(applied===false)throw changed();return null;
  },result=>{
   if(pending.kind==='save'){setBasis(result,false);setNotice(`Copia remota guardada en versión ${result.version}. No se modificó la cartera local.`);}
   else setNotice('Copia remota aplicada tras confirmación explícita. No se envió ningún cambio al servidor.');
  },e=>{
   // Once PUT was attempted, even an interrupted response can mean a commit.
   // Never retry blindly, and do not allow a stale/unknown remote basis.
   if(pending.kind==='save'&&e?.code!=='local_changed'){setBasis(null,true);setNotice('Vuelve a consultar la copia remota antes de intentar guardar. Tu cartera local se conserva.');}
  });
 }
 function backup(kind){
  const basis=remoteRef.current;
  if(kind==='remote'&&(!basis||basis.kind!=='snapshot'||staleRef.current))return;
  operate('Preparando respaldo JSON…',async s=>{
   const copy=kind==='remote'?basis.snapshot:(await captureLocal()).snapshot;
   return {envelope:await exportWorkspace(copy),filename:kind==='remote'?`cartera-remota-${s.id}-v${basis.version}.json`:'cartera-local-respaldo.json'};
  },({envelope,filename})=>{download(envelope,filename);setNotice('Respaldo JSON preparado. No incluye archivos fuente ni credenciales.');});
 }

 if(!enabled||!available)return <Paper variant="outlined" sx={{p:2}}><Stack spacing={1}><Typography variant="subtitle1" fontWeight={700}>Copia remota opcional</Typography><Alert severity="info">{enabled?'La copia remota sólo está disponible por HTTPS en este mismo sitio, con verificación SHA-256 y almacenamiento habilitado.':'Almacenamiento remoto deshabilitado. La cartera permanece local; no se envían datos.'}</Alert></Stack></Paper>;
 const usable=remote&&!needsRead&&!busy&&!localInfo?.pending&&!localInfo?.invalid&&!!localInfo?.digest;
 const snapshot=remote?.kind==='snapshot';
 return <Paper component="section" aria-label="Copia remota opcional" variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
  <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1}><Typography variant="subtitle1" fontWeight={700}>Copia remota opcional</Typography><Chip size="small" color={connected?'info':'default'} label={connected?(remote?.kind==='snapshot'?'Copia consultada':remote?.kind==='unavailable'?'Sin copia accesible':'Conexión solicitada'):'Desconectado'}/></Stack>
  <Typography variant="body2" color="text.secondary">Sólo metadatos de cartera, nombres, hashes e historial declarado. No se transfieren bytes de archivos fuente; no pegues su contenido sensible en notas. No es autenticación individual, firma, trabajo en equipo ni sincronización automática.</Typography>
  {!connected?<>
   <Alert severity="info">Necesitas un identificador y una credencial de espacio configurados por el administrador del servidor. La credencial sólo permanece en memoria durante esta conexión.</Alert>
   <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
    <TextField label="Identificador de espacio remoto" size="small" value={workspaceId} onChange={e=>setWorkspaceId(e.target.value)} inputProps={{maxLength:64}} fullWidth/>
    <TextField label="Credencial de espacio" size="small" type="password" inputRef={credentialInput} onChange={e=>setCredentialReady(validWorkspaceCredential(e.target.value))} inputProps={{maxLength:43,autoComplete:'off'}} fullWidth/>
   </Stack>
   <FormControlLabel control={<Checkbox checked={consent} onChange={e=>setConsent(e.target.checked)}/>} label="Quiero consultar esta copia remota; guardar o reemplazar la cartera requerirá otra confirmación."/>
   <Button variant="outlined" disabled={!consent||!validWorkspaceId(workspaceId)||!credentialReady||!!busy} onClick={connect}>Conectar y consultar copia remota</Button>
  </>:<>
   <Stack direction="row" justifyContent="space-between" alignItems="center"><Typography variant="body2" fontWeight={600}>Espacio: {connected}</Typography><Button size="small" onClick={()=>disconnect()}>Desconectar</Button></Stack>
   {needsRead&&<Alert severity="warning">La versión remota no está confirmada. Vuelve a consultar antes de guardar o aplicar.</Alert>}
   <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',sm:'repeat(2,minmax(0,1fr))'},gap:1}}>
    <Paper variant="outlined" sx={{p:1.5,minWidth:0}}><Typography variant="subtitle2">Cartera local</Typography><Typography variant="body2">{localInfo?.pending?'Verificando…':localInfo?.invalid?'Metadatos locales no verificables':`${localInfo?.count??'—'} proyectos`}</Typography>{localInfo?.digest&&<Typography variant="caption" sx={{overflowWrap:'anywhere'}} title={localInfo.digest}>SHA-256: {localInfo.digest.slice(0,16)}…</Typography>}</Paper>
    <Paper variant="outlined" sx={{p:1.5,minWidth:0}}><Typography variant="subtitle2">Copia remota</Typography><Typography variant="body2">{snapshot?`Versión ${remote.version} · ${remote.snapshot.projects.length} proyectos`:remote?.kind==='unavailable'?'No hay copia accesible':'Sin consultar'}</Typography>{snapshot&&<><Typography variant="caption" sx={{overflowWrap:'anywhere'}} title={remote.digest}>SHA-256: {remote.digest.slice(0,16)}…</Typography><Typography variant="caption" display="block">Actualizada: {remote.updatedAt}</Typography></>}</Paper>
   </Box>
   {snapshot&&localInfo?.digest&&<Alert severity={remote.digest===localInfo.digest?'success':'info'}>{remote.digest===localInfo.digest?'Las dos carteras tienen exactamente la misma huella de metadatos.':'Las carteras local y remota difieren. No se combina ni reemplaza nada automáticamente.'}</Alert>}
   <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1}>
    <Button size="small" variant="outlined" disabled={!!busy} onClick={readRemote}>Volver a consultar</Button>
    <Button size="small" variant="outlined" disabled={!!busy||!localInfo?.digest} onClick={()=>backup('local')}>Respaldo local JSON</Button>
    <Button size="small" variant="outlined" disabled={!snapshot||needsRead||!!busy} onClick={()=>backup('remote')}>Respaldo remoto JSON</Button>
    <Button size="small" variant="outlined" disabled={!usable||!snapshot||typeof onLoad!=='function'} onClick={()=>prepare('load')}>Aplicar copia remota a local</Button>
    <Button size="small" variant="contained" disabled={!usable} onClick={()=>prepare('save')}>{remote?.kind==='unavailable'?'Solicitar creación de copia remota':'Guardar copia local en servidor'}</Button>
   </Stack>
   <Typography variant="caption" color="text.secondary">Guardar exige credencial de escritura y la versión leída; si otra operación la cambió, debes volver a consultar. Desconectar cancela futuras solicitudes, pero una escritura ya iniciada puede haber terminado en el servidor.</Typography>
  </>}
  {busy&&<><LinearProgress/><Typography variant="caption">{busy}</Typography></>}
  {error&&<Alert severity="error">{error}</Alert>}{notice&&<Alert severity="info">{notice}</Alert>}
  {confirmation&&<Dialog open onClose={()=>setConfirmation(null)} fullWidth maxWidth="sm"><DialogTitle>{confirmation.kind==='save'?'Confirmar guardado remoto':'Confirmar reemplazo de cartera local'}</DialogTitle><DialogContent><Stack spacing={1.5} sx={{pt:1}}>
   <Alert severity="warning">{confirmation.kind==='save'?(confirmation.basis.kind==='unavailable'?'Solicita crear una instantánea de metadatos con versión esperada 0. Si la credencial no está autorizada o ya existe una copia, el servidor deberá rechazarla.':'Reemplaza la copia remota completa sólo si coincide con la versión consultada. Conserva un respaldo antes si necesitas la versión previa.'):'Se reemplazará la cartera local completa, incluso proyectos que sólo existen localmente. Exporta un respaldo primero si necesitas conservarla.'}</Alert>
   <Typography variant="body2">Espacio: {confirmation.basis.workspaceId} · versión esperada {confirmation.basis.version}</Typography><Typography variant="body2">Cartera local: {confirmation.local.snapshot.projects.length} proyectos · SHA-256 {confirmation.local.digest.slice(0,16)}…</Typography>
   {confirmation.basis.kind==='snapshot'&&<Typography variant="body2">Copia remota: {confirmation.basis.snapshot.projects.length} proyectos · SHA-256 {confirmation.basis.digest.slice(0,16)}…</Typography>}
   <Typography variant="caption">La acción se cancelará si la cartera local cambia antes de confirmar. No se realizará mezcla automática.</Typography>
  </Stack></DialogContent><DialogActions><Button onClick={()=>setConfirmation(null)}>Cancelar</Button><Button variant="contained" color={confirmation.kind==='load'?'warning':'primary'} onClick={confirm}>{confirmation.kind==='save'?'Confirmar guardado':'Confirmar reemplazo local'}</Button></DialogActions></Dialog>}
 </Stack></Paper>;
}
