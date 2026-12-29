import {createHash} from 'crypto';
import {ledgerReceiptFile,sessionLedgerFilesMatch} from './ledgerReceiptSource';
import {readFile} from './dossierModel';
const sha=t=>createHash('sha256').update(t).digest('hex');
function fixture(){
 const roles=['closure','gate','register','mapping'];
 const files=Object.fromEntries(roles.map(k=>[k,new File([k],k+'.dat')]));
 const entries=Object.fromEntries(roles.map(k=>[k,{file:files[k],sha256:sha(k)}]));
 entries.gate.pdfIdentityPolicy='strict-native-literal/v2';
 const state={session:{kind:'project'},entries};
 const manifest={schema:'release-case-ledger/v1',status:'human_drawing_review_required',professional_approval:false,gate_pdf_identity_policy:'strict-native-literal/v2',manifest_sha256:'a'.repeat(64),
  source_bindings:{closure_archive_sha256:sha('closure'),gate_json_sha256:sha('gate'),current_register_sha256:sha('register'),mapping_csv_sha256:sha('mapping')},marker:400};
 const raw=JSON.stringify(manifest).replace('"marker":400','"marker":400.0')+'\n';
 return {files,state,report:{manifest,manifest_json:raw}};
}
test('preserve exact receipt original numeric lexemes and upstream sha, no approval',async()=>{
 const {files,state,report}=fixture();const out=ledgerReceiptFile(report,state,files);
 expect(await readFile(out.file,true)).toBe(report.manifest_json);
 expect(out.file.name).toBe('expediente-cambio.json');
 expect(out.upstream).toEqual(Object.fromEntries(['closure','gate','register','mapping'].map(k=>[k,sha(k)])));
});
test('demo receipt can be retained locally, mixed identity/wrong source/approval fail',()=>{
 const {files,state,report}=fixture();
 expect(sessionLedgerFilesMatch({...state,session:{kind:'demo'}},files)).toBe(true);
 expect(()=>ledgerReceiptFile(report,state,{...files,gate:new File(['gate'],'gate.dat')})).toThrow(/cuatro archivos exactos/);
 const m={...report.manifest,professional_approval:true};
 expect(()=>ledgerReceiptFile({manifest:m,manifest_json:JSON.stringify(m)},state,files)).toThrow(/aprobación no permitida/);
 const wrong={...report.manifest,source_bindings:{...report.manifest.source_bindings,mapping_csv_sha256:'0'.repeat(64)}};
 expect(()=>ledgerReceiptFile({manifest:wrong,manifest_json:JSON.stringify(wrong)},state,files)).toThrow(/huellas/);
});
test('blocked ledger is evidence, not approval',()=>{
 const {files,state,report}=fixture();const m={...report.manifest,status:'blocked'};
 const out=ledgerReceiptFile({manifest:m,manifest_json:JSON.stringify(m)},state,files);
 expect(out.declaredStatus).toBe('blocked');
});

test('legacy gate or ledger PDF identity policy cannot become current handoff',()=>{
 const {files,state,report}=fixture();
 const old={...state,entries:{...state.entries,gate:{...state.entries.gate,pdfIdentityPolicy:'legacy'}}};
 expect(()=>ledgerReceiptFile(report,old,files)).toThrow(/recibos históricos/);
 const m={...report.manifest};delete m.gate_pdf_identity_policy;
 expect(()=>ledgerReceiptFile({manifest:m,manifest_json:JSON.stringify(m)},state,files)).toThrow();
});

test('recovered or exported exact closure receipt identity cannot be substituted in a later ledger',()=>{
 const {files,state,report}=fixture();state.entries.closure.receiptSha='b'.repeat(64);
 expect(()=>ledgerReceiptFile(report,state,files)).toThrow(/recibo de cierre/);
 const manifest={...report.manifest,source_bindings:{...report.manifest.source_bindings,closure_receipt_sha256:'b'.repeat(64)}};
 expect(ledgerReceiptFile({manifest,manifest_json:JSON.stringify(manifest)},state,files)).toBeTruthy();
});
