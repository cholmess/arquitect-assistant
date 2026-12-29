import {createHash} from 'crypto';
import {TextEncoder as Encoder} from 'util';
import {validateCandidateScan} from './gateBindingCandidatesModel';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:Encoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const digest=s=>createHash('sha256').update(s).digest('hex');
const config={pdf_code_box:[.68,.79,.99,.9],pdf_revision_box:[.68,.9,.99,.99],pdf_code_prefix:'SHEET',pdf_revision_prefix:'REV',dxf_block:'TITLE',dxf_code_tag:'SHEET',dxf_revision_tag:'REV'};
const expected={sheet_id:'A101',revision:'B',discipline:'arquitectura'};
const info={register_sha256:digest('registry'),sheets:[expected]};
const register=new File(['registry'],'reg.csv'),files=[new File(['pdf'],'a.pdf'),new File(['dxf'],'a.dxf')];
const inputs=[{filename:'a.pdf',sha256:digest('pdf'),format:'pdf'},{filename:'a.dxf',sha256:digest('dxf'),format:'dxf'}];
const obs=[{...inputs[0],page:1,code:'A101',code_status:'observed',revision:'A',revision_status:'observed'},{...inputs[1],layout:'SHEET',code:'A101',code_status:'observed',revision:'B',revision_status:'observed'}];
const base={schema:'strict-gate-binding-candidates/v1',pdf_identity_policy:'strict-native-literal/v2',human_confirmation_required:true,gate_verification_performed:false,register_sha256:info.register_sha256,config,input_files:inputs,
 inventory:[{...inputs[0],status:'parsed',page_count:1},{...inputs[1],status:'parsed',layouts:['Model','SHEET'],issued_layouts:['SHEET']}],coverage:{pdf:true,dxf:true},observations:obs,rows:[{expected,counts:{pdf:1,dxf:1},candidate:{pdf:obs[0],dxf:obs[1]},reason:'unique_literal_pair',warnings:[{format:'pdf',reason:'revision_mismatch'}]}],unique_pairs:1,unregistered_observations:0};
const args={info,register,files,config};
test('independently binds exact current byte hashes and unique literal candidate algebra, preserving stale revision warning',async()=>{
 const r=await validateCandidateScan(base,args);
 expect(r.seed.A101).toEqual({pdf_file:'a.pdf',pdf_page:'1',dxf_file:'a.dxf',dxf_layout:'SHEET'});
 expect(r.notes.A101.warnings).toEqual([{format:'pdf',reason:'revision_mismatch'}]);expect(r.pairs).toBe(1);
});
test('reject altered candidate, false coverage/count, missing page and same-name byte replacement',async()=>{
 for(const report of [
  {...base,rows:[{...base.rows[0],candidate:{...base.rows[0].candidate,pdf:{...obs[0],page:2}}}]},
  {...base,coverage:{pdf:false,dxf:true}},
  {...base,rows:[{...base.rows[0],warnings:[]}]},
  {...base,inventory:[{...base.inventory[0],page_count:2},base.inventory[1]]},
  {...base,unique_pairs:0}
 ])await expect(validateCandidateScan(report,args)).rejects.toThrow();
 await expect(validateCandidateScan(base,{...args,files:[new File(['changed'],'a.pdf'),files[1]]})).rejects.toThrow(/huella/);
 await expect(validateCandidateScan(base,{...args,guard:()=>false})).rejects.toThrow(/cambiaron/);
});
