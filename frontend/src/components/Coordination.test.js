import { render, screen } from '@testing-library/react';
import Coordination from './Coordination';

test('shows the scope, explicit limitations, and disabled review until files are selected', () => {
  render(<Coordination />);
  expect(screen.getByText('Coordinación de especialidades')).toBeTruthy();
  expect(screen.getByText('Alcantarillado')).toBeTruthy();
  expect(screen.getByText('Residuos / basura')).toBeTruthy();
  expect(screen.getByText(/No es una aprobación profesional/)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Revisar paquete' }).disabled).toBe(true);
});

// Exercise the upload → review → correction loop, including version binding.
test('sends a manual correction tied to the reviewed PDF digest', async () => {
  const { fireEvent, waitFor } = require('@testing-library/react');
  const page = { file:'plans.pdf', file_sha256:'digest-test', page:1, discipline:'arquitectura', text_source:'ocr', ocr_language:'eng', sheet_codes:[{value:'A-101'}], revisions:[], effective_sheet_code:null, effective_revision:null, sheet_code_source:'unverified', revision_source:'unverified' };
  const response = { page_count:1, registered_pages:0, text_pages:1, findings:[], pages:[page], limitations:['No aprueba planos.'] };
  global.fetch = jest.fn().mockResolvedValue({ok:true,json:async()=>response});
  const { container } = render(<Coordination />);
  const file = new File(['%PDF-fake'], 'plans.pdf', {type:'application/pdf'});
  fireEvent.change(container.querySelector('input[type=file]'), {target:{files:[file]}});
  fireEvent.mouseDown(screen.getByRole('combobox', {name:'Especialidad'}));
  fireEvent.click(await screen.findByRole('option',{name:'Arquitectura'}));
  fireEvent.click(screen.getByRole('button',{name:'Revisar paquete'}));
  await screen.findByText('Registro de láminas');
  fireEvent.change(screen.getByLabelText('Código confirmado'),{target:{value:'A-101'}});
  fireEvent.change(screen.getByLabelText('Revisión confirmada'),{target:{value:'B'}});
  fireEvent.click(screen.getByRole('button',{name:'Recalcular revisión con correcciones'}));
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  const manifest=JSON.parse(global.fetch.mock.calls[1][1].body.get('manifest'));
  expect(manifest.ocr).toBe(true);
  expect(manifest.corrections).toEqual([{file:'plans.pdf',file_sha256:'digest-test',page:1,sheet_code:'A-101',revision:'B'}]);
  await screen.findByText('Registro de láminas');
  delete global.fetch;
});
