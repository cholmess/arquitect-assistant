import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import IfcCrossGuidReview from './IfcCrossGuidReview';

const report={baseline:{register_sha256:'before-hash'},current:{register_sha256:'after-hash'},confirmation_sha256:'comparison-hash',common_coordinates_confirmed:false,coverage:{observed_only_before:1,observed_only_after:1}};
const candidate={candidate_sha256:'candidate',tag:'D001',before:{step_id:6,guid:'old',ifc_class:'IfcDoor',name:'Old'},after:{step_id:60,guid:'new',ifc_class:'IfcDoor',name:'New'},global_tag_before:{count:1},global_tag_after:{count:1}};
const candidates={candidate_report_sha256:'candidates-report',coverage:{candidate_pairs:1,unpaired_before:0,unpaired_after:0,unpaired_reasons:{}},
  sources:{baseline:{ifc_elements_scanned:3},current:{ifc_elements_scanned:3}},candidates:[candidate],unpaired:[]};
const declared={coverage:{declared_pairs:1,changes:1,unresolved:0},declared_report_sha256:'declared-report',
  declared_pairs:[{row_sha256:'row',candidate,declared_mapping:{note:'Manual'},comparison_status:'declared_pair_with_detected_changes',
    metadata_and_length_changes:[{field:'width',before:{value_m:1},after:{value_m:2}}],unresolved_evidence:[]}]};
function textOf(blob){return new Promise(resolve=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.readAsText(blob);});}

test('candidate remains separate, explicit pair confirmation and native raw JSON download, stale edits invalidate report',async()=>{
  const rawCandidates=JSON.stringify(candidates),rawDeclared=JSON.stringify(declared).replace('"value_m":1','"value_m":1.0');
  global.fetch=jest.fn(async url=>({ok:true,text:async()=>url.endsWith('/candidates')?rawCandidates:rawDeclared}));
  URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<IfcCrossGuidReview report={report} baseline={new File(['a'],'A.ifc')} current={new File(['b'],'B.ifc')}/>);
  fireEvent.click(screen.getByRole('button',{name:'Buscar candidatos Tag exactos'}));
  await screen.findByText(/1 pares candidatos/);
  const go=screen.getByRole('button',{name:/Reverificar y comparar pares declarados/});expect(go.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Declaro vínculo documental/}));
  fireEvent.change(screen.getByLabelText('Evidencia o motivo del vínculo D001'),{target:{value:'Manual'}});
  fireEvent.change(screen.getByLabelText('Responsable que declara los vínculos'),{target:{value:'PM'}});
  expect(go.disabled).toBe(false);fireEvent.click(go);
  await screen.findByText(/Comparación separada de 1 pares declarados/);
  const body=global.fetch.mock.calls[1][1].body;
  expect(body.get('scope_profile')).toBe('products');expect(body.get('baseline_register_sha256')).toBe('before-hash');expect(body.get('candidate_report_sha256')).toBe('candidates-report');
  expect(JSON.parse(body.get('mappings_json'))).toEqual([{candidate_sha256:'candidate',before_guid:'old',after_guid:'new',confirm_mapping:true,note:'Manual'}]);
  fireEvent.click(screen.getByRole('button',{name:'Descargar candidatos sin declarar'}));
  fireEvent.click(screen.getByRole('button',{name:'Descargar comparación de pares declarados'}));
  await waitFor(()=>expect(URL.createObjectURL).toHaveBeenCalledTimes(2));
  expect(await textOf(URL.createObjectURL.mock.calls[0][0])).toBe(rawCandidates);
  expect(await textOf(URL.createObjectURL.mock.calls[1][0])).toBe(rawDeclared); // retain Python-style 1.0 spelling
  fireEvent.change(screen.getByLabelText('Evidencia o motivo del vínculo D001'),{target:{value:'Otro'}});expect(screen.queryByRole('button',{name:'Descargar comparación de pares declarados'})).toBeNull();
});
