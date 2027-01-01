import {clouds,cloudPath,linePath,ringsPath} from './changePlanGeometry';
import {element,what} from './officeWords';

test('nearby changes share a cloud and far ones do not',()=>{
  const found=clouds([{guid:'a',box:[0,0,1,1]},{guid:'b',box:[1.4,0,2,1]},{guid:'c',box:[8,0,9,1]},{guid:'d',box:[2.3,.5,7.8,.6]}]);
  expect(found).toEqual([{box:[0,0,9,1],guids:['a','b','d','c']}].map(x=>({...x,guids:expect.arrayContaining(['a','b','c','d'])})));
  expect(clouds([{guid:'a',box:[0,0,1,1]},{guid:'c',box:[8,6,9,7]}]).map(n=>n.guids)).toEqual([['c'],['a']]);
});
test('metres grow upwards on the plan',()=>{
  expect(ringsPath([[0,0,1,0,1,2]])).toBe('M0 0L1 0L1 -2Z');expect(linePath([0,1,2,3])).toBe('M0 -1L2 -3');
  expect(cloudPath([0,0,1,1],.2,.4)).toMatch(/^M-0.2 -1.2A.*Z$/);
});
test('a change is told with the name people use',()=>{
  expect([element({kind:'Ventana',name:'Ventanal del estar'}),element({kind:'Muro',name:'Basic Wall:Generic 200'}),element({kind:'Recinto',name:'Dormitorio 1'})]).toEqual(['Ventanal del estar','Muro Basic Wall:Generic 200','Dormitorio 1']);
  expect(what({status:'modified',details:[{what:'ancho',before:'1,60 m',after:'3,00 m'},{what:'forma',before:'',after:''}]})).toBe('ancho: de 1,60 m a 3,00 m');
  expect([what({status:'removed'}),what({status:'modified',details:[{what:'nombre',before:'Estudio',after:'Dormitorio 3'}]})]).toEqual(['se saca','antes era Estudio']);
});
