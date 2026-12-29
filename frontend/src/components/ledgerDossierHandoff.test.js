import React from 'react';
import {act,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import {MemoryRouter,Routes,Route} from 'react-router-dom';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import {ReleaseSessionProvider,useReleaseSession} from './ReleaseSession';
import ProjectWorkspace from './ProjectWorkspace';
import ReleaseCase from './ReleaseCase';
import {createDossier,editItem,editable,emptyWorkspace,saveProject,writeLocalWorkspace,readLocalWorkspace,LOCAL_KEY} from './dossierModel';
const sha=x=>createHash('sha256').update(Buffer.from(x)).digest('hex');
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});
});
beforeEach(()=>localStorage.clear());
let ctx;
function Capture(){ctx=useReleaseSession();return null;}
function prepared(){
 const d=createDossier({id:'test-project',name:'Proyecto de prueba'},'Ana'),i=d.items.find(x=>x.id==='register');
 return editItem(d,'register',{...Object.fromEntries(editable.map(k=>[k,i[k]])),revision:'A',owner:'Ana'},'Ana','Asignación');
}
const gateRaw=JSON.stringify({pdf_identity_policy:'strict-native-literal/v2',register_sha256:sha('register')});
const closure=new File(['closure'],'cierre.zip'),gate=new File([gateRaw],'control.json'),register=new File(['register'],'registro.csv'),mapping=new File(['mapping'],'mapeo.csv');
const files={closure,gate,register,mapping};
const manifest={schema:'release-case-ledger/v1',status:'human_drawing_review_required',professional_approval:false,gate_pdf_identity_policy:'strict-native-literal/v2',manifest_sha256:'a'.repeat(64),
 source_bindings:{closure_archive_sha256:sha('closure'),gate_json_sha256:sha(gateRaw),current_register_sha256:sha('register'),mapping_csv_sha256:sha('mapping')},marker:400};
const raw=JSON.stringify(manifest).replace('"marker":400','"marker":400.0')+'\n';
async function prepareSession(d){
 await act(async()=>ctx.startProject(d));
 await act(async()=>{await ctx.storeClosure(closure,ctx.capture());});
 await act(async()=>{await ctx.storeGate(gate,register,sha('register'),ctx.capture());});
 await act(async()=>{await ctx.storeMapping(mapping,files,ctx.capture());});
 await act(async()=>{await ctx.storeLedger({manifest,manifest_json:raw},files,ctx.capture());});
}
function setup(){
 const d=prepared();writeLocalWorkspace(saveProject(emptyWorkspace(),d),localStorage,null);
 render(<MemoryRouter initialEntries={['/proyectos']}><ReleaseSessionProvider><Capture/><Routes><Route path="/proyectos" element={<ProjectWorkspace/>}/><Route path="/caso-entrega" element={<ReleaseCase/>}/></Routes></ReleaseSessionProvider></MemoryRouter>);
 return d;
}
function inspectResponse(){
 return {schema:'dossier-receipt-inspection/v1',kind:'release_ledger',label:'Expediente exacto del cambio',declared_status:'human_drawing_review_required',
  receipt_integrity:'self_digest_and_declared_structure_consistent',file_sha256:sha(raw),bytes:Buffer.byteLength(raw),embedded_digest:{field:'manifest_sha256',sha256:manifest.manifest_sha256},
  metrics:[],references:[],scope:'No se reabrieron planos.',source_artifact_bytes_reread:false,current_project_revision_verified:false,authorship_authenticated:false,professional_approval:false};
}
function open(){
 fireEvent.change(screen.getByLabelText('Tu nombre declarado'),{target:{value:'Ana'}});
 fireEvent.click(within(screen.getByRole('region',{name:'Registro de documentos y láminas'})).getByRole('button',{name:'Inspeccionar recibo JSON'}));
}
test('explicit ledger receipt attaches one existing received metadata event, no raw bytes, progression survives revisit',async()=>{
 const d=setup();await prepareSession(d);
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspectResponse()}));
 const before=localStorage.getItem(LOCAL_KEY);
 open();expect(global.fetch).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar expediente de esta sesión'}));
 await screen.findByText('Expediente exacto del cambio');
 expect(localStorage.getItem(LOCAL_KEY)).toBe(before);
 expect(global.fetch.mock.calls[0][1].body.get('file')).toBe(ctx.state.entries.ledger.file);
 fireEvent.click(screen.getByRole('button',{name:'Adjuntar como recibido'}));
 await screen.findByText(/Recibo adjuntado como recibido/);
 const saved=readLocalWorkspace().projects[0],i=saved.items.find(x=>x.id==='register');
 expect(i.status).toBe('received');
 expect(i.evidence).toHaveLength(1);expect(i.evidence[0]).toMatchObject({name:'expediente-cambio.json',sha256:sha(raw),bytes:Buffer.byteLength(raw),revision:'A'});
 expect(saved.history.length).toBe(d.history.length+1);expect(saved.history.at(-1).type).toBe('evidence_attached');
 expect(localStorage.getItem(LOCAL_KEY)).not.toContain('marker');expect(localStorage.getItem(LOCAL_KEY)).not.toContain('source_bindings');
 expect(ctx.ledgerAttachments()).toMatchObject([{itemId:'register',revision:'A',current:true}]);
 fireEvent.click(screen.getByRole('button',{name:'Cerrar',exact:true}));
 fireEvent.click(screen.getAllByRole('link',{name:'Flujo de entrega'})[0]);
 await screen.findByText('3 de 3 recibos exactos conservados en esta sesión');
 expect(screen.getByText(/Metadatos de evidencia recibida registrados en 1 requisito/)).toBeTruthy();
 expect(screen.queryByText(/entregables marcados como preparados/)).toBeNull();
 expect(screen.getByRole('link',{name:'Revisar requisitos del proyecto'})).toBeTruthy();
});
test('stale upstream after inspecting prevents event append; fifth receipt invalidated',async()=>{
 const d=setup();await prepareSession(d);global.fetch=jest.fn(async()=>({ok:true,json:async()=>inspectResponse()}));
 const before=localStorage.getItem(LOCAL_KEY);
 open();fireEvent.click(screen.getByRole('button',{name:'Inspeccionar expediente de esta sesión'}));
 await screen.findByText('Expediente exacto del cambio');
 act(()=>ctx.invalidate('mapping'));
 await waitFor(()=>expect(screen.queryByRole('dialog')).toBeNull());
 expect(screen.getByText(/La sesión de entrega cambió/)).toBeTruthy();
 expect(ctx.state.entries.ledger).toBeUndefined();expect(localStorage.getItem(LOCAL_KEY)).toBe(before);
});
