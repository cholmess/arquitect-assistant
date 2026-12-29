import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import IfcProductRegister from './IfcProductRegister';

test('source-linked product register and explicit selected-symbol assignment',async()=>{
  const row={step_id:7,guid:'0000000000000000000007',name:'Fixture X',tag:'F1',ifc_class:'IfcLightFixture',identity_status:'unique',type_status:'explicit',
    type_assignments:[{target:{name:'Type A'}}],dimensions:[],spatial:{storey:{guid:'s1',name:'P1',identity_status:'unique'},room:{name:'R101'},space_boundaries:[]},
    placement:{status:'explicit_local_chain',origin_m:[1,2,3],upright_xy:true,rotation_deg:90}};
  const report={source_sha256:'source',register_sha256:'register',ifc_schema:'IFC4',products:[row],length_unit:{status:'explicit',metres_per_unit:1},
    coverage:{products:1,unique_product_identities:1,explicit_type_assignments:1,products_with_explicit_length_facts:0,direct_room_associations:1,
      storey_associations:1,explicit_local_placements:1,upright_placements:1,classes:{IfcLightFixture:1}},limitations:['Documental']};
  global.fetch=jest.fn(async(url)=>({ok:true,json:async()=>url.endsWith('/inspect')?report:{proposed:1,requested:1,blocked:[],limitations:['Review'],confirmation_sha256:'confirmed'},blob:async()=>new Blob(['zip'])}));
  URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<IfcProductRegister/>);
  fireEvent.change(screen.getByLabelText('IFC de productos'),{target:{files:[new File(['ifc'],'a.ifc')]}});
  fireEvent.click(screen.getByRole('button',{name:'Extraer registro de productos'}));
  await screen.findByText('1 productos · IFC4');
  const exportRegister=screen.getByRole('button',{name:/Descargar producto/});
  expect(exportRegister.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/He revisado el alcance/}));
  fireEvent.click(exportRegister);
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  expect(global.fetch.mock.calls[1][1].body.get('confirmation_sha256')).toBe('register');
  await waitFor(()=>expect(screen.getByRole('button',{name:'Seleccionar todos los resultados con GUID único'}).disabled).toBe(false));
  fireEvent.click(screen.getByRole('button',{name:'Seleccionar todos los resultados con GUID único'}));
  fireEvent.click(screen.getByRole('button',{name:'Marcador ilustrativo (no técnico)'}));
  // Loading library clears prior assignments, not current selection.
  fireEvent.click(screen.getByRole('button',{name:'Asignar símbolo a selección (1)'}));
  fireEvent.change(screen.getByLabelText('Nivel documental para P1'),{target:{value:'N1'}});
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo coordenadas comunes/}));
  fireEvent.click(screen.getByRole('button',{name:'Revisar propuesta de símbolos'}));
  await screen.findByText('1 propuestas / 1 seleccionadas');
  const req=JSON.parse(global.fetch.mock.calls[2][1].body.get('request'));
  expect(req.placements).toEqual([{guid:row.guid,symbol:'REF_MARK',discipline:'electricidad'}]);
  expect(req.storey_levels).toEqual({s1:'N1'});
  const exportOverlay=screen.getByRole('button',{name:'Exportar contrato trazable'});
  expect(exportOverlay.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo estas propuestas/}));
  fireEvent.click(exportOverlay);
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(4));
  expect(global.fetch.mock.calls[3][1].body.get('confirmation_sha256')).toBe('confirmed');
});

test('opt-in classified elements report exclusions and never exposes geometry/markers or grouped quantities',async()=>{
  const row={step_id:9,guid:'0000000000000000000009',name:'Member X',tag:'M1',ifc_class:'IfcMember',identity_status:'unique',type_status:'missing_or_ambiguous',
    type_assignments:[],dimensions:[],spatial:{storey:null,room:null,space_boundaries:[]},placement:{status:'not_requested_metadata_scope'}};
  const report={source_sha256:'source',register_sha256:'scoped',ifc_schema:'IFC4',scope_profile:'authored_elements',products:[row],length_unit:{status:'explicit',metres_per_unit:1},
    scope_coverage:{observed_ifc_elements:2,included_occurrences:1,excluded_occurrences:1,excluded_classes:{IfcBuildingElementProxy:1}},
    coverage:{products:1,unique_product_identities:1,explicit_type_assignments:0,products_with_explicit_length_facts:0,direct_room_associations:0,
      storey_associations:0,explicit_local_placements:0,upright_placements:0,classes:{IfcMember:1}},limitations:['Metadatos']};
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>report,blob:async()=>new Blob(['zip'])}));
  render(<IfcProductRegister/>);
  fireEvent.change(screen.getByLabelText('IFC de productos'),{target:{files:[new File(['ifc'],'a.ifc')]}});
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Alcance IFC del inventario'}));
  fireEvent.click(screen.getByRole('option',{name:/Elementos clasificados arquitectura/}));
  fireEvent.click(screen.getByRole('button',{name:'Extraer registro de productos'}));
  await screen.findByText(/Objetos IfcElement observados.*incluidos en perfil: 1; excluidos: 1/);
  expect(global.fetch.mock.calls[0][1].body.get('scope_profile')).toBe('authored_elements');
  expect(screen.queryByRole('button',{name:'Revisar propuesta de símbolos'})).toBeNull();
  expect(screen.queryByRole('checkbox',{name:'Seleccionar producto 9'})).toBeNull();
  expect(screen.getByRole('button',{name:/Descargar elementos, dimensiones y relaciones/})).toBeTruthy();
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Alcance IFC del inventario'}));
  fireEvent.click(screen.getByRole('option',{name:/Productos y equipos/}));
  expect(screen.queryByRole('button',{name:/Descargar elementos, dimensiones y relaciones/})).toBeNull();
});
