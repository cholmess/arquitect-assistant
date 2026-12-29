import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,Chip,Dialog,DialogActions,DialogContent,DialogTitle,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import {createServerWorkspaceV2Client} from './serverWorkspaceV2Client';
import {validWorkspaceId,validWorkspaceCredential,RemoteWorkspaceError} from './serverWorkspaceClient';
import {classifyRemoteV2,assertRemoteBasis} from './workspaceV2RemoteModel';

const safeError=e=>e instanceof RemoteWorkspaceError?e.message:'La operación no se completó. Conserva las copias y vuelve a consultar manualmente.';
const stale=()=>new RemoteWorkspaceError('local_changed','La cartera local o la conexión cambió. Revisa ambas versiones y confirma nuevamente.');
function downloadRaw(raw,name){
 const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');
 a.href=url;a.download=name;document.body.appendChild(a);
 try{a.click();}finally{a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);}
}
export default function ServerWorkspaceV2Sync({snapshot,blocked,onSave,onLoad,client:injected,download=downloadRaw}){
 const defaultClient=useRef(null);if(!defaultClient.current)defaultClient.current=createServerWorkspaceV2Client();
 const client=injected||defaultClient.current,available=client.available();
 const local=useRef(snapshot);local.current=snapshot;
 const session=useRef(null),credential=useRef(null),operation=useRef(null),remoteRef=useRef(null),mounted=useRef(true);
 const [id,setId]=useState(''),[validToken,setValidToken]=useState(false),[consent,setConsent]=useState(false),[connected,setConnected]=useState(false),
 [remote,setRemote]=useState(null),[relation,setRelation]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),
 [pending,setPending]=useState(null),[backups,setBackups]=useState({}),[ack,setAck]=useState(false);
 const basis=value=>{remoteRef.current=value;setRemote(value);};
 function disconnect(render=true){
  operation.current?.controller.abort();operation.current=null;session.current=null;remoteRef.current=null;if(credential.current)credential.current.value='';
  if(render){setId('');setConnected(false);setValidToken(false);setConsent(false);setRemote(null);setRelation(null);setPending(null);setBusy('');setError('');setNotice('');}
 }
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;operation.current?.controller.abort();operation.current=null;session.current=null;remoteRef.current=null;};},[]);
 useEffect(()=>{
  let live=true;setRelation(null);
  if(remote&&snapshot)classifyRemoteV2(snapshot,remote).then(x=>{if(live)setRelation({local:snapshot,remote,value:x});},()=>{if(live)setError('Una de las copias no tiene un historial v2 verificable.');});
  return()=>{live=false;};
 },[snapshot,remote]);
 async function operate(label,work,success,failed){
  const active=session.current;if(!active||operation.current||!available)return;
  const controller=new AbortController(),op={controller};operation.current=op;setBusy(label);setError('');setNotice('');
  const alive=()=>mounted.current&&session.current===active&&operation.current===op&&!controller.signal.aborted;
  const timer=setTimeout(()=>controller.abort(),30000);
  try{const result=await work(active,controller.signal,alive);if(alive())success?.(result);}
  catch(e){
   if(mounted.current&&session.current===active&&operation.current===op){setError(e?.name==='AbortError'?'Operación interrumpida; el resultado remoto de una escritura iniciada puede ser incierto.':safeError(e));failed?.(e);}
  }finally{clearTimeout(timer);if(operation.current===op){operation.current=null;if(mounted.current){setBusy('');if(controller.signal.aborted){basis(null);setNotice('Consulta de nuevo: una escritura iniciada podría haber terminado en el servidor.');}}}}
 }
 function read(){
  if(!session.current||operation.current)return;
  setPending(null);basis(null);
  return operate('Consultando copia remota v2…',(s,signal)=>client.get(s.id,s.token,signal),r=>{basis(r);setNotice(r.kind==='unavailable'?'No hay una copia accesible o la credencial no está autorizada. La creación sólo puede intentarse con versión 0.':'Copia remota consultada; se verificó su historial completo. Nada cambió localmente.');});
 }
 function connect(){
  const token=credential.current?.value||'';
  if(!available||session.current||!consent||!validWorkspaceId(id)||!validWorkspaceCredential(token))return;
  session.current={id,token};if(credential.current)credential.current.value='';setValidToken(false);setConnected(true);read();
 }
 const ready=relation?.local===snapshot&&relation?.remote===remote?relation.value:null;
 function prepare(kind){
  if(blocked||busy||!ready||(kind==='save'?!ready.canSave:!ready.canLoad))return;
  setPending({kind,local:snapshot,remote});setBackups({});setAck(false);setError('');
 }
 function backup(which,localBasis=snapshot,remoteBasis=remote){
  try{
   const raw=which==='local'?localBasis.raw:remoteBasis.raw;
   if(typeof raw!=='string')throw stale();
   download(raw,which==='local'?'cartera-v2-local-respaldo.json':`cartera-v2-remota-${remoteBasis.workspaceId}-v${remoteBasis.version}.json`);
   if(pending)setBackups(p=>({...p,[which]:true}));
  }catch(e){setError(safeError(e));}
 }
 const confirmationCurrent=pending&&pending.local===snapshot&&pending.remote===remote;
 function confirm(){
  const p=pending;if(!confirmationCurrent||blocked||busy||!ack||!backups.local||p.remote.kind==='snapshot'&&!backups.remote)return;
  setPending(null);
  operate(p.kind==='save'?'Guardando versión remota v2…':'Aplicando copia remota v2…',async(s,signal,alive)=>{
   const guard=()=>{if(!alive()||local.current!==p.local||remoteRef.current!==p.remote)throw stale();};
   guard();
   if(p.kind==='save')return onSave(p.local,p.remote,(body,version,beforeSend)=>client.put(s.id,s.token,version,body,signal,()=>{guard();beforeSend();}),alive,signal);
   return onLoad(p.remote,p.local,async()=>{guard();const exact=await client.get(s.id,s.token,signal);guard();assertRemoteBasis(p.remote,exact);},alive,signal);
  },result=>{
   if(p.kind==='save'){basis(result);setNotice(`Copia remota v2 guardada en versión ${result.version}. No se modificó la cartera local.`);}
   else setNotice('Copia remota v2 aplicada mediante CAS local. No se escribió en el servidor; puede existir otra versión posterior.');
  },()=>{basis(null);setNotice('Consulta de nuevo antes de otra acción. No se reintenta ni se combina automáticamente.');});
 }
 if(!available)return <Alert severity="info">Copia remota v2 requiere HTTPS en este sitio. No se envían datos.</Alert>;
 return <Paper variant="outlined" component="section" aria-label="Copia remota v2 opcional" sx={{p:2}}><Stack spacing={1.5}>
  <Typography component="h3" variant="h6">Copia remota v2 opcional</Typography>
  <Typography variant="body2" color="text.secondary">Envía sólo historial y metadatos, no documentos fuente. Sin sincronización automática ni identidad personal verificada: el operador puede configurar credenciales compartidas o principales técnicos. El actor de cada decisión sigue declarado, no autenticado; no hay firma profesional. No pegues contenido sensible en notas. Usa credenciales v2 independientes; no se consulta ni modifica el servidor v1.</Typography>
  {!connected?<><TextField label="Identificador de espacio remoto v2" value={id} onChange={e=>setId(e.target.value)} inputProps={{maxLength:64}} size="small"/>
   <TextField label="Credencial de espacio v2" type="password" inputRef={credential} onChange={e=>setValidToken(validWorkspaceCredential(e.target.value))} inputProps={{autoComplete:'off',maxLength:43}} size="small"/>
   <FormControlLabel control={<Checkbox checked={consent} onChange={e=>setConsent(e.target.checked)}/>} label="Consultar la copia remota v2. La credencial permanece sólo en memoria; guardar o aplicar exige otra confirmación."/>
   <Button variant="outlined" disabled={!validWorkspaceId(id)||!validToken||!consent} onClick={connect}>Conectar y consultar copia v2</Button>
  </>:<>
   <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1} alignItems="center"><Chip label={'Espacio v2: '+id}/><Button size="small" onClick={()=>disconnect()}>Desconectar</Button></Stack>
   <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',sm:'repeat(2,minmax(0,1fr))'},gap:1}}>
    <Paper variant="outlined" sx={{p:1,minWidth:0}}><Typography fontWeight={700}>Local · v2</Typography><Typography variant="body2">{snapshot.body.workspace.projects.length} proyectos · {snapshot.body.extensions.length} historiales de extensión</Typography><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256: {JSON.parse(snapshot.raw).sha256}</Typography></Paper>
    <Paper variant="outlined" sx={{p:1,minWidth:0}}><Typography fontWeight={700}>Remota · v2</Typography>{remote?.kind==='snapshot'?<><Typography variant="body2">Versión {remote.version} · {remote.snapshot.workspace.projects.length} proyectos · {remote.snapshot.extensions.length} historiales de extensión</Typography><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256: {remote.digest}</Typography><Typography variant="caption" display="block">Fecha del servidor: {remote.updatedAt}</Typography></>:<Typography variant="body2">{remote?.kind==='unavailable'?'No hay copia accesible':'Sin versión confirmada'}</Typography>}</Paper>
   </Box>
   {ready&&<Alert severity={ready.kind==='divergent'?'warning':'info'}>{ready.reason}</Alert>}
   <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
    <Button variant="outlined" disabled={!!busy} onClick={read}>Volver a consultar</Button>
    <Button disabled={!!busy} onClick={()=>backup('local')}>Respaldo local v2 JSON</Button>
    <Button disabled={!!busy||remote?.kind!=='snapshot'} onClick={()=>backup('remote')}>Respaldo remoto v2 JSON</Button>
    <Button variant="outlined" disabled={blocked||!!busy||!ready?.canLoad} onClick={()=>prepare('load')}>Aplicar copia remota v2 a local</Button>
    <Button variant="contained" disabled={blocked||!!busy||!ready?.canSave} onClick={()=>prepare('save')}>{remote?.kind==='unavailable'?'Solicitar creación remota v2':'Guardar copia local v2 en servidor'}</Button>
   </Stack>
   <Typography variant="caption" color="text.secondary">Sólo se permite preservar o extender todos los historiales, no fusionarlos ni eliminarlos. Guardar compara la versión remota y mantiene el bloqueo local; aplicar vuelve a consultar la versión remota bajo bloqueo local. No existe una transacción distribuida. Desconectar no revierte una escritura ya iniciada.</Typography>
  </>}
  {busy&&<><LinearProgress/><Typography variant="caption">{busy}</Typography></>}
  {error&&<Alert severity="error">{error}</Alert>}{notice&&<Alert severity="info">{notice}</Alert>}
  {pending&&<Dialog open onClose={()=>setPending(null)} fullWidth maxWidth="sm"><DialogTitle>{pending.kind==='save'?'Confirmar escritura remota v2':'Confirmar aplicación local v2'}</DialogTitle><DialogContent><Stack spacing={1.5} sx={{pt:1}}>
    <Alert severity="warning">Copia completa exacta de una sola dirección; no se combina nada. Requiere respaldo local y, si existe, remoto de la versión consultada. No reemplaza ni modifica v1.</Alert>
    <Typography variant="body2">Espacio: {pending.remote.workspaceId} · versión esperada: {pending.remote.version}</Typography>
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Local SHA-256: {JSON.parse(pending.local.raw).sha256}</Typography>
    {pending.remote.kind==='snapshot'&&<Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Remota SHA-256: {pending.remote.digest}</Typography>}
    {!confirmationCurrent&&<Alert severity="error">La copia cambió. Cancela y vuelve a confirmar.</Alert>}
    <Button disabled={!confirmationCurrent} onClick={()=>backup('local',pending.local,pending.remote)}>Descargar respaldo local exacto</Button>
    {pending.remote.kind==='snapshot'&&<Button disabled={!confirmationCurrent} onClick={()=>backup('remote',pending.local,pending.remote)}>Descargar respaldo remoto exacto</Button>}
    <FormControlLabel control={<Checkbox checked={ack} disabled={!confirmationCurrent||!backups.local||pending.remote.kind==='snapshot'&&!backups.remote} onChange={e=>setAck(e.target.checked)}/>} label="Conservo los respaldos y autorizo esta dirección y versión exactas."/>
   </Stack></DialogContent><DialogActions><Button onClick={()=>setPending(null)}>Cancelar</Button><Button variant="contained" disabled={!confirmationCurrent||!ack||blocked||!!busy} onClick={confirm}>{pending.kind==='save'?'Confirmar escritura v2':'Confirmar aplicación local v2'}</Button></DialogActions></Dialog>}
 </Stack></Paper>;
}
