import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import IssueAssembly from './IssueAssembly';
test('prior and delta must both be supplied; export is gated by review',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({project:'Pilot',previous_revision:'A',current_revision:'B',active_sheets:1,actions:[{level:'N1',discipline:'electricidad',action:'copied_unchanged',artifact_origin:{revision:'A'}}],limitations:['Reviewed documentary draft'],confirmation_sha256:'test'})}));
  render(<IssueAssembly/>);
  const preview=screen.getByRole('button',{name:'Verificar inventario y preparar paquete'});
  expect(preview.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('ZIP de emisión previa'),{target:{files:[new File(['a'],'a.zip')]}});
  fireEvent.change(screen.getByLabelText('ZIP delta de reemisión'),{target:{files:[new File(['b'],'b.zip')]}});
  expect(preview.disabled).toBe(false);fireEvent.click(preview);
  await screen.findByText('Conservar exacta');
  const exportButton=screen.getByRole('button',{name:'Exportar paquete documental cotejado'});
  expect(exportButton.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo el inventario/}));
  await waitFor(()=>expect(exportButton.disabled).toBe(false));
});
