import {HEIGHTS,addOpening,calibrate,changeOpening,draftOf,emptyFloor,extent,fillGap,moveFloor,noteText,removeItem,snap} from './planDraft';

const wall=(a,b,t=.2)=>({a,b,t});
const room=()=>({...emptyFloor('p0','Primer piso',null),walls:[wall([0,0],[6,0]),wall([6,0],[6,4]),wall([6,4],[0,4]),wall([0,4],[0,0])]});
const base=floors=>({floors,kind:'dwg',file:'a.dwg',project:'Casa',heights:HEIGHTS,roof:{kind:'flat'},confirmed:{},scaleConfirmed:true,north:NaN});

test('openings stay inside their wall and never overlap',()=>{
  const {floor,index}=addOpening(room(),'door',[.1,0],.2);
  expect(floor.openings[index]).toMatchObject({kind:'door',p:[.4,0],width:.8,wall:0,swing:'single'});
  expect(addOpening(floor,'window',[.9,0],.2).error).toMatch(/no cabe/);
  expect(addOpening(floor,'window',[3,2],.2).error).toMatch(/Toca un muro/);
  expect(changeOpening(floor,0,{width:7})).toBeNull();
  const window=changeOpening({...floor,openings:[{...floor.openings[0],head:2}]},0,{kind:'window'}).openings[0];
  expect(window.swing).toBeUndefined();expect(window.head).toBeUndefined();
});

test('removing a wall takes its openings and renumbers the rest',()=>{
  let floor=addOpening(room(),'door',[3,0],.2).floor;floor=addOpening(floor,'window',[6,2],.2).floor;
  const next=removeItem(floor,{type:'wall',index:0});
  expect(next.walls).toHaveLength(3);expect(next.openings).toHaveLength(1);expect(next.openings[0]).toMatchObject({kind:'window',wall:0});
});

test('a gap becomes a wall or an opening as wide as the gap',()=>{
  const floor={...room(),gaps:[{a:[1,2],b:[1.95,2],t:.1}]};
  expect(fillGap(floor,0,'wall').openings).toHaveLength(0);
  const next=fillGap(floor,0,'door');
  expect(next.gaps).toHaveLength(0);expect(next.openings[0]).toMatchObject({p:[1.475,2],width:.95,wall:4});
});

test('a known measure scales the sketch and its tracing, not the wall thickness',()=>{
  const floor={...room(),image:{url:'x',w:100,h:100,scale:.1,x:0,y:0,known:null}};
  const next=calibrate(floor,[0,0],[6,0],3);
  expect(next.walls[0]).toEqual({a:[0,0],b:[3,0],t:.2});expect(next.image).toMatchObject({scale:.05,known:3});
  expect(extent(room()).map(v=>+v.toFixed(6))).toEqual([6.2,4.2]);
});

test('new walls snap to ends and to square directions',()=>{
  expect(snap(room(),[.1,.1],null,.2)).toEqual([0,0]);
  expect(snap(room(),[2.05,2.5],[2,1],.2)).toEqual([2,2.5]);
  expect(snap(room(),[2.05,3.95],[2,1],.2)).toEqual([2,4]);
});

test('moving a floor carries its background',()=>{
  const next=moveFloor({...room(),background:[0,0,1000,0]},1,-.5);
  expect(next.walls[0].a).toEqual([1,-.5]);expect(next.background).toEqual([1000,-500,2000,-500]);
});

test('the draft sends only what applies and only what was confirmed',()=>{
  const draft=draftOf({...base([room(),{...room(),name:'Fuera',use:false}]),confirmed:{heights:true,stairs:true,alignment:true,thickness:true}});
  expect(draft).toMatchObject({schema:'plan-draft/v1',scale_confirmed:true,confirmed:['heights'],heights:{clear:2.4,slab:.15},roof:{kind:'flat'}});
  expect(draft.levels.map(l=>l.name)).toEqual(['Primer piso']);expect(draft.north_deg).toBeUndefined();
  expect(noteText({code:'elementos_no_leidos',detail:['XREF ejes']})).toBe('No se leyeron: referencia externa ejes.');
});
