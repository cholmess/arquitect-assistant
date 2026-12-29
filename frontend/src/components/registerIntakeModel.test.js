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
 expect(()=>approvedRegister(p,[2],true,d.items,d.history)).toThrow(/cambió/);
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

test('sheet register requires explicit code-title and discipline alias; repeat preserves nonmapped fields, invalidates prior review via edit event',()=>{
 const {editItem,editable,attachEvidence,transition}=require('./dossierModel');
 const reg='sheet_id,discipline,sheet_revision,pdf_sha256,dxf_sha256\nSAN-101,agua_potable,C,'+'a'.repeat(64)+','+'b'.repeat(64)+'\nSAN-601,agua_potable,B,'+'a'.repeat(64)+','+'b'.repeat(64);
 const opts={source:{...source,delimiter:','},defaults,mapping:{code:0,discipline:1,revision:2},parsed:parseRegisterCsv(reg)};
 expect(()=>buildRegisterPreview(opts)).toThrow(/código y título/);
 expect(buildRegisterPreview({...opts,codeAsTitle:true}).results.every(r=>r.action==='conflict')).toBe(true);
 let p=buildRegisterPreview({...opts,codeAsTitle:true,disciplineAliases:{agua_potable:'water'}}),d=createDossier({name:'Retail'});
 expect(p.results.map(r=>r.action)).toEqual(['add','add']);
 for(const op of approvedRegister(p,[2,3],true).operations)d=addItem(d,op.values,'Ana');
 const first=d.items.find(i=>i.title==='SAN-101'),second=d.items.find(i=>i.title==='SAN-601');
 d=editItem(d,first.id,{...Object.fromEntries(editable.map(k=>[k,first[k]])),owner:'PM real',role:'Especialista',dueDate:'2027-01-03'},'Ana','Asigna');
 const ev={name:'plano.pdf',sha256:'c'.repeat(64),bytes:10,mime:'application/pdf',revision:'C',at:'2026-12-29T12:00:00.000Z'};
 d=attachEvidence(d,first.id,ev,'Ana');
 d=transition(d,first.id,'reviewed','Ana','Revisión humana');
 const updated=reg.replace('agua_potable,C','agua_potable,D');
 const rOpts={...opts,parsed:parseRegisterCsv(updated),source:{...opts.source,sha256:'d'.repeat(64)},codeAsTitle:true,disciplineAliases:{agua_potable:'water'},repeat:true,existingItems:d.items,existingHistory:d.history};
 p=buildRegisterPreview(rOpts);
 expect(p.results.map(r=>r.action)).toEqual(['update','no_change']);
 expect(p.results[0].values).toMatchObject({revision:'D',owner:'PM real',role:'Especialista',dueDate:'2027-01-03'});
 expect(p.results[0].reason).toContain('d'.repeat(64));
 expect(()=>approvedRegister(p,[3],true,d.items,d.history)).toThrow();
 const [op]=approvedRegister(p,[2],true,d.items,d.history).operations;
 expect(op.id).toBe(first.id);const old=d.history.length;d=editItem(d,op.id,op.values,'Ana',op.reason);
 const actual=d.items.find(i=>i.id===first.id);
 expect(actual).toMatchObject({revision:'D',status:'missing',review:null,evidence:[ev]});
 expect(d.items.find(i=>i.id===second.id).revision).toBe('B');
 expect(d.history.length).toBe(old+1);expect(d.history.at(-1).details.summary).toContain('d'.repeat(64));
 expect(()=>approvedRegister(p,[2],true,d.items,d.history)).toThrow(/cambió/);
 expect(buildRegisterPreview({...rOpts,existingItems:d.items}).results.map(r=>r.action)).toEqual(['no_change','no_change']);
 const missing=buildRegisterPreview({...rOpts,existingItems:d.items,parsed:parseRegisterCsv(updated.split('\n').slice(0,2).join('\n'))});
 expect(missing.results).toHaveLength(1);expect(d.items.find(i=>i.id===second.id)).toBeTruthy();
 for(const items of [[{...actual,archived:{}}],[{...actual,custom:false}],[actual,{...actual,id:'other'}],[{...actual,description:actual.description.replace('SAN-101','san-101'),title:'san-101'}]]){
  const conflict=buildRegisterPreview({...rOpts,existingItems:items});
  expect(conflict.results[0].action).toBe('conflict');
 }
});

test('repeat binds current row state, requires add/update selection, preserves blanks and rejects title-only or altered proposals',()=>{
 const {editItem,editable}=require('./dossierModel');
 const opts={source,defaults,mapping,parsed:parseRegisterCsv(csv,';')};
 let d=createDossier({name:'Caso'});
 const initial=approvedRegister(buildRegisterPreview(opts),[2],true).operations[0];
 d=addItem(d,initial.values,'Ana');
 const item=d.items.at(-1);
 const modified=csv.split('\r\n').slice(0,2).join('\r\n').replace('Equipo A;2027-01-08;B',';;D');
 const updateOpts={...opts,parsed:parseRegisterCsv(modified,';'),repeat:true,source:{...source,sha256:'2'.repeat(64)},existingItems:d.items,existingHistory:d.history};
 const p=buildRegisterPreview(updateOpts);
 expect(p.results[0].values).toMatchObject({owner:'Equipo A',dueDate:'2027-01-08',revision:'D'});
 expect(p.results[0].action).toBe('update');expect(p.results[0].changes).toEqual(['revision']);
 expect(buildRegisterPreview({...updateOpts,existingItems:[{...item,description:'Manual'}]}).results[0].action).toBe('conflict');
 const changed=editItem(d,item.id,{...Object.fromEntries(editable.map(k=>[k,item[k]])),owner:'Cambio concurrente'},'Ana','Cambio concurrente');
 expect(()=>approvedRegister(p,[2],true,changed.items,changed.history)).toThrow(/cambió/);
 const tampered=JSON.parse(JSON.stringify(p));tampered.results[0].targetId='otro';
 expect(()=>approvedRegister(tampered,[2],true,d.items,d.history)).toThrow(/cambió/);
 const statusOnly=buildRegisterPreview({...opts,parsed:parseRegisterCsv(csv.split('\r\n').slice(0,2).join('\r\n').replace('Approved','Accepted'),';'),repeat:true,existingItems:d.items,existingHistory:d.history});
 expect(statusOnly.results[0].action).toBe('no_change');expect(()=>approvedRegister(statusOnly,[2],true,d.items,d.history)).toThrow();
});

test('canonical creation marker prevents editable-description retargeting and duplicate original code',()=>{
 const {editItem,editable}=require('./dossierModel');
 const opts={source,defaults,mapping,parsed:parseRegisterCsv(csv.split('\r\n').slice(0,2).join('\r\n'),';')};
 const initial=approvedRegister(buildRegisterPreview(opts),[2],true).operations[0];
 let d=addItem(createDossier({name:'CDE binding'}),initial.values,'Ana');
 const original=d.items.at(-1);
 const f=i=>Object.fromEntries(editable.map(k=>[k,i[k]]));
 const altered=editItem(d,original.id,{...f(original),title:'OTHER · Planta',description:original.description.replace('Código: SAN-01','Código: OTHER')},'Ana','Cambio manual');
 const newCode={...opts,parsed:parseRegisterCsv(csv.split('\r\n').slice(0,2).join('\r\n').replace('SAN-01','OTHER'),';')};
 // Under old current-description-only matching this unique target was accepted.
 for(const [request,repeat] of [[newCode,true],[opts,true],[opts,false]]){
  const p=buildRegisterPreview({...request,repeat,existingItems:altered.items,existingHistory:altered.history});
  expect(p.results[0].action).toBe('conflict');
  expect(()=>approvedRegister(p,[2],true,altered.items,altered.history)).toThrow();
 }
 const removed=editItem(d,original.id,{...f(original),title:'Título personalizado',description:'Notas sin marcador'},'Ana','Cambio manual');
 expect(buildRegisterPreview({...opts,repeat:false,existingItems:removed.items,existingHistory:removed.history}).results[0].action).toBe('conflict');
 const personalized=editItem(d,original.id,{...f(original),title:'Nombre personalizado',description:original.description+' · Nota propia'},'Ana','Personalizar título');
 const update=buildRegisterPreview({...opts,parsed:parseRegisterCsv(csv.split('\r\n').slice(0,2).join('\r\n').replace(';B;sí',';D;sí'),';'),repeat:true,
    existingItems:personalized.items,existingHistory:personalized.history});
 expect(update.results[0].action).toBe('update');
 expect(update.results[0].targetId).toBe(original.id);
 expect(update.results[0].originalEventSeq).toBe(d.history.at(-1).seq);
 expect(buildRegisterPreview({...opts,repeat:true,existingItems:personalized.items}).errors).toMatchObject([expect.stringContaining('Falta historial original')]);
 // Copying a valid-looking provenance into a previously unrelated custom item
 // cannot change its origin. Also blocks original code while unrelated clone exists.
 const manual=addItem(d,{...f(original),title:'Otro',description:'Creado a mano'},'Ana');
 const copy=manual.items.at(-1);
 const copied=editItem(manual,copy.id,{...f(copy),title:original.title,description:original.description},'Ana','Copia manual');
 expect(buildRegisterPreview({...opts,repeat:true,existingItems:copied.items,existingHistory:copied.history}).results[0].action).toBe('conflict');
 const unrelated=addItem(createDossier({name:'Sólo manual'}),{...f(original),title:'Otro',description:'Creado a mano'},'Ana');
 const onlyCopy=editItem(unrelated,unrelated.items.at(-1).id,{...f(unrelated.items.at(-1)),title:original.title,description:original.description},'Ana','Copia manual');
 expect(buildRegisterPreview({...opts,repeat:true,existingItems:onlyCopy.items,existingHistory:onlyCopy.history}).results[0].action).toBe('conflict');
});
