import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import ReceiptAttachmentDialog from './ReceiptAttachmentDialog';

beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const item={id:'register',title:'Registro de documentos',revision:'A'};
const SHA=text=>createHash('sha256').update(text).digest('hex');
const body=(text='abc')=>({schema:'dossier-receipt-inspection/v1',kind:'release_ledger',label:'Expediente exacto del cambio',declared_status:'human_drawing_review_required',
 receipt_integrity:'self_digest_and_declared_structure_consistent',file_sha256:SHA(text),bytes:text.length,embedded_digest:{field:'manifest_sha256',sha256:'a'.repeat(64)},
 metrics:[{label:'Contenido de planos revisado',value:0}],references:[{label:'Registro',sha256:'b'.repeat(64)}],scope:'No se reabrieron planos.',source_artifact_bytes_reread:false,current_project_revision_verified:false,authorship_authenticated:false,professional_approval:false});
function select(text='abc',name='receipt.json'){
 fireEvent.change(screen.getByLabelText('Recibo JSON para inspección'),{target:{files:[new File([text],name,{type:'application/json'})]}});
}
test('explicit receipt inspection binds the same bytes and never auto-attaches',async()=>{
 const attach=jest.fn(),close=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>body()}));
 render(<ReceiptAttachmentDialog item={item} onClose={close} onAttach={attach}/>);
 select();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText('Expediente exacto del cambio');
 expect(attach).not.toHaveBeenCalled();
 expect(screen.getByText('Revisión humana de planos pendiente · no autenticado, no aprobado')).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 expect(attach.mock.calls[0][0]).toMatchObject({name:'receipt.json',sha256:SHA('abc'),bytes:3,revision:'A'});
 expect(close).toHaveBeenCalledTimes(1);
});
test('server/file digest mismatch cannot attach',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>body('different')}));
 const attach=jest.fn();render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText(/La respuesta no coincide con los bytes/);
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});
test('changing selected receipt invalidates delayed response',async()=>{
 let complete;const attach=jest.fn();
 global.fetch=jest.fn(()=>new Promise(resolve=>{complete=resolve;}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await waitFor(()=>expect(global.fetch).toHaveBeenCalled());
 select('new','new.json');complete({ok:true,json:async()=>body()});
 await waitFor(()=>expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true));
 expect(screen.queryByText('Expediente exacto del cambio')).toBeNull();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>body('new')}));
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText('Expediente exacto del cambio');
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 expect(attach.mock.calls[0][0].sha256).toBe(SHA('new'));
});
test('unknown receipt rejected; generic attach suggested without promotion',async()=>{
 global.fetch=jest.fn(async()=>({ok:false,json:async()=>({detail:'Tipo de recibo no reconocido. Adjunta como evidencia genérica.'})}));
 const attach=jest.fn();render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText('Tipo de recibo no reconocido. Adjunta como evidencia genérica.');
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});

test.each([
 ['external_sheet_gate','Control externo histórico (repetir)','historical_pdf_identity_policy_review_required','Recibo histórico: repetir control PDF con política estricta'],
 ['mixed_native_closure','Cierre mixto / DXF nativo','verified_declared_mixed_closure','Cierre mixto / atributos DXF declarado en el recibo'],
 ['ifc_closure_reverification','Paquete de reverificación IFC y cierre','all_exact_mappings_match','Correspondencias exactas declaradas en paquete IFC']
])('recognized %s displays declared scope, still no auto-attachment',async(kind,label,status,message)=>{
 const attach=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...body(),kind,label,declared_status:status})}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText(label);
 expect(screen.getByText(message+' · no autenticado, no aprobado')).toBeTruthy();
 expect(attach).not.toHaveBeenCalled();
});

test('session receipt inspection is explicit, exact bytes, and optional original remains after attach',async()=>{
 const file=new File(['abc'],'expediente-cambio.json',{type:'application/json'});
 const candidate={file,sha256:SHA('abc'),manifestSha256:'a'.repeat(64),declaredStatus:'human_drawing_review_required',isCurrent:()=>true,scopeCurrent:()=>true};
 const attach=jest.fn(),close=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>body()}));
 render(<ReceiptAttachmentDialog item={item} sessionReceipt={candidate} onClose={close} onAttach={attach}/>);
 expect(global.fetch).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar expediente de esta sesión'}));
 await screen.findByText('Expediente exacto del cambio');
 expect(global.fetch.mock.calls[0][1].body.get('file')).toBe(file);
 expect(attach).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 await screen.findByText(/Recibo adjuntado como recibido/);
 expect(attach.mock.calls[0][0]).toMatchObject({sha256:SHA('abc'),revision:'A'});
 expect(attach.mock.calls[0][1]).toBe(candidate);expect(close).not.toHaveBeenCalled();
 const oldCreate=URL.createObjectURL,oldRevoke=URL.revokeObjectURL;
 URL.createObjectURL=jest.fn(()=> 'blob:receipt');URL.revokeObjectURL=jest.fn();
 const click=jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 try{fireEvent.click(screen.getByRole('button',{name:'Descargar original exacto (opcional)'}));expect(URL.createObjectURL).toHaveBeenCalledWith(file); await waitFor(()=>expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:receipt'),{timeout:2000});}
 finally{click.mockRestore();URL.createObjectURL=oldCreate;URL.revokeObjectURL=oldRevoke;}
});

test('session receipt cannot attach when ticket becomes stale or embedded digest differs',async()=>{
 let current=true;const file=new File(['abc'],'expediente-cambio.json');
 const candidate={file,sha256:SHA('abc'),manifestSha256:'a'.repeat(64),declaredStatus:'human_drawing_review_required',isCurrent:()=>current,scopeCurrent:()=>current};
 const attach=jest.fn(),close=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...body(),embedded_digest:{field:'manifest_sha256',sha256:'b'.repeat(64)}})}));
 const view=render(<ReceiptAttachmentDialog item={item} sessionReceipt={candidate} onClose={close} onAttach={attach}/>);
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar expediente de esta sesión'}));
 await screen.findByText(/expediente de esta sesión cambió/);expect(attach).not.toHaveBeenCalled();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>body()}));
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar expediente de esta sesión'}));
 await screen.findByText('Expediente exacto del cambio');
 current=false;
 view.rerender(<ReceiptAttachmentDialog item={item} sessionReceipt={null} onClose={close} onAttach={attach}/>);
 await screen.findByText(/La sesión, proyecto o requisito cambió/);
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});

test('session receipt waits for durable CAS and rejection never reports attached',async()=>{
 const file=new File(['abc'],'expediente-cambio.json');
 const candidate={file,sha256:SHA('abc'),manifestSha256:'a'.repeat(64),declaredStatus:'human_drawing_review_required',isCurrent:()=>true,scopeCurrent:()=>true};
 let reject,resolve;
 const attach=jest.fn(()=>new Promise((res,rej)=>{resolve=res;reject=rej;})),close=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>body()}));
 render(<ReceiptAttachmentDialog item={item} sessionReceipt={candidate} onClose={close} onAttach={attach}/>);
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar expediente de esta sesión'}));
 await screen.findByText('Expediente exacto del cambio');
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
 expect(screen.queryByText(/Recibo adjuntado como recibido/)).toBeNull();expect(close).not.toHaveBeenCalled();
 reject(new Error('La cartera v2 cambió; no se sobrescribe.'));
 await screen.findByText('La cartera v2 cambió; no se sobrescribe.');
 expect(screen.queryByText(/Recibo adjuntado como recibido/)).toBeNull();expect(close).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar expediente de esta sesión'}));
 await screen.findByText('Expediente exacto del cambio');
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 expect(screen.queryByText(/Recibo adjuntado como recibido/)).toBeNull();
 resolve({committed:true});
 await screen.findByText(/Recibo adjuntado como recibido/);
});

test.each([
 ['office_literal_register','Procedencia de CSV literal','literal_derivative_not_approved','Procedencia literal declarada; CSV no adoptado ni aprobado'],
 ['office_literal_reverification','Reverificación de CSV literal','literal_derivative_reverified','Reproducción de CSV y procedencia declarada en el recibo'],
 ['office_literal_reverification','Reverificación bloqueada','literal_derivative_reverification_blocked','Reverificación literal bloqueada en el recibo'],
 ['gate_source_reverification','Replay de control','strict_gate_replay_metadata_match_declared','Replay de metadatos coincidentes declarado en el recibo'],
 ['gate_source_reverification','Replay de pendientes','strict_gate_replay_with_pending_declared','Replay de control con pendientes declarados (no conforme)']
])('new receipt %s: explicit received-only metadata',async(kind,label,status,message)=>{
 const attach=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...body(),kind,label,declared_status:status})}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText(label);
 expect(screen.getByText(message+' · no autenticado, no aprobado')).toBeTruthy();
 expect(attach).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 expect(attach.mock.calls[0][0]).toEqual(expect.objectContaining({name:'receipt.json',sha256:SHA('abc'),revision:'A',bytes:3}));
 expect(attach.mock.calls[0][0]).not.toHaveProperty('declared_status');
});
test('new receipt kind cannot claim unrelated status',async()=>{
 const attach=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...body(),kind:'office_literal_register',declared_status:'strict_gate_replay_metadata_match_declared'})}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText(/La respuesta no coincide con los bytes/);
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});
