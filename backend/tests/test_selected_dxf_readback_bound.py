"""Exact portal JS parser regressions; oversized line table rejected before decode."""
import subprocess
from pathlib import Path

JS=Path(__file__).resolve().parents[1]/'app/local_large_selected_portal_assets/app.js'
SCRIPT=r'''
const fs=require('fs'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8');
const actual=source.slice(source.indexOf('function selectedDxf('),source.indexOf('function selectedPdfEnvelope('));
const PARTIAL='PARTIAL SELECTED OCCURRENCES',guardText='Miembro DXF excede límite de líneas.';
const check=(v,m='validation')=>{if(!v)throw Error(m);},handle=x=>/^[a-fA-F0-9]{1,16}$/.test(x);
const step=n=>Number.isSafeInteger(n)&&n>0,eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const enc=new TextEncoder(),dec=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
let calls=0,stub=false;
const decode=bytes=>{calls++;if(stub)throw Error('decode reached');return dec.decode(bytes);};
const selected=eval(actual+'\nselectedDxf');
const sha='a'.repeat(64),guid='A'.repeat(22),plan={source:{sha256:sha},
 geometry_proof:{selected:[{step_id:7,guid,type:'IfcWall',result:'emitted',segment_count:1}]},
 sheets:[{palette_role:'arquitectura',segments:1}],native_titleblock:{request:{fields:[{role:'purpose',tag:'PURPOSE',value:PARTIAL}]}}};
const pairs=[
 [0,'SECTION'],[2,'HEADER'],[9,'$INSUNITS'],[70,'6'],[0,'ENDSEC'],
 [0,'SECTION'],[2,'ENTITIES'],[0,'LINE'],[5,'1A'],[330,'2B'],[100,'AcDbEntity'],[8,'arquitectura_IFCWALL'],
 [100,'AcDbLine'],[10,'0'],[20,'0'],[30,'0'],[11,'1'],[21,'0'],[31,'0'],[1001,'ARQUITECT'],
 [1000,sha],[1000,guid],[1071,'7'],[0,'ENDSEC'],
 [0,'SECTION'],[2,'BLOCKS'],[0,'ATTRIB'],[2,'PURPOSE'],[1,PARTIAL],[0,'ENDSEC'],[0,'EOF']
];
for(const nl of ['\n','\r\n'])for(const final of [true,false]){
 const raw=enc.encode(pairs.flatMap(([k,v])=>[String(k),v]).join(nl)+(final?nl:''));
 assert.doesNotThrow(()=>selected(raw,plan));
}
const cap=2600000;
stub=true;
function expect(raw,reaches){
 const before=calls;
 assert.throws(()=>selected(raw,plan),{message:reaches?'decode reached':guardText});
 assert.equal(calls-before,reaches?1:0);
}
const delimiters=n=>new Uint8Array(n).fill(10);
expect(delimiters(8*1024*1024),false);
expect(delimiters(cap+1),false);
expect(delimiters(cap),true); // final LF contributes no empty line
let noLF=delimiters(cap);noLF[cap-1]=65;expect(noLF,true); // cap-1 LFs + final text
noLF=delimiters(cap+1);noLF[cap]=65;expect(noLF,false); // cap LFs + final text
const crlf=new Uint8Array(2*cap);for(let i=0;i<crlf.length;i++)crlf[i]=i%2?10:13;
expect(crlf,true);
const overCRLF=new Uint8Array(crlf.length+2);overCRLF.set(crlf);overCRLF.set([13,10],crlf.length);
expect(overCRLF,false);
expect(new Uint8Array(),true); // empty decoder path is unchanged
console.log('exact DXF pre-decode bound and LF/CRLF parity passed');
'''


def test_selected_dxf_rejects_excessive_line_table_before_decode_and_preserves_boundaries():
    out=subprocess.run(['node','-e',SCRIPT,str(JS)],capture_output=True,text=True,timeout=20)
    assert out.returncode==0,out.stderr
    assert 'parity passed' in out.stdout
