import React, { useState } from 'react';
import { Alert, Box, Button, Checkbox, Chip, FormControlLabel, FormGroup, LinearProgress, MenuItem, Paper, Stack, TextField, Typography } from '@mui/material';

const disciplines = {
  arquitectura: 'Arquitectura', estructura: 'Estructura', electricidad: 'Electricidad',
  agua_potable: 'Agua potable', alcantarillado: 'Alcantarillado', aguas_lluvias: 'Aguas lluvias',
  residuos: 'Residuos / basura', climatizacion: 'Climatización', gas: 'Gas',
  incendios: 'Protección contra incendios', telecomunicaciones: 'Telecomunicaciones', otra: 'Otra',
};
const statusLabels = {
  difference_detected: 'Diferencia detectada', ambiguous_identity: 'Identidad ambigua',
  not_located_in_baseline: 'No localizada en la base', not_located_in_current: 'No localizada en la nueva',
  comparison_incomplete: 'Comparación incompleta', no_difference_detected_at_preview: 'Sin diferencia en vista acotada',
};
const signalLabels = {
  revision_label_changed: 'Cambió rótulo de revisión', revision_unverified: 'Revisión sin confirmar',
  render_changed: 'Cambió vista renderizada', native_text_changed: 'Cambió texto nativo o su ubicación',
  signature_unavailable: 'Huella no disponible', duplicate_code: 'Código duplicado', discipline_changed: 'Cambió especialidad declarada',
};

export default function EditionComparison() {
  const [sets, setSets] = useState({ baseline: [], current: [] });
  const [expected, setExpected] = useState(['arquitectura']);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showQuiet, setShowQuiet] = useState(false);
  const editions = { baseline: 'Emisión base', current: 'Emisión nueva' };
  function change(key, fn) {
    setSets(prev => ({...prev, [key]: fn(prev[key])}));
    setResult(null); setError('');
  }
  function view(key, page) {
    const file = sets[key].find(x => x.file.name === page.file)?.file;
    if (!file) return;
    const url = URL.createObjectURL(file);
    const a = document.createElement('a'); a.href = url + '#page=' + page.page; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
  async function compare() {
    setResult(null); setBusy(true); setError('');
    const form = new FormData();
    for (const key of Object.keys(editions)) sets[key].forEach(x => form.append(key,x.file));
    form.append('manifest', JSON.stringify({expected, baseline_disciplines: sets.baseline.map(x=>x.discipline), current_disciplines: sets.current.map(x=>x.discipline)}));
    try {
      const response = await fetch('/api/v1/coordination/editions/compare', {method:'POST', body:form});
      const body = await response.json();
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'No se pudieron comparar las emisiones.');
      setResult(body);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  function exportReport() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(result,null,2)], {type:'application/json'}));
    const a = document.createElement('a'); a.href=url; a.download='comparacion-emisiones.json'; a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  const canCompare = !busy && expected.length && Object.values(sets).every(list=>list.length && list.every(x=>x.discipline));
  function pageLink(key,p,i) {
    return <Box key={i}><Typography variant="body2">{editions[key]}: {p.file} · p. {p.page} · rev. {p.effective_revision || 'sin confirmar'}</Typography><Button size="small" onClick={()=>view(key,p)}>Abrir página</Button></Box>;
  }
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Comparar emisiones</Typography><Typography color="text.secondary">Prioriza láminas cambiadas y revisa sus referencias documentales.</Typography></Box>
    <Alert severity="warning">No certifica cambios de diseño ni coordinación. Compara texto nativo y una vista de resolución acotada; una lámina no localizada puede existir en un archivo no recibido o sin rótulo identificable. Escaneos sin texto deben verificarse manualmente.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Typography variant="h6">Alcance esperado en ambas emisiones</Typography><FormGroup row>{Object.entries(disciplines).map(([key, label])=><FormControlLabel key={key} label={label} control={<Checkbox disabled={busy} checked={expected.includes(key)} onChange={()=>{setExpected(prev=>prev.includes(key)?prev.filter(x=>x!==key):[...prev,key]);setResult(null);}}/>}/>)}</FormGroup></Paper>
    <Typography variant="body2">Hasta 24 PDF y 50 páginas por emisión; máximo 15 MB por PDF y 50 MB entre las dos emisiones.</Typography>
    <Stack direction={{xs:'column',md:'row'}} spacing={2}>
      {Object.entries(editions).map(([key,label])=><Paper key={key} variant="outlined" sx={{p:2,flex:1,minWidth:0}}><Stack spacing={1}>
        <Typography variant="h6">{label}</Typography>
        <Button component="label" disabled={busy} variant="outlined">Cargar {label.toLowerCase()}<input aria-label={label} type="file" hidden multiple accept="application/pdf,.pdf" onChange={e=>{const files=Array.from(e.target.files);change(key,prev=>[...prev,...files.map(file=>({file,discipline:''}))]);e.target.value='';}}/></Button>
        {sets[key].map((x,i)=><Box key={i}><Typography sx={{overflowWrap:'anywhere'}}>{x.file.name}</Typography><Stack direction="row" spacing={1}><TextField fullWidth select label={`Especialidad ${label} ${i+1}`} value={x.discipline} size="small" disabled={busy} onChange={e=>change(key,prev=>prev.map((item,n)=>i===n?{...item,discipline:e.target.value}:item))}>{Object.entries(disciplines).map(([d,l])=><MenuItem key={d} value={d}>{l}</MenuItem>)}</TextField><Button disabled={busy} onClick={()=>change(key,prev=>prev.filter((_,n)=>n!==i))}>Quitar</Button></Stack></Box>)}
      </Stack></Paper>)}
    </Stack>
    <Button variant="contained" disabled={!canCompare} onClick={compare}>Comparar paquetes</Button>
    {busy && <LinearProgress aria-label="Comparando emisiones"/>}{error && <Alert severity="error">{error}</Alert>}
    {result && <Stack spacing={2}>
      <Typography variant="h5">Cola de revisión documental</Typography>
      <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1}><Chip label={`${result.changes.filter(c=>c.status==='difference_detected').length} diferencias`}/><Chip color="warning" label={`${result.reference_review_queue.length} referencias a revisar`}/><Chip label={`${result.baseline.unknown_pages.length+result.current.unknown_pages.length} páginas sin identificar`}/></Stack>
      {!result.reference_review_queue.length && <Alert severity="info">No se encontraron referencias explícitas nativas hacia las láminas cambiadas o no localizadas. Otras dependencias pueden existir.</Alert>}
      {result.reference_review_queue.map((impact,i)=><Paper key={i} variant="outlined" sx={{p:2}}><Typography fontWeight={600}>{impact.referencing_sheet.effective_sheet_code} → {impact.target_sheet}</Typography><Typography variant="body2">{statusLabels[impact.target_change]} · confirmar si requiere actualización.</Typography><Typography variant="body2">Evidencia: {impact.evidence.text}</Typography>{pageLink('current',impact.referencing_sheet,i)}</Paper>)}
      <Typography variant="h5">Inventario comparado</Typography>
      <FormControlLabel control={<Checkbox checked={showQuiet} onChange={e=>setShowQuiet(e.target.checked)}/>} label="Incluir láminas sin diferencia detectada en vista acotada"/>
      {result.changes.filter(c=>showQuiet||c.status!=='no_difference_detected_at_preview'||c.signals.length).map(c=><Paper key={c.sheet_code} variant="outlined" sx={{p:2}}><Typography fontWeight={600}>{c.sheet_code} · {statusLabels[c.status]}</Typography>{c.signals.length>0 && <Typography variant="caption">{c.signals.map(s=>signalLabels[s]).join(' · ')}</Typography>}{c.before.map((p,i)=>pageLink('baseline',p,i))}{c.after.map((p,i)=>pageLink('current',p,i))}</Paper>)}
      {Object.keys(editions).map(key=><Box key={key}><Typography variant="h6">{editions[key]}: cobertura</Typography><Typography variant="body2">{result[key].page_count} páginas · {result[key].findings.length} observaciones documentales</Typography>{result[key].unknown_pages.map((p,i)=>pageLink(key,p,i))}{result[key].findings.map((f,i)=><Typography key={i} variant="body2">{f.message}</Typography>)}</Box>)}
      <Alert severity="warning">{result.limitations.join(' ')}</Alert>
      <Button variant="outlined" onClick={exportReport}>Exportar comparación JSON</Button>
    </Stack>}
  </Stack>;
}
