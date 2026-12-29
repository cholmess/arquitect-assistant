import React from 'react';
import {Alert,Button,Box,Paper,Stack,Typography} from '@mui/material';
import {CANDIDATE_REASON,CANDIDATE_WARN} from './gateBindingCandidatesModel';
export function CandidateNote({note}){
 if(!note)return null;
 const c=note.candidate;
 return <Alert severity={note.warnings.length||!c?'warning':'info'}>
  <Typography variant="body2">{CANDIDATE_REASON[note.reason]}</Typography>
  {c&&<Typography variant="body2">Revisión observada PDF: {c.pdf.revision??'no verificable'} · DXF: {c.dxf.revision??'no verificable'}.</Typography>}
  {note.warnings.map((w,i)=><Typography variant="caption" display="block" key={i}>{w.format.toUpperCase()}: {CANDIDATE_WARN[w.reason]}</Typography>)}
 </Alert>;
}
export default function GateBindingCandidates({ready,disabled,result,onScan,onCopy}){
 const r=result?.report;
 return <Paper variant="outlined" component="section" aria-label="Sugerencias de vínculos literales" sx={{p:1.5}}><Stack spacing={1.2}>
  <Typography fontWeight={700}>Opcional · buscar pares por código literal</Typography>
  <Typography variant="body2" color="text.secondary">Relee hasta 80 páginas y layouts emitidos de las fuentes actuales con los campos de título declarados. No usa nombres ni posición. Sólo sugiere parejas únicas; cualquier lectura de código incierta impide establecer unicidad global.</Typography>
  {!ready&&<Typography variant="caption" color="text.secondary">Lee el registro, selecciona PDF/DXF y declara primero las cajas, prefijos y tags exactos.</Typography>}
  <Button variant="outlined" disabled={disabled||!ready} onClick={onScan}>Buscar vínculos literales únicos</Button>
  {r&&<>
   <Typography fontWeight={700}>{result.pairs} de {r.rows.length} parejas literales únicas · falta confirmar y verificar</Typography>
   {(!r.coverage.pdf||!r.coverage.dxf)&&<Alert severity="warning">Cobertura incompleta: {!r.coverage.pdf?'PDF ':''}{!r.coverage.dxf?'DXF':''}. No se proponen parejas; usa la tabla manual o corrige las fuentes.</Alert>}
   {r.unregistered_observations>0&&<Alert severity="warning">{r.unregistered_observations} códigos literales no pertenecen al registro actual.</Alert>}
   {r.rows.map(row=><Paper variant="outlined" key={row.expected.sheet_id} sx={{p:1}}><Stack spacing={.5}>
    <Typography fontWeight={600}>{row.expected.sheet_id} · revisión esperada {row.expected.revision}</Typography>
    {row.candidate&&<Typography variant="body2">{row.candidate.pdf.filename} / página {row.candidate.pdf.page} · {row.candidate.dxf.filename} / layout {row.candidate.dxf.layout}</Typography>}
    {!row.candidate&&<Typography variant="caption">Códigos literales exactos encontrados: PDF {row.counts.pdf} · DXF {row.counts.dxf}</Typography>}
    <CandidateNote note={result.notes[row.expected.sheet_id]}/>
   </Stack></Paper>)}
   {(r.inventory.some(x=>x.status==='unsupported')||r.observations.some(o=>o.code===null||!r.rows.some(row=>row.expected.sheet_id===o.code)))&&<Box sx={{maxHeight:220,overflow:'auto'}}>
    <Typography variant="subtitle2">Fuentes y posiciones sin código verificable o fuera del registro</Typography>
    {r.inventory.filter(x=>x.status==='unsupported').map(x=><Typography key={x.filename} color="error" variant="body2">{x.filename}: archivo no verificable</Typography>)}
    {r.observations.filter(o=>o.code===null||!r.rows.some(row=>row.expected.sheet_id===o.code)).map(o=><Typography key={o.filename+'|'+(o.page??o.layout)} variant="body2">{o.filename} · {o.page?'página '+o.page:o.layout} · {o.code??o.code_status} · revisión {o.revision??o.revision_status}</Typography>)}
   </Box>}
   <Button variant="contained" disabled={disabled||!result.pairs} onClick={onCopy}>Copiar parejas únicas a un nuevo borrador de vínculos</Button>
   <Typography variant="caption" color="text.secondary">Reemplaza cualquier borrador de vínculos actual, deja las filas no resueltas en blanco y exige confirmación manual. Incluso una revisión observada antigua puede ser una pareja por código: el control final vuelve a leer todos los originales.</Typography>
  </>}
 </Stack></Paper>;
}
