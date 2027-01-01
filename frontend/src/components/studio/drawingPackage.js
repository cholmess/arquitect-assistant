import {readZipEntries} from './planGeometry';

const TYPES={svg:'image/svg+xml',pdf:'application/pdf',dxf:'application/dxf',csv:'text/csv',ifc:'application/x-step'};

export function save(url,name){const a=document.createElement('a');a.href=url;a.download=name;a.click();}

// Every address made for a package is released together with it.
export async function openPackage(blob,whole,table,model){
  const data=await blob.arrayBuffer(),files=await readZipEntries(data);
  const manifest=JSON.parse(new TextDecoder().decode(files.get('manifest.json')));
  const urls=[],url=(content,type)=>{const u=URL.createObjectURL(new Blob([content],{type}));urls.push(u);return u;};
  const link=name=>url(files.get(name),TYPES[name.split('.').pop()]);
  return {manifest,data,whole:link(whole),table:link(table),model:model&&files.has(model)?link(model):'',urls,
    sheets:manifest.sheets.map(s=>({...s,image:link(s.preview),pdfUrl:link(s.pdf),dxfUrl:link(s.dxf)}))};
}

function crc32(bytes){
  let c=~0;
  for(const b of bytes){c^=b;for(let k=0;k<8;k++)c=c&1?c>>>1^0xedb88320:c>>>1;}
  return ~c>>>0;
}

// One ZIP with each package in its own folder. The compressed bytes are copied
// as they came from the engine, so every file stays identical to the original,
// except those in `replace`, {path: bytes}.
export function joinPackages(packages){
  const parts=[],index=[];let at=0,size=0,count=0;
  for(const {folder,data,replace={}} of packages){
    const view=new DataView(data),bytes=new Uint8Array(data);
    let end=bytes.length-22;
    while(end>=0&&view.getUint32(end,true)!==0x06054b50)end--;
    if(end<0)throw new Error('El paquete no es un ZIP legible.');
    let from=view.getUint32(end+16,true);
    for(let i=view.getUint16(end+10,true);i>0;i--){
      const length=view.getUint16(from+28,true),source=view.getUint32(from+42,true),mine=replace[new TextDecoder().decode(bytes.subarray(from+46,from+46+length))];
      const packed=mine?mine.length:view.getUint32(from+20,true);
      const prefix=new TextEncoder().encode(folder+'/'),name=new Uint8Array(prefix.length+length);
      name.set(prefix);name.set(bytes.subarray(from+46,from+46+length),prefix.length);
      const start=source+30+view.getUint16(source+26,true)+view.getUint16(source+28,true);
      const local=new DataView(new ArrayBuffer(30)),entry=new DataView(new ArrayBuffer(46));
      new Uint8Array(entry.buffer).set(bytes.subarray(from,from+46));
      // Sizes and checksum go in the local header, so no data descriptor follows.
      entry.setUint16(8,view.getUint16(from+8,true)&~8,true);
      if(mine){entry.setUint16(10,0,true);entry.setUint32(16,crc32(mine),true);entry.setUint32(20,packed,true);entry.setUint32(24,packed,true);}
      entry.setUint16(28,name.length,true);entry.setUint16(30,0,true);entry.setUint16(32,0,true);entry.setUint32(42,at,true);
      local.setUint32(0,0x04034b50,true);
      new Uint8Array(local.buffer).set(new Uint8Array(entry.buffer,6,22),4);
      local.setUint16(26,name.length,true);
      parts.push(local.buffer,name,mine||bytes.subarray(start,start+packed));index.push(entry.buffer,name);
      at+=30+name.length+packed;size+=46+name.length;count++;
      from+=46+length+view.getUint16(from+30,true)+view.getUint16(from+32,true);
    }
  }
  const close=new DataView(new ArrayBuffer(22));
  close.setUint32(0,0x06054b50,true);close.setUint16(8,count,true);close.setUint16(10,count,true);close.setUint32(12,size,true);close.setUint32(16,at,true);
  return new Blob([...parts,...index,close.buffer],{type:'application/zip'});
}
