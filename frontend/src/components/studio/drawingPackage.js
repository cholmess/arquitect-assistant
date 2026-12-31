import {readZipEntries} from './planGeometry';

const TYPES={svg:'image/svg+xml',pdf:'application/pdf',dxf:'application/dxf',csv:'text/csv'};

export function save(url,name){const a=document.createElement('a');a.href=url;a.download=name;a.click();}

// Every address made for a package is released together with it.
export async function openPackage(blob,whole,table){
  const files=await readZipEntries(await blob.arrayBuffer());
  const manifest=JSON.parse(new TextDecoder().decode(files.get('manifest.json')));
  const urls=[],url=(data,type)=>{const u=URL.createObjectURL(new Blob([data],{type}));urls.push(u);return u;};
  const link=name=>url(files.get(name),TYPES[name.split('.').pop()]);
  return {manifest,zip:url(blob,'application/zip'),whole:link(whole),table:link(table),urls,
    sheets:manifest.sheets.map(s=>({...s,image:link(s.preview),pdfUrl:link(s.pdf),dxfUrl:link(s.dxf)}))};
}
