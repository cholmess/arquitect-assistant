import {applyOwn,applySite,collect,placeFrom,remember,remembered,versionChanges,versionOf} from './permitFile';
import {BLANK,newSide,siteOptions} from './siteOptions';

const sides=[newSide('calle'),newSide('vecino'),newSide('vecino'),newSide('vecino')];
const place={form:{...BLANK,width:'19',depth:'19',left:'2,6',below:'4,5',ground:'0'},sides};
const context=angle=>({angle_deg:angle,walls_box:[0,0,10,7],ground_level:0});

test.each([0,27])('moving a building moves its lot the other way, also when it is rotated %s degrees',angle=>{
  const before=siteOptions(place.form,sides,context(angle)).lot,after=siteOptions(...Object.values(applySite(place,{op:'shift',dx:1.4,dy:.5},context(angle))),context(angle)).lot;
  before.forEach(([x,y],i)=>{expect(after[i][0]).toBeCloseTo(x-1.4,2);expect(after[i][1]).toBeCloseTo(y-.5,2);});
});
test('a lot written by corners keeps its levels',()=>{
  const next=applySite({form:{...BLANK,shape:'points',points:'0; 0; 1,5\n10; 0; 1,5\n10; 10; 2'},sides},{op:'shift',dx:1,dy:-1},context(0));
  expect(next.form.points).toBe('-1; 1; 1,5\n9; 1; 1,5\n9; 11; 2');
});
test('the same move approved twice is made once, after the distances it needs',()=>{
  const shift={op:'shift',dx:1,dy:0},side={op:'side',index:0,setback_m:5};
  const {own,model}=collect([{id:'a',kind:'auto',ops:[shift]},{id:'mover',kind:'auto',ops:[side,shift]},{id:'n',kind:'input',ops:[{op:'rename_room',room:'x'}]},{id:'d',kind:'input',ops:[{op:'detail',key:'owner'}]}],{n:' Pasillo ',d:'Ana'});
  expect(own).toEqual([side,{op:'detail',key:'owner',value:'Ana'},shift]);expect(model).toEqual([{op:'rename_room',room:'x',name:'Pasillo'}]);
  const done=applyOwn({place,details:{owner:''},dimensions:true},own,context(0));
  expect(done.details.owner).toBe('Ana');expect(done.place.sides[0].setback).toBe('5');expect(done.place.form.left).toBe('3,6');expect(place.form.left).toBe('2,6');
});
test('a certificate fills what is empty and respects what was written',()=>{
  const norms={region:'Los Ríos',certificate:{source:'CIP N° 1',rows:[{key:'far',value:.6},{key:'front',value:3},{key:'street',value:12},{key:'height_m',value:null}]}};
  const out=placeFrom(norms,{form:{...BLANK,far:'0,5'},sides});
  expect([out.form.far,out.form.region,out.form.height_m,out.sides[0].setback,out.sides[0].width,out.sides[1].setback]).toEqual(['0,5','Los Ríos','','3','12','']);
});
test('a municipality is remembered by subject, once per acta',()=>{
  localStorage.clear();
  remember('Ñuñoa','1',['Cotas','Cotas','Rasantes']);remember('Ñuñoa','1',['Cotas','Rasantes']);remember('Ñuñoa','2',['Cotas']);remember('',3,['Cotas']);
  expect(remembered('Ñuñoa')).toEqual([['Cotas',2],['Rasantes',1]]);expect(remembered('Maipú')).toEqual([]);
});
test('a new version tells which printed sheets no longer hold',()=>{
  const sets=(shas,m2,status,name='Estudio')=>({arquitectura:{pack:{review:{checks:[{id:'w',title:'Ventana de Estudio',status}]},manifest:{files:shas,sheets:Object.keys(shas).map((preview,i)=>({code:`A-0${i+1}`,title:preview,drawings:[preview],preview})),areas:{floors:[{level:'Primer piso',gross_m2:m2,rooms:[{id:'r',name,m2:8}]}]}}}},especialidades:{reason:'x'}});
  const a=versionOf(sets({planta:'1',corte:'2'},74.88,'corregir')),b=versionOf(sets({planta:'9',corte:'2',techo:'3'},76,'sin_diferencias','Dormitorio 3')),out=versionChanges(a,b);
  expect(out.sheets.map(s=>[s.title,s.added])).toEqual([['planta',false],['techo',true]]);expect(out.same).toBe(1);
  expect(out.figures).toEqual(['Superficie de Primer piso: de 74,88 a 76 m²','Estudio ahora es Dormitorio 3']);expect(out.solved).toEqual(['Ventana de Estudio']);
  expect(versionChanges(b,b).none).toBe(true);expect(versionChanges(b,a).gone.map(s=>s.title)).toEqual(['techo']);expect(versionChanges(null,a)).toBe(null);
});
