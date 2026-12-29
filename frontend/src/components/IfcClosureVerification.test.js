import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import IfcClosureVerification from './IfcClosureVerification';

const result={status:'mapping_mismatch',all_draft_changes_match:false,all_approved_changes_linked:false,
  coverage:{exact_mapping_matches:0,draft_changes:1,changed_or_missing_mappings:1,unlinked_approved_changes:0,output_roles_rechecked:1},
  sources:[{side:'baseline',declared_filename:'A.ifc',uploaded_filename:'Renamed.ifc',filename_matches:false,bytes:1,source_sha256:'source',register_sha256:'register'}],
  comparison_sha256:'delta',recomputed_draft_sha256:'draft',closure_contract_sha256:'contract',closure_receipt_sha256:'receipt',
  draft_pin_supplied:true,contract_pin_supplied:false,manual_declarations:{common_coordinates_declared:false,approval_declared_by:'PM',approval_reference:'ref'},
  mapped_changes:[{canonical_id:'FX-1',field:'model',output_proof_for_exact_ifc_mapping:false,status:'mapping_changed',expected:{old:'A',new:'B',unit:'texto'},
    source_evidence:{mapping:{guid:'guid'},before_identity:{step_id:1},after_identity:{step_id:2},ifc_change:{field:'tag'}},recomputed_row_sha256:'row',
    differing_fields:['new'],closure_output_proof:[{role:'schedule',native_reference:'schedule: file.xlsx / Hoja!B2',prior_declared_observed:'A',observed_value:'C',observed_unit:'texto',output_sha256:'output'}],
    manual_action:'Resolver diferencia.'}],unlinked_approved_changes:[],unsupported:['No se autentica profesional.'],evidence_packet_sha256:'packet'};

function upload(label,name){fireEvent.change(screen.getByLabelText(label),{target:{files:[new File(['x'],name)]}});}
test('requires exact original files and closure package, reports mismatch separately, invalidates stale download',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,text:async()=>JSON.stringify(result)}));
  global.URL.createObjectURL=jest.fn(()=> 'blob:demo');global.URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  render(<IfcClosureVerification/>);
  const go=screen.getByRole('button',{name:'Releer IFC y comprobar copias emitidas'});
  expect(go.disabled).toBe(true);
  upload('IFC anterior original','Renamed.ifc');upload('IFC actual original','B.ifc');upload('Borrador IFC JSON guardado','draft.json');upload('ZIP de cierre documental emitido','closure.zip');
  fireEvent.change(screen.getByLabelText('SHA del borrador IFC esperado'),{target:{value:'bad'}});expect(go.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('SHA del borrador IFC esperado'),{target:{value:'a'.repeat(64)}});expect(go.disabled).toBe(false);
  fireEvent.click(go);
  await screen.findByText(/Los IFC se reprodujeron, pero hay mapeos/);
  expect(screen.getByText(/Las copias siguientes corresponden al contrato declarado/)).toBeTruthy();
  expect(screen.getByText('schedule: file.xlsx / Hoja!B2')).toBeTruthy();
  const body=global.fetch.mock.calls[0][1].body;
  expect(body.get('expected_draft_sha256')).toBe('a'.repeat(64));
  expect(body.get('baseline').name).toBe('Renamed.ifc');
  fireEvent.click(screen.getByRole('button',{name:'Descargar paquete JSON de procedencia'}));
  expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
  upload('IFC actual original','Changed.ifc');
  expect(screen.queryByRole('button',{name:'Descargar paquete JSON de procedencia'})).toBeNull();
});
