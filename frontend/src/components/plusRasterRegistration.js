// Local, experimental similarity registration. No File, network, storage,
// map, CRS, imagery metadata, source identity or site truth is consulted.
// Both coordinate systems have X right and Y down; positive angles are
// clockwise on screen. Only the first TWO anchors determine the transform.
import {polygonRasterScope} from './plusPolygonScenarioModel';

const KEYS=['imageWidthPx','imageHeightPx','parcel','localPointsM','imagePointsPx','tolerancePx'];
const POLYGON_KEYS=['imageWidthPx','imageHeightPx','parcelVerticesM','footprintVerticesM','localPointsM','imagePointsPx','tolerancePx'];
const RECT_KEYS=['x','y','width','depth'];
const TRANSFORM_KEYS=['a','b','c','d','e','f','scalePxPerM','rotationDeg'];

export const PLUS_RASTER_LIMITS=Object.freeze({
  maxSidePx:4096,maxPixels:16777216,minTolerancePx:.25,maxTolerancePx:50,
  minScalePxPerM:.001,maxScalePxPerM:100000,
});
export const PLUS_RASTER_LIMITATIONS=Object.freeze([
  'Registro visual experimental entre metros locales declarados y píxeles de la imagen seleccionada; no es una georreferenciación, levantamiento ni identificación del terreno.',
  'Dos puntos determinan una similitud directa (traslación, rotación y escala uniforme); el tercer punto independiente sólo comprueba un residual local. No se ajusta con el tercero ni se admiten reflejos.',
  'No se detectan linderos, calles, norte, CRS, ortorrectificación, perspectiva, escala real de la imagen ni vigencia de la fuente.',
  'Los tres controles son decisiones explícitas del operador y su compatibilidad no prueba que sean puntos reales correspondientes, ni valida el resto de la imagen.',
  'No es diseño, permiso, aprobación técnica, catastral o normativa. La imagen no se analiza ni se modifica mediante esta función.',
]);

const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&
  [Object.prototype,null].includes(Object.getPrototypeOf(v))&&
  Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const finite=n=>typeof n==='number'&&Number.isFinite(n);
const point=p=>Array.isArray(p)&&p.length===2&&finite(p[0])&&finite(p[1]);
const points=p=>Array.isArray(p)&&p.length===3&&[0,1,2].every(i=>point(p[i]));
const cleanZero=v=>Object.is(v,-0)?0:v;
const inside=(p,width,height)=>p[0]>=0&&p[0]<=width&&p[1]>=0&&p[1]<=height;
const diff=(a,b)=>[b[0]-a[0],b[1]-a[1]];
const len=v=>Math.hypot(v[0],v[1]);
const cross=(a,b)=>a[0]*b[1]-a[1]*b[0];
const corners=r=>[[r.x,r.y],[r.x+r.width,r.y],[r.x+r.width,r.y+r.depth],[r.x,r.y+r.depth]];
const validRect=r=>exact(r,RECT_KEYS)&&RECT_KEYS.every(k=>finite(r[k]))&&
  r.x>=0&&r.y>=0&&r.width>0&&r.depth>0&&r.x+r.width>r.x&&r.y+r.depth>r.y&&
  r.x<=10000&&r.y<=10000&&r.width<=10000&&r.depth<=10000;
const project=(p,t)=>[cleanZero(t.a*p[0]+t.c*p[1]+t.e),cleanZero(t.b*p[0]+t.d*p[1]+t.f)];

function triangle(p){
  const ab=diff(p[0],p[1]),ac=diff(p[0],p[2]),bc=diff(p[1],p[2]);
  const baseline=len(ab),longest=Math.max(baseline,len(ac),len(bc));
  const signed=cross(ab,ac);
  return {ab,baseline,longest,signed,height:baseline>0?Math.abs(signed)/baseline:0};
}

/** Exact explicit inputs. Malformed data throws; incompatible geometry gives
 * a blocked diagnostic and NEVER a usable transform or projected parcel. */
export function registerPlusContext(input){
  if(!exact(input,KEYS))throw new Error('Se requieren exactamente la imagen, parcela y tres controles explícitos.');
  const {parcel}=input;
  if(!validRect(parcel)||parcel.x!==0||parcel.y!==0||parcel.width<.001||parcel.depth<.001)
    throw new Error('Se requiere la parcela rectangular local de origen (0,0).');
  return registerSimilarity(input,parcel.width,parcel.depth,p=>inside(p,parcel.width,parcel.depth),corners(parcel));
}

/** Existing explicit parcel and accepted footprint, not a fitted/estimated site. */
export function registerPlusPolygonContext(input){
  if(!exact(input,POLYGON_KEYS))throw new Error('Se requieren exactamente la imagen, los dos polígonos y tres controles explícitos.');
  const {parcelVerticesM,footprintVerticesM}=input;
  const scope=polygonRasterScope(parcelVerticesM,footprintVerticesM);
  return registerSimilarity(input,scope.width,scope.depth,scope.contains,parcelVerticesM,footprintVerticesM);
}

function registerSimilarity(input,width,depth,contains,parcelVertices,footprintVertices=null){
  const {imageWidthPx:W,imageHeightPx:H,localPointsM,imagePointsPx,tolerancePx}=input;
  const lim=PLUS_RASTER_LIMITS;
  if(!Number.isSafeInteger(W)||!Number.isSafeInteger(H)||W<1||H<1||
     W>lim.maxSidePx||H>lim.maxSidePx||W*H>lim.maxPixels)
    throw new Error('Dimensiones de imagen fuera del límite explícito.');
  if(!points(localPointsM)||!points(imagePointsPx))
    throw new Error('Se requieren exactamente tres pares de coordenadas numéricas finitas.');
  if(!finite(tolerancePx)||tolerancePx<lim.minTolerancePx||tolerancePx>lim.maxTolerancePx)
    throw new Error('Declara una tolerancia entre 0,25 y 50 píxeles naturales.');
  const result=(reason,residualPx=null,transform=null,parcelPolygonPx=null,footprintPolygonPx=null)=>({
    status:reason===null?'registration_ready':'blocked',reason,residualPx,tolerancePx,transform,parcelPolygonPx,
    ...(footprintVertices===null?{}:{footprintPolygonPx}),
    limitations:[...PLUS_RASTER_LIMITATIONS,...(footprintVertices===null?[]:['Sólo se proyectan los vértices de parcela y huella expresamente declaradas; ningún control puede caer fuera del polígono local ni se ajustan o recortan sus límites.'])],
  });
  if(!localPointsM.every(contains)||
     !imagePointsPx.every(p=>inside(p,W,H)))
    return result('control_outside_bounds');

  const local=triangle(localPointsM),image=triangle(imagePointsPx);
  // A long baseline and an independently displaced control are prerequisites,
  // not fitted outcomes. Their tests are scale-relative on each domain.
  if(local.baseline<Math.max(.001,.02*Math.hypot(width,depth)))
    return result('local_baseline_too_short');
  if(image.baseline<Math.max(4,.005*Math.hypot(W,H)))
    return result('image_baseline_too_short');
  if(local.height<.03*local.longest)return result('local_third_near_collinear');
  if(image.height<.03*image.longest)return result('image_third_near_collinear');
  if(Math.sign(local.signed)!==Math.sign(image.signed))return result('reflection_not_supported');

  const [dx,dy]=local.ab,[vx,vy]=image.ab;
  const denom=dx*dx+dy*dy;
  const a=cleanZero((dx*vx+dy*vy)/denom),b=cleanZero((dx*vy-dy*vx)/denom);
  const c=cleanZero(-b),d=a;
  const [x0,y0]=localPointsM[0],[u0,v0]=imagePointsPx[0];
  const e=cleanZero(u0-a*x0-c*y0),f=cleanZero(v0-b*x0-d*y0);
  const scalePxPerM=Math.hypot(a,b),rotationDeg=cleanZero(Math.atan2(b,a)*180/Math.PI);
  const t={a,b,c,d,e,f,scalePxPerM,rotationDeg};
  if(!Object.values(t).every(finite)||scalePxPerM<lim.minScalePxPerM||scalePxPerM>lim.maxScalePxPerM)
    return result('scale_out_of_range');

  // Never use imagePointsPx[2] to calculate a transform coefficient.
  const predicted=project(localPointsM[2],t);
  const residualPx=len(diff(predicted,imagePointsPx[2]));
  if(!finite(residualPx))return result('nonfinite_transform');
  if(tolerancePx>Math.min(.1*image.baseline,.5*image.height,.5*local.height*scalePxPerM))
    return result('tolerance_too_large_for_controls',residualPx);
  if(residualPx>tolerancePx)return result('third_control_residual_exceeds_tolerance',residualPx);

  const poly=parcelVertices.map(p=>project(p,t)),foot=footprintVertices===null?null:footprintVertices.map(p=>project(p,t));
  if(!poly.every(point)||(foot!==null&&!foot.every(point)))return result('nonfinite_transform',residualPx);
  // Entire conceptual parcel must be in the selected raster. This epsilon is
  // solely for binary floating arithmetic at an exact boundary, not the
  // user tolerance and not a clipping/relocation allowance.
  const epsilon=1e-9*Math.max(W,H);
  const within=p=>p[0]>=-epsilon&&p[0]<=W+epsilon&&p[1]>=-epsilon&&p[1]<=H+epsilon;
  if(!poly.every(within))
    return result('parcel_outside_image',residualPx);
  if(foot!==null&&!foot.every(within))return result('footprint_outside_image',residualPx);
  return result(null,residualPx,t,poly,foot);
}

/** Map an existing local conceptual rectangle after successful registration.
 * Does not assign a parcel, infer geometry, or authenticate the result object.
 * Reject out-of-scope rectangles rather than extending the conceptual overlay. */
export function projectPlusRect(rect,registration){
  const t=registration?.transform,parcel=registration?.parcelPolygonPx;
  if(!validRect(rect)||registration?.status!=='registration_ready'||registration.reason!==null||Object.hasOwn(registration,'footprintPolygonPx')||
     !exact(t,TRANSFORM_KEYS)||!Object.values(t).every(finite)||t.a!==t.d||t.c!==-t.b||
     t.scalePxPerM!==Math.hypot(t.a,t.b)||t.scalePxPerM<PLUS_RASTER_LIMITS.minScalePxPerM||
     t.scalePxPerM>PLUS_RASTER_LIMITS.maxScalePxPerM||
     !Array.isArray(parcel)||parcel.length!==4||![0,1,2,3].every(i=>point(parcel[i])))
    throw new Error('No hay un registro visual listo para proyectar el rectángulo.');
  const poly=corners(rect).map(p=>project(p,t));
  const edges=parcel.map((p,i)=>diff(p,parcel[(i+1)%4]));
  // Direct similarity leaves the ordered local parcel corners with positive
  // cross product in the chosen down-axis convention. Tiny roundoff of
  // boundary positions is not an allowance to place new geometry outside.
  const maxEdge=Math.max(...edges.map(len));
  const epsilon=1e-9*maxEdge;
  if(!(maxEdge>0)||!edges.every((edge,i)=>cross(edge,edges[(i+1)%4])>0)||
     !poly.every(p=>point(p)&&parcel.every((v,i)=>cross(edges[i],diff(v,p))>=-epsilon*len(edges[i]))))
    throw new Error('Rectángulo fuera de la parcela conceptual registrada.');
  return poly;
}
