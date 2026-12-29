import {exactRowRanges} from './OfficeLiteralRegisterExport';

test('explicit inclusive ranges cannot silently skip, overlap or infer starts',()=>{
 expect(exactRowRanges('4-15, 17, 20-21')).toEqual({ranges:[[4,15],[17,17],[20,21]],rows:15});
 for(const bad of ['', '4-', '0-2', '2-1', '3-5,5-7', '3,2', '01-3', '1e2', '5002','4,,8','2.2'])expect(()=>exactRowRanges(bad)).toThrow();
});
