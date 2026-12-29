import React,{useRef,useState} from 'react';
import PdfFieldOcrCorroboration from './PdfFieldOcrCorroboration';
import {Alert,Box,Button,Checkbox,Chip,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

const API='/api/v1/issue-gate/';
const CHANGE_API=API+'change-fields/';
const labels={
  new_value_observed:'Valor nuevo observado',old_value_observed:'Valor anterior pendiente',
  conflicting_value:'Valor conflictivo',visibility_unverified:'Visibilidad no verificable',
  ambiguous:'Campo ambiguo',ambiguous_native_glyphs:'Caracteres nativos ambiguos',
  partial_evidence:'Texto recortado por caja',missing_evidence:'Sin texto nativo',
  source_hash_mismatch:'SHA del PDF no coincide',missing_pdf_file:'Falta PDF',
  missing_page:'Página ausente',unsupported_pdf_source:'PDF no verificable',
  unsupported_page_complexity:'Página demasiado compleja',unsupported_field_complexity:'Campo demasiado complejo',
  unverified_pdf_evidence:'Evidencia no verificable'
};
const keyOf=c=>JSON.stringify([c.canonical_id,c.field]);
function readBox(text){
  try{const a=JSON.parse(text);return Array.isArray(a)&&a.length===4&&a.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1)&&a[0]<a[2]&&a[1]<a[3]?a:null;}catch{return null;}
}
function sha(v){return typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);}
function fmt(value,prefix,suffix){return [prefix,value,suffix].filter(Boolean).join(' ');}
function saveRaw(raw,name){
  const u=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');
  a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
}

export default function PdfChangeFieldProof(){
  const [closure,setClosure]=useState(null),[inspection,setInspection]=useState(null),[files,setFiles]=useState([]);
  const [pdfName,setPdfName]=useState(''),[page,setPage]=useState('1'),[image,setImage]=useState(null);
  const [selected,setSelected]=useState(''),[boxText,setBoxText]=useState(''),[start,setStart]=useState(null),[prefix,setPrefix]=useState(''),[unitVisible,setUnitVisible]=useState(false);
  const [bindings,setBindings]=useState([]),[report,setReport]=useState(null),[reportRaw,setReportRaw]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState('');
  const epoch=useRef(0);
  const [nativeSnapshot,setNativeSnapshot]=useState(null);
  const change=inspection?.changes.find(c=>keyOf(c)===selected);
  const box=readBox(boxText),suffix=unitVisible?(change?.unit||''):'';
  const invalidate=()=>{epoch.current++;setReport(null);setReportRaw(null);setNativeSnapshot(null);setError('');};
  const clearBox=()=>{setBoxText('');setStart(null);};
  const openPdf=(name,p)=>{setPdfName(name);setPage(p);setImage(null);clearBox();invalidate();};
  const readyPreview=!!pdfName&&files.some(f=>f.name===pdfName)&&/^\d+$/.test(page)&&Number(page)>=1&&Number(page)<=100;
  const readyAdd=!!(inspection&&change?.pdf_literal_supported&&box&&image&&image.fileName===pdfName&&image.page===Number(page)&&sha(image.file_sha256)&&prefix.trim()===prefix&&prefix.length<=40&&bindings.length<100&&!busy);
  const usedFiles=files.filter(f=>bindings.some(b=>b.pdf_file===f.name));
  const readyVerify=!!(closure&&inspection&&bindings.length&&usedFiles.length&&bindings.every(b=>usedFiles.some(f=>f.name===b.pdf_file))&&!busy);

  async function run(action){
    const version=epoch.current;
    setBusy(action);setError('');
    try{
      const form=new FormData();
      let url=CHANGE_API+action;
      let snapshot=null;
      if(action==='inspect')form.append('closure',closure);
      else if(action==='pdf-preview'){
        url=API+'pdf-preview';form.append('file',files.find(f=>f.name===pdfName));form.append('page',page);
      }else{
        setReport(null);setReportRaw(null);setNativeSnapshot(null);
        const requestRaw=JSON.stringify({schema:'pdf-change-fields/v1',closure_receipt_sha256:inspection.closure_receipt_sha256,bindings});
        snapshot={closure,files:[...usedFiles],requestRaw};
        form.append('closure',snapshot.closure);snapshot.files.forEach(f=>form.append('files',f));
        form.append('bindings',requestRaw);
      }
      const r=await fetch(url,{method:'POST',body:form});
      if(!r.ok){const e=await r.json().catch(()=>({}));throw new Error(typeof e.detail==='string'?e.detail:'No se pudo verificar el campo PDF.');}
      const raw=action==='verify'?await r.text():null;
      const data=raw===null?await r.json():JSON.parse(raw);
      if(version!==epoch.current)return;
      if(action==='inspect'){
        if(data.status!=='verified_closure_fields_available'||!sha(data.closure_receipt_sha256)||!Array.isArray(data.changes)||!data.changes.length)throw new Error('Recibo comprobado incompleto.');
        setInspection(data);setSelected(keyOf(data.changes[0]));setPrefix('');setUnitVisible(false);setBindings([]);clearBox();
      }else if(action==='pdf-preview'){
        if(!sha(data.file_sha256)||data.page!==Number(page)||typeof data.png_base64!=='string'||!(data.width>0&&data.height>0))throw new Error('Vista PDF incompleta o desactualizada.');
        setImage({...data,fileName:pdfName});clearBox();
      }else{
        if(!sha(data.proof_sha256)||data.source_bindings?.closure_receipt_sha256!==inspection.closure_receipt_sha256||!Array.isArray(data.fields)||!Array.isArray(data.unmapped_changes)||data.professional_approval!==false||data.whole_drawing_content_verified!==false)throw new Error('Respuesta de prueba PDF incompleta o no vinculada al cierre.');
        setReport(data);setReportRaw(raw);setNativeSnapshot(snapshot);
      }
    }catch(e){if(version===epoch.current)setError(e.message);}
    finally{setBusy('');}
  }
  function chooseBox(event){
    if(busy||!image)return;
    const r=event.currentTarget.getBoundingClientRect();
    if(!r.width||!r.height)return;
    const p=[Math.max(0,Math.min(1,(event.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(event.clientY-r.top)/r.height))];
    if(!start){setStart(p);invalidate();return;}
    const next=[Math.min(start[0],p[0]),Math.min(start[1],p[1]),Math.max(start[0],p[0]),Math.max(start[1],p[1])].map(x=>Math.round(x*10000)/10000);
    setBoxText(JSON.stringify(next));setStart(null);invalidate();
  }
  function addBinding(){
    if(!readyAdd)return;
    if(bindings.some(b=>b.pdf_file===pdfName&&b.page===Number(page)&&Math.min(b.box[2],box[2])>Math.max(b.box[0],box[0])&&Math.min(b.box[3],box[3])>Math.max(b.box[1],box[1]))){
      setError('La caja se solapa con otro campo de esta página.');return;
    }
    setBindings(prev=>[...prev,{canonical_id:change.canonical_id,field:change.field,pdf_file:pdfName,pdf_sha256:image.file_sha256,page:Number(page),box,prefix,unit_suffix:suffix}]);
    clearBox();invalidate();
  }
  function rect(b,color,key){
    return <Box key={key} sx={{position:'absolute',left:b[0]*100+'%',top:b[1]*100+'%',width:(b[2]-b[0])*100+'%',height:(b[3]-b[1])*100+'%',border:'2px solid '+color,bgcolor:color+'20',pointerEvents:'none'}}/>;
  }
  return <Stack spacing={3}>
    <Box sx={{p:{xs:2,sm:4},borderRadius:3,bgcolor:'#102b47',color:'white'}}>
      <Typography variant="overline">Control de cambios · campos PDF</Typography>
      <Typography variant="h4" gutterBottom>Comprueba el valor realmente impreso en el PDF</Typography>
      <Typography sx={{color:'#c7d8e9'}}>Contrasta cajas de texto nativo elegidas por ti con el contrato aprobado y las copias de cierre verificadas. Distingue el valor anterior, el nuevo o una discrepancia.</Typography>
    </Box>
    <Alert severity="warning">Sólo campos de texto nativo explícitos y PDF de reimpresión exacto. No es revisión gráfica completa, equivalencia CAD, diseño técnico ni aprobación profesional. El OCR opcional se registra por separado y no cambia esta prueba nativa.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">1. Relee el cierre aprobado</Typography>
      <Button component="label" variant="outlined" disabled={!!busy}>Cargar ZIP de cierre documental<input hidden type="file" accept=".zip" disabled={!!busy} aria-label="ZIP de cierre para campos PDF" onChange={e=>{setClosure(e.target.files[0]||null);setInspection(null);setSelected('');setBindings([]);setPrefix('');setUnitVisible(false);clearBox();invalidate();}}/></Button>
      {closure&&<Typography>{closure.name}</Typography>}
      <Button variant="contained" disabled={!closure||!!busy} onClick={()=>run('inspect')}>Releer cierre y obtener cambios autorizados</Button>
      {inspection&&<>
        <Alert severity="success">{inspection.changes.length} cambios del recibo comprobado. Los valores se leen del contrato y no se pueden reemplazar aquí.</Alert>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Recibo exacto SHA-256: {inspection.closure_receipt_sha256}</Typography>
      </>}
    </Stack></Paper>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">2. Selecciona la caja donde debería aparecer el cambio</Typography>
      <Button component="label" variant="outlined" disabled={!!busy}>Cargar PDF de reimpresión<input type="file" multiple hidden accept=".pdf" disabled={!!busy} aria-label="PDF reimpresos para verificación de campos" onChange={e=>{const picked=Array.from(e.target.files);setFiles(picked);setBindings([]);openPdf(picked[0]?.name||'','1');}}/></Button>
      <Typography variant="body2">{files.length} PDF seleccionados. Los no vinculados no se envían a la prueba de campos.</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
        <TextField select fullWidth label="PDF exacto para la caja" value={pdfName} disabled={!!busy} onChange={e=>openPdf(e.target.value,'1')}>
          {files.map(f=><MenuItem key={f.name} value={f.name}>{f.name}</MenuItem>)}
        </TextField>
        <TextField type="number" label="Página PDF de campo" value={page} disabled={!!busy} inputProps={{min:1,max:100,step:1}} onChange={e=>openPdf(pdfName,e.target.value)}/>
        <Button disabled={!readyPreview||!!busy} onClick={()=>run('pdf-preview')}>Ver página de reimpresión</Button>
      </Stack>
      <TextField select fullWidth label="Cambio aprobado para la caja" value={selected} disabled={!inspection||!!busy}
        onChange={e=>{setSelected(e.target.value);setPrefix('');setUnitVisible(false);clearBox();invalidate();}}>
        {(inspection?.changes||[]).map(c=><MenuItem key={keyOf(c)} value={keyOf(c)}>{c.canonical_id} · {c.field}</MenuItem>)}
      </TextField>
      {change&&<>
        <Typography>{change.old} → <strong>{change.new}</strong> ({change.unit})</Typography>
        {!change.pdf_literal_supported&&<Alert severity="warning">Este valor no es comparable como texto nativo de una línea. Debe revisarse manualmente.</Alert>}
        <TextField label="Prefijo literal opcional" value={prefix} disabled={!!busy} inputProps={{maxLength:40}} helperText="Vacío si la caja contiene solamente el valor. Si incluye el ID u otra etiqueta, escribe el prefijo exacto."
          onChange={e=>{setPrefix(e.target.value);invalidate();}}/>
        <FormControlLabel control={<Checkbox checked={unitVisible} disabled={!!busy} onChange={e=>{setUnitVisible(e.target.checked);invalidate();}}/>} label={'El texto de la caja incluye la unidad literal «'+change.unit+'»'}/>
        <Typography variant="body2">Esperado anterior: {fmt(change.old,prefix,suffix)}<br/>Esperado nuevo: {fmt(change.new,prefix,suffix)}</Typography>
      </>}
      {image&&<>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>PDF reimpreso SHA-256: {image.file_sha256} · página {image.page}</Typography>
        <Typography variant="body2">Marca dos esquinas alrededor de la línea completa, sin otros campos. También puedes ingresar las coordenadas normalizadas.</Typography>
        <Box sx={{position:'relative',maxWidth:900,cursor:'crosshair',lineHeight:0}} onClick={chooseBox}>
          <Box component="img" alt="Vista de página PDF para seleccionar campo" src={'data:image/png;base64,'+image.png_base64} sx={{display:'block',width:'100%'}}/>
          {bindings.filter(b=>b.pdf_file===image.fileName&&b.page===image.page).map((b,i)=>rect(b.box,'#1976d2','saved-'+i))}
          {box&&rect(box,'#d97706','draft')}
          {start&&<Box sx={{position:'absolute',left:start[0]*100+'%',top:start[1]*100+'%',width:6,height:6,bgcolor:'#c00',borderRadius:3,pointerEvents:'none'}}/>}
        </Box>
      </>}
      <TextField label="Caja de campo PDF [x0,y0,x1,y1]" value={boxText} disabled={!image||!!busy} helperText="Origen arriba a la izquierda de la página mostrada, valores entre 0 y 1." onChange={e=>{setBoxText(e.target.value);setStart(null);invalidate();}}/>
      <Button variant="contained" disabled={!readyAdd} onClick={addBinding}>Añadir caja vinculada</Button>
    </Stack></Paper>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
      <Typography variant="h6">3. Verifica todos los campos vinculados</Typography>
      {!bindings.length&&<Typography variant="body2">Aún no has vinculado cajas.</Typography>}
      {bindings.map((b,i)=><Paper key={i} variant="outlined" sx={{p:1.5}}><Stack direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
        <Box sx={{overflowWrap:'anywhere'}}><Typography>{b.canonical_id} · {b.field}</Typography>
          <Typography variant="body2">{b.pdf_file} · página {b.page} · {JSON.stringify(b.box)}</Typography>
          <Typography variant="caption">{b.prefix&&'Prefijo '+b.prefix}{b.unit_suffix&&' · Unidad '+b.unit_suffix}</Typography></Box>
        <Button color="error" disabled={!!busy} aria-label={'Quitar caja '+(i+1)} onClick={()=>{setBindings(prev=>prev.filter((_,j)=>j!==i));invalidate();}}>Quitar</Button>
      </Stack></Paper>)}
      <Button variant="contained" disabled={!readyVerify} onClick={()=>run('verify')}>Verificar campos PDF vinculados</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">Resultado de evidencia textual</Typography>
      <Alert severity={report.status==='declared_pdf_fields_current'?'success':'warning'}>{report.status==='declared_pdf_fields_current'?'Campos declarados actuales. No es aprobación de la lámina.':'Hay campos pendientes o cambios sin vínculo. Revisión humana requerida.'}</Alert>
      <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
        <Chip label={report.counts.new_value_observed+' valor(es) nuevos observados'} color="success"/>
        <Chip label={report.counts.old_value_observed+' valor(es) anteriores'} color="warning"/>
        <Chip label={report.counts.review_required+' campos pendientes'} color={report.counts.review_required?'error':'default'}/>
        <Chip label={report.counts.unmapped_changes+' cambios sin caja'} color={report.counts.unmapped_changes?'warning':'default'}/>
      </Stack>
      {report.fields.map((f,i)=><Paper key={i} variant="outlined" sx={{p:1.5}}><Stack spacing={.5}>
        <Typography fontWeight={600}>{f.binding.canonical_id} · {f.binding.field}</Typography>
        <Chip sx={{alignSelf:'flex-start'}} label={labels[f.status]||f.status} color={f.status==='new_value_observed'?'success':'warning'}/>
        <Typography variant="body2">Anterior: {f.expected.old_text} · Nuevo: {f.expected.new_text}</Typography>
        <Typography variant="body2">Observado: {f.evidence.text||'No verificable'}</Typography>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>{f.binding.pdf_file} · página {f.binding.page} · SHA {f.actual_pdf_sha256||'no disponible'}</Typography>
        {f.evidence.detail&&<Typography variant="caption" color="warning.main">{f.evidence.detail}</Typography>}
      </Stack></Paper>)}
      {report.unmapped_changes.map((c,i)=><Alert key={i} severity="warning">Sin caja declarada: {c.canonical_id} · {c.field}</Alert>)}
      {report.input_files?.map(f=><Typography key={f.filename} variant="body2">PDF {f.filename}: {f.unexamined_pages?.length?'páginas no examinadas '+f.unexamined_pages.join(', '):'alcance de campos declarados'}</Typography>)}
      <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Huella de prueba: {report.proof_sha256}</Typography>
      <Alert severity="warning">{report.limitations?.join(' ')}</Alert>
      <Button variant="contained" disabled={!reportRaw||!!busy} onClick={()=>saveRaw(reportRaw,'prueba-campos-pdf.json')}>Descargar evidencia JSON exacta</Button>
    </Stack></Paper>}
    {report&&nativeSnapshot&&<PdfFieldOcrCorroboration key={report.proof_sha256} nativeReport={report} snapshot={nativeSnapshot} busy={busy} setBusy={setBusy}/>}
  </Stack>;
}
