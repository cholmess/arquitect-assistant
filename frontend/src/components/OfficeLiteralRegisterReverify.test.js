import {validateReverification} from './OfficeLiteralRegisterReverify';

test('a forged success or stale report cannot unlock verified evidence',async()=>{
 const files={source:new File(['source'],'original.csv'),derivative:new File(['csv'],'output.csv'),proof:new File(['proof'],'proof.json')};
 await expect(validateReverification({schema:'office-literal-reverification/v1',status:'literal_derivative_reverified',reverified:true},files)).rejects.toThrow();
 const checks=Object.fromEntries(['proof_integrity','source_name_exact','source_bytes_match','derivative_declared_sha_match','scope_reproduced','derivative_bytes_reproduced','semantic_provenance_reproduced'].map(k=>[k,true]));
 const report={schema:'office-literal-reverification/v1',source_modified:false,source_authority_authenticated:false,professional_approval_inferred:false,derived_register_adopted:false,native_writeback_performed:false,uploaded_source_name:files.source.name,uploaded_derivative_name:files.derivative.name,uploaded_source_bytes:files.source.size,uploaded_derivative_bytes:files.derivative.size,uploaded_proof_bytes:files.proof.size,limitations:[],reverification_sha256:'a'.repeat(64),checks,status:'literal_derivative_reverified',reverified:true,failure:null,verified_counts:{selected_rows:1,selected_columns:2,selected_cells:999}};
 await expect(validateReverification(report,files)).rejects.toThrow('Evidencia de éxito no coincide');
 await expect(validateReverification({...report,uploaded_source_name:'other.csv'},files)).rejects.toThrow('Respuesta de reverificación incompleta');
});
