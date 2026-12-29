import {TextEncoder as Encoder} from 'util';
import {buildSheetBinding,emptySheetBinding,inspectBindingInputs} from './sheetBindingModel';
beforeAll(()=>Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:Encoder}));
const info={register_sha256:'a'.repeat(64),sheets:[{sheet_id:'A101',revision:'B',discipline:'arquitectura'},{sheet_id:'A102',revision:'C',discipline:'arquitectura'}]};
const pdf=new File(['p'],'Paquete, norte.pdf'),dxf=new File(['d'],'Planos.dxf'),files=[pdf,dxf];
const a={pdf_file:pdf.name,pdf_page:'1',dxf_file:dxf.name,dxf_layout:'Planta "A"'};
test('explicit exact UTF-8 CSV with unresolved row and quoted, unmodified names',()=>{
 const r=buildSheetBinding({info,files,rows:{A101:a,A102:emptySheetBinding()}});
 expect(r).toEqual({raw:'sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout\nA101,"Paquete, norte.pdf",1,Planos.dxf,"Planta ""A"""\nA102,,,,\n',unresolved:1,total:2});
});
test('reject incomplete pairs, wrong exact file, duplicate page and layout, invalid page',()=>{
 const opts={info,files};
 for(const row of [{...a,pdf_page:''},{...a,pdf_page:'0'},{...a,pdf_page:'001'},{...a,pdf_file:'paquete, norte.pdf'},{...a,dxf_layout:''},{...a,dxf_layout:'＝SUM(A1)'}]){
  expect(()=>buildSheetBinding({...opts,rows:{A101:row,A102:emptySheetBinding()}})).toThrow();
 }
 expect(()=>buildSheetBinding({...opts,rows:{A101:a,A102:a}})).toThrow(/página PDF/);
 expect(()=>buildSheetBinding({...opts,rows:{A101:a,A102:{...a,pdf_page:'2',dxf_layout:'planta "a"'}}})).toThrow(/layout DXF/);
});
test('duplicate names, unsafe names and inventory must match exact File identity and layout',()=>{
 expect(()=>inspectBindingInputs(info,[pdf,new File(['x'],'PAQUETE, NORTE.pdf')])).toThrow(/ambiguos/);
 expect(()=>inspectBindingInputs(info,[new File(['x'],'=bad.pdf')])).toThrow(/inseguros/);
 expect(()=>buildSheetBinding({info,files,rows:{A101:a,A102:emptySheetBinding()},inventories:[{file:dxf,layouts:['Otro']}]})).toThrow(/inventario/);
 // A stale inventory from a same-name File is not treated as exact current evidence.
 expect(buildSheetBinding({info,files,rows:{A101:a,A102:emptySheetBinding()},inventories:[{file:new File(['different'],dxf.name),layouts:['Otro']}]}).unresolved).toBe(1);
});
