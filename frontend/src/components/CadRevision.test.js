import { fireEvent,render,screen } from '@testing-library/react';
import CadRevision from './CadRevision';

test('requires exact individual approval after preview',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({proposals:[{
    proposal_id:'p1',file:'a.dxf',id:'R-01',before:'Bodega',after:'Archivo',block:'ROOM',insert_handle:'1',attribute_handle:'2',position:[0,0,0],sha256:'abcdef'
  }],blockers:[],coverage:[],limitations:['Revisar en CAD']})}));
  render(<CadRevision/>);
  fireEvent.change(screen.getByLabelText('Archivos DXF'),{target:{files:[new File(['x'],'a.dxf')]}});
  fireEvent.change(screen.getByLabelText('ID 1'),{target:{value:'R-01'}});
  fireEvent.change(screen.getByLabelText('Valor anterior 1'),{target:{value:'Bodega'}});
  fireEvent.change(screen.getByLabelText('Valor nuevo 1'),{target:{value:'Archivo'}});
  fireEvent.click(screen.getByRole('button',{name:'Generar propuestas'}));
  const box=await screen.findByRole('checkbox',{name:/a.dxf/});
  expect(screen.getByRole('button',{name:'Descargar copias seleccionadas (0)'}).disabled).toBe(true);
  fireEvent.click(box);
  expect(screen.getByRole('button',{name:'Descargar copias seleccionadas (1)'}).disabled).toBe(false);
  fireEvent.change(screen.getByLabelText('Valor nuevo 1'),{target:{value:'Otro'}});
  expect(screen.queryByRole('checkbox',{name:/a.dxf/})).toBeNull();
});
