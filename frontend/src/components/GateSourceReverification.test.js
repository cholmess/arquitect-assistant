import React from 'react';
import {act,fireEvent,render,screen,waitFor} from '@testing-library/react';
import GateSourceReverification from './GateSourceReverification';

const open=()=>fireEvent.click(screen.getByRole('button',{name:'Releer recibo con originales exactos (opcional)'}));
const run=()=>screen.getByRole('button',{name:'Releer originales y reproducir recibo'});
const select=(name,files)=>fireEvent.change(screen.getByLabelText(name),{target:{files}});
function inputs(){
  select('Recibo para relectura',[new File(['r'],'receipt.json')]);
  select('Registro para relectura',[new File(['s'],'register.csv')]);
  select('Originales para relectura',[new File(['p'],'a.pdf'),new File(['d'],'a.dxf')]);
}
const sha='a'.repeat(64);
const proof={schema:'gate-source-reverification/v1',status:'strict_gate_report_reproduced',
 pdf_identity_policy:'strict-native-literal/v2',gate_status:'document_metadata_review_required',source_artifact_bytes_reread:true,report_semantically_reproduced:true,
 register_authority_authenticated:false,current_project_revision_verified:false,authorship_authenticated:false,professional_approval:false,whole_drawing_content_verified:false,
 counts:{metadata_verified:0,review_required:1,unmapped_pages_layouts:0,unsupported_files:0},proof_sha256:sha,
 source_bindings:Object.fromEntries(['receipt_file_sha256','gate_report_sha256','replayed_report_sha256','register_sha256','bindings_sha256','config_sha256'].map(k=>[k,sha]))};
const response=(p=proof)=>({ok:true,blob:async()=>({size:1000,text:async()=>JSON.stringify(p)})});

test('explicit separate upload, pending status retained, selection invalidates proof',async()=>{
 global.fetch=jest.fn(async()=>response());
 render(<GateSourceReverification/>);open();
 expect(run().disabled).toBe(true);inputs();expect(global.fetch).not.toHaveBeenCalled();
 fireEvent.click(run());await screen.findByText('El control reproducido sigue con revisión requerida; no resuelve sus pendientes.');
 const [url,request]=global.fetch.mock.calls[0];
 expect(url).toBe('/api/v1/issue-gate/reverify');expect(request.body.getAll('files').map(f=>f.name)).toEqual(['a.pdf','a.dxf']);
 expect(request.body.get('receipt').name).toBe('receipt.json');
 expect(request.body.get('register').name).toBe('register.csv');
 select('Originales para relectura',[new File(['s'],'new.pdf')]);
 expect(screen.queryByText('Reporte estricto reproducido con los bytes suministrados')).toBeNull();
 expect(screen.queryByRole('button',{name:'Descargar prueba exacta de relectura JSON'})).toBeNull();
});

test('closing aborts in-flight request and discards result, including delayed response',async()=>{
 let finish;global.fetch=jest.fn(()=>new Promise(resolve=>{finish=resolve;}));
 render(<GateSourceReverification/>);open();inputs();fireEvent.click(run());
 fireEvent.click(screen.getByRole('button',{name:'Cerrar y descartar relectura'}));
 expect(global.fetch.mock.calls[0][1].signal.aborted).toBe(true);
 open();expect(run().disabled).toBe(true);
 await act(async()=>finish(response()));
 expect(screen.queryByText('Reporte estricto reproducido con los bytes suministrados')).toBeNull();
});

test('reject unknown response and approval overstatement, no proof export',async()=>{
 global.fetch=jest.fn(async()=>response({...proof,professional_approval:true}));
 render(<GateSourceReverification/>);open();inputs();fireEvent.click(run());
 await screen.findByText('Respuesta de relectura no reconocida.');
 expect(screen.queryByRole('button',{name:'Descargar prueba exacta de relectura JSON'})).toBeNull();
});

test('duplicate filenames and bad extensions block network',async()=>{
 global.fetch=jest.fn();
 render(<GateSourceReverification/>);open();inputs();
 select('Originales para relectura',[new File(['a'],'a.pdf'),new File(['b'],'A.PDF')]);expect(run().disabled).toBe(true);
 select('Originales para relectura',[new File(['a'],'a.zip')]);expect(run().disabled).toBe(true);
 await waitFor(()=>expect(global.fetch).not.toHaveBeenCalled());
});

test('manual API v3 replay refuses browser result/export rather than relabeling as v2',async()=>{
 global.fetch=jest.fn(async()=>response({...proof,pdf_identity_policy:'strict-native-literal-first-outline/v3'}));
 render(<GateSourceReverification/>);open();inputs();fireEvent.click(run());
 await screen.findByText(/relectura PDF v3 por contorno sólo se admite por API manual/);
 expect(screen.queryByRole('button',{name:'Descargar prueba exacta de relectura JSON'})).toBeNull();
});
