import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import ReissueReview from './ReissueReview';

test('requires explicit PDF binding before verifying and keeps human review',async()=>{
  global.fetch=jest.fn(async(url)=>({ok:true,json:async()=>url.endsWith('/inspect')?{outputs:[{source_file:'ele.dxf'}],unselected_proposals:1,reported_blockers:0}:{summary:{old_pair_found:1},results:[],pdfs:[],unselected_proposals:1,reported_blockers:0,limitations:['No autoriza emisión.']}}));
  render(<ReissueReview/>);
  fireEvent.change(screen.getByLabelText('ZIP de revisión CAD'),{target:{files:[new File(['zip'],'r.zip')]}});
  fireEvent.click(screen.getByRole('button',{name:'Releer copia CAD y selección'}));
  await screen.findByText(/1 copias/);
  const verify=screen.getByRole('button',{name:'Contrastar impresiones y preparar paquete'});
  expect(verify.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Impresiones PDF'),{target:{files:[new File(['pdf'],'e.pdf')]}});
  fireEvent.mouseDown(screen.getByRole('combobox',{name:'PDF de ele.dxf'}));
  fireEvent.click(await screen.findByRole('option',{name:'e.pdf'}));
  expect(verify.disabled).toBe(false);
  fireEvent.click(verify);
  await screen.findByText('Par anterior localizado: 1');
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  expect(JSON.parse(global.fetch.mock.calls[1][1].body.get('manifest'))).toEqual({'ele.dxf':'e.pdf'});
  expect(screen.getByRole('button',{name:'Descargar paquete para revisión humana'})).toBeTruthy();
});
