// Local declaration only. The existing gate validates the exact CSV, source
// files, observed identity, revision and full package inventory independently.
const required=(ok,msg)=>{if(!ok)throw new Error(msg);};
const token=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$/;
const sha=/^[a-f0-9]{64}$/;
const fold=s=>s.normalize('NFKC').toUpperCase().toLowerCase();
const safe=v=>typeof v==='string'&&v===v.trim()&&!/[\p{C}\p{Zl}\p{Zp}]/u.test(v)&&!/[\p{Z}]/u.test(v.replace(/ /g,''))&&!/^[=+@-]/u.test(v.normalize('NFKC').trimStart());
const fileName=(v,ext)=>safe(v)&&v.length>=1&&v.length<=150&&v.toLowerCase().endsWith(ext)&&!/[\\/]/.test(v);
const csv=v=>/[",\r\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;
const max=1024*1024;
export const emptySheetBinding=()=>({pdf_file:'',pdf_page:'',dxf_file:'',dxf_layout:''});
export function inspectBindingInputs(info,files){
 required(info&&sha.test(info.register_sha256)&&Array.isArray(info.sheets)&&info.sheets.length>=1&&info.sheets.length<=100,'Lee primero el registro autorizado.');
 const ids=info.sheets.map(s=>s.sheet_id);
 required(ids.every(s=>typeof s==='string'&&token.test(s))&&new Set(ids.map(s=>s.toLowerCase())).size===ids.length,'Códigos de registro no verificables.');
 required(Array.isArray(files)&&files.length>=1&&files.length<=12&&files.every(f=>f&&Number.isSafeInteger(f.size)&&f.size>0&&f.size<=15*max&&(fileName(f.name,'.pdf')||fileName(f.name,'.dxf')))&&files.reduce((n,f)=>n+f.size,0)<=50*max,'Adjunta hasta 12 archivos PDF/DXF válidos, sin nombres inseguros, 15 MB cada uno y 50 MB en total.');
 required(new Set(files.map(f=>fold(f.name))).size===files.length,'Nombres de archivo repetidos o ambiguos. Selecciona archivos con nombres únicos.');
 return {ids,pdfs:files.filter(f=>f.name.toLowerCase().endsWith('.pdf')),dxfs:files.filter(f=>f.name.toLowerCase().endsWith('.dxf'))};
}
export function buildSheetBinding({info,files,rows,inventories=[]}){
 const {ids,pdfs,dxfs}=inspectBindingInputs(info,files);
 required(rows&&Object.keys(rows).length===ids.length&&ids.every(id=>Object.prototype.hasOwnProperty.call(rows,id)),'La tabla no coincide con el registro actual.');
 const seenPage=new Set(),seenLayout=new Set(),matched=[];
 let unresolved=0;
 for(const sid of ids){
  const r=rows[sid],{pdf_file:pdf,pdf_page:page,dxf_file:dxf,dxf_layout:layout}=r||{};
  required(typeof pdf==='string'&&typeof page==='string'&&typeof dxf==='string'&&typeof layout==='string',sid+': vínculo inválido.');
  required(Boolean(pdf)===Boolean(page)&&Boolean(dxf)===Boolean(layout),sid+': declara archivo y página/layout juntos, o deja ambos vacíos.');
  if(pdf){
   required(pdfs.some(f=>f.name===pdf)&&/^[1-9][0-9]{0,2}$/.test(page),sid+': PDF exacto y página entera positiva (1–999).');
   const k=fold(pdf)+'|'+page;required(!seenPage.has(k),sid+': la página PDF ya pertenece a otra lámina.');seenPage.add(k);
  }
  if(dxf){
   required(dxfs.some(f=>f.name===dxf)&&safe(layout)&&layout.length<=80,sid+': DXF exacto y nombre literal de layout seguro.');
   const k=fold(dxf)+'|'+fold(layout);required(!seenLayout.has(k),sid+': el layout DXF ya pertenece a otra lámina.');seenLayout.add(k);
   const inventory=inventories.find(x=>x.file===files.find(f=>f.name===dxf));
   if(inventory)required(inventory.layouts.includes(layout),sid+': el layout no figura literalmente en el inventario del archivo elegido.');
  }
  if(!pdf||!dxf)unresolved++;
  matched.push([sid,pdf,page,dxf,layout].map(csv).join(','));
 }
 const raw='sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout\n'+matched.join('\n')+'\n';
 required(new TextEncoder().encode(raw).byteLength<=256*1024,'Tabla de vínculos supera el límite CSV.');
 return {raw,unresolved,total:ids.length};
}
