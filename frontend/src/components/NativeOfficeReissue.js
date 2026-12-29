import React,{useState} from 'react';
import {sha256Bytes} from './dossierModel';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';
const API='/api/v1/plan-compiler/native-reissue/';
const actionNames={added:'Nueva',regenerated:'Regenerar',copied_unchanged:'Conservar bytes',retired_review_required:'Retirar (revisión obligatoria)'};

const V2='native-ifc-pdf-vector-emission/v2',LEGACY='native-ifc-pdf-vector-emission/legacy-shape-v1',POLICY='native-ifc-pdf-vector-review/v1';
const PDF_FIELDS=['before_native_pdf_emission_schema','before_native_pdf_endpoint_status','after_native_pdf_emission_schema','after_native_pdf_endpoint_status'];
const BEFORE={prior_v2_rechecked:'PDF previo v2: extremos de trazos re-leídos (no píxeles).',legacy_unverified:'PDF previo legado: extremos no verificados.'};
const AFTER={v2_prior_rechecked_copy:'Tras confirmar: conservar bytes v2 re-leídos, no verificar píxeles.',legacy_copy_unverified:'Tras confirmar: conservar PDF legado sin verificar extremos; no se promueve.',v2_check_required_on_generation:'Tras confirmar: exigir verificación v2 de extremos al generar; todavía no generado.'};
const cp=(a,b)=>{const aa=Array.from(a),bb=Array.from(b);for(let i=0;i<Math.min(aa.length,bb.length);i++){const d=aa[i].codePointAt(0)-bb[i].codePointAt(0);if(d)return d;}return aa.length-bb.length;};
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort(cp).map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const need=x=>{if(!x)throw new Error('La revisión PDF nativa no coincide con el inventario anterior o tiene estados contradictorios. Repite la verificación.');};
const id=s=>JSON.stringify([s.level,s.discipline]);
export async function validateNativePdfReview(review,inventory){
 need(review?.native_pdf_review_policy===POLICY&&review.previous_package_sha256===inventory.package_sha256&&Array.isArray(review.actions)&&review.actions.length>0&&Array.isArray(inventory.sheets));
 const old=new Map(inventory.sheets.map(s=>[id(s),s])),seen=new Set();need(old.size===inventory.sheets.length);
 for(const a of review.actions){
  const key=id(a),prior=old.get(key);need(!seen.has(key)&&Object.hasOwn(actionNames,a.action));seen.add(key);
  need(a.action==='added'?!prior:!!prior);
  const before=prior?.native_pdf_emission_schema_declared;
  const expected={};if(prior){need([V2,LEGACY].includes(before)&&a.before_revision===prior.sheet_metadata.revision);expected.before_native_pdf_emission_schema=before;expected.before_native_pdf_endpoint_status=before===V2?'prior_v2_rechecked':'legacy_unverified';}
  if(a.action==='copied_unchanged'){expected.after_native_pdf_emission_schema=before;expected.after_native_pdf_endpoint_status=before===V2?'v2_prior_rechecked_copy':'legacy_copy_unverified';}
  else if(a.action!=='retired_review_required'){expected.after_native_pdf_emission_schema=V2;expected.after_native_pdf_endpoint_status='v2_check_required_on_generation';}
  need(PDF_FIELDS.every(k=>Object.hasOwn(expected,k)?a[k]===expected[k]:!Object.hasOwn(a,k)));
 }
 need([...old.keys()].every(k=>seen.has(k)));
 const {confirmation_sha256:hash,...body}=review;need(typeof hash==='string'&&/^[a-f0-9]{64}$/.test(hash)&&await sha256Bytes(new TextEncoder().encode(canonical(body)))===hash);
 return review;
}

export default function NativeOfficeReissue(){
  const [open,setOpen]=useState(false),[previous,setPrevious]=useState(null),[inventory,setInventory]=useState(null);
  const [oldFiles,setOldFiles]=useState([]),[newFiles,setNewFiles]=useState([]),[same,setSame]=useState(false),[template,setTemplate]=useState(null);
  const [config,setConfig]=useState(''),[review,setReview]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState(false);
  function invalidate(){setReview(null);setConfirmed(false);setDone(false);setError('');}
  const ready=inventory&&oldFiles.length&&template&&(same||newFiles.length)&&config.trim();
  async function run(action){
    setBusy(true);setError('');setDone(false);
    if(action!=='export'){setReview(null);setConfirmed(false);}
    try{
      const f=new FormData();f.append('previous',previous);
      if(action!=='inspect'){
        const raw=JSON.parse(config);
        if(Object.prototype.hasOwnProperty.call(raw,'native_titleblock'))throw new Error('La receta de viñeta está fijada a la emisión anterior; no la incluyas en los campos editables.');
        oldFiles.forEach(x=>f.append('old_files',x));(same?oldFiles:newFiles).forEach(x=>f.append('new_files',x));
        f.append('native_template',template);f.append('manifest',JSON.stringify({...raw,native_titleblock:inventory.config.native_titleblock}));
        if(action==='export')f.append('confirmed_sha256',review.confirmation_sha256);
      }
      const r=await fetch(API+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo verificar la reemisión.');}
      if(action==='inspect'){
        const v=await r.json();const {native_titleblock,...editable}=v.config;
        setInventory(v);setConfig(JSON.stringify(editable,null,2));
      }else if(action==='preview')setReview(await validateNativePdfReview(await r.json(),inventory));
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='reemision-nativa-borrador.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);setDone(true);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Reemisión IFC con viñeta nativa</Typography>
    <Typography color="text.secondary">Reutiliza la viñeta original exacta y conserva los archivos sin cambios, con su procedencia histórica. No almacena plantillas.</Typography>
    <Button onClick={()=>setOpen(!open)} disabled={busy}>{open?'Ocultar reemisión':'Abrir reemisión nativa local'}</Button>
    {open&&<>
      <Alert severity="warning">Solo emisión IFC directa (sin overlay/contrato ni receta anclada). No admite cambiar plantilla, áreas o vinculaciones. Debes aportar el DXF fuente original y los modelos IFC exactos anteriores. No es aprobación profesional.</Alert>
      <Button component="label" variant="outlined" disabled={busy}>Cargar ZIP de emisión anterior<input hidden type="file" accept=".zip" aria-label="ZIP previo para reemisión nativa" onChange={e=>{setPrevious(e.target.files[0]||null);setInventory(null);setConfig('');setOldFiles([]);setNewFiles([]);setTemplate(null);setSame(false);invalidate();}}/></Button>
      {previous&&<Typography>{previous.name}</Typography>}
      <Button disabled={!previous||busy} onClick={()=>run('inspect')}>Inventariar emisión anterior</Button>
      {inventory&&<>
        <Alert severity="info">ZIP inventariado: {inventory.sheets.length} láminas. Aún no se ha reproducido la emisión con sus fuentes.</Alert>
        {inventory.sheets.some(s=>s.native_pdf_emission_schema_declared===LEGACY)&&<Alert severity="warning">El inventario declara PDF legado. Sus extremos no están verificados; conservarlo no lo convierte en v2.</Alert>}
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA paquete: {inventory.package_sha256}</Typography>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA plantilla exacta: {inventory.config.native_titleblock.request.source_sha256}</Typography>
        {Object.entries(inventory.source_bindings).map(([name,digest])=><Typography key={name} variant="caption" sx={{overflowWrap:'anywhere'}}>{name}: {digest}</Typography>)}
        <Button component="label" variant="outlined" disabled={busy}>Aportar IFC anteriores exactos<input hidden type="file" multiple accept=".ifc" aria-label="IFC anteriores para reemisión nativa" onChange={e=>{setOldFiles(Array.from(e.target.files));invalidate();}}/></Button>
        <Typography>{oldFiles.map(f=>f.name).join(', ')}</Typography>
        <FormControlLabel control={<Checkbox checked={same} disabled={busy} onChange={e=>{setSame(e.target.checked);invalidate();}}/>} label="Los IFC nuevos son los mismos archivos anteriores (solo actualizar registro u otros parámetros)."/>
        {!same&&<><Button component="label" variant="outlined" disabled={busy}>Aportar IFC nuevos<input hidden multiple type="file" accept=".ifc" aria-label="IFC nuevos para reemisión nativa" onChange={e=>{setNewFiles(Array.from(e.target.files));invalidate();}}/></Button>
          <Typography>{newFiles.map(f=>f.name).join(', ')}</Typography></>}
        <Button component="label" variant="outlined" disabled={busy}>Aportar plantilla DXF original<input hidden type="file" accept=".dxf" aria-label="Plantilla original para reemisión nativa" onChange={e=>{setTemplate(e.target.files[0]||null);invalidate();}}/></Button>
        {template&&<Typography>{template.name}</Typography>}
        <TextField multiline minRows={8} maxRows={22} label="Configuración y registro actual de reemisión (JSON)" value={config} disabled={busy} onChange={e=>{setConfig(e.target.value);invalidate();}} helperText="Edita niveles, modelos y registro. Actualiza revisión de cada lámina modificada. No cambies el código de una lámina activa."/>
        <Button variant="contained" disabled={!ready||busy} onClick={()=>run('preview')}>Verificar fuentes y comparar láminas</Button>
      </>}
      {review&&<Box><Stack spacing={1}>
        <Alert severity="info">Firmas anteriores reproducidas y viñetas verificadas. Revisa qué láminas se conservan, regeneran o retiran.</Alert>
        {review.actions.map(a=><Paper key={a.level+'|'+a.discipline} variant="outlined" sx={{p:1}}>
          <Typography>{a.sheet_id} · {a.level} · {a.discipline}</Typography>
          <Typography variant="body2">{actionNames[a.action]} · {a.before_revision||'—'} → {a.after_revision||'—'}</Typography>
          {a.before_native_pdf_endpoint_status&&<Typography variant="caption" display="block" color={a.before_native_pdf_endpoint_status==='legacy_unverified'?'warning.main':'text.secondary'}>{BEFORE[a.before_native_pdf_endpoint_status]}</Typography>}
          {a.after_native_pdf_endpoint_status&&<Typography variant="caption" display="block" color={a.after_native_pdf_endpoint_status==='legacy_copy_unverified'?'warning.main':'text.secondary'}>{AFTER[a.after_native_pdf_endpoint_status]}</Typography>}
        </Paper>)}
        <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo estas acciones exactas, incluidas las láminas retiradas y las que se conservan byte por byte."/>
        <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export')}>Descargar reemisión nativa confirmada</Button>
      </Stack></Box>}
      {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}{done&&<Alert severity="success">ZIP de reemisión generado. Incluye manifiesto, registro y revisión; guarda las fuentes originales para futuras reemisiones.</Alert>}
    </>}
  </Stack></Paper>;
}
