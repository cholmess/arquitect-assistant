import {createHash} from 'crypto';
import {TextEncoder,TextDecoder} from 'util';
import {verifyTriage,parseTriageMapping,boundedTriageResponse} from './officeTriageSource';
const SHA=s=>createHash('sha256').update(s).digest('hex');
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
beforeAll(()=>{
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});
 globalThis.TextEncoder=TextEncoder;globalThis.TextDecoder=TextDecoder;
});
const file=new File(['ID;Value;Unit\nA;1;m\n'],'source.csv');
const sha=SHA('ID;Value;Unit\nA;1;m\n');
const mapping={role:'boq',delimiter:';',id_column:'ID',fields:{value:{value_column:'Value',unit_column:'Unit'}},aliases:{}};
const context={file,fmt:'csv',sha,selection:{mapping}};
const base=()=>({schema:'office-format-triage/v1',format:'csv',source_sha256:sha,source_bytes:file.size,package:null,
 inventory:{row_records:1,header_width:3,ragged_rows:0},selected_locator:{delimiter:';'},selected_mapping_sha256:SHA(canonical(mapping)),
 selected_header_or_tags:{cells:['ID','Value','Unit'].map((label,i)=>({coordinate:String.fromCharCode(65+i)+'1',kind:'text',label})),omitted_cells:0,non_literal_or_empty:0,duplicate_labels:0},
 selected_mapping_check:{status:'mapped_structure_verified',reason:'Estructura, no aprobación.',schema_sha256:'b'.repeat(64),counts:{}},issues:[],read_only:true,approval_inferred:false,role_inferred:false,source_modified:false});
test('exact declared mapping including units and alias digest is required',async()=>{
 await expect(verifyTriage(base(),context)).resolves.toBe(true);
 const alternate={...mapping,fields:{value:{value_column:'Value',fixed_unit:'m'}}};
 await expect(verifyTriage(base(),{...context,selection:{mapping:alternate}})).rejects.toThrow('no coincide');
});
test.each([
 ['same file wrong size',r=>r.source_bytes++],
 ['wrong SHA',r=>r.source_sha256='f'.repeat(64)],
 ['wrong locator',r=>r.selected_locator.delimiter=','],
 ['wrong row',r=>r.selected_header_or_tags.cells[0].coordinate='A2'],
 ['wrong format shape',r=>r.inventory.layouts={not:'list'}],
 ['approval',r=>r.approval_inferred=true],
 ['contradictory scope',r=>r.issues=[{code:'scope_not_verified',next_action:'wrong'}]]
])('%s rejects before rendering',async(_,edit)=>{
 const result=base();edit(result);await expect(verifyTriage(result,context)).rejects.toThrow('no coincide');
});
test('explicit blocked scope is permitted but never treated as verified',async()=>{
 const r={...base(),inventory:{},selected_header_or_tags:null,issues:[{code:'scope_not_verified',next_action:'Solicita registro autorizado'}],selected_mapping_check:{status:'mapped_structure_blocked',reason:'No verificable.'}};
 await expect(verifyTriage(r,context)).resolves.toBe(true);
});
test('mapping rejects duplicate escaped keys and oversized payload',()=>{
 expect(()=>parseTriageMapping('{"role":"boq","fields":{},"aliases":{"A":"1","\\u0041":"2"}}')).toThrow('duplicada');
 expect(()=>parseTriageMapping('{"fields":{},"aliases":{},"x":"'+ 'a'.repeat(32768)+'"}')).toThrow('límite');
});
function stream(chunks){
 let i=0;const cancel=jest.fn(async()=>{}),releaseLock=jest.fn();
 return {body:{getReader:()=>({read:async()=>i<chunks.length?{done:false,value:chunks[i++]}:{done:true},cancel,releaseLock})},cancel,releaseLock};
}
test('bounded exact UTF8, duplicate rejection, and stream cancellation',async()=>{
 const raw='{"scope":"á"}',bytes=new TextEncoder().encode(raw),r=stream([bytes.slice(0,11),bytes.slice(11)]);
 await expect(boundedTriageResponse(r)).resolves.toEqual({raw,data:{scope:'á'}});expect(r.cancel).toHaveBeenCalled();
 await expect(boundedTriageResponse(stream([new TextEncoder().encode('{"a":1,"a":2}')] ))).rejects.toThrow('duplicada');
 const big=stream([new Uint8Array(512*1024),new Uint8Array(1)]);
 await expect(boundedTriageResponse(big)).rejects.toThrow('512 KiB');expect(big.cancel).toHaveBeenCalled();expect(big.releaseLock).toHaveBeenCalled();
});
