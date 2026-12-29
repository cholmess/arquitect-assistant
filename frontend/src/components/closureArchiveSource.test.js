import {createHash} from 'crypto';
import {TextEncoder,TextDecoder} from 'util';
import {canonicalClosure,parseClosureReceiptJSON,sameClosurePreview,closureArchiveReceipt,verifyGeneratedClosure} from './closureArchiveSource';
const hash=x=>createHash('sha256').update(x).digest('hex');
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:TextEncoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:TextDecoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});
});
const rawPosition=(tokens,role='native_dxf',format='dxf')=>'{"preview":{"coverage":[{"role":'+JSON.stringify(role)+',"position":['+tokens+'],"format":'+JSON.stringify(format)+'}]}}';
test('exact Python position lexemes retain integral, fractional, signed zero and scientific tokens',()=>{
 for(const tokens of ['10.0,12.0,0.0','12.3456789,-0.0,1e-05','-999999999.5,0.0001,5e-324']){
  const {value,exact}=parseClosureReceiptJSON(rawPosition(tokens));
  const canonical='{"preview":{"coverage":[{"format":"dxf","position":['+tokens+'],"role":"native_dxf"}]}}';
  expect(canonicalClosure(exact)).toBe(canonical);
  expect(value.preview.coverage[0].position).toHaveLength(3);
 }
 const a=parseClosureReceiptJSON(rawPosition('10.0,12.0,0.0')),b=parseClosureReceiptJSON(rawPosition('10,12,0'));
 expect(hash(canonicalClosure(a.exact))).not.toBe(hash(canonicalClosure(b.exact)));
 expect(sameClosurePreview(a.value,b.value)).toBe(true); // equality of decoded preview, digest still binds exact lexemes.
 expect(sameClosurePreview(JSON.parse('[-0.0,1.1]'),JSON.parse('[0.0,1.1]'))).toBe(false);
 expect(sameClosurePreview([1.1],[1.100000000001])).toBe(false);
});
test.each([
 rawPosition('10.00,12.0,0.0'),rawPosition('1E-05,12.0,0.0'),rawPosition('1e-5,12.0,0.0'),
 rawPosition('0.00001,12.0,0.0'),rawPosition('1e-999,12.0,0.0'),rawPosition('1e+16,12.0,0.0'),rawPosition('1000000001,12.0,0.0'),rawPosition('10.0,12.0'),rawPosition('10.0,12.0,0.0','schedule','xlsx'),
 '{"contract":{"value":10.0}}','{"preview":{"coverage":[{"role":"native_dxf","format":"dxf","position":[10.0,12.0,0.0],"record":1.0}]}}',
 '{"outputs":{"x.dxf":{"bytes":8.0}}}','{"preview":{"coverage":[{"role":"native_dxf","format":"dxf","position":[10.0,12.0,null]}]}}',
 '{"x":1,"x":2}','{"x":9007199254740992}'
])('rejects noncanonical or out-of-scope number lexemes, malformed positions or duplicate keys: %s',raw=>{
 expect(()=>parseClosureReceiptJSON(raw)).toThrow();
});
function crc32(bytes){let n=0xffffffff;for(const b of bytes){n^=b;for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;}return (n^0xffffffff)>>>0;}
function zipStored(parts){
 const locals=[],central=[];let offset=0;
 for(const [name,bytes] of parts){
  const n=Buffer.from(name),b=Buffer.from(bytes),crc=crc32(b);
  const l=Buffer.alloc(30);l.writeUInt32LE(0x04034b50,0);l.writeUInt16LE(20,4);l.writeUInt32LE(crc,14);l.writeUInt32LE(b.length,18);l.writeUInt32LE(b.length,22);l.writeUInt16LE(n.length,26);
  const c=Buffer.alloc(46);c.writeUInt32LE(0x02014b50,0);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt32LE(crc,16);c.writeUInt32LE(b.length,20);c.writeUInt32LE(b.length,24);c.writeUInt16LE(n.length,28);c.writeUInt32LE(0x81a40000,38);c.writeUInt32LE(offset,42);
  locals.push(l,n,b);central.push(c,n);offset+=l.length+n.length+b.length;
 }
 const directory=Buffer.concat(central),end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50,0);end.writeUInt16LE(parts.length,8);end.writeUInt16LE(parts.length,10);end.writeUInt32LE(directory.length,12);end.writeUInt32LE(offset,16);
 return new File([Uint8Array.from(Buffer.concat([...locals,directory,end]))],'closure.zip');
}
// Fixture models valid server-created ZIP syntax/hashes, not an actual DXF
// parser result. Real mixed native browser integration runs separately.
function fixture(){
 const name='native.dxf',old='synthetic old DXF',out='synthetic output DXF';
 const contract={approved:true,changes:[{id:'EQ',field:'model',old:'A',new:'B',unit:'text',required_roles:['native_dxf']}]};
 const mappings={[name]:{role:'native_dxf',layout:'Model',fields:{model:{attribute_tag:'MODEL',fixed_unit:'text'}}}};
 const position=['__F1__','__F2__','__F3__'];
 const row={format:'dxf',role:'native_dxf',position,proposal_id:'proposal-1'};
 const canon=v=>canonicalClosure(v).replace(/"__F1__"/g,'10.0').replace(/"__F2__"/g,'-0.0').replace(/"__F3__"/g,'1e-05');
 const base={status:'review_required',contract_sha256:hash(canon(contract)),blockers:[],sources:{[name]:{sha256:hash(old),mapping_sha256:hash(canon(mappings[name])),role:'native_dxf'}}};
 const preview={...base,proposals:[row],coverage:[row]};preview.preview_sha256=hash(canon(preview));
 const verification={...base,proposals:[],coverage:[row],sources:{[name]:{...base.sources[name],sha256:hash(out)}}};verification.preview_sha256=hash(canon(verification));
 const confirmation={preview_sha256:preview.preview_sha256,approved_proposal_ids:['proposal-1']};
 const receipt={status:'verified_declared_mixed_closure',preview,verification,contract,mappings,confirmation,outputs:{[name]:{sha256:hash(out),bytes:out.length}},native_dxf_sources:{[name]:{sha256:hash(old),bytes:old.length,path:'sources/'+name}}};
 receipt.receipt_sha256=hash(canon(receipt));
 const raw=canon(receipt),form=new FormData();
 for(const [k,v] of Object.entries({contract,mappings,confirmation}))form.append(k,JSON.stringify(v));
 form.append('files',new File([old],name));
 const archive=(text=raw,source=old,output=out)=>zipStored([['copies/'+name,output],['sources/'+name,source],['closure-evidence.json',text]]);
 return {raw,form,archive,decoded:JSON.parse(raw)};
}
test('mixed ZIP exact raw receipt, both preview hashes, output/source hashes and exact preview/form bind',async()=>{
 const f=fixture();
 expect((await verifyGeneratedClosure(f.archive(),f.decoded.preview,f.form)).receipt_sha256).toBe(f.decoded.receipt_sha256);
 // Changing only 10.0 to 10 preserves numeric semantics, but must break exact receipt digest.
 await expect(closureArchiveReceipt(f.archive(f.raw.replace('10.0','10')))).rejects.toThrow(/no coincide/);
 await expect(closureArchiveReceipt(f.archive(f.raw,undefined,'bad copy'))).rejects.toThrow(/no coincide/);
 await expect(closureArchiveReceipt(f.archive(f.raw,'bad original'))).rejects.toThrow(/no coincide/);
 const different=JSON.parse(f.raw).preview;different.proposals[0].position[1]=0;
 await expect(verifyGeneratedClosure(f.archive(),different,f.form)).rejects.toThrow(/no coincide/);
 const original=JSON.parse(f.raw),wrong='different archived DXF';
 // Compute exact canonical self hash without dropping position lexemes.
 const mutated=f.raw.replace(original.native_dxf_sources['native.dxf'].sha256,hash(wrong))
  .replace('"bytes":'+original.native_dxf_sources['native.dxf'].bytes+',"path"','"bytes":'+wrong.length+',"path"');
 const parsed=parseClosureReceiptJSON(mutated),{receipt_sha256,...body}=parsed.exact;
 const wrongRaw=mutated.replace(receipt_sha256,hash(canonicalClosure(body)));
 await expect(verifyGeneratedClosure(f.archive(wrongRaw,wrong),f.decoded.preview,f.form)).rejects.toThrow(/no coincide/);
 const changedForm=new FormData();for(const key of ['contract','mappings','confirmation'])changedForm.append(key,f.form.get(key));changedForm.append('files',new File(['changed upload'],'native.dxf'));
 await expect(verifyGeneratedClosure(f.archive(),f.decoded.preview,changedForm)).rejects.toThrow(/no coincide/);
});
