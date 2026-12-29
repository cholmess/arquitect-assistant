import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import IfcProductDelta from './IfcProductDelta';

test('product revisions require review of both exact sources and explicit coordinate scope',async()=>{
  const report={changed_facts:1,coverage:{matched_changed:1},unresolved_comparisons:0,
    baseline:{source_file:'A.ifc',source_sha256:'old'},current:{source_file:'B.ifc',source_sha256:'new'},
    products:[{guid:'G',status:'matched_changed',before:{name:'Door A'},after:{name:'Door B'},
      changes:[{field:'name',status:'explicit_metadata_changed',before:'Door A',after:'Door B'}],unresolved:[]}],
    limitations:['Review'],confirmation_sha256:'confirmed'};
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>report,blob:async()=>new Blob(['zip'])}));
  URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<IfcProductDelta/>);
  const compare=screen.getByRole('button',{name:'Comparar registros de productos'});
  expect(compare.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('IFC anterior de productos'),{target:{files:[new File(['a'],'A.ifc')]}});
  fireEvent.change(screen.getByLabelText('IFC actual de productos'),{target:{files:[new File(['b'],'B.ifc')]}});
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo mismo marco/}));
  fireEvent.click(compare);
  await screen.findByText('1 hechos con diferencias detectadas');
  expect(global.fetch.mock.calls[0][1].body.get('confirm_common_coordinates')).toBe('true');
  const download=screen.getByRole('button',{name:/Exportar historial/});
  expect(download.disabled).toBe(true);
  fireEvent.click(screen.getByRole('button',{name:'Ver evidencia'}));
  expect(screen.getByText('name · explicit_metadata_changed')).toBeTruthy();
  fireEvent.click(screen.getByRole('checkbox',{name:/He revisado el alcance/}));
  fireEvent.click(download);
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  expect(global.fetch.mock.calls[1][1].body.get('confirmation_sha256')).toBe('confirmed');
  await waitFor(()=>expect(compare.disabled).toBe(false));
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo mismo marco/}));
  expect(screen.queryByText('1 hechos con diferencias detectadas')).toBeNull();
});

test('select IFC fact, declare all mapping details, then download only a reverified unapproved draft',async()=>{
  const report={changed_facts:2,coverage:{matched_changed:1},unresolved_comparisons:0,
    baseline:{source_file:'A.ifc',source_sha256:'old'},current:{source_file:'B.ifc',source_sha256:'new'},
    products:[{guid:'G',status:'matched_changed',before:{name:'Door A',identity_status:'unique',ifc_class:'IfcDoor'},after:{name:'Door B',identity_status:'unique',ifc_class:'IfcDoor'},
      changes:[{field:'tag',kind:'metadata',status:'explicit_metadata_changed',before:'D001',after:'D002'},
      {field:'origin_m',kind:'local_origin',status:'explicit_local_origin_changed',before:[],after:[]}],unresolved:[]}],
    limitations:['Review'],confirmation_sha256:'confirmed'};
  const draft={contract:{approved:false,changes:[{id:'EQ1',field:'tag',old:'D001',new:'D002',unit:'texto',required_roles:['schedule']}]},evidence_sha256:'verified'};
  global.fetch=jest.fn(async(url)=>({ok:true,json:async()=>url.includes('closure-draft')?draft:report,text:async()=>JSON.stringify(url.includes('closure-draft')?draft:report)}));
  URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<IfcProductDelta/>);
  fireEvent.change(screen.getByLabelText('IFC anterior de productos'),{target:{files:[new File(['a'],'A.ifc')]}});
  fireEvent.change(screen.getByLabelText('IFC actual de productos'),{target:{files:[new File(['b'],'B.ifc')]}});
  fireEvent.click(screen.getByRole('button',{name:'Comparar registros de productos'}));
  await screen.findByText('2 hechos con diferencias detectadas');
  fireEvent.click(screen.getByRole('button',{name:'Ver evidencia'}));
  expect(screen.getAllByRole('button',{name:'Mapear al cierre'})).toHaveLength(1);
  fireEvent.click(screen.getByRole('button',{name:'Mapear al cierre'}));
  const verify=screen.getByRole('button',{name:/Verificar borrador contra/});
  expect(verify.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('ID canónico de equipo'),{target:{value:'EQ1'}});
  fireEvent.change(screen.getByLabelText('Campo canónico documental'),{target:{value:'tag'}});
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Unidad documental'}));
  fireEvent.click(screen.getByRole('option',{name:'texto'}));
  fireEvent.click(screen.getByRole('checkbox',{name:'Cuadro de equipos'}));
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo este mapeo/}));
  expect(verify.disabled).toBe(false);
  fireEvent.click(verify);
  const download=await screen.findByRole('button',{name:/Descargar borrador JSON/});
  expect(download.disabled).toBe(false);
  const body=global.fetch.mock.calls[1][1].body;
  expect(body.get('confirmation_sha256')).toBe('confirmed');
  expect(JSON.parse(body.get('mappings_json'))).toEqual([{guid:'G',change_index:0,id:'EQ1',field:'tag',unit:'texto',required_roles:['schedule'],confirm_mapping:true}]);
  fireEvent.change(screen.getByLabelText('Campo canónico documental'),{target:{value:'tag2'}});
  expect(screen.queryByRole('button',{name:/Descargar borrador JSON/})).toBeNull();
  expect(verify.disabled).toBe(true);
});

test('opt-in classified metadata delta has no coordinate or closure controls and filters exact class',async()=>{
  const scope={included_occurrences:2,observed_ifc_elements:3};
  const row=(guid,cls)=>({guid,status:'matched_changed',before:{name:'Old',ifc_class:cls,identity_status:'unique'},after:{name:'New',ifc_class:cls,identity_status:'unique'},
    changes:[{field:'name',kind:'metadata',status:'explicit_metadata_changed',before:'Old',after:'New'}],unresolved:[]});
  const report={scope_profile:'authored_elements',changed_facts:2,coverage:{matched_changed:2},unresolved_comparisons:0,
    baseline:{source_file:'A.ifc',source_sha256:'old',scope_coverage:scope},current:{source_file:'B.ifc',source_sha256:'new',scope_coverage:scope},
    products:[row('W','IfcWall'),row('M','IfcMember')],limitations:['Metadata only'],confirmation_sha256:'scoped'};
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>report,blob:async()=>new Blob(['zip'])}));
  render(<IfcProductDelta/>);
  fireEvent.change(screen.getByLabelText('IFC anterior de productos'),{target:{files:[new File(['a'],'A.ifc')]}});
  fireEvent.change(screen.getByLabelText('IFC actual de productos'),{target:{files:[new File(['b'],'B.ifc')]}});
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo mismo marco/}));
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Alcance IFC de comparación'}));
  fireEvent.click(screen.getByRole('option',{name:/Elementos clasificados arquitectura/}));
  expect(screen.queryByRole('checkbox',{name:/Confirmo mismo marco/})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Comparar registros de productos'}));
  await screen.findByText(/Perfil clasificado: 2\/3 anteriores/);
  expect(global.fetch.mock.calls[0][1].body.get('scope_profile')).toBe('authored_elements');
  expect(global.fetch.mock.calls[0][1].body.get('confirm_common_coordinates')).toBe('false');
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Clase exacta IFC'}));fireEvent.click(screen.getByRole('option',{name:'IfcMember'}));
  expect(screen.getByText('1 resultados')).toBeTruthy();expect(screen.queryByText('W')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Ver evidencia'}));
  expect(screen.queryByRole('button',{name:'Mapear al cierre'})).toBeNull();
});
