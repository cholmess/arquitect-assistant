import { fireEvent, render, screen, within } from '@testing-library/react';
import EditionComparison from './EditionComparison';

test('compares separately scoped issues and presents evidence without approval',async()=>{
  const page={file:'new.pdf',page:1,effective_sheet_code:'ELE-101',effective_revision:'B'};
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({
    baseline:{page_count:1,unknown_pages:[],findings:[]},current:{page_count:1,unknown_pages:[],findings:[]},
    changes:[{sheet_code:'ARQ-101',status:'difference_detected',signals:['render_changed'],before:[],after:[]}],
    reference_review_queue:[{referencing_sheet:page,target_sheet:'ARQ-101',target_change:'difference_detected',evidence:{text:'VER PLANO ARQ-101'}}],limitations:['Requiere revisión profesional.']
  })}));
  render(<EditionComparison/>);
  fireEvent.change(screen.getByLabelText('Emisión base'),{target:{files:[new File(['a'],'old.pdf',{type:'application/pdf'})]}});
  fireEvent.change(screen.getByLabelText('Emisión nueva'),{target:{files:[new File(['b'],'new.pdf',{type:'application/pdf'})]}});
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Especialidad Emisión base 1'}));
  fireEvent.click(within(screen.getByRole('listbox')).getByText('Arquitectura'));
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'Especialidad Emisión nueva 1'}));
  fireEvent.click(within(screen.getByRole('listbox')).getByText('Electricidad'));
  fireEvent.click(screen.getByRole('button',{name:'Comparar paquetes'}));
  expect(await screen.findByText('ELE-101 → ARQ-101')).toBeTruthy();
  expect(screen.getByText('Evidencia: VER PLANO ARQ-101')).toBeTruthy();
  const body=global.fetch.mock.calls[0][1].body;
  expect(body.get('baseline').name).toBe('old.pdf');
  expect(body.get('current').name).toBe('new.pdf');
  expect(JSON.parse(body.get('manifest')).current_disciplines).toEqual(['electricidad']);
  expect(screen.getByText('Requiere revisión profesional.')).toBeTruthy();
});
