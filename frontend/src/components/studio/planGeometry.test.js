import fs from 'fs';
import path from 'path';
import {closedRings,layerParts,parsePlanDxf} from './planGeometry';
import plan from './casaPatioDrawing.json';

const pairs=rows=>rows.map(([c,v])=>c+'\n'+v).join('\n')+'\n';
test('reads model lines and aligned labels, ignores paper space and counts what it does not draw',()=>{
  const text=pairs([[0,'SECTION'],[2,'HEADER'],[0,'ENDSEC'],[0,'SECTION'],[2,'ENTITIES'],
    [0,'LINE'],[8,'arquitectura_IFCWALL'],[10,'0'],[20,'1'],[30,'0'],[11,'2.5'],[21,'1'],
    [0,'TEXT'],[8,'ARQUITECTURA_ROOM_TAGS'],[10,'0'],[20,'0'],[40,'0.2'],[1,'Baño 1'],[11,'3'],[21,'4'],
    [0,'CIRCLE'],[8,'X'],[10,'0'],[20,'0'],[40,'1'],
    [0,'LINE'],[67,'1'],[8,'0'],[10,'9'],[20,'9'],[11,'9'],[21,'8'],
    [0,'ENDSEC'],[0,'EOF']]);
  expect(parsePlanDxf(text)).toEqual({layers:{arquitectura_IFCWALL:[[0,1,2.5,1]]},labels:[['Baño 1',3,4,.2]],other:1});
});
test('fills only cuts that close exactly',()=>{
  expect(closedRings([[0,0,1,0],[1,1,1,0],[1,1,0,0],[5,5,6,6]])).toEqual([[[0,0],[1,0],[1,1],[0,0]]]);
});
test('start page drawing holds every wall as a closed cut',()=>{
  const walls=plan.layers.arquitectura_IFCWALL,used=closedRings(walls).reduce((n,r)=>n+r.length-1,0);
  expect(used).toBe(walls.length);
  expect(layerParts('agua_potable_IFCPIPESEGMENT')).toEqual(['agua_potable','IFCPIPESEGMENT']);
  expect(fs.existsSync(path.join(__dirname,'../../../public/examples/casa-patio/casa-patio-arquitectura.ifc'))).toBe(true);
});
