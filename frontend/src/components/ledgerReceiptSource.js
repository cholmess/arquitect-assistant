/** Preserve backend manifest_json literally, never reserialize the receipt. */
const HASH=/^[0-9a-f]{64}$/;
const MAX_JSON=8*1024*1024;
export const STRICT_PDF_POLICY='strict-native-literal/v2';
const BINDINGS=Object.freeze({
 closure:'closure_archive_sha256',gate:'gate_json_sha256',
 register:'current_register_sha256',mapping:'mapping_csv_sha256',
});
export function sessionLedgerFilesMatch(state,files){
 return ['project','demo'].includes(state?.session?.kind)&&state.entries.gate?.pdfIdentityPolicy===STRICT_PDF_POLICY&&Object.keys(BINDINGS).every(k=>
  state.entries[k]?.file&&state.entries[k].file===files[k]&&HASH.test(state.entries[k].sha256));
}
export function ledgerReceiptFile(report,state,files){
 if(state?.entries?.gate?.pdfIdentityPolicy!==STRICT_PDF_POLICY)throw new Error('Repite el control de entrega con la política PDF nativa literal estricta actual. Los recibos históricos no son controles vigentes.');
 if(!sessionLedgerFilesMatch(state,files))throw new Error('Selecciona los cuatro archivos exactos de la sesión antes de conservar el expediente.');
 const raw=report?.manifest_json;
 if(typeof raw!=='string'||!raw.length)throw new Error('El servidor no devolvió el recibo original del expediente.');
 const file=new File([raw],'expediente-cambio.json',{type:'application/json'});
 if(file.size>MAX_JSON)throw new Error('El recibo del expediente supera 8 MB.');
 let manifest;
 try{manifest=JSON.parse(raw);}catch{throw new Error('El recibo original del expediente es inválido.');}
 if(!manifest||manifest.schema!=='release-case-ledger/v1'||
   !['blocked','human_drawing_review_required'].includes(manifest.status)||
   manifest.professional_approval!==false||manifest.gate_pdf_identity_policy!==STRICT_PDF_POLICY||!HASH.test(manifest.manifest_sha256||'')||
   report.manifest?.manifest_sha256!==manifest.manifest_sha256||report.manifest?.status!==manifest.status)
  throw new Error('El recibo no corresponde al expediente actual o declara una aprobación no permitida.');
 for(const [role,key] of Object.entries(BINDINGS))
  if(manifest.source_bindings?.[key]!==state.entries[role].sha256)
   throw new Error('Las huellas del expediente no coinciden con los cuatro archivos de esta sesión.');
 if(state.entries.closure.receiptSha&&manifest.source_bindings?.closure_receipt_sha256!==state.entries.closure.receiptSha)
  throw new Error('El recibo de cierre del expediente no coincide con el ZIP exacto de esta sesión.');
 return {file,manifestSha256:manifest.manifest_sha256,declaredStatus:manifest.status,
  upstream:Object.freeze(Object.fromEntries(Object.keys(BINDINGS).map(k=>[k,state.entries[k].sha256])))};
}
