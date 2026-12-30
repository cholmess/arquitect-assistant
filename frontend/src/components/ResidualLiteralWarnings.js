import React from 'react';
import {Alert,Box,Typography} from '@mui/material';
import {parseReleaseJSON} from './releaseConfigJSON';

const REVIEW_LIMIT=8*1024*1024;
const WRAPPER_LIMIT=16*1024*1024+256*1024;
const SCHEMA='csv-residual-literal-advisory/v1';
const H=/^[a-f0-9]{64}$/;
const count=(v,max)=>Number.isSafeInteger(v)&&v>=0&&v<=max;
const literal=(s,max)=>typeof s==='string'&&s.length>0&&[...s].length<=max;
const exactKeys=(o,keys)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(o,k));

export function validatedResidualAdvisory(scan,review){
 if(!exactKeys(scan,['schema','preview_sha256','status','eligible_csv_targets','unresolved_csv_targets','other_or_missing_format_targets','cell_change_pairs_checked','characters_checked','budget_exhausted','matching_cell_change_pairs_observed','examples_truncated','examples'])
    ||scan.schema!==SCHEMA||!H.test(scan.preview_sha256)||scan.preview_sha256!==review?.preview_sha256
    ||!['complete','partial','not_applicable'].includes(scan.status)||!Array.isArray(review.coverage)
    ||!count(scan.eligible_csv_targets,300)||!count(scan.unresolved_csv_targets,300)||!count(scan.other_or_missing_format_targets,400)
    ||!count(scan.cell_change_pairs_checked,100000)||!count(scan.characters_checked,4*1024*1024)
    ||!count(scan.matching_cell_change_pairs_observed,scan.cell_change_pairs_checked)
    ||typeof scan.budget_exhausted!=='boolean'||typeof scan.examples_truncated!=='boolean'
    ||!Array.isArray(scan.examples)||scan.examples.length!==Math.min(24,scan.matching_cell_change_pairs_observed)
    ||scan.examples_truncated!==(scan.matching_cell_change_pairs_observed>scan.examples.length))return null;
 const csvRows=review.coverage.filter(r=>typeof r.file==='string'&&/\.csv$/i.test(r.file));
 const eligible=csvRows.filter(r=>['proposed','already_current'].includes(r.status));
 if(scan.eligible_csv_targets!==eligible.length||scan.unresolved_csv_targets!==csvRows.length-eligible.length
    ||scan.other_or_missing_format_targets!==review.coverage.length-csvRows.length
    ||(!eligible.length&&(scan.cell_change_pairs_checked!==0||scan.characters_checked!==0||scan.budget_exhausted))
    ||scan.status!==(scan.budget_exhausted||scan.unresolved_csv_targets>0?'partial':eligible.length?'complete':'not_applicable'))return null;
 const seen=new Set();
 for(const e of scan.examples){
  if(!exactKeys(e,['file','canonical_id','field','old','record','column','column_index','same_record','match_type'])
     ||!literal(e.file,128)||!literal(e.canonical_id,128)||!literal(e.field,128)||!literal(e.old,256)||!literal(e.column,256)
     ||!count(e.record,5001)||e.record<2||!count(e.column_index,100)||e.column_index<1
     ||typeof e.same_record!=='boolean'||!['whole_cell','bounded_text'].includes(e.match_type))return null;
  const r=eligible.find(r=>r.file===e.file&&r.canonical_id===e.canonical_id&&r.field===e.field&&r.old===e.old);
  if(!r||e.same_record!==(r.record===e.record)||csvRows.some(t=>t.file===e.file&&t.record===e.record&&t.column===e.column))return null;
  const key=JSON.stringify([e.file,e.canonical_id,e.field,e.record,e.column]);
  if(seen.has(key))return null;
  seen.add(key);
 }
 return scan;
}

// Keep review_json exactly as returned by the worker; do not reserialize
// Python numeric lexemes or include the advisory in approval/config hashes.
export function parseAdvisoryPreview(raw){
 const value=parseReleaseJSON(raw,WRAPPER_LIMIT);
 if(Object.prototype.hasOwnProperty.call(value,'review_json')){
  if(!exactKeys(value,['review_json','residual_literal_scan'])||typeof value.review_json!=='string')throw Error('Respuesta de revisión incompleta.');
  const review=parseReleaseJSON(value.review_json,REVIEW_LIMIT);
  return {review,rawReport:value.review_json,advisory:validatedResidualAdvisory(value.residual_literal_scan,review)};
 }
 // Legacy endpoint/mocks have no advisory. Preserve raw report bytes and
 // explicitly surface that residual inspection did not occur.
 const review=parseReleaseJSON(raw,REVIEW_LIMIT);
 return {review,rawReport:raw,advisory:null};
}

export default function ResidualLiteralWarnings({scan}){
 if(!scan)return <Typography variant="caption" color="text.secondary">Inspección de menciones residuales no disponible en esta revisión. Revisa manualmente las celdas no mapeadas.</Typography>;
 const found=scan.matching_cell_change_pairs_observed;
 return <Alert severity={found||scan.status==='partial'?'warning':'info'} sx={{minWidth:0,overflowWrap:'anywhere'}}>
  <Typography fontWeight={700} variant="body2">Menciones residuales posibles · inspección CSV</Typography>
  <Typography variant="body2">Sólo inspección de esta vista, fuera del recibo y de la verificación de cierre. No busca en XLSX, DOCX, DXF ni otros archivos; no modifica celdas ajenas al cambio.</Typography>
  {scan.status==='not_applicable'?<Typography variant="body2">No hay un objetivo CSV resuelto para inspeccionar.</Typography>:
   <Typography variant="body2" sx={{mt:.5}}>{found?found+' coincidencia(s) de celda y cambio observadas. Pueden ser menciones incidentales o corresponder a otros equipos. Revisa antes de decidir si debes declarar otro cambio.':'No se detectaron coincidencias literales dentro de la parte inspeccionada; no demuestra ausencia de otras dependencias.'}</Typography>}
  {scan.status==='partial'&&<Typography variant="body2" sx={{mt:.5}}>Inspección parcial: {scan.budget_exhausted?'se alcanzó el límite de búsqueda. ':''}{scan.unresolved_csv_targets?scan.unresolved_csv_targets+' objetivo(s) CSV no resueltos. ':''}No interpretes la ausencia de coincidencias como cobertura completa.</Typography>}
  {scan.examples.length>0&&<Box component="ul" sx={{pl:2,mb:0,mt:.5}}>
   {scan.examples.map((e,i)=><Typography component="li" variant="body2" key={i}>{e.file} · Registro {e.record} · Columna {e.column} ({e.column_index}) · {e.canonical_id} / {e.field} · Valor anterior «{e.old}» · {e.same_record?'mismo registro':'otro registro, posiblemente ajeno'}</Typography>)}
  </Box>}
  {scan.examples_truncated&&<Typography variant="caption">Ejemplos limitados a {scan.examples.length}; hay más coincidencias observadas, sin mostrar contenido de celdas.</Typography>}
 </Alert>;
}
