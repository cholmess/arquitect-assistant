import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import ReleaseLedger from './ReleaseLedger';

const report={manifest:{
  status:'human_drawing_review_required',counts:{changes:1,role_checks:3,metadata_matched_links:1,drawing_content_reviewed:0,blockers:0},
  approval:{declared_by:'Profesional',reference:'CO-42'},blockers:[],tabular_warnings:[],
  cases:[{canonical_id:'P-01',field:'material',old:'PVC',new:'HDPE',unit:'texto',roles:[{role:'schedule',file:'cuadro.csv',record:2,column:'Material',observed:'HDPE',observed_unit:'texto'}],
    sheet_links:[{sheet_id:'A101',declared_revision:'B',current_revision:'B',discipline:'arquitectura',metadata_status:'metadata_receipt_matches_current_register',drawing_content_status:'not_reviewed',evidence:{pdf:{filename:'a.pdf',page:1},dxf:{filename:'a.dxf',layout:'SHEET'}}}]}],
  manifest_sha256:'a'.repeat(64)},manifest_json:'{}',checklist_csv:'manifest_sha256,human_reviewer,human_decision\n'};
function setup(){
  render(<MemoryRouter><ReleaseLedger/></MemoryRouter>);
  const button=screen.getByRole('button',{name:'Preparar expediente de cambio'});
  expect(button.disabled).toBe(true);
  for(const [name,file] of [['ZIP de cierre de cambios','closure.zip'],['JSON de control de entrega','gate.json'],['Registro actual de láminas','reg.csv'],['Vínculos cambio a lámina','map.csv']]){
    fireEvent.change(screen.getByLabelText(name),{target:{files:[new File(['x'],file)]}});
  }
  expect(button.disabled).toBe(false);return button;
}
test('joins four uploaded artifacts but preserves human drawing review',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>report}));
  fireEvent.click(setup());
  await screen.findByText('Evidencias conciliadas: falta revisar el contenido real de los planos');
  expect(screen.getByText('Contenido del plano: no revisado')).toBeTruthy();
  expect(screen.getByRole('button',{name:'Descargar expediente JSON'})).toBeTruthy();
  expect(global.fetch.mock.calls[0][1].body.get('closure').name).toBe('closure.zip');
  expect(global.fetch.mock.calls[0][1].body.get('mapping').name).toBe('map.csv');
});
test('blocked report cannot be mistaken for release approval',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...report,manifest:{...report.manifest,status:'blocked',counts:{...report.manifest.counts,blockers:1},blockers:[{reason:'gate_package_review_required'}]}})}));
  fireEvent.click(setup());
  await screen.findByText('Expediente bloqueado: faltan evidencias o hay discrepancias');
  expect(screen.getByText('El control de entrega contiene pendientes, archivos no verificables o documentos sin vínculo.')).toBeTruthy();
});
test('changing supplied evidence clears result, inputs locked in flight',async()=>{
  let resolve;
  global.fetch=jest.fn(()=>new Promise(r=>{resolve=r;}));
  const b=setup();fireEvent.click(b);
  expect(screen.getByLabelText('Registro actual de láminas').disabled).toBe(true);
  resolve({ok:true,json:async()=>report});
  await screen.findByText('Evidencias conciliadas: falta revisar el contenido real de los planos');
  fireEvent.change(screen.getByLabelText('Registro actual de láminas'),{target:{files:[new File(['new'],'new.csv')]}});
  expect(screen.queryByText('Evidencias conciliadas: falta revisar el contenido real de los planos')).toBeNull();
  await waitFor(()=>expect(b.disabled).toBe(true));
});

test('native evidence displays precise worksheet and Word table coordinates',async()=>{
 const nativeRoles=[{role:'schedule',file:'equipos.xlsx',format:'xlsx',worksheet:'Equipos',cell_reference:'B3',observed:'MX-B',observed_unit:'texto'},
 {role:'spec_register',file:'eett.docx',format:'docx',table_index:1,table_row:2,cell_column:2,cell_reference:'T1:R2:C2',observed:'MX-B',observed_unit:'texto'}];
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...report,manifest:{...report.manifest,cases:[{...report.manifest.cases[0],roles:nativeRoles}]}})}));
 fireEvent.click(setup());
 await screen.findByText(/Equipos!B3/);
 expect(screen.getByText(/tabla 1 · fila 2 · columna 2/)).toBeTruthy();
});

test('manual v3 ledger response is explicitly unsupported in browser, no export',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({...report,manifest:{...report.manifest,gate_pdf_identity_policy:'strict-native-literal-first-outline/v3'}})}));
 fireEvent.click(setup());
 await screen.findByText(/expediente PDF v3 por contorno sólo se admite por API manual/);
 expect(screen.queryByRole('button',{name:'Descargar expediente JSON'})).toBeNull();
});
