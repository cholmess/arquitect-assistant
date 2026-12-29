import React,{useRef,useState} from 'react';
import {Accordion,AccordionDetails,AccordionSummary,Alert,Box,Button,Checkbox,Chip,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
import OfficeFormatTriage from './OfficeFormatTriage';

const LABELS={schedule:'Cuadro de equipos',boq:'Presupuesto',spec_register:'Especificaciones',native_dxf:'Plano DXF nativo'};
const LIMIT=512*1024;
const TOKEN=/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/;
const API='/api/v1/office-mapping-profile/';
const label=role=>LABELS[role]||role;
const fileFormat=f=>f?.name.split('.').pop().toLowerCase();
function download(raw,name){
  const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');
  a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function Evidence({value}){return <Typography component="pre" variant="caption" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',m:0,maxHeight:240,overflow:'auto'}}>{JSON.stringify(value,null,2)}</Typography>;}
function Hash({value,what}){return <Typography variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>{what}: {value}</Typography>;}
function validatePreview(p){
  if(!p||p.schema!=='office-closure-mapping-profile/v1'||!/^[a-f0-9]{64}$/.test(p.profile_sha256)||!p.roles||Array.isArray(p.roles))throw new Error('Selecciona sólo el objeto de perfil portable JSON.');
  const roles=Object.entries(p.roles);
  if(!roles.length||roles.length>4||roles.some(([r,v])=>!Object.prototype.hasOwnProperty.call(LABELS,r)||!v||!['csv','xlsx','docx','dxf'].includes(v.format)||!v.mapping||!v.schema_signature))throw new Error('Perfil o roles no admitidos.');
  return p; // Preview only; native worker checks exact hash/schema on apply.
}
export function parseNewAliases(text){
  const pairs=text.split(/\r?\n/).filter(line=>line.trim()).map(line=>line.split('\t'));
  if(pairs.length>5000||pairs.some(p=>p.length!==2||!TOKEN.test(p[0])||!TOKEN.test(p[1])))throw new Error('Un alias por línea: ID canónico, tabulación, ID local exacto. Sin espacios ni encabezado.');
  const keys=new Set(pairs.map(p=>p[0])), vals=new Set(pairs.map(p=>p[1]));
  if(keys.size!==pairs.length||vals.size!==pairs.length||pairs.some(([k,v])=>k!==v&&keys.has(v)))throw new Error('Alias duplicados, colisiones o cadenas no admitidos.');
  return Object.fromEntries(pairs);
}
function RoleDetails({role,p}){
  return <Box><Typography fontWeight={600}>{label(role)} · {p.format.toUpperCase()}</Typography>
    <Hash what="SHA esquema" value={p.schema_sha256}/><Evidence value={{localizadores:p.mapping,firma:p.schema_signature}}/></Box>;
}
function Blockers({items=[]}){return items.length>0&&<Alert severity="error"><Typography fontWeight={600}>Propuesta bloqueada; no hay mapeo parcial.</Typography>{items.map((b,i)=><Typography variant="body2" key={i}>{label(b.role)} {b.file&&'· '+b.file}: {b.reason}</Typography>)}</Alert>;}
async function post(path,body){
  const response=await fetch(API+path,{method:'POST',body});const raw=await response.text();
  let data;try{data=JSON.parse(raw);}catch{throw new Error('El servidor no devolvió evidencia JSON.');}
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'No se pudo verificar el esquema de oficina.');
  return {data,raw};
}
// Optional explicit callback; parent must still independently validate the new
// contract, preview and confirmation. Never passes prior approval or contract.
export default function OfficeMappingProfile({onApplyMappings,disabled=false,sessionClosure=null}){
  const [prior,setPrior]=useState(null),[candidate,setCandidate]=useState(null),[candidateRaw,setCandidateRaw]=useState('');
  const [profileFile,setProfileFile]=useState(null),[profile,setProfile]=useState(null),[choices,setChoices]=useState({});
  const [report,setReport]=useState(null),[rawProof,setRawProof]=useState(''),[busy,setBusy]=useState(''),[error,setError]=useState(''),[applied,setApplied]=useState(false);
  const epoch=useRef(0),priorInput=useRef(null);
  function clearReport(){setReport(null);setRawProof('');setApplied(false);setError('');}
  function changeRole(role,change){clearReport();setChoices(old=>({...old,[role]:{...old[role],...change,confirmed:false}}));}
  const entries=Object.entries(profile?.roles||{});
  let selections=null;
  let invalidAlias='';
  try{
    if(entries.length&&entries.every(([role,p])=>choices[role]?.file&&choices[role].confirmed&&fileFormat(choices[role].file)===p.format&&choices[role].file.size<=1048576&&choices[role].file.size>0)){
      const chosen=entries.map(([role])=>[role,{file:choices[role].file.name,aliases:parseNewAliases(choices[role].aliases||'')}]);
      if(new Set(chosen.map(([,x])=>x.file.toLowerCase())).size!==chosen.length)throw new Error('Selecciona un archivo distinto por cada rol.');
      selections=Object.fromEntries(chosen);
    }
  }catch(e){invalidAlias=e.message;}
  async function loadProfile(file){
    const id=++epoch.current;clearReport();setProfile(null);setProfileFile(null);setChoices({});setBusy('Leyendo perfil');
    try{
      if(!file)return;
      if(!file.size||file.size>LIMIT)throw new Error('Perfil vacío o supera 512 KB.');
      const p=validatePreview(JSON.parse(await file.text()));
      if(epoch.current===id){setProfile(p);setProfileFile(file);setChoices(Object.fromEntries(Object.keys(p.roles).map(role=>[role,{file:null,aliases:'',confirmed:false}])));}
    }catch(e){if(epoch.current===id)setError(e.message);}
    finally{if(epoch.current===id)setBusy('');}
  }
  async function create(){
    setCandidate(null);setCandidateRaw('');setError('');setBusy('Releyendo cierre anterior');
    try{const form=new FormData();form.append('closure',prior);const {data,raw}=await post('candidate',form);setCandidate(data);setCandidateRaw(raw);}
    catch(e){setError(e.message);}finally{setBusy('');}
  }
  async function apply(){
    clearReport();setBusy('Releyendo las nuevas fuentes');
    try{
      const form=new FormData();form.append('profile',profileFile);
      for(const [role] of entries)form.append('files',choices[role].file);
      form.append('selection',JSON.stringify(selections));const {data,raw}=await post('apply',form);setReport(data);setRawProof(raw);
    }catch(e){setError(e.message);}finally{setBusy('');}
  }
  const ok=report?.status==='mapping_proposal_requires_new_approved_contract'&&report.new_contract_required===true&&report.approval_inherited===false&&report.profile_sha256===profile?.profile_sha256&&Boolean(report.mappings)&&Boolean(selections)&&!busy&&!disabled;
  async function handoff(){
    if(!ok||applied||!onApplyMappings)return;
    setError('');setBusy('Entregando mapeos al cierre actual');
    try{
      const accepted=await onApplyMappings(report.mappings,{files:entries.map(([role])=>choices[role].file),report,rawProof});
      if(accepted===false)throw new Error('El cierre actual no aceptó estos mapeos; puedes descargar la propuesta.');
      setApplied(true);
    }catch(e){setError(e.message||'El cierre actual no aceptó estos mapeos.');}
    finally{setBusy('');}
  }
  const locked=Boolean(busy)||disabled;
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h5">Perfil reutilizable de oficina</Typography>
    <Alert severity="info">Si aún no tienes un cierre verificado, usa la inspección de formato de abajo para reconocer hojas, tablas y campos. Si ya tienes uno, crea o reutiliza un perfil de esos campos exactos. El perfil no incluye IDs, valores, alias concretos, archivos ni aprobaciones anteriores. Cada emisión exige otro contrato aprobado, previsualización y confirmación.</Alert>
    <Accordion disableGutters>
      <AccordionSummary expandIcon={<span>▾</span>}>Opcional: triage de una fuente antes de mapear</AccordionSummary>
      <AccordionDetails><OfficeFormatTriage disabled={locked}/></AccordionDetails>
    </Accordion>
    <Typography variant="h6">1. Crear perfil desde cierre anterior</Typography>
    <Typography variant="body2">Carga el ZIP de cierre real. Se releen recibo y copias de salida antes de proponer un esquema. No se autentica quién aprobó.</Typography>
    <input ref={priorInput} type="file" aria-label="ZIP cierre anterior" accept=".zip" disabled={locked} onChange={e=>{setPrior(e.target.files?.[0]||null);setCandidate(null);setCandidateRaw('');setError('');}}/>
    {sessionClosure?.file&&<Button variant="outlined" disabled={locked} onClick={()=>{if(priorInput.current)priorInput.current.value='';setPrior(sessionClosure.file);setCandidate(null);setCandidateRaw('');setError('');}}>Usar ZIP de cierre de esta sesión</Button>}
    {prior&&<Typography variant="caption">Cierre seleccionado: {prior.name} · {prior.size} B (pendiente de relectura del servidor)</Typography>}
    <Button variant="outlined" disabled={locked||!prior||prior.size>16*1024*1024||!prior.size} onClick={create}>Verificar cierre y proponer perfil</Button>
    {candidate&&<Stack spacing={1}>
      <Hash what="SHA cierre anterior" value={candidate.provenance?.closure_zip_sha256}/><Hash what="SHA recibo releído" value={candidate.provenance?.verified_receipt_sha256}/>
      <Blockers items={candidate.blockers}/>
      {candidate.profile&&<>
        <Alert severity="success">Perfil candidato de {Object.keys(candidate.profile.roles).length} roles. Esquemas de las copias releídos, sin aprobación heredada.</Alert>
        <Hash what="SHA perfil portable" value={candidate.profile.profile_sha256}/>
        {Object.entries(candidate.profile.roles).map(([role,p])=><RoleDetails key={role} role={role} p={p}/>)}
        <Button disabled={locked} onClick={()=>download(JSON.stringify(candidate.profile,null,2),'perfil-oficina.json')}>Descargar sólo perfil portable</Button>
      </>}
      <Button disabled={locked} onClick={()=>download(candidateRaw,'evidencia-candidato-perfil.json')}>Descargar evidencia del candidato (incluye huellas del cierre previo)</Button>
    </Stack>}
    <Typography variant="h6">2. Nueva emisión: elegir perfil y archivos</Typography>
    <Typography variant="body2">Importa el perfil portable y elige una fuente distinta por rol (máx. 1 MB cada una). Declara alias de esta emisión, aunque ninguno sea necesario. No se seleccionan por semejanza de nombres.</Typography>
    <input type="file" aria-label="Perfil portable JSON" accept=".json,application/json" disabled={locked} onChange={e=>loadProfile(e.target.files?.[0]||null)}/>
    {profile&&<Stack spacing={2}>
      <Hash what="SHA declarado (pendiente de verificación de servidor)" value={profile.profile_sha256}/>
      {entries.map(([role,p])=><Paper variant="outlined" sx={{p:1.5}} key={role}><Stack spacing={1}>
        <RoleDetails role={role} p={p}/>
        <input type="file" aria-label={'Nueva fuente '+label(role)} accept={'.'+p.format} disabled={locked} onChange={e=>changeRole(role,{file:e.target.files?.[0]||null})}/>
        {choices[role]?.file&&(fileFormat(choices[role].file)!==p.format||choices[role].file.size>1048576||!choices[role].file.size)&&<Alert severity="error">Formato o tamaño no admitido para este rol.</Alert>}
        <TextField label={'Alias nuevos '+label(role)} multiline minRows={2} disabled={locked} value={choices[role]?.aliases||''} onChange={e=>changeRole(role,{aliases:e.target.value})} helperText="ID canónico y local separados por TAB (pega desde dos columnas de una hoja de cálculo), un par por línea. Vacío si no hay alias." inputProps={{maxLength:256*1024}}/>
        <FormControlLabel control={<Checkbox disabled={locked||!choices[role]?.file} checked={Boolean(choices[role]?.confirmed)} onChange={e=>{clearReport();setChoices(old=>({...old,[role]:{...old[role],confirmed:e.target.checked}}));}}/>} label={'Confirmo archivo y alias nuevos: '+label(role)}/>
      </Stack></Paper>)}
      {invalidAlias&&<Alert severity="error">{invalidAlias}</Alert>}
      <Button variant="contained" disabled={locked||!selections} onClick={apply}>Reverificar esquema y proponer mapeos</Button>
    </Stack>}
    {busy&&<><LinearProgress/><Typography role="status">{busy}</Typography></>}
    {error&&<Alert severity="error">{error}</Alert>}
    {report&&<Stack spacing={1}>
      <Blockers items={report.blockers}/>
      {ok&&<Alert severity="success">Esquema exacto verificado en {report.observations.length} nuevas fuentes. Propuesta de mapeos solamente; no hay contrato ni aprobación.</Alert>}
      <Hash what="SHA propuesta" value={report.mapping_proposal_sha256}/>
      {report.observations.map(o=><Paper variant="outlined" sx={{p:1.5}} key={o.role}>
        <Typography fontWeight={600}>{label(o.role)} · {o.file}</Typography><Hash what="SHA fuente nueva" value={o.source_sha256}/><Hash what="SHA esquema" value={o.schema_sha256}/>
        <Typography variant="body2">{o.rows_checked} filas/instancias · {o.mapped_cells_checked} celdas mapeadas · {o.blank_value_cells} valores vacíos (no autorizados)</Typography>
        {report.mappings?.[o.file]&&<Evidence value={report.mappings[o.file]}/>}
      </Paper>)}
      <Stack direction="row" flexWrap="wrap" gap={1}>
        <Chip label={report.effort_proxy.required_role_selections+' selecciones nuevas'}/><Chip label={report.effort_proxy.reused_field_bindings+' vinculaciones campo/unidad reutilizadas'}/>
        <Chip label={report.effort_proxy.reused_locator_bindings+' opciones de localizador reutilizadas'}/><Chip label={report.effort_proxy.new_alias_declarations+' alias nuevos'}/>
      </Stack>
      <Typography variant="caption">Recuento de decisiones de mapeo, no tiempo humano ahorrado. No demuestra editabilidad de futuros valores ni fidelidad visual.</Typography>
      <Button disabled={locked} onClick={()=>download(rawProof,'evidencia-reutilizacion-perfil.json')}>Descargar evidencia exacta de propuesta</Button>
      {ok&&<Button onClick={()=>download(JSON.stringify(report.mappings,null,2),'mapeos-nueva-emision.json')}>Descargar sólo mapeos propuestos</Button>}
      {ok&&onApplyMappings&&<Button variant="outlined" disabled={applied} onClick={handoff}>Reutilizar estos mapeos en cierre actual</Button>}
      {applied&&<Alert severity="info">Mapeos entregados al cierre actual. Verifica nuevo contrato y aprobación; este perfil no los suministra.</Alert>}
    </Stack>}
  </Stack></Paper>;
}
