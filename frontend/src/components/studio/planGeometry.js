// Reads back the package that the plan compiler produced, in the browser.
// Nothing here creates or corrects geometry: it only shows what the DXF holds.
export const PAPERS={A3:[420,297],A2:[594,420],A1:[841,594]};
const MAX_ENTRY=48*1024*1024;

export async function readZipEntries(buffer,wanted=()=>true){
  const view=new DataView(buffer),bytes=new Uint8Array(buffer);
  let end=bytes.length-22;
  while(end>=0&&view.getUint32(end,true)!==0x06054b50)end--;
  if(end<0)throw new Error('El paquete no es un ZIP legible.');
  const total=view.getUint16(end+10,true),out=new Map();
  let at=view.getUint32(end+16,true);
  for(let i=0;i<total;i++){
    if(view.getUint32(at,true)!==0x02014b50)throw new Error('Índice ZIP inválido.');
    const method=view.getUint16(at+10,true),packed=view.getUint32(at+20,true),size=view.getUint32(at+24,true);
    const nameLength=view.getUint16(at+28,true),skip=view.getUint16(at+30,true)+view.getUint16(at+32,true),local=view.getUint32(at+42,true);
    const name=new TextDecoder().decode(bytes.subarray(at+46,at+46+nameLength));
    at+=46+nameLength+skip;
    if(!wanted(name))continue;
    if(size>MAX_ENTRY)throw new Error('Archivo demasiado grande para la vista previa.');
    const start=local+30+view.getUint16(local+26,true)+view.getUint16(local+28,true),data=bytes.subarray(start,start+packed);
    if(method===0)out.set(name,data);
    else if(method===8)out.set(name,new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer()));
    else throw new Error('Compresión ZIP no compatible.');
  }
  return out;
}

export function parsePlanDxf(text){
  const rows=text.split(/\r?\n/),layers={},labels=[];
  let section='',entity=null,other=0;
  const close=()=>{
    if(!entity||section!=='ENTITIES'||entity[67]==='1')return;
    const n=code=>Number(entity[code]);
    if(entity.type==='LINE')(layers[entity[8]]||(layers[entity[8]]=[])).push([n(10),n(20),n(11),n(21)]);
    else if(entity.type==='TEXT')labels.push([entity[1],entity[11]===undefined?n(10):n(11),entity[21]===undefined?n(20):n(21),n(40)]);
    else other++;
  };
  for(let i=0;i+1<rows.length;i+=2){
    const code=rows[i].trim(),value=rows[i+1];
    if(code==='0'){
      close();entity={type:value.trim()};
      if(entity.type==='ENDSEC'){section='';entity=null;}
    }else if(code==='2'&&entity?.type==='SECTION'){section=value.trim();entity=null;}
    else if(entity&&!(code in entity))entity[code]=code==='1'?value:value.trim();
  }
  return {layers,labels,other};
}

export async function readPlanPackage(blob){
  const files=await readZipEntries(await blob.arrayBuffer(),n=>n==='manifest.json'||n.endsWith('.dxf'));
  const decode=name=>new TextDecoder().decode(files.get(name));
  const manifest=JSON.parse(decode('manifest.json')),extents=new Map(manifest.levels.map(l=>[l.level.level,l.extent_m]));
  return {manifest,sheets:manifest.sheets.map(s=>({id:s.level+'/'+s.discipline,level:s.level,discipline:s.discipline,code:s.sheet_metadata?.sheet_id||'',
    extent:extents.get(s.level),...parsePlanDxf(decode(Object.keys(s.files).find(n=>n.endsWith('.dxf'))))}))};
}

export const layerParts=name=>{const at=name.lastIndexOf('_IFC');return at<0?[name,'']:[name.slice(0,at),name.slice(at+1)];};

export function boundsOf(layers){
  const b=[Infinity,Infinity,-Infinity,-Infinity];
  for(const segments of Object.values(layers))for(const [x0,y0,x1,y1] of segments){
    b[0]=Math.min(b[0],x0,x1);b[1]=Math.min(b[1],y0,y1);b[2]=Math.max(b[2],x0,x1);b[3]=Math.max(b[3],y0,y1);
  }
  return b[0]===Infinity?null:b;
}

export const linePath=segments=>segments.map(([a,b,c,d])=>`M${a} ${b}L${c} ${d}`).join('');

// Joins section cuts into closed rings so that walls can be shown solid, as in
// a printed plan. Anything that does not close exactly stays as plain lines.
export function closedRings(segments){
  const key=(x,y)=>Math.round(x*1000)+','+Math.round(y*1000),touching=new Map(),used=new Set(),rings=[];
  segments.forEach(([x0,y0,x1,y1],i)=>{for(const k of [key(x0,y0),key(x1,y1)]){if(!touching.has(k))touching.set(k,[]);touching.get(k).push(i);}});
  segments.forEach((s,first)=>{
    if(used.has(first))return;
    used.add(first);
    const start=key(s[0],s[1]),ring=[[s[0],s[1]],[s[2],s[3]]];
    let at=key(s[2],s[3]);
    while(at!==start){
      const next=touching.get(at).find(i=>!used.has(i));
      if(next===undefined)return;
      used.add(next);
      const [x0,y0,x1,y1]=segments[next],forward=key(x0,y0)===at,point=forward?[x1,y1]:[x0,y0];
      ring.push(point);at=key(...point);
    }
    rings.push(ring);
  });
  return rings;
}
export const ringPath=rings=>rings.map(r=>'M'+r.map(p=>p.join(' ')).join('L')+'Z').join('');
