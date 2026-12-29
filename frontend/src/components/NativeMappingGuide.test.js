import React,{useState} from 'react';
import {act,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import {createHash} from 'crypto';
import NativeMappingGuide,{ObservedField,RoleAliases,parseAliasesText} from './NativeMappingGuide';

const sha=s=>createHash('sha256').update(s).digest('hex');
const contents='ID;Model;Unit\nA;X;u\n';
const file=(body=contents,name='source.csv')=>new File([body],name,{type:'text/plain'});
beforeAll(()=>Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}}));
const report=(body=contents,format='csv',inventory={},header={cells:['ID','Model','Unit'].map((label,i)=>({label,coordinate:String.fromCharCode(65+i)+'1',kind:'text'})),omitted_cells:0,non_literal_or_empty:0,duplicate_labels:0},locator={delimiter:';'})=>({
 schema:'office-format-triage/v1',format,source_sha256:sha(body),source_bytes:body.length,read_only:true,approval_inferred:false,role_inferred:false,source_modified:false,issues:[],inventory,selected_locator:locator,selected_header_or_tags:header
});
const success=data=>({ok:true,json:async()=>data});
function select(label,option){const group=screen.queryByRole('radiogroup',{name:label});if(group){fireEvent.click(within(group).getByRole('radio',{name:option}));return;}fireEvent.mouseDown(screen.getByRole('combobox',{name:label}));fireEvent.click(screen.getByRole('option',{name:option}));}
function startCSV(){fireEvent.click(screen.getByRole('button',{name:'Elegir encabezados o tags observados · Cuadro'}));select('Separador de guía CSV','Punto y coma (;)');fireEvent.click(screen.getByRole('button',{name:'Leer etiquetas y elegir campos'}));}

test('explicit CSV scope read, exact file SHA, no inferred field mapping',async()=>{
 const f=file(),onUse=jest.fn();global.fetch=jest.fn(async()=>success(report()));
 render(<NativeMappingGuide file={f} roleLabel="Cuadro" onUse={onUse}/>);
 expect(onUse).not.toHaveBeenCalled();startCSV();
 await waitFor(()=>expect(onUse).toHaveBeenCalledTimes(1));
 expect(global.fetch).toHaveBeenCalledTimes(1);
 expect(global.fetch.mock.calls[0][1].body.get('source')).toBe(f);
 expect(JSON.parse(global.fetch.mock.calls[0][1].body.get('selection'))).toEqual({locator:{delimiter:';'}});
 expect(onUse).toHaveBeenCalledWith({file:f,sourceSha:sha(contents),format:'csv',locator:{delimiter:';'},options:['ID','Model','Unit'],formulaCount:0});
});

test.each([
 ['wrong source hash',()=>({...report(),source_sha256:'a'.repeat(64)}),'no coincide con los bytes'],
 ['duplicate header',()=>({...report(),selected_header_or_tags:{...report().selected_header_or_tags,duplicate_labels:2}}),'No hay encabezados'],
 ['nonliteral omitted',()=>({...report(),selected_header_or_tags:{...report().selected_header_or_tags,omitted_cells:1}}),'No hay encabezados'],
 ['source role inferred',()=>({...report(),role_inferred:true}),'no coincide con los bytes']
])('%s blocks explicit use',async(_,data,text)=>{
 const onUse=jest.fn();global.fetch=jest.fn(async()=>success(data()));
 render(<NativeMappingGuide file={file()} roleLabel="Cuadro" onUse={onUse}/>);
 startCSV();await screen.findByText(new RegExp(text));
 expect(onUse).not.toHaveBeenCalled();
});

test('same filename replacement invalidates pending scope before explicit use',async()=>{
 let resolve;const onUse=jest.fn();global.fetch=jest.fn(()=>new Promise(r=>{resolve=r;}));
 const view=render(<NativeMappingGuide file={file()} roleLabel="Cuadro" onUse={onUse}/>);
 startCSV();await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(1));
 view.rerender(<NativeMappingGuide file={file('different')} roleLabel="Cuadro" onUse={onUse}/>);
 await act(async()=>resolve(success(report())));
 await waitFor(()=>expect(screen.queryByRole('dialog')).toBeNull());expect(onUse).not.toHaveBeenCalled();
});

test('XLSX explicit visible worksheet and row, hidden worksheet not selectable',async()=>{
 const f=file(contents,'file.xlsx'),onUse=jest.fn(),shape={worksheets:[{worksheet:'Equipment',state:'visible',row_records:4,formula_cells:2},{worksheet:'Hidden',state:'hidden',row_records:3,formula_cells:1}]};
 global.fetch=jest.fn(async(_,opts)=>{const locator=JSON.parse(opts.body.get('selection')).locator||null;const h=report().selected_header_or_tags;return success(report(contents,'xlsx',shape,locator?{...h,cells:h.cells.map(c=>({...c,coordinate:c.coordinate.replace('1','2')}))}:null,locator));});
 render(<NativeMappingGuide file={f} roleLabel="Cuadro" onUse={onUse}/>);
 fireEvent.click(screen.getByRole('button',{name:'Elegir encabezados o tags observados · Cuadro'}));
 await screen.findByRole('radiogroup',{name:'Hoja observada de guía'});
 expect(screen.queryByRole('radio',{name:/Hidden/})).toBeNull();expect(screen.getByText(/El libro contiene fórmulas/)).toBeTruthy();select('Hoja observada de guía','Equipment · 4 filas · 2 fórmula(s)');
 fireEvent.change(screen.getByLabelText('Fila literal de encabezados de guía'),{target:{value:'2'}});
 fireEvent.click(screen.getByRole('button',{name:'Leer etiquetas y elegir campos'}));
 await waitFor(()=>expect(onUse).toHaveBeenCalledTimes(1));
 expect(onUse.mock.calls[0][0].locator).toEqual({worksheet:'Equipment',header_row:2});expect(onUse.mock.calls[0][0].formulaCount).toBe(3);
});

test('structured alias per actual canonical ID, exact raw fallback and collisions',()=>{
 function Harness(){const [value,setValue]=useState('{}');return <><RoleAliases ids={['A','B','A','']} roleLabel="Cuadro" value={value} onChange={setValue}/><output aria-label="payload">{value}</output></>;}
 render(<Harness/>);
 expect(screen.getAllByLabelText('Alias local A · Cuadro')).toHaveLength(1);
 fireEvent.change(screen.getByLabelText('Alias local A · Cuadro'),{target:{value:'B'}});
 expect(screen.getByText(/Alias no válido o colisión/)).toBeTruthy();
 fireEvent.change(screen.getByLabelText('Alias local A · Cuadro'),{target:{value:'LOCAL-7'}});
 fireEvent.change(screen.getByLabelText('Alias local B · Cuadro'),{target:{value:'LOCAL-8'}});
 expect(JSON.parse(screen.getByLabelText('payload').textContent)).toEqual({A:'LOCAL-7',B:'LOCAL-8'});
 fireEvent.click(screen.getByRole('button',{name:'Editar alias JSON avanzado · Cuadro'}));
 fireEvent.change(screen.getByLabelText('Alias JSON · Cuadro'),{target:{value:'{"A":"OTH-1"}'}});
 expect(screen.getByLabelText('Alias local A · Cuadro').value).toBe('OTH-1');
 expect(screen.getByLabelText('Alias local B · Cuadro').value).toBe('');
});

test('observed field never infers selection: exact option and manual fallback',()=>{
 const update=jest.fn();const view=render(<ObservedField guide={{options:['ID','MODEL']}} label="Columna" value="" onChange={e=>update(e.target.value)}/>);
 select('Columna','MODEL');expect(update).toHaveBeenCalledWith('MODEL');
 view.rerender(<ObservedField label="Columna" value="MODEL" onChange={e=>update(e.target.value)}/>);
 expect(screen.getByLabelText('Columna').value).toBe('MODEL');
});

test('raw alias fallback refuses duplicated keys rather than silently collapsing',()=>{
 expect(()=>parseAliasesText('{"A":"X","A":"Y"}')).toThrow(/duplicad[oa]/);
 expect(()=>parseAliasesText('{"A":"X","\\u0041":"Y"}')).toThrow(/duplicad[oa]/);
 expect(()=>parseAliasesText('{"A":99}')).toThrow();
 expect(parseAliasesText('{"A":"Q:7","B":"LOCAL-8"}')).toEqual({A:'Q:7',B:'LOCAL-8'});
});

test('DXF explicit layout and block produce only literal observed tags',async()=>{
 const f=file(contents,'source.dxf'),onUse=jest.fn();
 const shape={native_layout_inventory:true,layouts:[{layout:'Model',insert_groups:[{block:'Fixture',instances:2,observed_tags:['ID','MODEL','UNIT']}]}]};
 global.fetch=jest.fn(async(_,opts)=>{const locator=JSON.parse(opts.body.get('selection')).locator||null;return success(report(contents,'dxf',shape,locator?{observed_tags:['ID','MODEL','UNIT']}:null,locator));});
 render(<NativeMappingGuide file={f} roleLabel="Cuadro" onUse={onUse}/>);
 fireEvent.click(screen.getByRole('button',{name:'Elegir encabezados o tags observados · Cuadro'}));
 await screen.findByRole('radiogroup',{name:'Layout observado de guía'});
 select('Layout observado de guía','Model');select('Bloque observado de guía','Fixture');
 fireEvent.click(screen.getByRole('button',{name:'Leer etiquetas y elegir campos'}));
 await waitFor(()=>expect(onUse).toHaveBeenCalledTimes(1));
 expect(onUse.mock.calls[0][0]).toMatchObject({locator:{layout:'Model',block:'Fixture'},format:'dxf',options:['ID','MODEL','UNIT']});
});
