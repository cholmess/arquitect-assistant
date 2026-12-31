import React, { useState } from 'react';
import PlanAlignment from './PlanAlignment';
import { Alert, Box, Button, Checkbox, Chip, FormControlLabel, FormGroup, LinearProgress, MenuItem, Paper, Stack, TextField, Typography } from '@mui/material';

const disciplines = {
  arquitectura: 'Arquitectura', estructura: 'Estructura', electricidad: 'Electricidad',
  agua_potable: 'Agua potable', alcantarillado: 'Alcantarillado', aguas_lluvias: 'Aguas lluvias',
  residuos: 'Residuos / basura', climatizacion: 'Climatización', gas: 'Gas',
  incendios: 'Protección contra incendios', telecomunicaciones: 'Telecomunicaciones', otra: 'Otra',
};
const kinds = {
  discipline_missing: 'Especialidad no recibida', unreadable_page: 'Página sin texto extraíble',
  sheet_identity_unverified: 'Identidad de lámina a confirmar', revision_unverified: 'Revisión a confirmar',
  conflicting_revisions: 'Revisiones en conflicto', duplicate_sheet_code: 'Código repetido',
  reference_not_located: 'Referencia no localizada',
};

export default function Coordination() {
  const [files, setFiles] = useState([]);
  const [expected, setExpected] = useState(['arquitectura']);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [ocr, setOcr] = useState(true);
  const [edits, setEdits] = useState({});
  const [busy, setBusy] = useState(false);
  const canReview = !busy && files.length > 0 && files.every(x => x.discipline) && expected.length > 0;
  const addFiles = event => {
    const selected = Array.from(event.target.files);
    setFiles(previous => [...previous, ...selected.map(file => ({ file, discipline: '' }))]);
    event.target.value = '';
    setResult(null); setEdits({}); setError('');
  };
  function toggle(key) {
    setExpected(previous => previous.includes(key) ? previous.filter(x => x !== key) : [...previous, key]);
    setResult(null);
  }
  function pageKey(p) { return JSON.stringify([p.file, p.file_sha256, p.page]); }
  function editPage(p, field, value) {
    const key = pageKey(p);
    setEdits(prev => ({ ...prev, [key]: { ...(prev[key] || { file: p.file, file_sha256: p.file_sha256, page: p.page }), [field]: value.trim() || null } }));
  }
  function viewPage(p) {
    const selected = files.find(x => x.file.name === p.file);
    if (!selected) return;
    const url = URL.createObjectURL(selected.file);
    const link = document.createElement('a'); link.href = `${url}#page=${p.page}`; link.target = '_blank'; link.rel = 'noopener noreferrer'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
  async function review() {
    setBusy(true); setError(''); setResult(null);
    const form = new FormData();
    files.forEach(x => form.append('files', x.file));
    form.append('manifest', JSON.stringify({ disciplines: files.map(x => x.discipline), expected, ocr, corrections: Object.values(edits) }));
    try {
      const res = await fetch('/api/v1/coordination/review', { method: 'POST', body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo analizar el paquete.');
      setResult(data);
    } catch (err) { setError(err.message || 'No se pudo analizar el paquete.'); }
    finally { setBusy(false); }
  }
  function exportReport() {
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a'); link.href = url; link.download = 'revision-documental.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Coordinación de especialidades</Typography>
      <Typography color="text.secondary">Revisión documental preliminar de un paquete de planos PDF.</Typography></Box>
    <Alert severity="info">Prototipo: identifica referencias explícitas, versiones y cobertura documental. OCR local opcional para escaneos; sus rótulos deben confirmarse. No verifica interferencias, normativa, dimensionamiento o seguridad. No es una aprobación profesional.</Alert>
    <Paper variant="outlined" sx={{ p: 3 }}>
      <Typography variant="h6">1. Alcance del proyecto</Typography>
      <Typography variant="body2" color="text.secondary">Selecciona solo las especialidades que esperas recibir para este paquete.</Typography>
      <FormGroup row>{Object.entries(disciplines).map(([key, label]) => <FormControlLabel key={key} label={label} control={<Checkbox checked={expected.includes(key)} onChange={() => toggle(key)} disabled={busy} />} />)}</FormGroup>
    </Paper>
    <Paper variant="outlined" sx={{ p: 3 }}>
      <Typography variant="h6">2. Planos recibidos</Typography>
      <Typography variant="body2" color="text.secondary">Hasta 24 PDF; 15 MB por archivo, 50 MB y 100 páginas por paquete. Asigna la especialidad a cada archivo.</Typography>
      <Button component="label" variant="outlined" sx={{ my: 2 }} disabled={busy}>Agregar planos PDF<input type="file" hidden multiple accept="application/pdf,.pdf" onChange={addFiles} /></Button>
      <Stack spacing={1}>{files.map((item, i) => <Stack key={i} direction={{ xs: 'column', sm: 'row' }} alignItems={{ sm: 'center' }} spacing={1}>
        <Typography sx={{ flex: 1, overflowWrap: 'anywhere' }}>{item.file.name}</Typography>
        <TextField select size="small" label="Especialidad" value={item.discipline} disabled={busy} sx={{ minWidth: 190 }} onChange={e => {setFiles(prev => prev.map((x, n) => n === i ? {...x, discipline: e.target.value} : x)); setResult(null);}}>{Object.entries(disciplines).map(([key,label]) => <MenuItem value={key} key={key}>{label}</MenuItem>)}</TextField>
        <Button disabled={busy} onClick={() => {setFiles(prev => prev.filter((_, n) => n !== i)); setResult(null); setEdits({});}}>Quitar</Button>
      </Stack>)}</Stack>
      <FormControlLabel control={<Checkbox checked={ocr} disabled={busy} onChange={e => {setOcr(e.target.checked); setResult(null);}} />} label="Intentar OCR local (hasta 8 páginas sin texto; puede demorar)" /><br/>
      <Button variant="contained" disabled={!canReview} onClick={review} sx={{ mt: 2 }}>Revisar paquete</Button>
    </Paper>
    {busy && <LinearProgress aria-label="Analizando paquete" />}{error && <Alert severity="error">{error}</Alert>}
    {result && <Paper variant="outlined" sx={{ p: 3 }}><Stack spacing={2}>
      <Typography variant="h6">3. Observaciones para revisar</Typography>
      <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap><Chip label={`${result.page_count} páginas`} /><Chip label={`${result.registered_pages} identificadas`} /><Chip label={`${result.text_pages} con texto`} /><Chip color="warning" label={`${result.findings.length} observaciones`} /></Stack>
      {result.findings.length === 0 && <Alert severity="info">No se detectaron observaciones con las reglas actuales. No implica que el proyecto cumpla ni que esté coordinado.</Alert>}
      {result.findings.map((finding, i) => <Paper key={i} variant="outlined" sx={{ p: 2 }}><Typography fontWeight={600}>{kinds[finding.kind] || finding.kind}</Typography><Typography>{finding.message}</Typography>
        {finding.register_complete === false && <Typography variant="caption" color="warning.main">El registro de láminas está incompleto.</Typography>}
        {finding.reference_requires_confirmation && <Typography variant="caption" color="warning.main">Referencia leída por OCR: confirmar visualmente.</Typography>}
        {finding.evidence.map((e, index) => <Box key={index} sx={{ mt: 1, borderLeft: '2px solid', borderColor: 'divider', pl: 1 }}><Typography variant="caption">{e.file} · página {e.page} · {e.source === 'manual' ? 'Dato declarado' : e.source === 'ocr' ? 'OCR por confirmar' : 'Evidencia del documento'}</Typography><Button size="small" disabled={busy} onClick={() => viewPage(e)}>Abrir página</Button>{e.text && <Typography variant="body2">{e.text}</Typography>}</Box>)}
      </Paper>)}
      <Typography variant="subtitle2">Registro de láminas</Typography>
      <Typography variant="body2" color="text.secondary">Compara los candidatos con el plano original. Escribe únicamente los datos que hayas verificado; las correcciones quedan registradas como declaraciones manuales, no evidencia extraída.</Typography>
      {result.pages.map(p => <Paper key={pageKey(p)} variant="outlined" sx={{ p: 2 }}><Stack spacing={1}>
        <Typography variant="body2" fontWeight={600}>{p.file} · p. {p.page} · {disciplines[p.discipline]}</Typography>
        <Button size="small" disabled={busy} onClick={() => viewPage(p)} sx={{ alignSelf: 'flex-start' }}>Abrir plano original</Button>
        <Typography variant="caption">Fuente: {p.text_source === 'ocr' ? `OCR (${p.ocr_language}) por confirmar` : p.text_source === 'native' ? 'Texto nativo' : `Sin texto (${p.ocr_status})`}</Typography>
        <Typography variant="body2">Candidatos: {p.sheet_codes.map(x => x.value).join(', ') || 'ninguno'} · rev. {p.revisions.map(x => x.value).join(', ') || 'ninguna'}</Typography>
        <Typography variant="body2">Registro actual: {p.effective_sheet_code || 'sin confirmar'} ({p.sheet_code_source}) · rev. {p.effective_revision || 'sin confirmar'} ({p.revision_source})</Typography>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
          <TextField label="Código confirmado" size="small" disabled={busy} placeholder={p.effective_sheet_code || 'Ej. ARQ-101'} value={edits[pageKey(p)]?.sheet_code ?? ''} onChange={e => editPage(p, 'sheet_code', e.target.value)} />
          <TextField label="Revisión confirmada" size="small" disabled={busy} placeholder={p.effective_revision || 'Ej. A'} value={edits[pageKey(p)]?.revision ?? ''} onChange={e => editPage(p, 'revision', e.target.value)} />
        </Stack>
        {edits[pageKey(p)] && <Button size="small" disabled={busy} onClick={() => setEdits(prev => {const next = {...prev}; delete next[pageKey(p)]; return next;})}>Descartar corrección de esta página</Button>}
      </Stack></Paper>)}
      <Button variant="contained" disabled={!canReview} onClick={review}>Recalcular revisión con correcciones</Button>
      {Object.keys(edits).length > 0 && <Typography variant="caption" color="text.secondary">El informe exportado refleja la última revisión ejecutada, no las ediciones pendientes.</Typography>}
      <Alert severity="warning">{result.limitations.join(' ')}</Alert>
      <Button variant="outlined" onClick={exportReport}>Exportar evidencias JSON</Button>
    </Stack></Paper>}
    {result && result.pages.length >= 2 && <PlanAlignment files={files} pages={result.pages} />}
  </Stack>;
}
