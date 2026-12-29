import React, { useState } from 'react';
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
  const [busy, setBusy] = useState(false);
  const canReview = !busy && files.length > 0 && files.every(x => x.discipline) && expected.length > 0;
  const addFiles = event => {
    const selected = Array.from(event.target.files);
    setFiles(previous => [...previous, ...selected.map(file => ({ file, discipline: '' }))]);
    event.target.value = '';
    setResult(null); setError('');
  };
  function toggle(key) {
    setExpected(previous => previous.includes(key) ? previous.filter(x => x !== key) : [...previous, key]);
    setResult(null);
  }
  async function review() {
    setBusy(true); setError(''); setResult(null);
    const form = new FormData();
    files.forEach(x => form.append('files', x.file));
    form.append('manifest', JSON.stringify({ disciplines: files.map(x => x.discipline), expected }));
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
    <Box><Typography variant="h4">Coordinación de especialidades</Typography>
      <Typography color="text.secondary">Revisión documental preliminar de un paquete de planos PDF.</Typography></Box>
    <Alert severity="info">Prototipo: identifica referencias explícitas, versiones y cobertura documental. No realiza OCR ni verifica interferencias, normativa, dimensionamiento o seguridad. No es una aprobación profesional.</Alert>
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
        <Button disabled={busy} onClick={() => {setFiles(prev => prev.filter((_, n) => n !== i)); setResult(null);}}>Quitar</Button>
      </Stack>)}</Stack>
      <Button variant="contained" disabled={!canReview} onClick={review} sx={{ mt: 2 }}>Revisar paquete</Button>
    </Paper>
    {busy && <LinearProgress aria-label="Analizando paquete" />}{error && <Alert severity="error">{error}</Alert>}
    {result && <Paper variant="outlined" sx={{ p: 3 }}><Stack spacing={2}>
      <Typography variant="h6">3. Observaciones para revisar</Typography>
      <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap><Chip label={`${result.page_count} páginas`} /><Chip label={`${result.registered_pages} identificadas`} /><Chip label={`${result.text_pages} con texto`} /><Chip color="warning" label={`${result.findings.length} observaciones`} /></Stack>
      {result.findings.length === 0 && <Alert severity="info">No se detectaron observaciones con las reglas actuales. No implica que el proyecto cumpla ni que esté coordinado.</Alert>}
      {result.findings.map((finding, i) => <Paper key={i} variant="outlined" sx={{ p: 2 }}><Typography fontWeight={600}>{kinds[finding.kind] || finding.kind}</Typography><Typography>{finding.message}</Typography>
        {finding.register_complete === false && <Typography variant="caption" color="warning.main">El registro de láminas está incompleto.</Typography>}
        {finding.evidence.map((e, index) => <Box key={index} sx={{ mt: 1, borderLeft: '2px solid', borderColor: 'divider', pl: 1 }}><Typography variant="caption">{e.file} · página {e.page}</Typography>{e.text && <Typography variant="body2">{e.text}</Typography>}</Box>)}
      </Paper>)}
      <Typography variant="subtitle2">Registro de láminas</Typography>
      {result.pages.map((p,i) => <Typography variant="body2" key={i}>{p.file} · p. {p.page} · {disciplines[p.discipline]} · {p.sheet_codes.map(x => x.value).join(', ') || 'código sin verificar'} · rev. {p.revisions.map(x => x.value).join(', ') || 'sin verificar'}</Typography>)}
      <Alert severity="warning">{result.limitations.join(' ')}</Alert>
      <Button variant="outlined" onClick={exportReport}>Exportar evidencias JSON</Button>
    </Stack></Paper>}
  </Stack>;
}
