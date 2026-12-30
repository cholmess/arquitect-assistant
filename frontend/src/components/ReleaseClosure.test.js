import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent, within } from '@testing-library/react';
import ReleaseClosure,{commonUnitCandidates,validCanonicalToken,validClosureLiteral} from './ReleaseClosure';

const reviewed = {
  status: 'review_required', preview_sha256: 'preview-hash', contract_sha256: 'contract-hash',
  sources: { 'demo-cuadro.csv': { role: 'schedule', sha256: 'source-hash', mapping_sha256: 'mapping-hash' } },
  proposals: [{ proposal_id: 'proposal-hash' }],
  blockers: [],
  coverage: [
    { canonical_id: 'FX-01', role: 'schedule', field: 'modelo', old: 'MX-100', new: 'MX-200',
      unit: 'texto', observed: 'MX-100', observed_unit: 'texto', file: 'demo-cuadro.csv',
      record: 2, column: 'Modelo', status: 'proposed', proposal_id: 'proposal-hash' },
    { canonical_id: 'FX-01', role: 'spec_register', field: 'modelo', old: 'MX-100', new: 'MX-200',
      unit: 'texto', observed: 'MX-200', status: 'already_current' }
  ]
};
const approve = () => fireEvent.click(screen.getByLabelText(/Declaro que estos cambios/));
const example = () => fireEvent.click(screen.getByRole('button', { name: 'Cargar ejemplo sintético completo' }));
const checkButton = () => screen.getByRole('button', { name: 'Verificar dependencias' });
const exportButton = () => screen.getByRole('button', { name: 'Descargar copias verificadas y evidencia' });

afterEach(() => jest.restoreAllMocks());

test('synthetic onboarding requires approval; sends exact role mappings and requires preview confirmation', async () => {
  global.fetch = jest.fn(async () => ({ ok: true, json: async () => reviewed, blob: async () => new Blob(['zip']) }));
  window.URL.createObjectURL = jest.fn(() => 'blob:zip');
  window.URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  render(<ReleaseClosure/>);
  expect(checkButton().disabled).toBe(true);
  example();
  expect(screen.getByText(/Modo ejemplo sintético/)).toBeTruthy();
  expect(checkButton().disabled).toBe(true);
  approve();
  expect(checkButton().disabled).toBe(false);
  fireEvent.click(checkButton());
  await screen.findByText('1 cambios propuestos');
  expect(screen.getByRole('list', { name: 'Etapas del cierre' }).querySelector('[aria-current="step"]')).toHaveTextContent('Revisión');
  const entry = screen.getByText('FX-01 · modelo · Cuadro de equipos / artefactos').closest('.closure-entry');
  expect(within(entry).getByText('Autorizado')).toBeVisible();
  expect(within(entry).getByText('MX-200 (texto)')).toBeVisible();
  expect(within(entry).getByText('Observado en fuente')).toBeVisible();
  expect(within(entry).getByText('MX-100 (texto)')).toBeVisible();
  expect(within(entry).getByText('demo-cuadro.csv · Registro 2 · Modelo')).toBeVisible();

  const form = global.fetch.mock.calls[0][1].body;
  expect(form.getAll('files').map(f => f.name)).toEqual(['demo-cuadro.csv', 'demo-presupuesto.csv', 'demo-especificaciones.csv']);
  expect(JSON.parse(form.get('contract')).approved).toBe(true);
  expect(JSON.parse(form.get('mappings'))['demo-presupuesto.csv'].aliases).toEqual({ 'FX-01': 'P-01' });
  expect(exportButton().disabled).toBe(true);
  fireEvent.click(screen.getByLabelText(/Revisé las dependencias/));
  expect(exportButton().disabled).toBe(false);
  fireEvent.click(exportButton());
  await screen.findByText(/El ZIP de cierre o su recibo no coincide/);
  expect(window.URL.createObjectURL).not.toHaveBeenCalled();
  expect(JSON.parse(global.fetch.mock.calls[1][1].body.get('confirmation'))).toEqual({
    preview_sha256: 'preview-hash', approved_proposal_ids: ['proposal-hash']
  });
});

test('blocked coverage prevents export; correcting a field discards preview with no stale confirmation', async () => {
  global.fetch = jest.fn(async () => ({
    ok: true,
    json: async () => ({ ...reviewed, status: 'blocked', blockers: [{ reason: 'unit_mismatch', file: 'demo-cuadro.csv', canonical_id: 'FX-01' }] })
  }));
  render(<ReleaseClosure/>);
  example(); approve(); fireEvent.click(checkButton());
  await screen.findByText(/Emisión bloqueada/);
  expect(exportButton().disabled).toBe(true);
  expect(screen.getByLabelText(/Revisé las dependencias/).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Columna ID · Cuadro de equipos / artefactos'), { target: { value: 'Otro ID' } });
  expect(screen.queryByRole('button', { name: 'Descargar copias verificadas y evidencia' })).toBeNull();
});

test('import JSON does not inherit approval or files', async () => {
  global.fetch = jest.fn();
  render(<ReleaseClosure/>);
  fireEvent.click(screen.getByText('Importar contrato y mapeos JSON'));
  fireEvent.click(screen.getByRole('button', { name: 'Rellenar JSON de ejemplo' }));
  fireEvent.click(screen.getByRole('button', { name: 'Importar configuración' }));
  expect(screen.getByLabelText('Responsable que autorizó el cambio').value).toBe('Profesional DEMO');
  expect(screen.getByLabelText(/Declaro que estos cambios/).checked).toBe(false);
  approve();
  expect(checkButton().disabled).toBe(true);
  expect(global.fetch).not.toHaveBeenCalled();
});

test('changing authorized value after successful preview invalidates technical approval and review', async () => {
  global.fetch = jest.fn(async () => ({ ok: true, json: async () => reviewed }));
  render(<ReleaseClosure/>);
  example(); approve(); fireEvent.click(checkButton());
  await screen.findByText('1 cambios propuestos');
  fireEvent.click(screen.getByLabelText(/Revisé las dependencias/));
  fireEvent.change(screen.getByLabelText('Valor aprobado 1'), { target: { value: 'MX-300' } });
  expect(screen.queryByText('1 cambios propuestos')).toBeNull();
  expect(screen.getByLabelText(/Declaro que estos cambios/).checked).toBe(false);
  expect(checkButton().disabled).toBe(true);
});

test('XLSX role uses explicit worksheet and header instead of CSV delimiter', async () => {
  global.fetch = jest.fn(async () => ({ ok: true, json: async () => reviewed }));
  render(<ReleaseClosure/>);
  example(); approve();
  fireEvent.change(screen.getByLabelText('Archivo Cuadro de equipos / artefactos'), {
    target: { files: [new File(['zip'], 'cuadro.xlsx')] }
  });
  expect(checkButton().disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Hoja XLSX · Cuadro de equipos / artefactos'), { target: { value: 'Equipos' } });
  fireEvent.change(screen.getByLabelText('Fila de encabezados · Cuadro de equipos / artefactos'), { target: { value: '3' } });
  expect(checkButton().disabled).toBe(false);
  fireEvent.click(checkButton());
  await screen.findByText('1 cambios propuestos');
  const mapping = JSON.parse(global.fetch.mock.calls[0][1].body.get('mappings'))['cuadro.xlsx'];
  expect(mapping.worksheet).toBe('Equipos');
  expect(mapping.header_row).toBe(3);
  expect(mapping.delimiter).toBeUndefined();
});

test('read-only workbook shows exact manual cell instruction and permits review JSON, never closure ZIP', async () => {
  global.fetch = jest.fn(async () => ({
    ok: true, json: async () => ({
      ...reviewed, status: 'blocked',
      blockers: [{ reason: 'xlsx_formula_workbook_read_only', file: 'cuadro.xlsx' }],
      coverage: [{ canonical_id: 'FX-01', role: 'schedule', field: 'modelo', old: 'MX-100', new: 'MX-200',
        unit: 'texto', observed: 'MX-100', file: 'cuadro.xlsx', worksheet: 'Equipos', cell_reference: 'B3',
        cell_reason: 'formula_workbook', status: 'xlsx_read_only_instruction' }]
    })
  }));
  window.URL.createObjectURL = jest.fn(() => 'blob:review');
  window.URL.revokeObjectURL = jest.fn();
  const click = jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
    expect(this.download).toBe('revision-documental.json');
  });
  render(<ReleaseClosure/>);
  example(); approve(); fireEvent.click(checkButton());
  await screen.findByText(/Equipos!B3/);
  expect(exportButton().disabled).toBe(true);
  fireEvent.click(screen.getByRole('button', { name: 'Descargar informe de revisión e instrucciones' }));
  expect(click).toHaveBeenCalled();
  expect(global.fetch).toHaveBeenCalledTimes(1);
});

test('explicit DOCX table and header mapping are sent without CSV delimiter', async () => {
  global.fetch = jest.fn(async () => ({ ok: true, json: async () => reviewed }));
  render(<ReleaseClosure/>);
  example(); approve();
  fireEvent.change(screen.getByLabelText('Archivo Registro de especificaciones'), {
    target: { files: [new File(['docx'], 'eett.docx')] }
  });
  fireEvent.change(screen.getByLabelText('Tabla directa DOCX · Registro de especificaciones'), { target: { value: '2' } });
  fireEvent.change(screen.getByLabelText('Fila de encabezados · Registro de especificaciones'), { target: { value: '3' } });
  expect(checkButton().disabled).toBe(false);
  fireEvent.click(checkButton());
  await screen.findByText('1 cambios propuestos');
  const mapping = JSON.parse(global.fetch.mock.calls[0][1].body.get('mappings'))['eett.docx'];
  expect(mapping.table_index).toBe(2);
  expect(mapping.header_row).toBe(3);
  expect(mapping.delimiter).toBeUndefined();
});

test('Office demo loads actual three-format assets and requires human approval again', async () => {
  const config = {
    contract: { approved: true, approved_by: 'DEMOSTRACIÓN', approval_ref: 'CO-42', changes: [
      { id: 'FX-01', field: 'model', old: 'A', new: 'B', unit: 'texto', required_roles: ['schedule', 'boq', 'spec_register'] }
    ] },
    mappings: {
      'demo-equipos.xlsx': { role: 'schedule', worksheet: 'Equipos', header_row: 1, id_column: 'ID', aliases: {}, fields: { model: { value_column: 'Modelo', fixed_unit: 'texto' } } },
      'demo-presupuesto.csv': { role: 'boq', delimiter: ';', id_column: 'ID', aliases: {}, fields: { model: { value_column: 'Modelo', fixed_unit: 'texto' } } },
      'demo-eett.docx': { role: 'spec_register', table_index: 1, header_row: 1, id_column: 'ID', aliases: {}, fields: { model: { value_column: 'Modelo', fixed_unit: 'texto' } } }
    }
  };
  global.fetch = jest.fn(async url => url.endsWith('configuration.json') ?
    { ok: true, json: async () => config } : url.includes('/examples/') ?
      { ok: true, blob: async () => new Blob(['synthetic']) } : { ok: true, json: async () => reviewed });
  render(<ReleaseClosure/>);
  fireEvent.click(screen.getByRole('button', { name: 'Cargar ejemplo Office: DOCX + XLSX + CSV' }));
  await screen.findByText('demo-eett.docx');
  expect(screen.getByText('demo-equipos.xlsx')).toBeTruthy();
  expect(checkButton().disabled).toBe(true);
  approve(); fireEvent.click(checkButton());
  await screen.findByText('1 cambios propuestos');
  const body = global.fetch.mock.calls[4][1].body;
  expect(body.getAll('files').map(f => f.name)).toEqual(['demo-equipos.xlsx', 'demo-presupuesto.csv', 'demo-eett.docx']);
});

test('Office plus native DXF demo explicitly maps attributes and reconfirms approval', async () => {
  const config={
    contract:{approved:true,approved_by:'DEMO',approval_ref:'CO-42',changes:[
      {id:'FX-01',field:'modelo',old:'MX-A',new:'MX-B',unit:'texto',required_roles:['schedule','boq','spec_register']}
    ]},
    mappings:{
      'demo-equipos.xlsx':{role:'schedule',worksheet:'Equipos',header_row:1,id_column:'ID',aliases:{},fields:{modelo:{value_column:'Modelo',unit_column:'Unidad'}}},
      'demo-presupuesto.csv':{role:'boq',delimiter:';',id_column:'ID',aliases:{},fields:{modelo:{value_column:'Modelo',unit_column:'Unidad'}}},
      'demo-eett.docx':{role:'spec_register',table_index:1,header_row:1,id_column:'ID',aliases:{},fields:{modelo:{value_column:'Modelo',unit_column:'Unidad'}}}
    }
  };
  const cadCoverage={canonical_id:'FX-01',field:'modelo',role:'native_dxf',old:'MX-A',new:'MX-B',unit:'texto',observed:'MX-A',file:'demo-equipos.dxf',format:'dxf',layout:'Model',insert_handle:'31',attribute_handle:'32',attribute_tag:'MODEL',local_id:'FX-01',status:'proposed',proposal_id:'dxf-id'};
  global.fetch=jest.fn(async url=>url.endsWith('configuration.json')?{ok:true,json:async()=>config}:url.includes('/examples/')?{ok:true,blob:async()=>new Blob(['synthetic'])}:{ok:true,json:async()=>({...reviewed,coverage:[cadCoverage]})});
  render(<ReleaseClosure/>);
  fireEvent.click(screen.getByRole('button',{name:'Cargar ejemplo Office + DXF nativo'}));
  await screen.findByText('demo-equipos.dxf');
  expect(screen.getByLabelText('Layout DXF exacto').value).toBe('Model');
  expect(screen.getByLabelText('Tag ATTRIB valor modelo').value).toBe('MODEL');
  expect(checkButton().disabled).toBe(true);
  approve();fireEvent.click(checkButton());
  await screen.findByText(/Layout Model · INSERT 31 · ATTRIB MODEL/);
  const form=global.fetch.mock.calls[5][1].body;
  expect(form.getAll('files').map(f=>f.name)).toEqual(['demo-equipos.xlsx','demo-presupuesto.csv','demo-eett.docx','demo-equipos.dxf']);
  const m=JSON.parse(form.get('mappings'))['demo-equipos.dxf'];
  expect(m).toEqual({role:'native_dxf',layout:'Model',block:'DEMO_EQUIPMENT',id_tag:'ID',aliases:{},fields:{modelo:{attribute_tag:'MODEL',unit_tag:'UNIT'}}});
  expect(screen.getByText(/fuente DXF original se incluye/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Tag ATTRIB valor modelo'),{target:{value:'OTHER'}});
  expect(screen.queryByText(/Layout Model · INSERT 31/)).toBeNull();
});

test('explicit common declared unit fills only empty fixed mappings and clears prior preview', async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>reviewed}));
 render(<ReleaseClosure/>);example();approve();fireEvent.click(checkButton());await screen.findByText('1 cambios propuestos');
 const unit=screen.getByLabelText('Unidad fija modelo · Cuadro de equipos / artefactos');
 fireEvent.change(unit,{target:{value:''}});
 expect(screen.queryByText('1 cambios propuestos')).toBeNull();
 const button=screen.getByRole('button',{name:'Confirmar y aplicar unidad «texto» a 1 rol · modelo'});
 expect(unit.value).toBe('');fireEvent.click(button);expect(unit.value).toBe('texto');
 expect(screen.queryByRole('button',{name:/Confirmar y aplicar unidad/})).toBeNull();
 fireEvent.click(checkButton());await screen.findByText('1 cambios propuestos');
 const mappings=JSON.parse(global.fetch.mock.calls[1][1].body.get('mappings'));
 expect(mappings['demo-presupuesto.csv'].fields.modelo).toEqual({value_column:'Descripcion',unit_column:'Unidad'});
 expect(mappings['demo-especificaciones.csv'].fields.modelo).toEqual({value_column:'Modelo',unit_column:'Unidad'});
});

test('common unit candidates abstain on mixed/blank contract units and preserve explicit tag, column and nonempty fixed values',()=>{
 const file=new File(['a'],'x.csv');const roles=['schedule','boq','spec_register','native_dxf'];
 const row={field:'modelo',unit:'texto',required_roles:roles};
 const artifact=b=>({file,fields:{modelo:b}});
 const a={schedule:artifact({value_column:'Modelo',fixed_unit:''}),boq:artifact({value_column:'Desc',unit_column:''}),spec_register:artifact({value_column:'Model',fixed_unit:' '}),native_dxf:artifact({attribute_tag:'MODEL',unit_tag:''})};
 expect(commonUnitCandidates([row],a)).toEqual([{field:'modelo',unit:'texto',roles:['schedule']}]);
 for(const unit of ['',' ','TEXT','texto '])expect(commonUnitCandidates([row,{...row,unit}],a)).toEqual([]);
 expect(commonUnitCandidates([row],{...a,schedule:{...a.schedule,file:null}})).toEqual([]);
 expect(commonUnitCandidates([row],{...a,schedule:artifact({value_column:'Modelo',fixed_unit:'mm'})})).toEqual([]);
});

test('invalid natural-language canonical field blocks mapping and verification without conversion or lost roles',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>reviewed}));
 render(<ReleaseClosure/>);example();
 const field=screen.getByLabelText('Campo 1'),id=screen.getByLabelText('ID de equipo 1');
 expect(screen.getByText(/Identificador canónico, por ejemplo referencia_catalogo/)).toBeTruthy();
 for(const bad of ['Referencia catálogo','referencia catalogo','_modelo','modelo ','x'.repeat(129)]){
  fireEvent.change(field,{target:{value:bad}});
  expect(field.value).toBe(bad);expect(field.getAttribute('aria-invalid')).toBe('true');
  expect(screen.getByText(/Campo canónico inválido/)).toBeTruthy();
  expect(screen.queryByLabelText('Archivo Cuadro de equipos / artefactos')).toBeNull();
  approve();expect(checkButton().disabled).toBe(true);
  expect(global.fetch).not.toHaveBeenCalled();
 }
 fireEvent.change(field,{target:{value:'modelo'}});
 expect(field.getAttribute('aria-invalid')).toBe('false');
 expect(screen.getByLabelText('Archivo Cuadro de equipos / artefactos')).toBeTruthy();
 fireEvent.change(id,{target:{value:'EQ DOS'}});
 expect(id.getAttribute('aria-invalid')).toBe('true');approve();expect(checkButton().disabled).toBe(true);
 fireEvent.change(id,{target:{value:'FX-01'}});
 expect(screen.getByLabelText(/Declaro que estos cambios/).checked).toBe(false);
 approve();expect(checkButton().disabled).toBe(false);fireEvent.click(checkButton());
 await screen.findByText('1 cambios propuestos');
 expect(JSON.parse(global.fetch.mock.calls[0][1].body.get('contract')).changes[0]).toMatchObject({id:'FX-01',field:'modelo',required_roles:['schedule','boq','spec_register']});
 expect(validCanonicalToken('A._:/-9')).toBe(true);expect(validCanonicalToken('a\n')).toBe(false);
 expect(validCanonicalToken('a'.repeat(128))).toBe(true);expect(validCanonicalToken('a'.repeat(129))).toBe(false);
});

test('canonical ASCII grammar and literal Unicode/negative value parity',()=>{
 for(const valid of ['a','0','A._:/-9','a'.repeat(128)])expect(validCanonicalToken(valid)).toBe(true);
 for(const invalid of [null,0,'','-1','+1','_a','é','Ａ','😀','a\n','a\u0000','a\u00a0','a'.repeat(129)])expect(validCanonicalToken(invalid)).toBe(false);
 for(const valid of ['Ana Pérez','-12','-12,34','-١٢.٣','😀'.repeat(256),'a\u2028b'])expect(validClosureLiteral(valid)).toBe(true);
 for(const invalid of [null,0,'',' Ana','Ana ','=formula','＋12','－12','-abc','a\u202e','a\u0000','😀'.repeat(257)])expect(validClosureLiteral(invalid)).toBe(false);
});

test('invalid authority reference or value does not submit a contract; a negative literal survives exactly',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>reviewed}));render(<ReleaseClosure/>);example();
 const auth=screen.getByLabelText('Referencia de aprobación'),value=screen.getByLabelText('Valor aprobado 1');
 fireEvent.change(auth,{target:{value:'=formula'}});approve();expect(checkButton().disabled).toBe(true);
 expect(auth.getAttribute('aria-invalid')).toBe('true');expect(global.fetch).not.toHaveBeenCalled();
 fireEvent.change(auth,{target:{value:'CO-42'}});fireEvent.change(value,{target:{value:'＋1'}});approve();
 expect(value.getAttribute('aria-invalid')).toBe('true');expect(checkButton().disabled).toBe(true);
 fireEvent.change(value,{target:{value:'-1,25'}});approve();expect(checkButton().disabled).toBe(false);
 fireEvent.click(checkButton());await screen.findByText('1 cambios propuestos');
 expect(JSON.parse(global.fetch.mock.calls[0][1].body.get('contract')).changes[0].new).toBe('-1,25');
});

test('duplicate canonical target cannot submit a declared change contract',()=>{
 global.fetch=jest.fn();render(<ReleaseClosure/>);example();
 fireEvent.click(screen.getByRole('button',{name:'Añadir cambio'}));
 for(const [label,value] of [['ID de equipo 2','FX-01'],['Campo 2','modelo'],['Valor anterior 2','MX-100'],['Valor aprobado 2','MX-300'],['Unidad 2','texto']])
  fireEvent.change(screen.getByLabelText(label),{target:{value}});
 approve();expect(screen.getByText('No repitas un mismo ID y campo canónico en más de un cambio.')).toBeTruthy();
 expect(checkButton().disabled).toBe(true);expect(global.fetch).not.toHaveBeenCalled();
});
