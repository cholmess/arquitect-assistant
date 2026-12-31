import React from 'react';
import {Alert,Box,Typography} from '@mui/material';
import {parseReleaseJSON} from './releaseConfigJSON';

const REVIEW_LIMIT=8*1024*1024;
const WRAPPER_LIMIT=16*1024*1024+256*1024;
const SCHEMA='residual-literal-advisory/v2';
const RESOLVED=['proposed','already_current','xlsx_read_only_instruction','docx_read_only_instruction','dxf_read_only_instruction'];
const H=/^[a-f0-9]{64}$/;
const count=(v,max)=>Number.isSafeInteger(v)&&v>=0&&v<=max;
const literal=(s,max)=>typeof s==='string'&&s.length>0&&[...s].length<=max;
const exactKeys=(o,keys)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(o,k));

const sameNames=(a,b)=>Array.isArray(a)&&a.length===b.length&&a.every((x,i)=>x===b[i]);

export function validatedResidualAdvisory(scan,review){
 if(!exactKeys(scan,['schema','preview_sha256','status','eligible_targets','unresolved_targets','inspected_files','uninspected_files','cell_change_pairs_checked','characters_checked','budget_exhausted','matching_cell_change_pairs_observed','examples_truncated','examples'])
    ||scan.schema!==SCHEMA||!H.test(scan.preview_sha256)||scan.preview_sha256!==review?.preview_sha256
    ||!['complete','partial','not_applicable'].includes(scan.status)||!Array.isArray(review.coverage)
    ||!count(scan.eligible_targets,400)||!count(scan.unresolved_targets,400)
    ||!count(scan.cell_change_pairs_checked,100000)||!count(scan.characters_checked,4*1024*1024)
    ||!count(scan.matching_cell_change_pairs_observed,scan.cell_change_pairs_checked)
    ||typeof scan.budget_exhausted!=='boolean'||typeof scan.examples_truncated!=='boolean'
    ||!Array.isArray(scan.inspected_files)||!Array.isArray(scan.uninspected_files)
    ||!Array.isArray(scan.examples)||scan.examples.length!==Math.min(24,scan.matching_cell_change_pairs_observed)
    ||scan.examples_truncated!==(scan.matching_cell_change_pairs_observed>scan.examples.length))return null;
 const eligible=review.coverage.filter(r=>RESOLVED.includes(r.status)&&typeof r.file==='string');
 const files=[...new Set(eligible.map(r=>r.file))].sort();
 if(scan.eligible_targets!==eligible.length||scan.unresolved_targets!==review.coverage.length-eligible.length
    // Every resolved file must be declared either inspected or not; none may vanish.
    ||!sameNames([...scan.inspected_files,...scan.uninspected_files].sort(),files)
    ||(!scan.inspected_files.length&&(scan.cell_change_pairs_checked!==0||scan.characters_checked!==0||scan.budget_exhausted))
    ||scan.status!==(scan.budget_exhausted||scan.unresolved_targets>0||scan.uninspected_files.length?'partial':eligible.length?'complete':'not_applicable'))return null;
 for(const e of scan.examples){
  if(!exactKeys(e,['file','canonical_id','field','old','location','same_record','match_type'])
     ||!literal(e.file,128)||!literal(e.canonical_id,128)||!literal(e.field,128)||!literal(e.old,256)||!literal(e.location,400)
     ||typeof e.same_record!=='boolean'||!['whole_cell','bounded_text'].includes(e.match_type)
     ||!scan.inspected_files.includes(e.file)
     ||!eligible.some(r=>r.file===e.file&&r.canonical_id===e.canonical_id&&r.field===e.field&&r.old===e.old))return null;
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
 if(!scan)return <Typography variant="caption" color="text.secondary">Inspección de menciones residuales no disponible en esta revisión. Revisa manualmente los textos no mapeados.</Typography>;
 const found=scan.matching_cell_change_pairs_observed;
 return <Alert severity={found||scan.status==='partial'?'warning':'info'} sx={{minWidth:0,overflowWrap:'anywhere'}}>
  <Typography fontWeight={700} variant="body2">Menciones residuales posibles</Typography>
  <Typography variant="body2">Sólo inspección de esta vista, fuera del recibo y de la verificación de cierre. Busca el valor anterior en el resto de los archivos con cambios; no lee imágenes ni resultados de fórmulas y no modifica nada.</Typography>
  {scan.status==='not_applicable'?<Typography variant="body2">No hay un cambio localizado para inspeccionar.</Typography>:
   <Typography variant="body2" sx={{mt:.5}}>{found?found+' coincidencia(s) del valor anterior observadas. Pueden ser menciones incidentales o corresponder a otros equipos. Revisa antes de decidir si debes declarar otro cambio.':'No se detectaron coincidencias literales dentro de la parte inspeccionada; no demuestra ausencia de otras dependencias.'}</Typography>}
  {scan.status==='partial'&&<Typography variant="body2" sx={{mt:.5}}>Inspección parcial: {scan.budget_exhausted?'se alcanzó el límite de búsqueda. ':''}{scan.unresolved_targets?scan.unresolved_targets+' cambio(s) sin localizar. ':''}{scan.uninspected_files.length?'Sin inspeccionar: '+scan.uninspected_files.join(', ')+'. ':''}No interpretes la ausencia de coincidencias como cobertura completa.</Typography>}
  {scan.examples.length>0&&<Box component="ul" sx={{pl:2,mb:0,mt:.5}}>
   {scan.examples.map((e,i)=><Typography component="li" variant="body2" key={i}>{e.file} · {e.location} · {e.canonical_id} / {e.field} · Valor anterior «{e.old}» · {e.same_record?'mismo registro':'otro registro, posiblemente ajeno'}</Typography>)}
  </Box>}
  {scan.examples_truncated&&<Typography variant="caption">Ejemplos limitados a {scan.examples.length}; hay más coincidencias observadas, sin mostrar su contenido.</Typography>}
 </Alert>;
}
