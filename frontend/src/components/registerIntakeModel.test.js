import {parseRegisterCsv,buildRegisterPreview,approvedRegister} from './registerIntakeModel';
import {createDossier,addItem,validateDossier} from './dossierModel';
const source={name:'register.csv',bytes:100,sha256:'a'.repeat(64),delimiter:';'};
const defaults={discipline:'other',phase:'design',required:true};
const mapping={code:0,title:1,discipline:2,owner:3,dueDate:4,revision:5,required:6,phase:7,status:8};
const csv='Code;Title;Discipline;Owner;Due;Revision;Req;Phase;Status\r\nSAN-01;"Planta; ""agua""";Agua potable;Equipo A;2027-01-08;B;sí;Emisión;Approved\r\nELEC-01;Plano;electricity;Equipo B;;C;no;design;Unknown';
function preview(input=csv,overrides={}){return buildRegisterPreview({source,defaults,mapping,parsed:parseRegisterCsv(input,';'),...overrides});}
test('quoted cells, exact raw text and approved requirements are only missing',()=>{
 const p=preview();
 expect(p.results[0].raw[1]).toBe('Planta; "agua"');
 expect(p.results[0].values).toMatchObject({discipline:'water',phase:'issue',required:true,revision:'B',dueDate:'2027-01-08'});
 expect(p.results[1].warnings.join('')).toMatch(/no reconocido/);
 expect(()=>approvedRegister(p,[2],false)).toThrow();
 const result=approvedRegister(p,[2,3],true);let d=createDossier({name:'Prueba'});
 result.values.forEach(v=>{d=addItem(d,v,'Revisor');});
 expect(validateDossier(d).items.slice(-2).map(x=>[x.status,x.evidence,x.review])).toEqual([['missing',[],null],['missing',[],null]]);
 expect(result.provenance.approvedRecords).toEqual([2,3]);
 expect(result.provenance.results[0].raw[8]).toBe('Approved');
 expect(result.values[0].description).toContain(source.sha256);
 expect(()=>approvedRegister(p,[2],true,d.items)).toThrow(/cambió/);
});
test('ambiguous/duplicate codes, invalid schema, formulas and unknown mappings fail closed',()=>{
 const duplicate=preview(csv.replace('ELEC-01','san-01'));
 expect(duplicate.results.every(r=>r.errors.join().includes('duplicado'))).toBe(true);
 expect(()=>approvedRegister(duplicate,[2],true)).toThrow();
 for(const input of [csv.replace('Agua potable','SAN'),csv.replace('2027-01-08','08/01/2027'),csv.replace('sí','?'),csv.replace('Equipo A','=1+1'),csv.replace('Equipo B;;C','Equipo B;C')]){
   const p=preview(input);expect(p.results.some(r=>r.errors.length)).toBe(true);expect(()=>approvedRegister(p,[2],true)).toThrow();
 }
 expect(()=>preview(csv,{mapping:{...mapping,title:0}})).toThrow();
 expect(()=>preview(csv,{mapping:{title:1}})).toThrow();
});
test('strict bounds, BOM and CSV structure',()=>{
 expect(parseRegisterCsv('\uFEFFa,b\r\n1,2\n').rows).toEqual([['1','2']]);
 expect(()=>parseRegisterCsv('a,a\n1,2')).toThrow();
 expect(()=>parseRegisterCsv('a,A\n1,2')).toThrow();
 expect(()=>parseRegisterCsv('a,b\n"1"x,2')).toThrow();
 expect(()=>parseRegisterCsv('a,b\n"1,2')).toThrow();
 expect(()=>parseRegisterCsv('a,b\n'+('x'.repeat(2001)) + ',z')).toThrow();
 expect(()=>parseRegisterCsv('a,b\n'+('1,2\n'.repeat(201)))).toThrow();
});
