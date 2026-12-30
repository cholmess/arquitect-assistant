import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import PlanCompiler from './PlanCompiler';
test('requires explicit coordinate confirmation and posts levels for editable package',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,blob:async()=>new Blob(['x'])}));
  URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<PlanCompiler/>);
  fireEvent.change(screen.getByLabelText('Modelos IFC para planos'),{target:{files:[new File(['a'],'a.ifc')]}});
  const button=screen.getByRole('button',{name:'Generar paquete de planos PDF + DXF'});
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Especialidad a.ifc'}));
  fireEvent.click(await screen.findByRole('option',{name:'arquitectura'}));
  expect(button.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo que los IFC/}));
  expect(button.disabled).toBe(false);
  fireEvent.click(button);
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(1));
  const req=JSON.parse(global.fetch.mock.calls[0][1].body.get('manifest'));
  expect(req.levels).toEqual([{level:'Nivel 1',section_z:1.2,band_bottom:0,band_top:3}]);
  expect(req.disciplines).toEqual({'a.ifc':'arquitectura'});
  await screen.findByText(/ZIP generado/);
});

test('confirmed native template and explicit paper rectangles are required and submitted with registered sheets',async()=>{
  const catalog={source_sha256:'a'.repeat(64),candidates:[{layout:'A3',insert_handle:'AB',block_name:'TITLE',candidate_flat_block:true,
    text_labels:[],field_tags:[{tag:'ID'},{tag:'REV'},{tag:'SCALE'}]}],flat_layouts:[]};
  const proposal={confirmation_sha256:'b'.repeat(64),selected_geometry:1,selected_fields:3,selected_labels:0,limitations:['Draft'],
    template:{paper_mm:[420,297],insertion_mm:[300,5],block_base:[0,0],entities:[{kind:'LINE',start:[0,0],end:[100,0],source_handle:'L'}]}};
  global.fetch=jest.fn(async url=>({ok:true,json:async()=>url.endsWith('/catalog')?catalog:proposal,blob:async()=>new Blob(['ZIP'])}));
  URL.createObjectURL=jest.fn(()=> 'blob:native');URL.revokeObjectURL=jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<PlanCompiler/>);
  fireEvent.change(screen.getByLabelText('Modelos IFC para planos'),{target:{files:[new File(['a'],'a.ifc')]}});
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Especialidad a.ifc'}));
  fireEvent.click(await screen.findByRole('option',{name:'arquitectura'}));
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo que los IFC/}));
  fireEvent.click(screen.getByText('Preparar plantilla editable'));
  fireEvent.click(screen.getByText('Aplicar registro de oficina'));
  fireEvent.click(screen.getByLabelText('Usar viñeta DXF nativa de oficina (opcional)'));
  const gen=screen.getByRole('button',{name:'Generar paquete de planos PDF + DXF'});
  expect(gen.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('DXF para viñeta nativa'),{target:{files:[new File(['template'],'template.dxf')]}});
  fireEvent.click(screen.getByText('Inventariar viñetas de papel'));
  await screen.findByText('1 INSERT de papel · 0 layouts');
  fireEvent.mouseDown(screen.getByLabelText('INSERT de viñeta'));
  fireEvent.click(await screen.findByRole('option',{name:'A3 · TITLE · AB'}));
  for(const [tag,role,value] of [['ID','Código lámina','A-001'],['REV','Revisión','A'],['SCALE','Escala','1:100']]){
    fireEvent.mouseDown(screen.getByLabelText('Rol explícito '+tag));
    fireEvent.click(await screen.findByRole('option',{name:role}));
    fireEvent.change(screen.getByLabelText('Nuevo valor '+tag),{target:{value}});
  }
  fireEvent.click(screen.getByLabelText('Confirmo que el layout usa mm de papel y escala nominal 1:1.'));
  fireEvent.click(screen.getByLabelText('Confirmo que las entidades seleccionadas son papelería neutra autorizada, sin firmas ni sellos.'));
  fireEvent.click(screen.getByText('Preparar viñeta editable'));
  await screen.findByLabelText('Vista aproximada de viñeta confirmable');
  fireEvent.click(screen.getByLabelText('Confirmo esta propuesta y revisaré en CAD antes de usarla.'));
  fireEvent.click(screen.getByText('Usar viñeta confirmada en planos IFC'));
  for(const [area,vals] of [['Área de viñeta',[295,2,410,50]],['Ventana del modelo',[15,60,405,250]]]){
    for(const [i,coord] of ['X mín','Y mín','X máx','Y máx'].entries())fireEvent.change(screen.getByLabelText(area+' '+coord),{target:{value:String(vals[i])}});
  }
  expect(gen.disabled).toBe(true);
  fireEvent.click(screen.getByLabelText('Confirmo estas áreas explícitas de papel, reservadas sin superposición.'));
  expect(gen.disabled).toBe(false);
  fireEvent.change(screen.getByLabelText('Área de viñeta X máx'),{target:{value:'405'}});
  expect(gen.disabled).toBe(true);
  fireEvent.click(screen.getByLabelText('Confirmo estas áreas explícitas de papel, reservadas sin superposición.'));
  fireEvent.click(gen);
  await screen.findByText(/ZIP generado/);
  const sent=global.fetch.mock.calls.at(-1)[1].body;
  const req=JSON.parse(sent.get('manifest'));
  expect(sent.get('native_template').name).toBe('template.dxf');
  expect(req.native_titleblock.confirmation_sha256).toBe('b'.repeat(64));
  expect(req.native_titleblock.placement).toEqual({schema:'office-sheet-placement/v1',reserved_rect_mm:[295,2,405,50],viewport_rect_mm:[15,60,405,250],confirm_reserved_area:true});
  expect(req.sheet_profile.sheets[0].sheet_id).toBe('ARQ-01');
});

test('separate heating ventilation gas and telecom are explicit source selections, with legacy HVAC and no inferred frame',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,blob:async()=>new Blob(['x'])}));
 URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();
 jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 const roles=['arquitectura','hvac','calefaccion','ventilacion','gas','telecomunicaciones'];
 render(<PlanCompiler/>);fireEvent.change(screen.getByLabelText('Modelos IFC para planos'),{target:{files:roles.map(r=>new File([r],r+'.ifc'))}});
 for(const role of roles){fireEvent.mouseDown(screen.getByRole('combobox',{name:'Especialidad '+role+'.ifc'}));fireEvent.click(await screen.findByRole('option',{name:role}));}
 const button=screen.getByRole('button',{name:'Generar paquete de planos PDF + DXF'});expect(button.disabled).toBe(true);expect(fetch).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo que los IFC/}));expect(button.disabled).toBe(false);fireEvent.click(button);
 await waitFor(()=>expect(fetch).toHaveBeenCalledTimes(1));const req=JSON.parse(fetch.mock.calls[0][1].body.get('manifest'));
 expect(req.disciplines).toEqual(Object.fromEntries(roles.map(r=>[r+'.ifc',r])));
 await screen.findByText(/ZIP generado/);
});
