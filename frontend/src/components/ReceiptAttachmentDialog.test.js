import React from 'react';
import {render,screen,fireEvent,waitFor,within,act} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import DossierDashboard from './DossierDashboard';
import {createDossier,editItem,editable} from './dossierModel';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder,TextDecoder as NodeTextDecoder} from 'util';
import ReceiptAttachmentDialog from './ReceiptAttachmentDialog';

beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'TextDecoder',{configurable:true,value:NodeTextDecoder});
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

test('human declaration receipt cannot be promoted or cross-labeled',async()=>{
 const attach=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...body(),kind:'document_review_declarations',declared_status:'document_metadata_verified'})}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText(/La respuesta no coincide con los bytes/);
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
function archiveFixture(blocked=false){
 const proof={schema:'release-review-archive-replay/v1',status:blocked?'review_archive_reproduced_blocked':'review_archive_reproduced_pending',
  archive_sha256:'1'.repeat(64),package_manifest_sha256:'2'.repeat(64),ledger_manifest_sha256:'3'.repeat(64),exact_archive_bytes_reproduced:true,
  gate_originals_reread:false,current_project_revision_verified:false,authorship_authenticated:false,professional_approval:false,submission_performed:false,
  members:Array.from({length:7},(_,i)=>({name:'member'+i,bytes:1,sha256:'4'.repeat(64)})),counts:{changes:1,sheet_links:1,blockers:blocked?1:0}};
 proof.replay_sha256=SHA(canonical(proof));
 const raw=JSON.stringify(proof),response={...body(raw),kind:'review_archive_replay',label:'Constancia de replay de paquete archivado',declared_status:proof.status,
  embedded_digest:{field:'replay_sha256',sha256:proof.replay_sha256},metrics:[{label:'Cambios declarados',value:1},{label:'Vínculos declarados',value:1},{label:'Bloqueos declarados',value:blocked?1:0},{label:'Contenido de planos revisado',value:0}],
  references:[{label:'ZIP declarado',sha256:proof.archive_sha256},{label:'Manifiesto de paquete declarado',sha256:proof.package_manifest_sha256},{label:'Expediente declarado',sha256:proof.ledger_manifest_sha256},...proof.members.map(m=>({label:m.name,sha256:m.sha256}))],
  scope:'El recibo declara reproducción previa del paquete archivado. Aquí sólo se inspeccionó el JSON y su estructura; no se recibió ni reabrió el ZIP, sus miembros ni los originales del control, no se autenticó origen, vigencia, firma o aprobación. Adjuntar conserva únicamente evidencia recibida.'};
 return {raw,response};
}
test.each([false,true])('archive declaration exact compact response remains received-only %s',async blocked=>{
 const {raw,response}=archiveFixture(blocked),attach=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText('Constancia de replay de paquete archivado');expect(attach).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[0][0].sha256).toBe(SHA(raw));
});
test('archive blocked declaration cannot be relabeled pending by echoed reply',async()=>{
 const {raw,response}=archiveFixture(true);response.declared_status='review_archive_reproduced_pending';
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 const attach=jest.fn();render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText(/La respuesta no coincide con la constancia exacta/);
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});

function humanFixture(){
 const proof={schema:'document-review-declaration-receipt/v1',status:'received_only_human_declarations',
 baseline:{ledger_file_sha256:'1'.repeat(64),ledger_manifest_sha256:'2'.repeat(64),ledger_source_bindings:{closure_archive_sha256:'3'.repeat(64)}},declaration_file_sha256:'4'.repeat(64),
 rows:[{decision:'pending'}],counts:{pending:1},ledger_exactly_reproduced:true,gate_original_source_bytes_reread:false,drawing_content_independently_verified:false,reviewer_identity_authenticated:false,professional_approval:false,submission_performed:false,project_review_status_changed:false,impact_scope_complete_verified:false};
 proof.receipt_sha256=SHA(canonical(proof));const raw=JSON.stringify(proof),response={...body(raw),kind:'document_review_declarations',label:'Declaraciones humanas por lámina',declared_status:proof.status,
 embedded_digest:{field:'receipt_sha256',sha256:proof.receipt_sha256},metrics:[{label:'Láminas con declaración',value:1},{label:'Contenido revisado según declaración',value:0},{label:'Corrección requerida declarada',value:0},{label:'Pendientes declarados',value:1}],
 references:[{label:'Expediente original declarado',sha256:proof.baseline.ledger_file_sha256},{label:'Manifiesto de expediente declarado',sha256:proof.baseline.ledger_manifest_sha256},{label:'Declaraciones originales declaradas',sha256:proof.declaration_file_sha256},{label:'closure_archive_sha256',sha256:proof.baseline.ledger_source_bindings.closure_archive_sha256}],
 scope:'Sólo se inspeccionó el JSON autocontenido y su estructura. No se recibió ni reprodujo el ZIP, expediente, declaraciones originales o PDF/DXF; no se comprueba que la persona revisó el contenido ni se autentica su identidad, vigencia o aprobación. Adjuntar conserva evidencia recibida, no revisión o presentación.'};
 return {raw,response};
}
test('human declaration exact display remains received-only',async()=>{
 const {raw,response}=humanFixture(),attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Declaraciones humanas por lámina');
 expect(attach).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[0][0].sha256).toBe(SHA(raw));
});
test.each([r=>{r.metrics[1].value=1;r.metrics[3].value=0;},r=>{r.references[0].sha256='f'.repeat(64);},r=>{r.scope='Review authenticated';},r=>{r.embedded_digest.sha256='f'.repeat(64);},r=>{r.kind='release_ledger';r.declared_status='human_drawing_review_required';}])('human declaration rejects altered inspection display for exact raw hash',async mutate=>{
 const {raw,response}=humanFixture();mutate(response);global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={jest.fn()}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide con las declaraciones humanas exactas/);
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});

function specialtyFixture(){
 const counts={selected_elements:2,included_elements:1,selected_omitted:1,unselected_elements:3,excluded_opening_elements:1,model_ifc_elements_total:6,direct_selected:2,direct_included:1,direct_omitted:1,space_descendant_selected:0,space_descendant_included:0,space_descendant_omitted:0,declared_mesh_triangles:8,projected_dxf_segments:4};
 const names=['manifest.json','specialty.dxf','specialty.pdf'];
 const proof={schema:'large-specialty-portable-receipt/v1',status:'documentary_draft_review_required',archive:{bytes:500,sha256:'1'.repeat(64),members:Object.fromEntries(names.map((n,i)=>[n,{bytes:500,sha256:String(i+2).repeat(64)}]))},source_reference:{filename:'a.ifc',sha256:'5'.repeat(64)},manifest_sha256:'6'.repeat(64),segment_content_sha256:'7'.repeat(64),draft_schema:'large-specialty-documentary-draft/v1',declared_config:{schema:'large-specialty-draft/v1',storey_step_id:42,discipline:'estructura',mode:'projection',paper:'A2',scale:200},displayed_ifc_level:'Level 2',nominal_extent_m:[0,0,1.25,2.5],counts,boundaries:{zip_member_bytes_hash_checked:true,declared_manifest_consistency_checked:true,dxf_line_identity_segments_and_nominal_viewport_reread:true,pdf_member_hash_and_header_checked:true,pdf_vectors_reread:false,original_ifc_bytes_reread:false,source_geometry_verified:false,current_project_revision_verified:false,authorship_authenticated:false,professional_approval:false,whole_level_coverage_verified:false,design_inferred:false},receipt_sha256:'a'.repeat(64)};
 // Server checks Python canonical float representation; browser binds exact
 // selected raw hash and echoed receipt digest, not a lossy JS number hash.
 const raw=JSON.stringify(proof).replace('"nominal_extent_m":[0,0,','"nominal_extent_m":[0.0,0.0,');
 const response={...body(raw),kind:'large_specialty_portable',label:'Borrador de especialidad IFC declarado',declared_status:proof.status,embedded_digest:{field:'receipt_sha256',sha256:proof.receipt_sha256},metrics:[['Elementos seleccionados declarados','selected_elements'],['Incluidos declarados','included_elements'],['Omitidos seleccionados declarados','selected_omitted'],['No seleccionados declarados','unselected_elements'],['Aberturas excluidas declaradas','excluded_opening_elements'],['Incluidos directos declarados','direct_included'],['Incluidos de espacios declarados','space_descendant_included'],['Segmentos DXF declarados','projected_dxf_segments']].map(([label,k])=>({label,value:counts[k]})),references:[{label:'IFC original declarado',sha256:proof.source_reference.sha256},{label:'ZIP declarado',sha256:proof.archive.sha256},{label:'Manifiesto canónico declarado',sha256:proof.manifest_sha256},{label:'Contenido de segmentos declarado',sha256:proof.segment_content_sha256},...names.map(n=>({label:n,sha256:proof.archive.members[n].sha256}))],scope:'Alcance declarado: nivel directo; nivel IFC Level 2 (STEP 42), estructura, projection, papel A2 escala 1:200. Banda y extensión declaradas en metros, sin verificar unidad de fuente. Sólo se inspeccionó el JSON: no se recibió ni reabrió ZIP, manifiesto, IFC, DXF o PDF. El recibo declara comprobaciones locales previas, no autentica fuente, vigencia, geometría, cobertura total, diseño o aprobación. Adjuntar conserva evidencia recibida.'};return {raw,response};
}
test('specialty exact portable JSON attaches as received only after explicit action',async()=>{
 const {raw,response}=specialtyFixture(),attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Borrador de especialidad IFC declarado');expect(attach).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[0][0].sha256).toBe(SHA(raw));
});
test.each([r=>{r.metrics[1].value=2;},r=>{r.references[0].sha256='f'.repeat(64);},r=>{r.scope='Verified geometry';},r=>{r.embedded_digest.sha256='f'.repeat(64);},r=>{r.kind='release_ledger';r.declared_status='human_drawing_review_required';}])('specialty rejects altered display despite exact selected hash',async mutate=>{
 const {raw,response}=specialtyFixture();mutate(response);global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={jest.fn()}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide con el recibo exacto de especialidad/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});

test.each([
 p=>{p.nominal_extent_m=[1,2,1,2];},
 p=>{p.archive.members['specialty.pdf'].bytes=4;},
 p=>{p.archive.bytes=23;},
 p=>{p.counts.declared_mesh_triangles=0;},
 p=>{p.counts.projected_dxf_segments=0;},
 p=>{p.declared_config.storey_step_id=0;}
])('specialty refuses internally impossible selected bytes even with matching response file hash',async mutate=>{
 const {raw,response}=specialtyFixture(),proof=JSON.parse(raw);mutate(proof);const invalid=JSON.stringify(proof);
 response.file_sha256=SHA(invalid);response.bytes=new TextEncoder().encode(invalid).length;
 if(proof.counts.projected_dxf_segments===0)response.metrics[7].value=0;
 response.scope=response.scope.replace('STEP 42','STEP '+proof.declared_config.storey_step_id);
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={jest.fn()}/>);select(invalid);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide con el recibo exacto de especialidad/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});

function fullContractFixture(){
 const ident=(n,bytes=1000)=>({sha256:n.repeat(64),bytes}),counts={active_sheets:19,prior_sheets_preserved:17,delta_sheets_included:2,active_origin_contracts:2,retired_sheets:1};
 const proof={schema:'documentary-contract-operator-receipt/v1',status:'documentary_review_required',operator_plan_file:ident('1'),operator_confirmation_sha256:'2'.repeat(64),inputs:{previous_zip:ident('3',10000),current_contract_raw:ident('4'),delta_zip:ident('5'),retirement_declaration_raw:ident('6',20)},full_archive:ident('7',50000),manifest_sha256:'8'.repeat(64),core_confirmation_sha256:'9'.repeat(64),baseline_revision:'A',current_revision:'B',current_contract_sha256:'a'.repeat(64),counts,explicit_retirement:[['L2','otra']],full_archive_bytes_reproduced:true,active_origin_artifacts_replayed:true,prior_delta_member_bytes_compared:true,professional_approval:false,authorship_authenticated:false,current_project_revision_verified:false,submission_performed:false,design_inferred:false,previous_archive_mutation_performed:false,limitations:['Exact bytes reproduced from supplied local archives and declared standalone contracts; a self-digest is not a signature or authenticated history.','Active origin compiler replay and prior/delta byte comparison are bounded documentary checks, not physical design, general CAD/PDF visual equivalence or professional approval.','Keep exact inputs, plan and output separately; attach as received evidence only.']};proof.receipt_sha256=SHA(canonical(proof));const raw=JSON.stringify(proof);
 const response={...body(raw),kind:'full_contract_operator',label:'Recibo de reemisión completa documental',declared_status:proof.status,embedded_digest:{field:'receipt_sha256',sha256:proof.receipt_sha256},metrics:[['Láminas activas declaradas','active_sheets'],['Láminas previas conservadas declaradas','prior_sheets_preserved'],['Láminas delta incluidas declaradas','delta_sheets_included'],['Orígenes activos declarados','active_origin_contracts'],['Retiros explícitos declarados','retired_sheets']].map(([label,k])=>({label,value:counts[k]})),references:[{label:'ZIP anterior declarado',sha256:proof.inputs.previous_zip.sha256},{label:'Contrato actual crudo declarado',sha256:proof.inputs.current_contract_raw.sha256},{label:'ZIP delta declarado',sha256:proof.inputs.delta_zip.sha256},{label:'Declaración de retiros cruda',sha256:proof.inputs.retirement_declaration_raw.sha256},{label:'Plan de operador declarado',sha256:proof.operator_plan_file.sha256},{label:'Confirmación de operador declarada',sha256:proof.operator_confirmation_sha256},{label:'ZIP completo declarado',sha256:proof.full_archive.sha256},{label:'Manifiesto declarado',sha256:proof.manifest_sha256},{label:'Confirmación del núcleo declarada',sha256:proof.core_confirmation_sha256},{label:'Contrato actual canónico declarado',sha256:proof.current_contract_sha256}],scope:'Reemisión documental declarada A → B. Retiros explícitos declarados: L2 / otra. Sólo se inspeccionó el JSON y su estructura. No se recibió ni reprodujo el ZIP completo, anterior, delta, contratos o plan de operador. Las comprobaciones de bytes y orígenes son declaraciones previas, no verificación de autoría, vigencia, fidelidad visual, diseño o aprobación. Adjuntar conserva evidencia recibida.'};return {raw,response};
}
test('full contract receipt with explicit retirement remains received-only',async()=>{
 const {raw,response}=fullContractFixture(),attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de reemisión completa documental');expect(attach).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[0][0].sha256).toBe(SHA(raw));
});
test.each([r=>{r.metrics[4].value=0;},r=>{r.references[3].sha256='f'.repeat(64);},r=>{r.scope='Authenticated reissue';},r=>{r.embedded_digest.sha256='f'.repeat(64);},r=>{r.kind='release_ledger';r.declared_status='human_drawing_review_required';}])('full contract rejects changed display with exact raw hash',async mutate=>{
 const {raw,response}=fullContractFixture();mutate(response);global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={jest.fn()}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide con el recibo exacto de reemisión completa/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});


test.each([
 p=>{p.inputs.previous_zip.bytes=23;},
 p=>{p.inputs.delta_zip.bytes=23;},
 p=>{p.full_archive.bytes=23;},
 p=>{p.inputs.retirement_declaration_raw.bytes=1;},
 p=>{delete p.limitations;},
 p=>{p.extra='verified';},
 p=>{p.operator_plan_file.bytes=9999999;},
 p=>{p.operator_plan_file.bytes=1;},
 p=>{p.inputs.current_contract_raw.bytes=1;},
 p=>{p.inputs.delta_zip.sha256=p.inputs.previous_zip.sha256;}
])('full contract rejects impossible resealed raw declaration even if response exactly echoes it',async mutate=>{
 const {raw,response}=fullContractFixture(),proof=JSON.parse(raw);mutate(proof);delete proof.receipt_sha256;proof.receipt_sha256=SHA(canonical(proof));const invalid=JSON.stringify(proof);
 response.file_sha256=SHA(invalid);response.bytes=new TextEncoder().encode(invalid).length;response.embedded_digest.sha256=proof.receipt_sha256;
 response.references[2].sha256=proof.inputs.delta_zip.sha256;
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={jest.fn()}/>);select(invalid);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide con el recibo exacto de reemisión completa/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});
test('full contract refuses raw decimal numeric lexeme even with JS-canonical digest and matching response',async()=>{
 const {raw,response}=fullContractFixture(),invalid=raw.replace('"retired_sheets":1','"retired_sheets":1.0');
 response.file_sha256=SHA(invalid);response.bytes=new TextEncoder().encode(invalid).length;
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={jest.fn()}/>);select(invalid);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide con el recibo exacto de reemisión completa/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});


test('full contract refuses nine impossible retired levels with matching displayed scope and count',async()=>{
 const {raw,response}=fullContractFixture(),proof=JSON.parse(raw);proof.explicit_retirement=Array.from({length:9},(_,i)=>['L'+i,'otra']);proof.counts.retired_sheets=9;proof.inputs.retirement_declaration_raw.bytes=1024;
 delete proof.receipt_sha256;proof.receipt_sha256=SHA(canonical(proof));const invalid=JSON.stringify(proof);
 response.file_sha256=SHA(invalid);response.bytes=new TextEncoder().encode(invalid).length;response.embedded_digest.sha256=proof.receipt_sha256;response.metrics[4].value=9;
 response.scope=response.scope.replace('L2 / otra',proof.explicit_retirement.map(k=>k.join(' / ')).join(', '));
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={jest.fn()}/>);select(invalid);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide con el recibo exacto de reemisión completa/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});

function nativeDraftFixture(schema='declared-ifc-native-literal-tags-receipt/v1'){
 const id={bytes:1000,sha256:'1'.repeat(64)},mixed=schema!=='drawing-production-work-order-receipt/v1',tagged=schema.includes('literal-tags');
 const proof={schema,status:'received_documentary_review_required',native_template:id,plan_raw:id,archive:id,confirmation_sha256:'2'.repeat(64),manifest_sha256:'3'.repeat(64),
  source_plan_reproduced:true,native_artifacts_semantically_rechecked:true,archive_bytes_reproduced:false,pre_titleblock_source_dxf_hash_reproduced:false,professional_approval:false,authorship_authenticated:false,design_inferred:false,alignment_verified:false,submission_performed:false,
  counts:{verified_sheets:1,verified_artifacts:2,[mixed?'source_tagged_segments':'model_line_occurrences']:4,...(tagged?{verified_literal_tag_labels:1}:{})},
  sheets:[mixed?{segments:4,...(tagged?{literal_tag_labels:[{}]}:{})}:{pdf_emission:{line_occurrences:4}}],
  ...(mixed?{source:id,recipe_raw:id,inventory_raw:id,declaration_raw:id,geometry_proof_sha256:'4'.repeat(64),source_tagged_endpoints_rechecked:true,legacy_reissue_compatible:false}:{source_identities:[id],order_raw:id,exact_emitted_source_tags_rechecked:true}),
  ...(tagged?{literal_tags_rechecked:true,literal_tag_label_evidence:{selected_labels:1}}:{})};
 proof.receipt_sha256=SHA(canonical(proof));const raw=JSON.stringify(proof);
 const refs=[{label:'IFC declarado',sha256:id.sha256},{label:'Plantilla declarada',sha256:id.sha256},{label:'Plan declarado',sha256:id.sha256},{label:'ZIP declarado',sha256:id.sha256},{label:'Manifiesto declarado',sha256:proof.manifest_sha256},{label:'Confirmación declarada',sha256:proof.confirmation_sha256},...(mixed?['Receta declarada','Inventario declarado','Vistas declaradas']:['Orden declarada']).map(label=>({label,sha256:id.sha256})),...(mixed?[{label:'Prueba geométrica declarada',sha256:proof.geometry_proof_sha256}]:[])];
 const response={...body(raw),kind:'native_drawing_draft',label:'Recibo de borrador nativo IFC declarado',declared_status:proof.status,embedded_digest:{field:'receipt_sha256',sha256:proof.receipt_sha256},
 metrics:[{label:'Láminas declaradas',value:1},{label:'Artefactos declarados',value:2},{label:'Trazos declarados',value:4},...(tagged?[{label:'Tags literales declarados',value:1}]:[])],references:refs,
 scope:'Sólo se inspeccionó el JSON y su estructura. No se recibieron ni releyeron IFC, DXF, PDF, ZIP, plantilla, orden o plan. Las comprobaciones nativas son declaraciones previas, no verificación actual de fuentes, alcance, visibilidad, diseño, vigencia, autoría o aprobación. Adjuntar conserva únicamente evidencia recibida.'};
 response.bytes=new TextEncoder().encode(raw).length;return {raw,response};
}
test.each(['drawing-production-work-order-receipt/v1','declared-ifc-native-receipt/v1','declared-ifc-native-literal-tags-receipt/v1'])('native receipt attaches exact metadata only after explicit click %s',async schema=>{
 const {raw,response}=nativeDraftFixture(schema),attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));render(<ReceiptAttachmentDialog item={item} project={{name:'Proyecto ficticio',code:'EX-01'}} onClose={jest.fn()} onAttach={attach}/>);
 expect(screen.getByText('Destino elegido: Proyecto ficticio · EX-01')).toBeTruthy();
 expect(screen.getByText('Registro de documentos · REV A')).toBeTruthy();
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de borrador nativo IFC declarado');
 expect(screen.getByText(/Este recibo no verifica esa relación ni relee el ZIP de borradores/)).toBeTruthy();
 expect(attach).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[0][0]).toMatchObject({sha256:SHA(raw),revision:'A'});
});
test.each([r=>{r.metrics[3].value=2;},r=>{r.references[1].sha256='5'.repeat(64);},r=>{r.scope='Visible / approved';},r=>{r.embedded_digest.sha256='5'.repeat(64);},r=>{r.kind='release_ledger';r.declared_status='human_drawing_review_required';}])('native receipt refuses altered summary even with exact selected raw hash',async mutate=>{
 const {raw,response}=nativeDraftFixture(),attach=jest.fn();mutate(response);global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide con el recibo exacto de borrador nativo/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});

test('native inspection cannot attach after current requirement revision or permission scope changes',async()=>{
 const {raw,response}=nativeDraftFixture(),attach=jest.fn(),close=jest.fn();let scope=true;
 const current=()=>scope;
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 const view=render(<ReceiptAttachmentDialog item={item} onClose={close} onAttach={attach} projectScopeCurrent={current}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de borrador nativo IFC declarado');
 scope=false;
 view.rerender(<ReceiptAttachmentDialog item={{...item,revision:'B'}} onClose={close} onAttach={attach} projectScopeCurrent={current}/>);
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 expect(attach).not.toHaveBeenCalled();
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});

test('native inspection refuses boolean per-sheet count despite coherent echoed summary',async()=>{
 const {raw,response}=nativeDraftFixture('declared-ifc-native-receipt/v1'),p=JSON.parse(raw),attach=jest.fn();
 p.sheets[0].segments=true;p.counts.source_tagged_segments=1;delete p.receipt_sha256;p.receipt_sha256=SHA(canonical(p));
 const changed=JSON.stringify(p);response.file_sha256=SHA(changed);response.bytes=new TextEncoder().encode(changed).length;
 response.metrics[2].value=1;response.embedded_digest.sha256=p.receipt_sha256;
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select(changed);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText(/La respuesta no coincide con el recibo exacto de borrador nativo/);
 expect(attach).not.toHaveBeenCalled();
});

test('committed native receipt returns only to its exact requirement with manual review next step',async()=>{
 const initial=createDossier({id:'native-next-test',name:'Proyecto ficticio'},'Ana');
 const before=editItem(initial,'register',{...Object.fromEntries(editable.map(k=>[k,initial.items.find(i=>i.id==='register')[k]])),revision:'A',owner:'Ana'},'Ana','Asignación');
 const {raw,response}=nativeDraftFixture('declared-ifc-native-literal-tags-receipt/v1');
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>response}));
 let current=before,releaseCommit,commitStarted;
 function Harness(){
  const [state,setState]=React.useState(before),[busy,setBusy]=React.useState(false);
  return <MemoryRouter><DossierDashboard dossier={state} actor="Ana" readOnly={busy} onChange={(next,expected)=>{
   expect(expected).toBe(current);setBusy(true);commitStarted=true;
   return new Promise(resolve=>{releaseCommit=()=>{current=next;setState(next);setBusy(false);resolve(next);};});
  }}/></MemoryRouter>;
 }
 render(<Harness/>);
 const card=screen.getByRole('region',{name:before.items.find(i=>i.id==='register').title});
 fireEvent.click(within(card).getByRole('button',{name:'Inspeccionar recibo JSON'}));
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText('Recibo de borrador nativo IFC declarado');
 expect(screen.queryByText(/Recibo de borrador nativo recibido · revisión humana pendiente/)).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 expect(commitStarted).toBe(true);
 expect(current).toBe(before);
 expect(screen.queryByText(/Recibo de borrador nativo recibido · revisión humana pendiente/)).toBeNull();
 await act(async()=>releaseCommit());
 await screen.findByText('Recibo de borrador nativo recibido · revisión humana pendiente');
 expect(screen.queryByRole('dialog')).toBeNull();
 expect(document.activeElement).toBe(card);
 expect(within(card).getByText(/Comprueba en CAD\/PDF/)).toBeTruthy();
 expect(within(card).getByText(/usa «Registrar estado»/)).toBeTruthy();
 expect(current.items.find(i=>i.id==='register')).toMatchObject({status:'received',review:null,submission:null});
 expect(current.history.length).toBe(before.history.length+1);
 expect(current.history.at(-1).type).toBe('evidence_attached');
 fireEvent.click(within(card).getByRole('button',{name:'Registrar estado'}));
 expect(screen.getByRole('dialog',{name:'Registrar estado documental'})).toBeTruthy();
 expect(screen.getByRole('button',{name:'Confirmar registro'}).disabled).toBe(true);
 expect(current.history.length).toBe(before.history.length+1);
});

const largeSelectedFixture=require('./__fixtures__/large-selected-native-receipt.json');
test('actual selected native receipt only attends explicit partial workflow and CAS guard',async()=>{
 const {raw,inspection}=largeSelectedFixture,attach=jest.fn(),notify=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspection}));let current=true;
 const view=render(<ReceiptAttachmentDialog item={item} project={{name:'Proyecto ficticio',code:'EX-01'}} onClose={jest.fn()} onAttach={attach} onNativeReceived={notify} projectScopeCurrent={()=>current}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText('Recibo de borrador IFC parcial · ocurrencias seleccionadas');
 expect(screen.getByText(/no contiene conteos de ocurrencias seleccionadas/)).toBeTruthy();
 expect(screen.getByText(/no equivale a planta, sistema ni especialidad completa/)).toBeTruthy();
 expect(attach).not.toHaveBeenCalled();expect(notify).not.toHaveBeenCalled();
 current=false;view.rerender(<ReceiptAttachmentDialog item={item} project={{name:'Proyecto ficticio',code:'EX-01'}} onClose={jest.fn()} onAttach={attach} onNativeReceived={notify} projectScopeCurrent={()=>current}/>);
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach).not.toHaveBeenCalled();
});
test.each([
 r=>{r.metrics[0].value=2;},
 r=>{r.references[7].sha256='a'.repeat(64);},
 r=>{r.scope=r.scope.replace('no planta completa','planta completa');},
 r=>{r.kind='native_drawing_draft';},
 r=>{r.professional_approval=true;}
])('selected receipt coherent-looking display substitution refuses attach',async mutate=>{
 const {raw,inspection}=largeSelectedFixture,r=JSON.parse(JSON.stringify(inspection));mutate(r);
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));const attach=jest.fn();
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));
 await screen.findByText(/La respuesta no coincide/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});
test.each([
 p=>{p.partial_scope='WHOLE LEVEL';},
 p=>{p.source.bytes=96*1024**2+1;},
 p=>{p.counts.verified_sheets=2;},
 p=>{p.legacy_reissue_compatible=true;},
 p=>{p.sheet.native_pdf_emission.pixel_visibility_verified=true;}
])('selected receipt independently rejects resealed raw false scope or flags',async mutate=>{
 const p=JSON.parse(largeSelectedFixture.raw),r=JSON.parse(JSON.stringify(largeSelectedFixture.inspection));mutate(p);
 delete p.receipt_sha256;p.receipt_sha256=SHA(canonical(p));const raw=canonical(p);
 r.file_sha256=SHA(raw);r.bytes=new TextEncoder().encode(raw).length;r.embedded_digest.sha256=p.receipt_sha256;
 const attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));
 render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/recibo exacto de selección parcial IFC/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});

test('actual selected partial receipt applies received-only after guarded asynchronous dossier save',async()=>{
 const {raw,inspection}=largeSelectedFixture;
 let before=createDossier({id:'partial-native-test',name:'Parcial sintético'},'Ana');
 // Use a current explicit revision with no automatic review.
 const initial=before.items.find(i=>i.id==='register');
 before=editItem(before,initial.id,{...Object.fromEntries(editable.map(k=>[k,initial[k]])),revision:'A',owner:'Ana'},'Ana','Declarar revisión');
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspection}));let current=before,release;
 function Harness(){
  const [state,setState]=React.useState(before);
  return <MemoryRouter><DossierDashboard dossier={state} actor="Ana" onChange={(next,expected,guard)=>{
   expect(expected).toBe(current);return new Promise(resolve=>{release=()=>{guard?.();current=next;setState(next);resolve(next);};});
  }}/></MemoryRouter>;
 }
 render(<Harness/>);
 const card=screen.getByRole('region',{name:before.items.find(i=>i.id==='register').title});
 fireEvent.click(within(card).getByRole('button',{name:'Inspeccionar recibo JSON'}));
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de borrador IFC parcial · ocurrencias seleccionadas');
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(current).toBe(before);
 await act(async()=>release());await screen.findByText('Recibo IFC parcial recibido · revisión humana pendiente');
 expect(current.items.find(i=>i.id==='register')).toMatchObject({status:'received',review:null,submission:null});
 expect(current.history.at(-1).type).toBe('evidence_attached');expect(current.history.length).toBe(before.history.length+1);
});

const importedDeltaFixture=require('./__fixtures__/imported-order-delta-receipt.json');
test('actual imported delta receipt explicit received only, no project revision inferred',async()=>{
 const {raw,inspection}=importedDeltaFixture,attach=jest.fn(),notify=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspection}));
 render(<ReceiptAttachmentDialog item={item} project={{id:'project-selected',createdAt:'2026-01-01T00:00:00.000Z',name:'Proyecto elegido',code:'P-1'}} onClose={jest.fn()} onAttach={attach} onNativeReceived={notify}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de delta nativo de orden importada');
 expect(screen.getByText(/no contiene una revisión del proyecto/)).toBeTruthy();expect(attach).not.toHaveBeenCalled();
 const acknowledge=screen.getByRole('checkbox',{name:'Declaro que este recibo corresponde al proyecto, requisito y revisión elegidos'});expect(acknowledge.checked).toBe(false);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
 fireEvent.click(acknowledge);fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[0][0]).toMatchObject({sha256:SHA(raw),revision:'A'});expect(typeof attach.mock.calls[0][2]).toBe('function');expect(notify.mock.calls[0][1]).toBe('imported_order_native_delta');
});
test.each([
 r=>{r.metrics[0].value++;},r=>{r.references[0].sha256='a'.repeat(64);},r=>{r.scope='Emisión completa';},r=>{r.professional_approval=true;},r=>{r.kind='native_drawing_draft';}
])('imported delta forged display cannot attach',async mutate=>{
 const {raw,inspection}=importedDeltaFixture,r=JSON.parse(JSON.stringify(inspection));mutate(r);const attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});
test.each([p=>{p.complete_issue=true;},p=>{p.prior_sheet_bytes_verified=true;},p=>{p.archive.bytes++;},p=>{p.sheet_actions[0].status='new_sheet';}])('imported delta coherently rehashed declaration fails structural binding',async mutate=>{
 const p=JSON.parse(importedDeltaFixture.raw),r=JSON.parse(JSON.stringify(importedDeltaFixture.inspection));mutate(p);delete p.receipt_sha256;p.receipt_sha256=SHA(canonical(p));const raw=canonical(p);r.file_sha256=SHA(raw);r.bytes=new TextEncoder().encode(raw).length;r.embedded_digest.sha256=p.receipt_sha256;
 const attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));render(<ReceiptAttachmentDialog item={item} onClose={jest.fn()} onAttach={attach}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide/);expect(attach).not.toHaveBeenCalled();
});
test('imported delta stale project scope revokes exact receipt attachment',async()=>{
 const {raw,inspection}=importedDeltaFixture,attach=jest.fn();let current=true;global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspection}));
 const view=render(<ReceiptAttachmentDialog item={item} projectScopeCurrent={()=>current} onClose={jest.fn()} onAttach={attach}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de delta nativo de orden importada');current=false;view.rerender(<ReceiptAttachmentDialog item={item} projectScopeCurrent={()=>current} onClose={jest.fn()} onAttach={attach}/>);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});

const importedDestinationProject={id:'dest-a',createdAt:'2026-01-01T00:00:00.000Z',name:'Destino A',code:'P-A'};
const importedDestinationCheckbox=()=>screen.getByRole('checkbox',{name:'Declaro que este recibo corresponde al proyecto, requisito y revisión elegidos'});
async function inspectImportedDestination(){select(importedDeltaFixture.raw,'delta.json');fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de delta nativo de orden importada');}
test('same receipt reinspection for new revision requires fresh destination acknowledgement and preserves prior receipt',async()=>{
 const r=importedDeltaFixture.inspection,attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));
 const {rerender}=render(<ReceiptAttachmentDialog item={item} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);
 await inspectImportedDestination();fireEvent.click(importedDestinationCheckbox());expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(false);
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[0][0].revision).toBe('A');
 rerender(<ReceiptAttachmentDialog item={{...item,revision:'C'}} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);await inspectImportedDestination();expect(importedDestinationCheckbox().checked).toBe(false);expect(screen.getByText(/Revisión elegida: C/)).toBeTruthy();expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach).toHaveBeenCalledTimes(1);
 fireEvent.click(importedDestinationCheckbox());fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[1][0].revision).toBe('C');expect(attach.mock.calls[0][0].sha256).toBe(attach.mock.calls[1][0].sha256);
});
test('destination change with same named revision and delayed persistence invalidates explicit token and CAS guard',async()=>{
 const r=importedDeltaFixture.inspection;global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));let guard,resolve;
 const attach=jest.fn((meta,source,provided)=>{guard=provided;return new Promise(res=>{resolve=res;});});
 const {rerender}=render(<ReceiptAttachmentDialog item={item} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);
 await inspectImportedDestination();fireEvent.click(importedDestinationCheckbox());fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(guard()).toBe(true);
 rerender(<ReceiptAttachmentDialog item={item} project={{...importedDestinationProject,id:'dest-b'}} onClose={jest.fn()} onAttach={attach}/>);expect(guard()).toBe(false);expect(importedDestinationCheckbox().checked).toBe(false);
 await act(async()=>resolve());
});
test('same-name replacement revokes acknowledgement, missing project identity refuses attachment',async()=>{
 const r=importedDeltaFixture.inspection,attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));
 const {rerender}=render(<ReceiptAttachmentDialog item={item} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);await inspectImportedDestination();fireEvent.click(importedDestinationCheckbox());await inspectImportedDestination();expect(importedDestinationCheckbox().checked).toBe(false);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
 rerender(<ReceiptAttachmentDialog item={item} project={null} onClose={jest.fn()} onAttach={attach}/>);expect(importedDestinationCheckbox().disabled).toBe(true);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});

test('same-revision changed requirement meaning cannot reuse prior imported delta destination acknowledgement',async()=>{
 const r=importedDeltaFixture.inspection,attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));const initial={...item,description:'Alcance inicial'};
 const {rerender}=render(<ReceiptAttachmentDialog item={initial} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);await inspectImportedDestination();fireEvent.click(importedDestinationCheckbox());expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(false);
 rerender(<ReceiptAttachmentDialog item={{...initial,description:'Otro alcance'}} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);expect(importedDestinationCheckbox().checked).toBe(false);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});

const mixedHistoricalFixture=require('./__fixtures__/mixed-historical-current-review-receipt.json');
test('actual mixed historical/current review receipt requires fresh explicit destination and received only',async()=>{
 const {raw,inspection}=mixedHistoricalFixture,attach=jest.fn(),notify=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspection}));
 render(<ReceiptAttachmentDialog item={item} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach} onNativeReceived={notify}/>);
 select(raw,'review-receipt.json');fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de revisión histórica/actual · artefactos seleccionados');
 expect(screen.getByText(/Los miembros HISTORICAL no equivalen a bytes actuales/)).toBeTruthy();expect(importedDestinationCheckbox().checked).toBe(false);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
 fireEvent.click(importedDestinationCheckbox());fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach.mock.calls[0][0]).toMatchObject({sha256:SHA(raw),revision:'A'});expect(typeof attach.mock.calls[0][2]).toBe('function');expect(notify.mock.calls[0][1]).toBe('mixed_historical_current_review');
});
test.each([r=>{r.metrics[1].value++;},r=>{r.references[4].sha256='a'.repeat(64);},r=>{r.scope='Emisión actual verificada';},r=>{r.professional_approval=true;},r=>{r.kind='native_drawing_draft';}])('mixed historical review forged response cannot attach',async mutate=>{
 const {raw,inspection}=mixedHistoricalFixture,r=JSON.parse(JSON.stringify(inspection));mutate(r);const attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));render(<ReceiptAttachmentDialog item={item} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);
 select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide/);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});
test.each([p=>{p.current_issue=true;},p=>{p.historical_bytes_are_current_source=true;},p=>{p.archive_raw.bytes++;},p=>{p.members[0].source.sha256='0'.repeat(64);},p=>{p.counts.requested_historical++;}])('mixed historical receipt coherently rehashed false declaration cannot attach',async mutate=>{
 const p=JSON.parse(mixedHistoricalFixture.raw),r=JSON.parse(JSON.stringify(mixedHistoricalFixture.inspection));mutate(p);delete p.receipt_sha256;p.receipt_sha256=SHA(canonical(p));const raw=canonical(p);r.file_sha256=SHA(raw);r.bytes=new TextEncoder().encode(raw).length;r.embedded_digest.sha256=p.receipt_sha256;
 const attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>r}));render(<ReceiptAttachmentDialog item={item} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText(/La respuesta no coincide/);expect(attach).not.toHaveBeenCalled();
});
test('mixed historical review destination revision change revokes checked acknowledgement',async()=>{
 const {raw,inspection}=mixedHistoricalFixture,attach=jest.fn();global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspection}));
 const view=render(<ReceiptAttachmentDialog item={item} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);select(raw);fireEvent.click(screen.getByRole('button',{name:'Inspeccionar JSON'}));await screen.findByText('Recibo de revisión histórica/actual · artefactos seleccionados');fireEvent.click(importedDestinationCheckbox());expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(false);
 view.rerender(<ReceiptAttachmentDialog item={{...item,revision:'C'}} project={importedDestinationProject} onClose={jest.fn()} onAttach={attach}/>);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);expect(attach).not.toHaveBeenCalled();
});

test('own V2 commit keeps exact destination declaration through UI busy but not hard scope invalidation',async()=>{
 const {inspection}=importedDeltaFixture;global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspection}));let guard,reject;
 const attach=jest.fn((meta,source,provided)=>{guard=provided;return new Promise((_,rej)=>{reject=rej;});});
 const props={item,project:importedDestinationProject,onClose:jest.fn(),onAttach:attach};
 const view=render(<ReceiptAttachmentDialog {...props} projectReadOnly={false} projectScopeReadOnly={false}/>);
 await inspectImportedDestination();fireEvent.click(importedDestinationCheckbox());fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(guard()).toBe(true);
 view.rerender(<ReceiptAttachmentDialog {...props} projectReadOnly projectScopeReadOnly={false}/>);
 expect(guard()).toBe(true);expect(importedDestinationCheckbox().checked).toBe(true);expect(importedDestinationCheckbox().disabled).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(attach).toHaveBeenCalledTimes(1);
 view.rerender(<ReceiptAttachmentDialog {...props} projectReadOnly projectScopeReadOnly/>);
 expect(guard()).toBe(false);expect(importedDestinationCheckbox().checked).toBe(false);
 await act(async()=>reject(new Error('Conflict')));await screen.findByText('Conflict');
 expect(guard()).toBe(false);expect(props.onClose).not.toHaveBeenCalled();
});
test('foreign V2 busy before own attachment invalidates acknowledgement and cannot start another mutation',async()=>{
 const {inspection}=importedDeltaFixture;global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspection}));
 const props={item,project:importedDestinationProject,onClose:jest.fn(),onAttach:jest.fn()};
 const view=render(<ReceiptAttachmentDialog {...props} projectReadOnly={false} projectScopeReadOnly={false}/>);
 await inspectImportedDestination();fireEvent.click(importedDestinationCheckbox());
 view.rerender(<ReceiptAttachmentDialog {...props} projectReadOnly projectScopeReadOnly={false}/>);
 expect(importedDestinationCheckbox().checked).toBe(false);expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));expect(props.onAttach).not.toHaveBeenCalled();
 view.rerender(<ReceiptAttachmentDialog {...props} projectReadOnly={false} projectScopeReadOnly={false}/>);
 expect(screen.getByRole('button',{name:'Adjuntar como recibido'}).disabled).toBe(true);
});
