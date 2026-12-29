import {createHash} from 'crypto';import {TextEncoder} from 'util';import {checkExactMappingCandidate} from './ExactMappingCandidates';
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';const sha=x=>createHash('sha256').update(canonical(x)).digest('hex');
beforeAll(()=>{Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:TextEncoder});Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});});
const request={source_sha256:'a'.repeat(64),role:'schedule',locator:{delimiter:','},contract:{approved:true,changes:[{id:'A',field:'model',old:'X',new:'Y',unit:'text',required_roles:['schedule']}]},aliases:{A:'P-1'},units:{model:{fixed_unit:'text'}}};const file={name:'a.csv',size:10};
function report(){let r={schema:'office-mapping-candidates/v1',source_sha256:request.source_sha256,source_bytes:file.size,filename:file.name,request_sha256:sha(request),locator:request.locator,role:request.role,contract_sha256:sha(request.contract),read_only:true,authority_inferred:false,writeability_inferred:false,mapping_applied:false,status:'unique_literal_candidate_review_required',reason:'exact_declared_ids_values_units_only',candidate:{id_column:'ID',fields:{model:{value_column:'Value',fixed_unit:'text'}},aliases:request.aliases,matched_changes:1}};r.report_sha256=sha(r);return r;}
test('exact source-bound candidate passes',async()=>{await expect(checkExactMappingCandidate(report(),request,file,['ID','Value'])).resolves.toEqual(report().candidate);});
test.each([r=>{r.authority_inferred=true;},r=>{r.source_sha256='b'.repeat(64);},r=>{r.candidate.aliases={A:'P-2'};},r=>{r.candidate.fields.model.fixed_unit='mm';},r=>{r.candidate.fields.model.value_column='ID';},r=>{r.candidate.fields.model.value_column='Unknown';},r=>{r.candidate.matched_changes=2;},r=>{r.mapping_applied=true;}])('rehashed contradictory candidate rejected',async mutate=>{const r=report();mutate(r);delete r.report_sha256;r.report_sha256=sha(r);await expect(checkExactMappingCandidate(r,request,file,['ID','Value'])).rejects.toThrow('Candidato no coincide');});

test('rehashed candidate cannot use its declared unit column as ID',async()=>{
 const q={...request,units:{model:{unit_column:'Unit'}}},r=report();
 r.request_sha256=sha(q);r.candidate={...r.candidate,id_column:'Unit',fields:{model:{value_column:'Value',unit_column:'Unit'}}};
 delete r.report_sha256;r.report_sha256=sha(r);
 await expect(checkExactMappingCandidate(r,q,file,['ID','Value','Unit'])).rejects.toThrow('Candidato no coincide');
});
test.each(['BAD\u202eFIELD','=FORMULA','＠FULLWIDTH'])('rehashed unsafe candidate label rejected without guide options',async label=>{
 const r=report();r.candidate.fields.model.value_column=label;delete r.report_sha256;r.report_sha256=sha(r);
 await expect(checkExactMappingCandidate(r,request,file)).rejects.toThrow('Candidato no coincide');
});
