import React from 'react';
import {render,screen} from '@testing-library/react';
import ResidualLiteralWarnings,{parseAdvisoryPreview,validatedResidualAdvisory} from './ResidualLiteralWarnings';
const hash='a'.repeat(64);
const row={file:'equipos.csv',canonical_id:'E-01',field:'potencia',old:'10',record:2,column:'Potencia',status:'proposed'};
const review={preview_sha256:hash,coverage:[row]};
const raw='{"preview_sha256":"'+hash+'","coverage":'+JSON.stringify([row])+',"lexical_test":1.0}';
const example={file:row.file,canonical_id:row.canonical_id,field:row.field,old:row.old,record:2,column:'Notas',column_index:3,same_record:true,match_type:'bounded_text'};
const scan={schema:'csv-residual-literal-advisory/v1',preview_sha256:hash,status:'complete',eligible_csv_targets:1,unresolved_csv_targets:0,other_or_missing_format_targets:0,cell_change_pairs_checked:3,characters_checked:20,budget_exhausted:false,matching_cell_change_pairs_observed:1,examples_truncated:false,examples:[example]};
test('wrapper keeps exact old report JSON and advisory separate',()=>{
 const v=parseAdvisoryPreview(JSON.stringify({review_json:raw,residual_literal_scan:scan}));
 expect(v.review.lexical_test).toBe(1);
 expect(v.rawReport).toBe(raw);
 expect(v.advisory).toEqual(scan);
 expect(v.review).not.toHaveProperty('residual_literal_scan');
});
test('old response and malformed/out-of-context advisory do not assert absence',()=>{
 expect(parseAdvisoryPreview(raw).advisory).toBeNull();
 expect(validatedResidualAdvisory({...scan,preview_sha256:'b'.repeat(64)},review)).toBeNull();
 expect(validatedResidualAdvisory({...scan,examples:[{...example,cell_content:'private'}]},review)).toBeNull();
 expect(validatedResidualAdvisory({...scan,examples:[{...example,column:'Potencia'}]},review)).toBeNull();
 expect(validatedResidualAdvisory({...scan,cell_change_pairs_checked:100001},review)).toBeNull();
 render(<ResidualLiteralWarnings scan={null}/>);
 expect(screen.getByText(/no disponible/)).toBeTruthy();
});
test('visible location warns about incidental matches and excludes receipt, no auto-edit claim',()=>{
 render(<ResidualLiteralWarnings scan={scan}/>);
 expect(screen.getByText(/Registro 2 · Columna Notas/)).toBeTruthy();
 expect(screen.getByText(/coincidencias? de celda|coincidencia\(s\)/)).toBeTruthy();
 expect(screen.getByText(/fuera del recibo/)).toBeTruthy();
});
test('partial scan explicitly non-complete even with zero matches',()=>{
 render(<ResidualLiteralWarnings scan={{...scan,status:'partial',budget_exhausted:true,matching_cell_change_pairs_observed:0,examples:[]}}/>);
 expect(screen.getByText(/Inspección parcial/)).toBeTruthy();
 expect(screen.getByText(/no demuestra ausencia/)).toBeTruthy();
});
