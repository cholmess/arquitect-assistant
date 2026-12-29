import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,Chip,FormControlLabel,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

const labels={
  native_new_ocr_corroborated:'OCR coincide con valor nuevo nativo',
  native_old_ocr_corroborated:'OCR coincide con valor anterior pendiente',
  ocr_matches_expected_new_native_review_required:'OCR lee el nuevo valor; prueba nativa pendiente',
  ocr_matches_expected_old_native_review_required:'OCR lee el valor anterior; prueba nativa pendiente',
  native_ocr_disagreement_review_required:'Discrepancia entre texto nativo y píxeles',
  native_and_ocr_conflicting_value_review_required:'Ambos leen un valor conflictivo',
  ocr_conflicting_visible_text_review_required:'OCR lee un valor conflictivo',
  ocr_manual_review_required:'OCR no concluyente; revisión humana'
};
const sha=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const percent=v=>Number.isFinite(v)?(v*100).toFixed(1)+' %':'No disponible';
const metric=v=>Number.isFinite(v)?v.toFixed(1)+' / 100':'No disponible';

function download(raw){
  const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');
  a.href=url;a.download='corroboracion-ocr-campos-pdf.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

export default function PdfFieldOcrCorroboration({nativeReport,snapshot,busy,setBusy}){
  const [selected,setSelected]=useState([]),[language,setLanguage]=useState('eng'),[consent,setConsent]=useState(false);
  const [result,setResult]=useState(null),[raw,setRaw]=useState(null),[error,setError]=useState('');
  const clear=()=>{setResult(null);setRaw(null);setError('');};
  const rows=nativeReport.fields.filter(f=>sha(f.binding?.binding_sha256));
  const ready=!!(!busy&&consent&&selected.length>0&&selected.length<=8);
  async function run(){
    if(!ready)return;
    clear();setBusy('ocr-corroborate');
    try{
      const request={schema:'pdf-field-ocr-corroboration/v1',opt_in_local_ocr:true,language,
        native_proof_sha256:nativeReport.proof_sha256,native_request:JSON.parse(snapshot.requestRaw),binding_sha256s:selected};
      const form=new FormData();
      form.append('closure',snapshot.closure);snapshot.files.forEach(f=>form.append('files',f));
      form.append('corroboration',JSON.stringify(request));
      const r=await fetch('/api/v1/issue-gate/change-fields/ocr-corroborate',{method:'POST',body:form});
      if(!r.ok){const e=await r.json().catch(()=>({}));throw new Error(typeof e.detail==='string'?e.detail:'No se pudo corroborar por OCR.');}
      const text=await r.text(),data=JSON.parse(text);
      if(data.schema!=='pdf-field-ocr-corroboration-evidence/v1'||data.status!=='ocr_corroboration_recorded_review_required'||
         !sha(data.ocr_evidence_sha256)||data.professional_approval!==false||data.whole_drawing_content_verified!==false||
         data.native_policy_overridden!==false||data.native_proof_status!==nativeReport.status||
         data.source_bindings?.native_proof_sha256!==nativeReport.proof_sha256||
         !Object.entries(nativeReport.source_bindings).every(([key,value])=>data.source_bindings[key]===value)||
         !Array.isArray(data.fields)||data.fields.length!==selected.length||data.selected_fields!==selected.length||
         data.engine?.language!==language||!data.fields.every((f,i)=>{
           const source=rows.find(row=>row.binding.binding_sha256===selected[i]);
           return source&&f.binding?.binding_sha256===selected[i]&&f.native_status===source.status&&
             f.binding.pdf_sha256===source.binding.pdf_sha256&&f.binding.page===source.binding.page;
         }))throw new Error('Corroboración no vinculada exactamente a la prueba nativa.');
      setResult(data);setRaw(text);
    }catch(e){setError(e.message);}
    finally{setBusy('');}
  }
  return <Paper variant="outlined" sx={{p:2,borderColor:'#8ab0c4'}}><Stack spacing={2}>
    <Typography variant="h6">4. Corroboración óptica opcional</Typography>
    <Alert severity="info">El OCR local lee los píxeles de las mismas cajas y revalida la prueba nativa exacta. No busca fuera de ellas, no cambia sus estados y nunca aprueba la lámina.</Alert>
    <Typography variant="body2">Selecciona entre 1 y 8 cajas de la evidencia anterior. Se reutilizan los bytes del mismo ZIP y los mismos PDF; no hace falta subir otros archivos.</Typography>
    <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Prueba nativa SHA-256: {nativeReport.proof_sha256}</Typography>
    {rows.map((row,i)=><Box key={row.binding.binding_sha256}>
      <FormControlLabel label={'Caja OCR '+(i+1)+': '+row.binding.canonical_id+' · '+row.binding.field+' · página '+row.binding.page+' · '+row.binding.pdf_file}
        control={<Checkbox checked={selected.includes(row.binding.binding_sha256)}
          disabled={!!busy||(!selected.includes(row.binding.binding_sha256)&&selected.length>=8)}
          onChange={e=>{clear();setSelected(prev=>e.target.checked?[...prev,row.binding.binding_sha256]:prev.filter(v=>v!==row.binding.binding_sha256));}}/>}/>
      <Typography display="block" variant="caption" sx={{pl:4,overflowWrap:'anywhere'}}>Vínculo SHA-256: {row.binding.binding_sha256}</Typography>
    </Box>)}
    <Typography variant="body2">{selected.length} de 8 cajas seleccionadas</Typography>
    <TextField select label="Idioma OCR local" value={language} disabled={!!busy} onChange={e=>{setLanguage(e.target.value);clear();}}>
      <MenuItem value="eng">Inglés (eng)</MenuItem><MenuItem value="spa">Español (spa)</MenuItem><MenuItem value="spa+eng">Español + inglés (spa+eng)</MenuItem>
    </TextField>
    <FormControlLabel label="Autorizo esta lectura OCR local opcional de las cajas elegidas"
      control={<Checkbox checked={consent} disabled={!!busy} onChange={e=>{setConsent(e.target.checked);clear();}}/>}/>
    <Button variant="outlined" disabled={!ready} onClick={run}>Corroborar cajas mediante OCR local</Button>
    {error&&<Alert severity="error">{error}</Alert>}
    {result&&<>
      <Alert severity="warning">Evidencia OCR separada. No reemplaza el resultado nativo ni elimina revisiones pendientes.</Alert>
      <Typography variant="body2">{result.selected_fields} cajas examinadas · {result.unselected_native_fields} cajas nativas no seleccionadas · Motor: {result.engine.status} ({result.engine.language})</Typography>
      {result.fields.map(f=><Paper key={f.binding.binding_sha256} variant="outlined" sx={{p:1.5}}><Stack spacing={.5}>
        <Typography fontWeight={600}>{f.binding.canonical_id} · {f.binding.field} · página {f.binding.page}</Typography>
        <Chip sx={{alignSelf:'flex-start'}} label={labels[f.status]||f.status} color={f.status==='native_new_ocr_corroborated'?'info':'warning'}/>
        <Typography variant="body2">Texto nativo: {f.native_observed_text||'No disponible'} · Estado nativo: {f.native_status}</Typography>
        <Typography variant="body2">Texto OCR: {f.ocr.text||'No disponible'}</Typography>
        <Typography variant="body2">Esperado anterior: {f.expected.old_text} · Nuevo: {f.expected.new_text}</Typography>
        <Typography variant="body2">Confianza OCR mínima: {metric(f.ocr.minimum_confidence)} · Media: {metric(f.ocr.mean_confidence)}</Typography>
        <Typography variant="body2">Tinta cubierta por las palabras: {percent(f.ocr.ink_in_word_boxes_fraction)} · Fracción de tinta: {percent(f.ocr.ink_fraction)}</Typography>
        <Typography variant="caption" color="text.secondary">Estado motor/caja: {f.ocr.status} · Confianza heurística, no probabilidad de acierto.</Typography>
      </Stack></Paper>)}
      <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Huella de evidencia OCR: {result.ocr_evidence_sha256}</Typography>
      <Alert severity="warning">{result.limitations.join(' ')}</Alert>
      <Button variant="outlined" disabled={!raw||!!busy} onClick={()=>download(raw)}>Descargar evidencia OCR JSON exacta</Button>
    </>}
  </Stack></Paper>;
}
