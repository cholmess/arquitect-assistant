import {registerPlusContext,projectPlusRect,PLUS_RASTER_LIMITS} from './plusRasterRegistration';

const parcel={x:0,y:0,width:100,depth:60};
const local=[[0,0],[100,0],[20,50]];
const map=(s,deg,e,f)=>p=>{
 const r=deg*Math.PI/180,a=s*Math.cos(r),b=s*Math.sin(r);
 return [a*p[0]-b*p[1]+e,b*p[0]+a*p[1]+f];
};
const input=(overrides={})=>({
 imageWidthPx:1000,imageHeightPx:800,parcel:{...parcel},
 localPointsM:local.map(p=>[...p]),imagePointsPx:local.map(map(6,20,200,100)),
 tolerancePx:2,...overrides,
});
const expectBlocked=(r,reason)=>{
 expect(r.status).toBe('blocked');expect(r.reason).toBe(reason);
 expect(r.transform).toBeNull();expect(r.parcelPolygonPx).toBeNull();
};
function closePoint(a,b){expect(a[0]).toBeCloseTo(b[0],8);expect(a[1]).toBeCloseTo(b[1],8);}

test('direct two-anchor uniform local metre to raster px mapping, clockwise down axes',()=>{
 const v=input(),before=JSON.stringify(v),r=registerPlusContext(v);
 expect(r.status).toBe('registration_ready');expect(r.reason).toBeNull();
 expect(r.transform.scalePxPerM).toBeCloseTo(6,12);
 expect(r.transform.rotationDeg).toBeCloseTo(20,12);
 expect(r.residualPx).toBeCloseTo(0,10);
 expect(r.transform.c).toBe(-r.transform.b);expect(r.transform.d).toBe(r.transform.a);
 expect(r.parcelPolygonPx).toHaveLength(4);
 const project=map(6,20,200,100);
 [[0,0],[100,0],[100,60],[0,60]].forEach((p,i)=>closePoint(r.parcelPolygonPx[i],project(p)));
 const rect={x:10,y:15,width:30,depth:10};
 [[10,15],[40,15],[40,25],[10,25]].forEach((p,i)=>closePoint(projectPlusRect(rect,r)[i],project(p)));
 expect(JSON.stringify(v)).toBe(before);
 expect(registerPlusContext(v)).toEqual(r);
 expect(r.limitations.join(' ')).toMatch(/no es una georreferenciación/);
});

test('independent third control does not participate in fitting; residual at tolerance admitted',()=>{
 const v=input({imagePointsPx:[[100,100],[600,100],[200,350]],tolerancePx:2});
 const r=registerPlusContext(v);
 const noisy=input({imagePointsPx:[[100,100],[600,100],[202,350]],tolerancePx:2});
 const r2=registerPlusContext(noisy);
 expect(r2.status).toBe('registration_ready');
 expect(r2.residualPx).toBe(2);
 expect(r2.transform).toEqual(r.transform);
 expect(r2.parcelPolygonPx).toEqual(r.parcelPolygonPx);
 noisy.imagePointsPx[2]=[202.001,350];
 const failed=registerPlusContext(noisy);
 expectBlocked(failed,'third_control_residual_exceeds_tolerance');
 expect(failed.residualPx).toBeGreaterThan(2);
 expect(()=>projectPlusRect(parcel,failed)).toThrow();
});

test('180-degree rotated context is supported, reflection is not',()=>{
 const rotated=input({imagePointsPx:local.map(map(4,180,700,500))});
 const r=registerPlusContext(rotated);
 expect(r.status).toBe('registration_ready');
 expect(Math.abs(r.transform.rotationDeg)).toBeCloseTo(180);
 const reflected=input({imagePointsPx:local.map(([x,y])=>[100+5*x,500-5*y])});
 expectBlocked(registerPlusContext(reflected),'reflection_not_supported');
});

test('nonuniform scale/shear cannot pass independent third residual',()=>{
 expectBlocked(registerPlusContext(input({imagePointsPx:[[100,100],[600,100],[220,400]]})),
  'third_control_residual_exceeds_tolerance');
});

test.each([
 ['control_outside_bounds',{localPointsM:[[-1,0],[100,0],[20,50]]}],
 ['control_outside_bounds',{imagePointsPx:[[0,0],[1001,0],[30,100]]}],
 ['local_baseline_too_short',{localPointsM:[[0,0],[0,0],[20,50]]}],
 ['local_baseline_too_short',{localPointsM:[[0,0],[1,0],[20,50]]}],
 ['image_baseline_too_short',{imagePointsPx:[[100,100],[100,100],[200,350]]}],
 ['image_baseline_too_short',{imagePointsPx:[[100,100],[104,100],[200,350]]}],
 ['local_third_near_collinear',{localPointsM:[[0,0],[100,0],[30,1]]}],
 ['image_third_near_collinear',{imagePointsPx:[[100,100],[600,100],[200,102]]}],
 ['tolerance_too_large_for_controls',{imagePointsPx:[[100,100],[200,100],[120,150]],tolerancePx:11}],
 ['tolerance_too_large_for_controls',{imagePointsPx:[[100,100],[600,100],[200,118]],tolerancePx:10}],
 ['parcel_outside_image',{localPointsM:[[1,1],[25,1],[10,15]],imagePointsPx:[[100,100],[700,100],[325,450]]}],
])('blocks %s, no usable transform', (reason,overrides)=>{
 expectBlocked(registerPlusContext(input(overrides)),reason);
});

test('rejects extreme scales before output, even if finite controls',()=>{
 const tiny={x:0,y:0,width:.001,depth:.001};
 expectBlocked(registerPlusContext(input({parcel:tiny,localPointsM:[[0,0],[.001,0],[.0003,.001]],
    imagePointsPx:[[100,100],[600,100],[250,600]]})),'scale_out_of_range');
 const huge={x:0,y:0,width:10000,depth:10000};
 expectBlocked(registerPlusContext(input({parcel:huge,localPointsM:[[0,0],[10000,0],[3000,10000]],
    imageWidthPx:100,imageHeightPx:100,imagePointsPx:[[10,10],[18,10],[12.4,18]],tolerancePx:.25})),'scale_out_of_range');
});

test('exact raster edge admitted without cropping; user tolerance never excuses outside parcel',()=>{
 const v=input({parcel:{x:0,y:0,width:100,depth:80},localPointsM:[[0,0],[100,0],[10,40]],
  imagePointsPx:[[0,0],[1000,0],[100,400]],imageWidthPx:1000,imageHeightPx:800,tolerancePx:20});
 const r=registerPlusContext(v);
 expect(r.status).toBe('registration_ready');
 expect(r.parcelPolygonPx).toEqual([[0,0],[1000,0],[1000,800],[0,800]]);
 expect(projectPlusRect(v.parcel,r)).toEqual(r.parcelPolygonPx);
 expect(()=>projectPlusRect({x:99,y:0,width:2,depth:1},r)).toThrow(/fuera/);
 // Two anchors slightly inside, exact matching third, but the extrapolated
 // parcel protrudes by a pixel. Tolerance=20 cannot permit clipping.
 const cropped={...v,localPointsM:[[1,0],[99,0],[10,40]],
  imagePointsPx:[[9,0],[989,0],[99,400]]};
 expectBlocked(registerPlusContext(cropped),'parcel_outside_image');
});

test.each([
 {imageWidthPx:4097},{imageHeightPx:0},{imageWidthPx:100.5},{imageWidthPx:'1000'},
 {imageWidthPx:true},{tolerancePx:0},{tolerancePx:50.01},{tolerancePx:Infinity},
 {tolerancePx:'2'},{tolerancePx:false},
 {parcel:{x:1,y:0,width:100,depth:60}},{parcel:{x:0,y:0,width:0,depth:60}},
 {parcel:{x:0,y:0,width:10001,depth:60}},{parcel:{...parcel,map:'unsupported'}},
 {localPointsM:[[0,0],[1,1]]},{localPointsM:[[0,0],[1,1],[NaN,2]]},
 {imagePointsPx:[[0,0],[1,1],[2,3,4]]},{imagePointsPx:[[0,0],[1,1],[false,1]]},
 {localPointsM:Array(3)},{reflection:true},{imagePointsPx:null},
])('malformed or oversized input throws',overrides=>{
 expect(()=>registerPlusContext(input(overrides))).toThrow();
});

test('all required input keys explicit and no byte, network or storage dependency',()=>{
 const v=input();delete v.tolerancePx;
 expect(()=>registerPlusContext(v)).toThrow();
 expect(()=>registerPlusContext({...input(),image:new Uint8Array([1,2])})).toThrow();
 expect(PLUS_RASTER_LIMITS.maxSidePx).toBe(4096);
 expect(PLUS_RASTER_LIMITS.maxPixels).toBe(16777216);
});

test('deterministic randomized rigid scale/rotation/translation tests and wrong independent control',()=>{
 // Fixed LCG, chosen parcel always inside a 1200 px image.
 let seed=73405;
 const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/2**32);
 for(let i=0;i<100;i++){
  const s=1+random()*3,deg=-180+360*random();
  const base=map(s,deg,600,600);
  const v=input({imageWidthPx:1200,imageHeightPx:1200,imagePointsPx:local.map(base),tolerancePx:.5});
  const r=registerPlusContext(v);
  expect(r.status).toBe('registration_ready');
  expect(r.transform.scalePxPerM).toBeCloseTo(s,10);
  expect(r.residualPx).toBeLessThan(1e-9);
  r.parcelPolygonPx.forEach((p,j)=>closePoint(p,[[0,0],[100,0],[100,60],[0,60]].map(base)[j]));
  const wrong=v.imagePointsPx.map(p=>[...p]);wrong[2][0]+=.6;
  expectBlocked(registerPlusContext({...v,imagePointsPx:wrong}),'third_control_residual_exceeds_tolerance');
 }
});
