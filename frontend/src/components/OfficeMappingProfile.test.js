import {parseNewAliases} from './OfficeMappingProfile';

test('explicit exact new aliases and no silent normalization',()=>{
  expect(parseNewAliases('P-A\tB-A\nP-B\tB-B')).toEqual({'P-A':'B-A','P-B':'B-B'});
  expect(parseNewAliases('')).toEqual({});
  for(const invalid of ['P-A B-A',' P-A\tB-A','P-A\tB-A\nP-A\tB-B','P-A\tB-A\nP-B\tB-A','P-A\tP-B\nP-B\tB-B','P-A\tB-A\tX','__proto__\tX'])expect(()=>parseNewAliases(invalid)).toThrow();
});
