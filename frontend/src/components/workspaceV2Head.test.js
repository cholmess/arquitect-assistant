import {createHash,webcrypto} from 'node:crypto';
import {TextEncoder as NodeEncoder} from 'node:util';
import {awaitCommittedV2,recordCommitV2} from './workspaceV2Head';
beforeAll(()=>{if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});if(!globalThis.TextEncoder)globalThis.TextEncoder=NodeEncoder;});
const sha=s=>createHash('sha256').update(s).digest('hex');
// Smallest IndexedDB double for one store: callbacks fire asynchronously.
function fakeIdb(){
 const data=new Map(),later=f=>setTimeout(f,0);
 const db={close(){},createObjectStore(){},transaction(){const t={objectStore:()=>({
  get:k=>{const q={};later(()=>{q.result=data.get(k);t.oncomplete();});return q;},
  put:(v,k)=>{const q={};later(()=>{data.set(k,v);t.oncomplete();});return q;}})};return t;}};
 return {data,open(){const q={result:db};later(()=>q.onsuccess());return q;}};
}
test('a writer that still sees the old copy waits for the committed one',async()=>{
 const idb=fakeIdb();await recordCommitV2('nueva',{idb});expect([...idb.data.values()]).toEqual([sha('nueva')]);
 let reads=0;const storage={getItem:()=>++reads<4?'vieja':'nueva'};
 expect(await awaitCommittedV2(storage,{idb})).toBe(true);expect(reads).toBe(4);
});
test('a copy that never appears ends the wait and leaves the decision to the comparison',async()=>{
 const idb=fakeIdb();await recordCommitV2('nueva',{idb});
 expect(await awaitCommittedV2({getItem:()=>'otra'},{idb,waitMs:60})).toBe(false);
 expect(await awaitCommittedV2({getItem:()=>null},{idb,waitMs:60})).toBe(false);
});
test('missing, empty or failing IndexedDB does not block saving',async()=>{
 const storage={getItem:()=>'x'};
 expect(await awaitCommittedV2(storage,{idb:null})).toBe(false);
 expect(await awaitCommittedV2(storage,{idb:fakeIdb()})).toBe(false);
 const broken={open(){throw new Error('no');}};
 expect(await awaitCommittedV2(storage,{idb:broken})).toBe(false);await expect(recordCommitV2('x',{idb:broken})).resolves.toBeUndefined();
});
