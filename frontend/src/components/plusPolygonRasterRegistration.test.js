import {registerPlusPolygonContext} from './plusRasterRegistration';
import {polygonRasterControlNumber} from './plusPolygonScenarioModel';

const map=(s,deg,e,f)=>p=>{const r=deg*Math.PI/180,a=s*Math.cos(r),b=s*Math.sin(r);return [a*p[0]-b*p[1]+e,b*p[0]+a*p[1]+f]};
const land=[[-10,-10],[30,-10],[30,5],[5,5],[5,30],[-10,30]];
const foot=[[-5,-5],[15,-5],[15,0],[0,0],[0,15],[-5,15]];
const local=[[-10,-10],[30,-10],[-10,30]];
const input=(overrides={})=>({imageWidthPx:500,imageHeightPx:500,parcelVerticesM:land,footprintVerticesM:foot,
 localPointsM:local,imagePointsPx:local.map(map(4,25,240,100)),tolerancePx:1,...overrides});
const blocked=(r,reason)=>{expect(r.status).toBe('blocked');expect(r.reason).toBe(reason);expect(r.transform).toBeNull();expect(r.parcelPolygonPx).toBeNull();expect(r.footprintPolygonPx).toBeNull();};
function near(a,b){expect(a[0]).toBeCloseTo(b[0],8);expect(a[1]).toBeCloseTo(b[1],8);}

test('concave parcel and concave accepted footprint, signed coordinates, exact translation rotation positive scale',()=>{
 const v=input(),before=JSON.stringify(v),r=registerPlusPolygonContext(v),project=map(4,25,240,100);
 expect(r.status).toBe('registration_ready');expect(r.transform.scalePxPerM).toBeCloseTo(4,12);
 expect(r.transform.rotationDeg).toBeCloseTo(25,12);expect(r.residualPx).toBeLessThan(1e-8);
 r.parcelPolygonPx.forEach((p,i)=>near(p,project(land[i])));r.footprintPolygonPx.forEach((p,i)=>near(p,project(foot[i])));
 expect(JSON.stringify(v)).toBe(before);expect(registerPlusPolygonContext(v)).toEqual(r);
 const reverse=registerPlusPolygonContext(input({parcelVerticesM:[...land].reverse(),footprintVerticesM:[...foot].reverse()}));
 expect(reverse.transform).toEqual(r.transform);expect(reverse.parcelPolygonPx).toEqual([...r.parcelPolygonPx].reverse());
});

test('rotated triangle fits actual image even if an unused bounding rectangle corner is cropped',()=>{
 const parcelVerticesM=[[0,0],[10,0],[0,10]],footprintVerticesM=[[1,1],[3,1],[1,3]],localPointsM=parcelVerticesM;
 const project=map(10,45,80,10);
 expect(project([10,10])[1]).toBeGreaterThan(100);
 const r=registerPlusPolygonContext(input({imageWidthPx:200,imageHeightPx:100,parcelVerticesM,footprintVerticesM,localPointsM,imagePointsPx:localPointsM.map(project),tolerancePx:.5}));
 expect(r.status).toBe('registration_ready');expect(r.parcelPolygonPx).toHaveLength(3);expect(r.footprintPolygonPx).toHaveLength(3);
});

test('local control in outside concavity blocked, exact edge and vertex admitted without fuzzy bbox tolerance',()=>{
 let controls=[[-10,-10],[30,-10],[20,20]];
 blocked(registerPlusPolygonContext(input({localPointsM:controls,imagePointsPx:controls.map(map(4,25,240,100))})),'control_outside_bounds');
 controls=[[-10,-10],[30,-10],[5,20]];
 expect(registerPlusPolygonContext(input({localPointsM:controls,imagePointsPx:controls.map(map(4,25,240,100))})).status).toBe('registration_ready');
 controls=[[-10,-10],[30,-10],[5.000000000001,20]];
 blocked(registerPlusPolygonContext(input({localPointsM:controls,imagePointsPx:controls.map(map(4,25,240,100))})),'control_outside_bounds');
 const triangle=[[0,0],[10,0],[0,10]],f=[[1,1],[2,1],[1,2]],p=[[0,0],[10,0],[4.125,5.875]];
 const project=map(10,0,30,30),v=input({parcelVerticesM:triangle,footprintVerticesM:f,localPointsM:p,imagePointsPx:p.map(project)});
 expect(registerPlusPolygonContext(v).status).toBe('registration_ready');
 p[2]=[4.125,5.875000000001];blocked(registerPlusPolygonContext({...v,imagePointsPx:p.map(project)}),'control_outside_bounds');
});

test('both polygon outputs null for crop, reflection, independent third residual, and excessive tolerance',()=>{
 const controls=[[-5,-5],[20,-5],[-5,20]];
 blocked(registerPlusPolygonContext(input({localPointsM:controls,imagePointsPx:controls.map(map(8,0,40,40)),tolerancePx:2})),'parcel_outside_image');
 blocked(registerPlusPolygonContext(input({imagePointsPx:local.map(([x,y])=>[100+4*x,300-4*y])})),'reflection_not_supported');
 const v=input(),r=registerPlusPolygonContext(v),noisy=v.imagePointsPx.map(p=>[...p]);noisy[2][0]+=.5;
 const ok=registerPlusPolygonContext({...v,imagePointsPx:noisy});expect(ok.transform).toEqual(r.transform);
 expect(ok.parcelPolygonPx).toEqual(r.parcelPolygonPx);expect(ok.footprintPolygonPx).toEqual(r.footprintPolygonPx);
 noisy[2][0]+=1;blocked(registerPlusPolygonContext({...v,imagePointsPx:noisy}),'third_control_residual_exceeds_tolerance');
 blocked(registerPlusPolygonContext({...v,tolerancePx:50}),'tolerance_too_large_for_controls');
});

test.each([
 {parcelVerticesM:[[0,0],[3,3],[0,3],[3,0]]},{parcelVerticesM:[...land,land[0]]},
 {parcelVerticesM:Array(3)},{parcelVerticesM:Array.from({length:101},(_,i)=>[i,0])},
 {parcelVerticesM:[[-10,-10],[30.0001,-10],[30,5],[5,5],[5,30],[-10,30]]},
 {parcelVerticesM:[[0,0],[1,1],[2,2]]},{parcelVerticesM:[[0,0],[10001,0],[0,1]]},
 {footprintVerticesM:[[0,0],[10,0],[10,10],[0,10]]}, // protrudes in notch
 {footprintVerticesM:[[0,0],[15,0],[0,15]]}, // endpoints inside, edge crosses notch
 {footprintVerticesM:[[-10,-10],[0,-10],[0,0]]}, // touching
 {footprintVerticesM:null},{localPointsM:[[0,0],[1,1],[NaN,0]]},{imageWidthPx:4097},
 {imagePointsPx:[[1,2],[3,4],[true,6]]},{tolerancePx:0},{crs:'EPSG:4326'},
])('malformed or non-contained declared geometry rejects, not repaired',patch=>{
 expect(()=>registerPlusPolygonContext(input(patch))).toThrow();
});

test('typed control precision alias rejected rather than moved onto parcel boundary',()=>{
 expect(polygonRasterControlNumber('5.000')).toBe(5);
 expect(polygonRasterControlNumber('-0.000001')).toBe(-.000001);
 expect(()=>polygonRasterControlNumber('5.000000000000000000001')).toThrow(/precisión/);
 expect(()=>polygonRasterControlNumber('10000.00000000000001')).toThrow(/precisión/);
});

test('deterministic randomized rotations preserve all supplied vertices and block third drift',()=>{
 let seed=90;const rnd=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/2**32);
 for(let i=0;i<70;i++){
  const project=map(2+rnd()*2,360*rnd()-180,250,250);
  const v=input({imagePointsPx:local.map(project),tolerancePx:.5}),r=registerPlusPolygonContext(v);
  expect(r.status).toBe('registration_ready');r.parcelPolygonPx.forEach((p,j)=>near(p,project(land[j])));r.footprintPolygonPx.forEach((p,j)=>near(p,project(foot[j])));
  const wrong=v.imagePointsPx.map(p=>[...p]);wrong[2][0]+=.75;
  blocked(registerPlusPolygonContext({...v,imagePointsPx:wrong}),'third_control_residual_exceeds_tolerance');
 }
});
