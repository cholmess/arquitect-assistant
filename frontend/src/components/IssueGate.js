import React,{useEffect,useRef,useState} from 'react';
import {readFile,sha256Bytes} from './dossierModel';
import {parseReleaseJSON} from './releaseConfigJSON';
import {gateConfigBytes,downloadConfig} from './agentConfigExport';
import SheetBindingTable from './SheetBindingTable';
import GateTitleProfile from './GateTitleProfile';
import GateBindingCandidates from './GateBindingCandidates';
import {validateCandidateScan} from './gateBindingCandidatesModel';
import {inspectBindingInputs} from './sheetBindingModel';
import {V2,V3,advancedTitleConfig,advancedTemplate,readAdvancedBindings,validateAdvancedReport,isOutlineField} from './advancedGateModel';
import {canExportGateTitleProfile,exportGateTitleProfile,validateTitleConfig,GATE_OUTLINE_POLICY} from './gateTitleProfileModel';
import {ReleaseSessionBanner,useReleaseSession} from './ReleaseSession';
import {Link} from 'react-router-dom';
import GateSourceReverification from './GateSourceReverification';
import {Alert,Box,Button,Checkbox,Chip,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

function download(data,name,mime='text/csv'){
  const u=URL.createObjectURL((data instanceof Blob?data:new Blob([data],{type:mime}))),a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
}
const IDENTITY_POLICY=V2;
const STRICT_VISIBILITY='strict_native_literal_glyph_font_paint_raster_checks_not_render_proof';
const boxHint='Ejemplo de sintaxis: [0.10,0.20,0.30,0.40]. Cuatro coordenadas 0–1, con corchetes, punto decimal y comas; x0 < x1 e y0 < y1. Origen arriba a la izquierda.';
const boxesOverlap=(a,b)=>a&&b&&Math.min(a[2],b[2])>Math.max(a[0],b[0])&&Math.min(a[3],b[3])>Math.max(a[1],b[1]);
function parseBox(v){try{const b=JSON.parse(v);return Array.isArray(b)&&b.length===4&&b.every(n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=1)&&b[0]<b[2]&&b[1]<b[3]?b:null;}catch{return null;}}

export default function IssueGate(){
  const release=useReleaseSession();
  const [handoff,setHandoff]=useState(false),[sourceClass,setSourceClass]=useState('manual');
  const [pdfPolicy,setPdfPolicy]=useState(V2),[perSheet,setPerSheet]=useState(false);
  const advanced=pdfPolicy===V3||perSheet;
  const [advancedRows,setAdvancedRows]=useState(null),[advancedConfirmed,setAdvancedConfirmed]=useState(false);
  const handoffAllowed=!advanced&&release?.state.session&&(release.state.session.kind==='demo'?sourceClass==='session-demo':sourceClass==='manual');
  const manualSource=()=>{if(sourceClass!=='manual')setSourceClass('mixed');};
  const [register,setRegister]=useState(null),[registerInfo,setRegisterInfo]=useState(null),[bindings,setBindings]=useState(null),[files,setFiles]=useState([]),
    [pdfName,setPdfName]=useState(''),[page,setPage]=useState('1'),[image,setImage]=useState(null),[mode,setMode]=useState('code'),[start,setStart]=useState(null),
    [codeBox,setCodeBox]=useState(''),[revBox,setRevBox]=useState(''),[codePrefix,setCodePrefix]=useState('SHEET'),[revPrefix,setRevPrefix]=useState('REV'),
    [cadName,setCadName]=useState(''),[cadInfo,setCadInfo]=useState(null),[block,setBlock]=useState(''),[codeTag,setCodeTag]=useState(''),[revTag,setRevTag]=useState(''),
    [report,setReport]=useState(null),[reportRaw,setReportRaw]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState('');
  const [configBasis,setConfigBasis]=useState(null);
  const [guideEpoch,setGuideEpoch]=useState(0),[guidedActive,setGuidedActive]=useState(false),[inventories,setInventories]=useState([]);
  const guidedBasis=useRef(null),profileSource=useRef(0),profileApplied=useRef(false);
  const [profileKey,setProfileKey]=useState(0);
  const [candidateResult,setCandidateResult]=useState(null),[candidateSeed,setCandidateSeed]=useState(null);
  const candidateDraft=useRef(false);
  const configEpoch=useRef(0);
  useEffect(()=>()=>{configEpoch.current++;},[]);
  const reset=(affectSession=!advanced)=>{configEpoch.current+=1;setCandidateResult(null);if(affectSession)release?.invalidate('gate');setHandoff(false);setReport(null);setReportRaw(null);setConfigBasis(null);setError('');};
  const sessionId=()=>release?.capture()?.id??null;
  const clearGuided=()=>{if(guidedBasis.current){guidedBasis.current=null;setGuidedActive(false);setBindings(null);}};
  const forgetCandidateDraft=()=>{candidateDraft.current=false;setCandidateSeed(null);};
  const clearCandidateDraft=()=>{if(candidateDraft.current){forgetCandidateDraft();clearGuided();setBindings(null);setGuideEpoch(n=>n+1);}};
  const configChanged=()=>{setStart(null);setAdvancedConfirmed(false);clearCandidateDraft();reset();};
  const sourceChanged=()=>{
    setStart(null);clearCandidateDraft();clearGuided();setGuideEpoch(n=>n+1);setInventories([]);
    setAdvancedConfirmed(false);setAdvancedRows(null);if(advanced)setBindings(null);
    profileSource.current++;setProfileKey(profileSource.current);
    // In contrast to manually typed fields, configurations imported for one
    // exact source selection must be explicitly re-applied after changing it.
    if(profileApplied.current){profileApplied.current=false;setCodeBox('');setRevBox('');setCodePrefix('SHEET');setRevPrefix('REV');setBlock('');setCodeTag('');setRevTag('');setStart(null);}
  };
  function changePolicy(nextPdf,nextPerSheet){
    if(busy)return;
    manualSource();sourceChanged();reset(false);setBindings(null);setAdvancedRows(null);setAdvancedConfirmed(false);
    // Both directions are local mode transitions, not a new session gate.
    // Returning from standalone discards its sources so nothing can be
    // promoted by merely selecting the legacy policy.
    if(advanced&&nextPdf===V2&&!nextPerSheet){
      setRegister(null);setRegisterInfo(null);setFiles([]);setPdfName('');setCadName('');setPage('1');
      setCodeBox('');setRevBox('');setCodePrefix('SHEET');setRevPrefix('REV');
    }
    setPdfPolicy(nextPdf);setPerSheet(nextPerSheet);setBlock('');setCodeTag('');setRevTag('');setImage(null);setCadInfo(null);
  }
  async function inspectAdvancedBindings(file){
    manualSource();forgetCandidateDraft();clearGuided();setBindings(null);setAdvancedRows(null);setAdvancedConfirmed(false);reset();
    if(!file)return;
    const epoch=configEpoch.current;
    setBusy('binding');
    try{
      const rows=await readAdvancedBindings(file,registerInfo,files,perSheet);
      if(epoch!==configEpoch.current)return;
      setBindings(file);setAdvancedRows(rows);
    }catch(e){if(epoch===configEpoch.current)setError(e.message);}
    finally{setBusy('');}
  }
  const guideEdited=()=>{if(guidedBasis.current){clearGuided();reset();}};
  const bindingCurrent=!guidedActive||guidedBasis.current?.register===register&&guidedBasis.current?.files===files&&guidedBasis.current?.sessionId===sessionId();
  const cb=parseBox(codeBox),rb=parseBox(revBox),overlap=!!boxesOverlap(cb,rb);
  const codeInvalid=codeBox!==''&&!cb,revInvalid=revBox!==''&&!rb;
  const boxHelper=invalid=>invalid?'Caja inválida. '+boxHint:overlap?'Las cajas de código y revisión no deben solaparse.':boxHint;
  const profileReady=!advanced&&!!register&&files.some(f=>f.name.toLowerCase().endsWith('.pdf'))&&files.some(f=>f.name.toLowerCase().endsWith('.dxf'));
  const baseTitleConfig={pdf_code_box:cb,pdf_revision_box:rb,pdf_code_prefix:codePrefix,pdf_revision_prefix:revPrefix,dxf_block:block,dxf_code_tag:codeTag,dxf_revision_tag:revTag};
  let titleReady=false,titleError='',titleConfig=baseTitleConfig;
  if(cb&&rb&&!overlap&&(perSheet||block)&&codeTag&&revTag)try{if(advanced)titleConfig=advancedTitleConfig(baseTitleConfig,pdfPolicy,perSheet);else validateTitleConfig(baseTitleConfig);titleReady=true;}catch(e){titleError=e.message;}
  let candidateReady=false;
  if(profileReady&&registerInfo&&titleReady&&!start)try{inspectBindingInputs(registerInfo,files);candidateReady=true;}catch{/* keep the manual workflow available */}
  const ready=register&&bindings&&bindingCurrent&&files.length&&titleReady&&!start&&!busy&&(!advanced||advancedRows&&advancedConfirmed);
  async function request(action,explicitCadFile=null){
    if(action==='verify'){if(!ready)return;reset();}
    const epoch=configEpoch.current,ticket=release?.capture();
    const inspectionFile=action==='cad-inspect'?(explicitCadFile||files.find(x=>x.name===cadName)):null;
    if(action==='cad-inspect'&&!files.includes(inspectionFile))return;
    setBusy(action);setError('');
    try{
      const f=new FormData();
      if(action==='register')f.append('register',register);
      else if(action==='pdf-preview'){f.append('file',files.find(x=>x.name===pdfName));f.append('page',page);}
      else if(action==='cad-inspect')f.append('file',inspectionFile);
      else{
        f.append('register',register);f.append('bindings',bindings);files.forEach(x=>f.append('files',x));
        f.append('config',JSON.stringify(titleConfig));
        setReport(null);setReportRaw(null);
      }
      const r=await fetch('/api/v1/issue-gate/'+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo verificar el paquete.');}
      const raw=action==='verify'?await r.blob():null;
      const rawReport=raw===null?null:await readFile(raw,true);
      const x=rawReport===null?await r.json():parseReleaseJSON(rawReport,8*1024*1024);
      if(epoch!==configEpoch.current)return;
      if(action==='register')setRegisterInfo(x);
      else if(action==='pdf-preview'){setImage(x);setStart(null);}
      else if(action==='cad-inspect'){
        const actual=await sha256Bytes(await readFile(inspectionFile));
        if(epoch!==configEpoch.current)return;
        if(x.filename!==inspectionFile.name||x.file_sha256!==actual||!Array.isArray(x.layouts)||x.layouts.some(l=>typeof l.layout!=='string'))throw new Error('El inventario no coincide con el archivo DXF exacto.');
        setInventories(old=>[...old.filter(v=>v.file!==inspectionFile),{file:inspectionFile,layouts:x.layouts.map(l=>l.layout)}]);
        if(!explicitCadFile||inspectionFile.name===cadName)setCadInfo(x);
      }
      else{
        if(advanced){
          await validateAdvancedReport(x,{config:titleConfig,policy:pdfPolicy,register,registerInfo,bindings,files,rows:advancedRows,rawReport,guard:()=>epoch===configEpoch.current});
          if(epoch!==configEpoch.current)return;
        }else if(x.pdf_identity_policy===GATE_OUTLINE_POLICY)throw new Error('Activa explícitamente el control PDF v3; no se convierte a v2.');
        else if(Object.prototype.hasOwnProperty.call(x.config||{},'dxf_selector_policy')||Object.prototype.hasOwnProperty.call(x.config||{},'pdf_identity_policy')||x.pdf_identity_policy!==IDENTITY_POLICY||!Array.isArray(x.sheets)||x.sheets.some(s=>['code','revision'].some(field=>{
          const e=s.evidence?.pdf?.[field];return (s.status==='metadata_verified'||e?.status==='observed')&&(e?.status!=='observed'||e.visibility!==STRICT_VISIBILITY);
        })))throw new Error('Control de identidad PDF anterior o incompleto: repite con la política estricta vigente.');
        setReport(x);setReportRaw(raw);setConfigBasis({form:f,report:x,rawReport,epoch,ticket});
      }
    }catch(e){if(epoch===configEpoch.current)setError(e.message);}finally{setBusy('');}
  }
  async function loadSessionDemo(){
    const a=release?.state.demoInputs;if(!a)return;
    sourceChanged();reset(true);setPdfPolicy(V2);setPerSheet(false);setBusy('demo');const epoch=configEpoch.current;
    try{
      const c=validateTitleConfig(JSON.parse(await readFile(a['gate-config.json'],true)));
      if(epoch!==configEpoch.current)return;
      setRegister(a['sheet-register.csv']);setRegisterInfo(null);setBindings(a['sheet-bindings.csv']);
      const f=[a['local-017-planos.pdf'],a['local-017-planos.dxf']];setFiles(f);setPdfName(f[0].name);setCadName(f[1].name);
      setImage(null);setCadInfo(null);setCodeBox(JSON.stringify(c.pdf_code_box));setRevBox(JSON.stringify(c.pdf_revision_box));
      setCodePrefix(c.pdf_code_prefix);setRevPrefix(c.pdf_revision_prefix);setBlock(c.dxf_block);setCodeTag(c.dxf_code_tag);setRevTag(c.dxf_revision_tag);setSourceClass('session-demo');
    }catch(e){if(epoch===configEpoch.current)setError(e.message);}finally{setBusy('');}
  }
  async function useGuidedBinding(raw,{hashFiles,guard}){
    if(busy||!register||!registerInfo||!files.length)throw new Error('Lee el registro y selecciona fuentes antes de generar vínculos.');
    reset();setBusy('binding');const epoch=configEpoch.current,ticket=release?.capture(),sid=ticket?.id??null;
    const check=()=>{if(epoch!==configEpoch.current||!guard()||sid!==null&&!release?.matches(ticket)||sid!==sessionId())throw new Error('Las fuentes, la tabla o la sesión cambiaron. No se generó el vínculo vigente.');};
    try{
      const actualRegister=await sha256Bytes(await readFile(register));check();
      if(actualRegister!==registerInfo.register_sha256)throw new Error('El registro leído no coincide con el archivo seleccionado.');
      const fingerprints=[];
      if(hashFiles)for(const file of files){
        const sha256=await sha256Bytes(await readFile(file));check();fingerprints.push({name:file.name,sha256});
      }
      check();
      const csvFile=new File([raw],'vinculos-laminas-guiados.csv',{type:'text/csv;charset=utf-8'});
      guidedBasis.current={register,files,sessionId:sid};setBindings(csvFile);setGuidedActive(true);
      return {files:fingerprints};
    }finally{setBusy('');}
  }
  function applyTitleProfile(config){
    if(advanced||busy||!profileReady||profileSource.current!==profileKey)throw new Error('Las fuentes actuales cambiaron. Vuelve a seleccionar y confirmar el perfil.');
    const c=validateTitleConfig(config);
    // Deliberately no file, sheet, page, layout, binding or status assignments.
    configChanged();profileApplied.current=true;setStart(null);
    setCodeBox(JSON.stringify(c.pdf_code_box));setRevBox(JSON.stringify(c.pdf_revision_box));
    setCodePrefix(c.pdf_code_prefix);setRevPrefix(c.pdf_revision_prefix);
    setBlock(c.dxf_block);setCodeTag(c.dxf_code_tag);setRevTag(c.dxf_revision_tag);
  }
  async function saveTitleProfile(){
    if(advanced||busy||!reportRaw||!canExportGateTitleProfile(report))return;
    const epoch=configEpoch.current;setBusy('profile-export');setError('');
    try{
      const raw=await exportGateTitleProfile(report);
      if(epoch!==configEpoch.current)return;
      download(raw,'perfil-vineta.json','application/json');
    }catch(e){if(epoch===configEpoch.current)setError(e.message);}finally{setBusy('');}
  }
  async function scanCandidates(){
    if(advanced||busy||!candidateReady)return;
    setCandidateResult(null);setBusy('candidates');setError('');
    const epoch=configEpoch.current,ticket=release?.capture(),sid=ticket?.id??null;
    const guard=()=>epoch===configEpoch.current&&(sid===null?sessionId()===null:release?.matches(ticket));
    try{
      const form=new FormData();form.append('register',register);files.forEach(f=>form.append('files',f));form.append('config',JSON.stringify(titleConfig));
      const response=await fetch('/api/v1/issue-gate/binding-candidates',{method:'POST',body:form});
      if(!response.ok){const e=await response.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo realizar el barrido literal.');}
      const parsed=await response.json();
      const result=await validateCandidateScan(parsed,{info:registerInfo,register,files,config:titleConfig,guard});
      if(guard())setCandidateResult({...result,basis:{register,files,epoch,ticket,sid}});
    }catch(e){if(guard())setError(e.message);}finally{setBusy('');}
  }
  function copyCandidates(){
    const r=candidateResult,basis=r?.basis;
    if(busy||!r?.pairs||basis.register!==register||basis.files!==files||basis.epoch!==configEpoch.current||
       (basis.sid===null?sessionId()!==null:!release?.matches(basis.ticket))){
      setCandidateResult(null);setError('Las fuentes, campos o sesión cambiaron; repite el barrido.');return;
    }
    // Explicit switch to a new draft; do not preserve a previously uploaded
    // CSV or issue receipt behind the displayed proposed table.
    clearGuided();setBindings(null);reset();candidateDraft.current=true;
    setCandidateSeed({rows:r.seed,notes:r.notes});setGuideEpoch(n=>n+1);
  }
  const configCurrent=()=>{const current=release?.capture();return configBasis&&configBasis.report===report&&configBasis.epoch===configEpoch.current&&
    (configBasis.ticket?.id??null)===(current?.id??null)&&(configBasis.ticket?.version??null)===(current?.version??null);};
  async function saveAgentConfig(){
    if(advanced||busy||!canExportGateTitleProfile(report)||!configCurrent())return;
    const basis=configBasis;setBusy('agent-config');setError('');
    try{const raw=await gateConfigBytes(basis.form,basis.report,configCurrent,basis.rawReport);if(configCurrent())downloadConfig(raw,'gate-config.json');}
    catch(e){if(configCurrent())setError(e.message);}finally{setBusy('');}
  }
  async function sendGate(){
    const epoch=configEpoch.current,ticket=release?.capture();
    if(advanced||!handoffAllowed||!reportRaw||!register||!report)return;
    setBusy('handoff');setError('');
    try{
      const gate=new File([reportRaw],'control-documental.json',{type:'application/json'});
      await release.storeGate(gate,register,report.register_sha256,ticket);
      if(epoch===configEpoch.current)setHandoff(true);
    }catch(e){if(epoch===configEpoch.current)setError(e.message);}finally{setBusy('');}
  }
  function selectBox(event){
    if(busy)return;
    const r=event.currentTarget.getBoundingClientRect(),p=[Math.max(0,Math.min(1,(event.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(event.clientY-r.top)/r.height))];
    if(!start){configChanged();setStart(p);return;}
    const b=[Math.min(start[0],p[0]),Math.min(start[1],p[1]),Math.max(start[0],p[0]),Math.max(start[1],p[1])];
    (mode==='code'?setCodeBox:setRevBox)(JSON.stringify(b.map(x=>Math.round(x*10000)/10000)));setStart(null);configChanged();
  }
  function rect(b,color){
    return b&&<Box sx={{position:'absolute',left:(b[0]*100)+'%',top:(b[1]*100)+'%',width:((b[2]-b[0])*100)+'%',height:((b[3]-b[1])*100)+'%',border:'2px solid '+color,bgcolor:color+'22',pointerEvents:'none'}}/>;
  }
  return <Stack spacing={3}>
    <Box sx={{p:{xs:2,sm:4},borderRadius:3,bgcolor:'#102b47',color:'white'}}><Typography variant="overline">Control de entrega independiente</Typography><Typography variant="h4" gutterBottom>Verifica las revisiones de planos recibidos</Typography><Typography sx={{color:'#c7d8e9'}}>Contrasta el registro autorizado con los campos de título realmente presentes en PDF y DXF de terceros, incluso si fueron producidos con otra herramienta.</Typography></Box>
    <ReleaseSessionBanner/>
    <Alert severity="warning">{pdfPolicy===V2?'Política estricta de identidad PDF v2:':'Política experimental de identidad PDF v3:'} texto nativo literal, fuente y glifos verificables, sin incertidumbre detectada de visibilidad. Un PDF complejo o escaneado puede requerir revisión. Especialidad/rol se declara en el registro, no se comprueba en la viñeta. No demuestra visibilidad renderizada, equivalencia PDF/CAD, normativa, diseño ni aprobación profesional.</Alert>
    <Button component={Link} to="/cierre-cambios">Propagar un cambio aprobado entre registros tabulares</Button>
    <GateSourceReverification/>
    {advanced&&<Alert severity="info">La relectura web de recibos anterior conserva únicamente el flujo v2; el recibo avanzado mantiene su política exacta.</Alert>}
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
      <Typography component="h2" variant="h6">Políticas de control</Typography>
      <TextField select label="Política PDF" value={pdfPolicy} disabled={!!busy} onChange={e=>changePolicy(e.target.value,perSheet)}>
        <MenuItem value={V2}>v2 · Identidad nativa literal estricta (predeterminada)</MenuItem>
        <MenuItem value={V3}>v3 · Contorno inicial acotado (experimental, explícito)</MenuItem>
      </TextField>
      <TextField select label="Selector CAD" value={perSheet?'per-sheet':'global'} disabled={!!busy} onChange={e=>changePolicy(pdfPolicy,e.target.value==='per-sheet')}>
        <MenuItem value="global">Bloque global exacto (predeterminado)</MenuItem>
        <MenuItem value="per-sheet">Bloque literal por lámina (CSV de seis columnas)</MenuItem>
      </TextField>
      {advanced&&<Alert severity="warning">Modo manual independiente experimental. No modifica los archivos retenidos en la sesión. Conserva únicamente el recibo exacto descargable; no se incorpora al expediente ni al agente local y no usa perfiles ni candidatos. v3 sólo admite el testigo acotado de un contorno inicial no intersectante, no una prueba de visibilidad. No verifica geometría, normativa, emisión ni aprobación profesional.</Alert>}
    </Stack></Paper>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">1. Registro autorizado y archivos de emisión</Typography>
      {release?.state.demoInputs&&<Button variant="contained" disabled={!!busy} onClick={loadSessionDemo}>Cargar planos, registro y viñeta del ejemplo de esta sesión</Button>}
      <Button component="label" variant="outlined" disabled={!!busy}>Registro de láminas CSV<input hidden disabled={!!busy} type="file" accept=".csv" aria-label="Registro externo de láminas" onChange={e=>{const file=e.target.files[0];e.target.value='';manualSource();sourceChanged();setRegister(file);setRegisterInfo(null);reset();}}/></Button>
      {register&&<Typography>{register.name}</Typography>}
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button disabled={!register||!!busy} onClick={()=>request('register')}>Leer códigos esperados</Button><Button disabled={!registerInfo} onClick={()=>download(advanced?advancedTemplate(registerInfo,perSheet):registerInfo.binding_template_csv,'vinculos-laminas.csv')}>Descargar tabla de vínculos</Button><Button onClick={()=>download('sheet_id,discipline,sheet_revision\nA101,arquitectura,B\n','registro-ejemplo.csv')}>Registro ejemplo</Button></Stack>
      {registerInfo&&<Typography>{registerInfo.sheets.length} láminas esperadas. Vincula explícitamente archivo PDF, página, archivo DXF y layout por código.{perSheet?' Declara además el bloque literal de CAD en cada fila.':''}</Typography>}
      <Button component="label" variant="outlined" disabled={!!busy||advanced&&(!registerInfo||!files.length)}>{perSheet?'Vínculos CSV completados (seis columnas)':'Vínculos CSV completados'}<input hidden disabled={!!busy||advanced&&(!registerInfo||!files.length)} type="file" accept=".csv" aria-label="Vínculos de páginas y layouts" onChange={e=>{const file=e.target.files[0];e.target.value='';if(advanced){inspectAdvancedBindings(file);return;}manualSource();forgetCandidateDraft();clearGuided();setBindings(file);setGuideEpoch(n=>n+1);reset();}}/></Button>
      {bindings&&<Typography>{bindings.name}</Typography>}
      <Button component="label" variant="outlined" disabled={!!busy}>Planos PDF y DXF<input hidden disabled={!!busy} multiple type="file" accept=".pdf,.dxf" aria-label="Planos externos PDF DXF" onChange={e=>{const f=Array.from(e.target.files);e.target.value='';manualSource();sourceChanged();setFiles(f);setPdfName(f.find(x=>x.name.toLowerCase().endsWith('.pdf'))?.name||'');setCadName(f.find(x=>x.name.toLowerCase().endsWith('.dxf'))?.name||'');setImage(null);setCadInfo(null);reset();}}/></Button>
      <Typography>{files.length} archivos seleccionados (hasta 12 por paquete).</Typography>
      {!advanced&&<SheetBindingTable key={guideEpoch} info={registerInfo} files={files} inventories={inventories} disabled={!!busy} active={guidedActive} initialRows={candidateSeed?.rows} initialNotes={candidateSeed?.notes}
        onDraftChange={guideEdited} onInspect={f=>request('cad-inspect',f)} onUse={useGuidedBinding}/>}
      {advanced&&<Alert severity="info">Lee primero el registro, selecciona los PDF/DXF exactos y carga la plantilla CSV completada. {perSheet?'Cada vínculo DXF exige archivo, layout y bloque literal; no se seleccionan por inferencia ni por comodín.':'Declara explícitamente archivo/página y archivo/layout.'}</Alert>}
      {advanced&&advancedRows&&<Paper variant="outlined" sx={{p:1,maxHeight:330,overflow:'auto'}}><Stack spacing={.5}>{advancedRows.map(r=><Typography variant="body2" key={r.sheet_id}>{r.sheet_id} · PDF {r.pdf_file||'pendiente'} {r.pdf_page} · DXF {r.dxf_file||'pendiente'} {r.dxf_layout}{perSheet?' · bloque declarado '+(r.dxf_block||'pendiente'):''}</Typography>)}</Stack></Paper>}
    </Stack></Paper>
    {!advanced&&<GateTitleProfile key={profileKey} ready={profileReady} disabled={!!busy} onApply={applyTitleProfile}/>}
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">2. Define los campos de viñeta PDF</Typography>
      <Typography variant="body2">Selecciona un PDF representativo del mismo formato. Haz clic en dos esquinas de cada campo (código y revisión) o introduce su caja normalizada. Deja un margen generoso alrededor de la línea completa, sin tocar el otro campo ni texto vecino; los tokens parciales requieren revisión.</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
        <TextField select label="PDF representativo" value={pdfName} disabled={!!busy} onChange={e=>{setPdfName(e.target.value);setImage(null);setStart(null);setAdvancedConfirmed(false);reset();}} fullWidth>{files.filter(x=>x.name.toLowerCase().endsWith('.pdf')).map(x=><MenuItem key={x.name} value={x.name}>{x.name}</MenuItem>)}</TextField>
        <TextField label="Página de ejemplo" type="number" value={page} onChange={e=>{setPage(e.target.value);setImage(null);setStart(null);setAdvancedConfirmed(false);reset();}} disabled={!!busy}/>
        <Button disabled={!pdfName||!Number.isInteger(Number(page))||Number(page)<1||!!busy} onClick={()=>request('pdf-preview')}>Vista de página</Button>
      </Stack>
      {image&&<><Stack direction="row"><Button disabled={!!busy} variant={mode==='code'?'contained':'outlined'} onClick={()=>{setMode('code');setStart(null);}}>Marcar código</Button><Button disabled={!!busy} variant={mode==='revision'?'contained':'outlined'} onClick={()=>{setMode('revision');setStart(null);}}>Marcar revisión</Button></Stack>
        <Box sx={{position:'relative',maxWidth:900,cursor:'crosshair'}} onClick={selectBox}><Box component="img" alt="Vista de viñeta PDF" src={'data:image/png;base64,'+image.png_base64} sx={{width:'100%',display:'block'}}/>{rect(cb,'#1976d2')}{rect(rb,'#d97706')}{start&&<Box sx={{position:'absolute',left:(start[0]*100)+'%',top:(start[1]*100)+'%',width:5,height:5,borderRadius:2,bgcolor:'red'}}/>}</Box>
      {start&&<Alert severity="info" action={<Button disabled={!!busy} onClick={()=>setStart(null)}>Cancelar selección</Button>}>Selecciona la segunda esquina. El control está pendiente.</Alert>}
      </>}
      <TextField disabled={!!busy} label="Caja de código PDF [x0,y0,x1,y1]" value={codeBox} onChange={e=>{setCodeBox(e.target.value);configChanged();}} error={codeInvalid||overlap} helperText={boxHelper(codeInvalid)}/>
      <TextField disabled={!!busy} label="Prefijo exacto de código PDF" value={codePrefix} onChange={e=>{setCodePrefix(e.target.value);configChanged();}} helperText="Vacío si el campo solo contiene el código."/>
      <TextField disabled={!!busy} label="Caja de revisión PDF [x0,y0,x1,y1]" error={revInvalid||overlap} helperText={boxHelper(revInvalid)} value={revBox} onChange={e=>{setRevBox(e.target.value);configChanged();}}/>
      <TextField disabled={!!busy} label="Prefijo exacto de revisión PDF" value={revPrefix} onChange={e=>{setRevPrefix(e.target.value);configChanged();}}/>
    </Stack></Paper>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">3. Identifica el bloque de título CAD</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
        <TextField label="DXF representativo" select fullWidth value={cadName} disabled={!!busy} onChange={e=>{setCadName(e.target.value);setCadInfo(null);setAdvancedConfirmed(false);reset();}}>{files.filter(x=>x.name.toLowerCase().endsWith('.dxf')).map(x=><MenuItem key={x.name} value={x.name}>{x.name}</MenuItem>)}</TextField>
        <Button disabled={!cadName||!!busy} onClick={()=>request('cad-inspect')}>Inspeccionar atributos</Button>
      </Stack>
      {cadInfo&&<Box sx={{maxHeight:250,overflow:'auto'}}>{cadInfo.layouts.flatMap(l=>l.blocks.map(b=><Paper key={l.layout+'-'+b.handle} sx={{p:1,mb:1}} variant="outlined"><Stack direction="row" spacing={1}><Typography>{l.layout} · {b.name}</Typography>{!perSheet&&<Button disabled={!!busy} size="small" onClick={()=>{setBlock(b.name);configChanged();}}>Elegir bloque</Button>}</Stack>{b.attributes.map(a=><Stack key={a.handle} direction="row" spacing={1}><Typography variant="body2">{a.tag}: {a.value}</Typography><Button disabled={!!busy} size="small" onClick={()=>{setCodeTag(a.tag);configChanged();}}>Código</Button><Button disabled={!!busy} size="small" onClick={()=>{setRevTag(a.tag);configChanged();}}>Revisión</Button></Stack>)}</Paper>))}</Box>}
      {!perSheet&&<TextField disabled={!!busy} label="Nombre exacto de bloque CAD" value={block} onChange={e=>{setBlock(e.target.value);configChanged();}}/>}
      <TextField disabled={!!busy} label="Tag de código CAD" value={codeTag} onChange={e=>{setCodeTag(e.target.value);configChanged();}}/>
      <TextField disabled={!!busy} label="Tag de revisión CAD" value={revTag} onChange={e=>{setRevTag(e.target.value);configChanged();}}/>
      {titleError&&<Alert severity="warning">{titleError}</Alert>}
      {!advanced&&<GateBindingCandidates ready={candidateReady} disabled={!!busy} result={candidateResult} onScan={scanCandidates} onCopy={copyCandidates}/>}
      {advanced&&advancedRows&&<FormControlLabel control={<Checkbox checked={advancedConfirmed} disabled={!!busy} onChange={e=>{reset();setAdvancedConfirmed(e.target.checked);}}/>} label="Confirmo la tabla explícita y las fuentes exactas actuales. No es revisión del contenido."/>}
      <Button variant="contained" disabled={!ready} onClick={()=>request('verify')}>Verificar coherencia de código y revisión</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">Resultado del control documental</Typography>
      <Typography variant="caption">Política de identidad PDF: {report.pdf_identity_policy}</Typography>
      {advanced&&<Typography variant="caption">Selector CAD: {perSheet?'bloque literal explícito por lámina':'bloque global exacto'}. Observación de metadatos únicamente.</Typography>}
      <Alert severity={report.status==='document_metadata_verified'?'info':'error'}>
        <Typography fontWeight={700}>{report.status==='document_metadata_verified'?'Paquete: campos documentales coinciden':'Paquete: revisión requerida'}</Typography>
        {report.status==='document_metadata_verified'?'Coincidencia de código y revisión en el alcance declarado. No es aprobación profesional.':'Resuelve los archivos no verificables, páginas/layouts sin vínculo o discrepancias antes de confiar en la completitud del control.'}
      </Alert>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1} useFlexGap flexWrap="wrap">
        <Chip color="info" label={report.counts.metadata_verified+' coincidencias'}/>
        <Chip color={report.counts.review_required?'error':'default'} label={report.counts.review_required+' láminas pendientes'}/>
        <Chip color={report.counts.unmapped_pages_layouts?'warning':'default'} label={report.counts.unmapped_pages_layouts+' páginas/layouts sin vínculo'}/>
        <Chip color={report.counts.unsupported_files?'error':'default'} label={(report.counts.unsupported_files||0)+' archivos no verificables'}/>
      </Stack>
      {report.sheets.map(s=><Paper key={s.expected.sheet_id} variant="outlined" sx={{p:1}}><Typography>{s.expected.sheet_id} · Especialidad declarada: {s.expected.discipline} · REV {s.expected.revision} · {s.status==='metadata_verified'?'Campos coinciden':'Revisar'}</Typography>
        {s.issues.map((i,n)=><Typography color="error" variant="body2" key={n}>{i.format.toUpperCase()} · {i.reason}</Typography>)}
        {Object.entries(s.evidence).map(([fmt,e])=><Typography key={fmt} variant="body2">{fmt.toUpperCase()} · {e.filename||'Sin archivo'} · {e.page?'página '+e.page:e.layout||''} · código {e.code?.value||e.code?.status||'—'} · revisión {e.revision?.value||e.revision?.status||'—'}{advanced&&fmt==='dxf'&&' · bloque observado: '+(e.block||'no observado')}{advanced&&fmt==='dxf'&&perSheet&&' · bloque declarado: '+(s.binding?.dxf_block||'pendiente')}{advanced&&fmt==='pdf'&&['code','revision'].filter(k=>isOutlineField(e[k])).length>0&&' · testigo experimental de contorno inicial (no prueba renderizada)'}{e.code?.detail&&' · Código: '+e.code.detail}{e.revision?.detail&&' · Revisión: '+e.revision.detail}</Typography>)}
      </Paper>)}
      {report.unmapped.map((x,i)=><Typography variant="body2" key={i} color="warning.main">Sin vínculo: {x.filename} · {x.page?'página '+x.page:x.layout}</Typography>)}
      {(report.unsupported||[]).map((x,i)=><Typography variant="body2" key={i} color="error">Archivo no verificable: {x.filename}</Typography>)}
      <Alert severity="warning">{report.limitations.join(' ')}</Alert>
      <Button variant="contained" disabled={!reportRaw} onClick={()=>download(reportRaw,'control-documental.json','application/json')}>Descargar reporte con evidencia y hashes</Button>
      {!advanced&&<><Button variant="outlined" disabled={!canExportGateTitleProfile(report)||!!busy||!configCurrent()} onClick={saveAgentConfig}>Descargar configuración de viñeta para agente local</Button>
      <Typography variant="caption">Sólo los siete campos exactos de la viñeta del control vigente. En el portal local opcional selecciona nuevamente los planos, registro, tabla de vínculos y vínculos de cambios con láminas; verifica y confirma allí. Sin aprobación técnica ni transferencia automática.</Typography></>}
      {!advanced&&canExportGateTitleProfile(report)&&<Button variant="outlined" disabled={!!busy||!reportRaw} onClick={saveTitleProfile}>Descargar sólo perfil de viñeta para otra emisión</Button>}
      {!advanced&&release?.state.session&&<Button variant="outlined" disabled={!handoffAllowed||!reportRaw||!!busy} onClick={sendGate}>Usar control y registro exactos en expediente</Button>}
      {!advanced&&release?.state.session&&!handoffAllowed&&<Alert severity="info">Carga las fuentes del contexto correcto para conservar resultados en la sesión (ejemplo precargado o proyecto manual, no mezcla).</Alert>}
      {handoff&&<Alert severity="success" action={<Button component={Link} to="/expediente-cambio" color="inherit">Siguiente: expediente de cambio</Button>}>Control y registro exactos conservados en sesión. Los pendientes del control siguen pendientes.</Alert>}
    </Stack></Paper>}
  </Stack>;
}
