import '@testing-library/jest-dom';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import PdfChangeFieldProof from './PdfChangeFieldProof';

const receipt='a'.repeat(64),source='b'.repeat(64),proof='c'.repeat(64);
const inspection={status:'verified_closure_fields_available',closure_receipt_sha256:receipt,changes:[
 {canonical_id:'FX-LAV-01',field:'modelo',old:'GR-100',new:'GR-200',unit:'texto',pdf_literal_supported:true},
 {canonical_id:'EQ02',field:'diametro',old:'10',new:'20',unit:'mm',pdf_literal_supported:true}]};
const preview={page:1,file_sha256:source,png_base64:'AA==',width:400,height:300};
const report={schema:'pdf-change-field-proof/v1',status:'pdf_fields_review_required',professional_approval:false,whole_drawing_content_verified:false,proof_sha256:proof,source_bindings:{closure_receipt_sha256:receipt},
 counts:{mapped_fields:1,new_value_observed:0,old_value_observed:1,review_required:1,unmapped_changes:1},
 fields:[{binding:{canonical_id:'FX-LAV-01',field:'modelo',pdf_file:'plan.pdf',page:1},expected:{old_text:'FX-LAV-01 GR-100',new_text:'FX-LAV-01 GR-200'},evidence:{text:'FX-LAV-01 GR-100'},status:'old_value_observed',actual_pdf_sha256:source}],
 unmapped_changes:[{canonical_id:'EQ02',field:'diametro'}],input_files:[{filename:'plan.pdf',unexamined_pages:[2]}],limitations:['No aprobación']};
test('verified closure selector, exact preview hash/box binding, raw evidence and stale state',async()=>{
 const raw=JSON.stringify(report,null,3)+'\n';
 global.fetch=jest.fn(async url=>url.endsWith('/inspect')?{ok:true,json:async()=>inspection}:url.endsWith('/pdf-preview')?{ok:true,json:async()=>preview}:{ok:true,text:async()=>raw});
 const blobSpy=jest.fn(()=> 'blob:proof');URL.createObjectURL=blobSpy;URL.revokeObjectURL=jest.fn();
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 render(<PdfChangeFieldProof/>);
 const add=screen.getByText('Añadir caja vinculada'),verify=screen.getByText('Verificar campos PDF vinculados');
 expect(add).toBeDisabled();expect(verify).toBeDisabled();
 fireEvent.change(screen.getByLabelText('ZIP de cierre para campos PDF'),{target:{files:[new File(['zip'],'closure.zip')]}});
 fireEvent.click(screen.getByText('Releer cierre y obtener cambios autorizados'));
 await screen.findByText(/2 cambios del recibo comprobado/);
 fireEvent.change(screen.getByLabelText('PDF reimpresos para verificación de campos'),{target:{files:[new File(['pdf'],'plan.pdf')]}});
 fireEvent.click(screen.getByText('Ver página de reimpresión'));
 await screen.findByAltText('Vista de página PDF para seleccionar campo');
 expect(add).toBeDisabled();
 fireEvent.change(screen.getByLabelText('Prefijo literal opcional'),{target:{value:'FX-LAV-01'}});
 fireEvent.change(screen.getByLabelText('Caja de campo PDF [x0,y0,x1,y1]'),{target:{value:'[0.1,0.4,0.5,0.6]'}});
 expect(add).not.toBeDisabled();fireEvent.click(add);
 expect(verify).not.toBeDisabled();fireEvent.click(verify);
 await screen.findByText('Valor anterior pendiente');
 const body=global.fetch.mock.calls[2][1].body;
 const mapping=JSON.parse(body.get('bindings'));
 expect(mapping.closure_receipt_sha256).toBe(receipt);
 expect(mapping.bindings).toEqual([{canonical_id:'FX-LAV-01',field:'modelo',pdf_file:'plan.pdf',pdf_sha256:source,page:1,box:[.1,.4,.5,.6],prefix:'FX-LAV-01',unit_suffix:''}]);
 expect(screen.getByText('Sin caja declarada: EQ02 · diametro')).toBeInTheDocument();
 fireEvent.click(screen.getByText('Descargar evidencia JSON exacta'));
 const blob=blobSpy.mock.calls[0][0];
 const text=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsText(blob);});
 expect(text).toBe(raw);
 fireEvent.change(screen.getByLabelText('PDF reimpresos para verificación de campos'),{target:{files:[new File(['new'],'plan.pdf')]}});
 expect(screen.queryByText('Descargar evidencia JSON exacta')).not.toBeInTheDocument();
 expect(verify).toBeDisabled();expect(add).toBeDisabled();
});
