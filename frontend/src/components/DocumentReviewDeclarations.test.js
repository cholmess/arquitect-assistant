import {createHash} from 'crypto';
import {TextEncoder} from 'util';
import {verifyDocumentReviewReceipt,validDeclaration} from './DocumentReviewDeclarations';
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const digest=x=>createHash('sha256').update(x).digest('hex');
beforeAll(()=>{Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:TextEncoder});Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});});
const declarations={schema:'document-review-declarations/v1',baseline:{review_archive:{archive_sha256:'a'.repeat(64)}},rows:[{row_id:'row1',decision:'pending',note:'Local note',reviewer_declared:'Reviewer',date_declared:'2026-12-29',evidence_ref_declared:'Notebook row 1',source_locators:[{format:'pdf',filename:'a.pdf',file_sha256:'c'.repeat(64),page:1}],evidence_locators_declared:[{format:'pdf',filename:'a.pdf',file_sha256:'c'.repeat(64),page:1}]}]};
const bytes=new TextEncoder().encode(canonical(declarations));
function receipt(){const r={schema:'document-review-declaration-receipt/v1',status:'received_only_human_declarations',baseline:declarations.baseline,declaration_file_sha256:digest(bytes),counts:{pending:1},rows:declarations.rows,ledger_exactly_reproduced:true,gate_original_source_bytes_reread:false,drawing_content_independently_verified:false,reviewer_identity_authenticated:false,professional_approval:false,submission_performed:false,project_review_status_changed:false,impact_scope_complete_verified:false,limitations:['Declaraciones humanas de contenido por lámina explícitamente afectada; no verificación independiente de notas ni referencias declaradas.','El expediente se reproduce con los cinco archivos exactos aportados; originales del control PDF/DXF no se reciben ni releen.','No implica aprobación profesional, autenticación, estado de proyecto revisado, emisión, entrega ni cobertura de impacto completa.']};r.receipt_sha256=digest(canonical(r));return r;}
test('verified receipt exact declarations only',async()=>{await expect(verifyDocumentReviewReceipt(receipt(),declarations,bytes)).resolves.toBeUndefined();});
test.each([r=>{r.professional_approval=true;},r=>{r.counts={reviewed_content_declared:1};},r=>{r.status='approved';},r=>{r.extra='promotion';},r=>{r.declaration_file_sha256='b'.repeat(64);},r=>{r.rows=[{...r.rows[0],note:'changed'}];}])('rehashed contradictory received-only receipt refused',async mutate=>{const r=receipt();mutate(r);delete r.receipt_sha256;r.receipt_sha256=digest(canonical(r));await expect(verifyDocumentReviewReceipt(r,declarations,bytes)).rejects.toThrow('Respuesta no coincide');});

test.each([
 {date_declared:'2026-02-29'},{date_declared:'0000-01-01'},{note:'A\nB'},{reviewer_declared:'A\u202eB'},
 {decision:'approved'},{evidence_locators_declared:[]},
 {evidence_locators_declared:[{format:'pdf',filename:'a.pdf',file_sha256:'c'.repeat(64),page:2}]}
])('local declaration rejects unsafe or invalid literal/date/locator',patch=>expect(validDeclaration({...declarations.rows[0],...patch})).toBe(false));
test('explicit leap date and accented reviewer preserve valid declaration',()=>expect(validDeclaration({...declarations.rows[0],date_declared:'2024-02-29',reviewer_declared:'Revisora Íñiguez'})).toBe(true));
