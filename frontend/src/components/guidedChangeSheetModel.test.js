import {validateGuide,mappingCSV,sameProof} from './guidedChangeSheetModel';
const proof={closure:'a'.repeat(64),gate:'b'.repeat(64),register:'c'.repeat(64)};
const template={changes:2,receipt_sha256:'d'.repeat(64),closure_archive_sha256:proof.closure,mapping_template_csv:'canonical_id,field,sheet_id,sheet_revision\nFS-1,model,,\nFS-2,model,,\n',change_rows:[{canonical_id:'FS-1',field:'model',old:'A',new:'B',unit:'text'},{canonical_id:'FS-2',field:'model',old:'C',new:'D',unit:'text'}]};
const register={register_sha256:proof.register,sheets:[{sheet_id:'A101',revision:'R2',discipline:'arquitectura'},{sheet_id:'S101',revision:'R1',discipline:'agua'}]};
const gate={pdf_identity_policy:'strict-native-literal/v2',register_sha256:proof.register,report_sha256:'e'.repeat(64),status:'document_metadata_verified'};
const guide=()=>validateGuide(template,register,gate,proof);
test('multiple explicit current links and pending preserve exact CSV',()=>{
 expect(mappingCSV(guide(),[['0','1'],['pending']])).toBe('canonical_id,field,sheet_id,sheet_revision\nFS-1,model,A101,R2\nFS-1,model,S101,R1\nFS-2,model,,\n');
 expect(sameProof(proof,{...proof})).toBe(true);expect(sameProof(proof,{...proof,gate:'f'.repeat(64)})).toBe(false);
});
test('rejects ambiguous or undeclared links',()=>{
 for(const choices of [[[''],['1']],[['0','0'],['1']],[['pending','1'],['0']],[['9'],['1']],[['01'],['1']]])expect(()=>mappingCSV(guide(),choices)).toThrow();
});
test('rejects stale hashes, policy and duplicate labels',()=>{
 expect(()=>validateGuide(template,register,{...gate,register_sha256:proof.gate},proof)).toThrow();
 expect(()=>validateGuide({...template,mapping_template_csv:'bad'},register,gate,proof)).toThrow();
 expect(()=>validateGuide({...template,closure_archive_sha256:proof.gate},register,gate,proof)).toThrow();
 expect(()=>validateGuide(template,register,{...gate,pdf_identity_policy:'legacy'},proof)).toThrow();
 expect(()=>validateGuide(template,{...register,sheets:[...register.sheets,{...register.sheets[0],sheet_id:'a101'}]},gate,proof)).toThrow();
 expect(()=>validateGuide({...template,change_rows:[template.change_rows[0],template.change_rows[0]]},register,gate,proof)).toThrow();
});
