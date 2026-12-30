import {readFile,sha256Bytes} from './dossierModel';
export const RASTER_MAX=5*1024*1024,DIM_MAX=4096;
const need=(v,m='Imagen no admitida o dimensiones no verificables.')=>{if(!v)throw new Error(m);};
const PNG=[137,80,78,71,13,10,26,10],ascii=b=>Array.from(b,x=>String.fromCharCode(x)).join('');
function dimensions(width,height,mime){
 need(Number.isInteger(width)&&width>0&&width<=DIM_MAX&&Number.isInteger(height)&&height>0&&height<=DIM_MAX,'Dimensiones fuera del límite de 4096 × 4096 píxeles.');
 return {width,height,mime};
}
// Inspect the actual encoded dimensions before asking the browser decoder to
// allocate pixels. Only single-frame PNG and ordinary baseline/progressive JPEG.
export function rasterHeader(bytes,declaredType){
 need(bytes instanceof Uint8Array&&bytes.length>=24&&bytes.length<=RASTER_MAX);
 const d=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
 if(PNG.every((v,i)=>bytes[i]===v)){
  need(!declaredType||declaredType==='image/png');need(d.getUint32(8)===13&&ascii(bytes.subarray(12,16))==='IHDR');
  const info=dimensions(d.getUint32(16),d.getUint32(20),'image/png');let off=8,data=false,ended=false;
  while(off+12<=bytes.length){const len=d.getUint32(off),kind=ascii(bytes.subarray(off+4,off+8));need(len<=bytes.length-off-12&&/^[A-Za-z]{4}$/.test(kind)&&kind!=='acTL'&&kind!=='fcTL'&&kind!=='fdAT');
   if(kind==='IHDR')need(off===8&&len===13);if(kind==='IDAT')data=true;
   off+=12+len;
   if(kind==='IEND'){need(len===0&&off===bytes.length);ended=true;break;}
  }
  need(ended&&data);return info;
 }
 need(bytes[0]===0xff&&bytes[1]===0xd8&&(!declaredType||declaredType==='image/jpeg'));let off=2,info=null,scan=false;
 while(off<bytes.length){need(bytes[off++]===0xff);while(bytes[off]===0xff)off++;const marker=bytes[off++];need(marker!==0&&marker!==0xd8&&marker!==0xd9&&off+2<=bytes.length);
  const len=d.getUint16(off);need(len>=2&&off+len<=bytes.length);
  if([0xc0,0xc1,0xc2].includes(marker)){need(!info&&len>=8&&bytes[off+2]===8);info=dimensions(d.getUint16(off+5),d.getUint16(off+3),'image/jpeg');}
  else if([0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf].includes(marker))need(false);
  if(marker===0xda){scan=true;break;}off+=len;
 }
 need(info&&scan&&bytes[bytes.length-2]===0xff&&bytes[bytes.length-1]===0xd9);return info;
}
export async function decodeAuthorizedRaster(file,current){
 need(typeof current==='function'&&current(),'Se requiere permiso explícito vigente.');
 need(file instanceof File&&file.size>0&&file.size<=RASTER_MAX&&/\.(png|jpe?g)$/i.test(file.name)&&(!file.type||['image/png','image/jpeg'].includes(file.type)),'Selecciona un único PNG o JPEG de hasta 5 MiB.');
 const bytes=new Uint8Array(await readFile(file));need(current()&&bytes.length===file.size,'La selección o el permiso ya no están vigentes.');
 const info=rasterHeader(bytes,file.type);
 need((info.mime==='image/png')===/\.png$/i.test(file.name),'La extensión no coincide con el formato real.');
 const sha=await sha256Bytes(bytes);need(current(),'La selección o el permiso ya no están vigentes.');
 need(typeof createImageBitmap==='function','El navegador no admite la decodificación local acotada de imágenes.');
 const bitmap=await createImageBitmap(new Blob([bytes],{type:info.mime}),{imageOrientation:'none'});
 try{need(current()&&bitmap.width===info.width&&bitmap.height===info.height&&bitmap.width<=DIM_MAX&&bitmap.height<=DIM_MAX,'La imagen decodificada no coincide con las dimensiones declaradas o el permiso vigente.');return {...info,bytes:file.size,sha,bitmap};}
 catch(e){bitmap.close();throw e;}
}
