import {decisionLines,previewDecision,prepareDecisionReceipt} from './DecisionSourceBinding';
import {TextEncoder,TextDecoder} from 'util';
import {webcrypto} from 'crypto';
beforeAll(()=>{global.TextEncoder=TextEncoder;global.TextDecoder=TextDecoder;Object.defineProperty(global,'crypto',{value:webcrypto,configurable:true});});
const contract={approved:true,approved_by:'Coordinación',approval_ref:'REF-1',changes:[{id:'E-1',field:'height',old:'4',new:'5',unit:'mm',required_roles:['schedule']}]};
const raw=s=>new TextEncoder().encode(s),source=(old='4')=>`Responsable: Coordinación.\r\nReferencia: REF-1\r\nE-1 height ${old} a 5 mm\r\n`;
test('byte evidence independently sliced with multibyte and CRLF, terminal LF excluded',async()=>{const b=raw(source()),l=decisionLines(b);expect(l).toHaveLength(3);const p=previewDecision(contract,l,[1,2,3]);for(const e of p){for(const v of Object.values(e.literals))expect(new TextDecoder().decode(b.slice(v.start_byte,v.end_byte_exclusive))).toBe(v.value);}const r=await prepareDecisionReceipt('decision.txt',b,contract,[1,2,3],true);expect(JSON.parse(r.receipt)).toMatchObject({selected_literal_count:7,authorization_semantically_verified:false,professional_approval_authenticated:false});});
test.each(['40','.4',',4','＋4','₋4','4%',"4’5",'4٫5','4,5','−4','4 4'])('abstains on partial or ambiguous token %s',v=>{expect(()=>previewDecision(contract,decisionLines(raw(source(v))),[1,2,3])).toThrow();});
test('no implicit semantics: negation and reversed values are literal-review only',async()=>{const r=await prepareDecisionReceipt('decision.txt',raw('Coordinación\nREF-1\nNO E-1 height 5 a 4 mm\n'),contract,[1,2,3],true);expect(JSON.parse(r.receipt).status).toBe('declared_decision_literals_observed_review_required');});
test('duplicate selected source line and wrong selection reject',()=>{expect(()=>previewDecision(contract,decisionLines(raw(source()+'E-1 height 4 a 5 mm\r\n')),[1,2,3])).toThrow();expect(()=>previewDecision(contract,decisionLines(raw(source())),[1,1,3])).toThrow();});

test('no receipt before explicit relation declaration',async()=>{await expect(prepareDecisionReceipt('decision.txt',raw(source()),contract,[1,2,3],false)).rejects.toThrow('Relación documental no declarada.');});

test('async preparation snapshots exact raw bytes, contract and selected lines before hashing',async()=>{
 const b=raw(source()),prior=b.slice(),c=JSON.parse(JSON.stringify(contract)),chosen=[1,2,3],original=JSON.stringify(c);
 const digest=webcrypto.subtle.digest.bind(webcrypto.subtle);let release;
 const spy=jest.spyOn(webcrypto.subtle,'digest').mockImplementationOnce((...args)=>new Promise(resolve=>{release=()=>digest(...args).then(resolve);}));
 try{
  const pending=prepareDecisionReceipt('decision.txt',b,c,chosen,true);
  expect(release).toBeDefined();
  b[0]=88;c.changes[0].old='99';chosen[2]=2;release();
  const result=await pending,r=JSON.parse(result.receipt),m=JSON.parse(result.selection);
  expect(result.contract).toBe(original);expect(m.changes[0].physical_line).toBe(3);
  expect(r.source_sha256).toBe(Buffer.from(await digest('SHA-256',prior)).toString('hex'));
  const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
  expect(r.contract_sha256).toBe(Buffer.from(await digest('SHA-256',raw(canonical(JSON.parse(original))))).toString('hex'));
 }finally{spy.mockRestore();}
});

test.each(['٫4','4٬5','1’4',"1'4",'€4','4°','±4'])('refuses additional core numeric-subtoken guard %s',v=>{
 expect(()=>previewDecision(contract,decisionLines(raw(source(v))),[1,2,3])).toThrow();
});
test('exact physical-line count, byte limit, UTF8 controls and strict own contract fields',async()=>{
 expect(decisionLines(raw('x\n'.repeat(5000)))).toHaveLength(5000);
 expect(()=>decisionLines(raw('x\n'.repeat(5001)))).toThrow(/5000/);
 expect(()=>decisionLines(raw('a'.repeat(4097)))).toThrow(/4096/);
 expect(()=>decisionLines(raw('\ufeff'+source()))).toThrow();
 expect(()=>decisionLines(Uint8Array.from([0xff]))).toThrow();
 expect(()=>decisionLines(raw(source().replace('4','4\u202e')))).toThrow();
 const inherited=Object.create({approved:true,approved_by:contract.approved_by});
 inherited['approved|approved_by']=true;inherited.approval_ref=contract.approval_ref;inherited.changes=contract.changes;
 await expect(prepareDecisionReceipt('decision.txt',raw(source()),inherited,[1,2,3],true)).rejects.toThrow(/contrato/);
});
