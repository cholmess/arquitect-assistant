import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import ProjectReissue from './ProjectReissue';
test('project workflow restores exact source configuration from prior issue',async()=>{
  global.fetch=jest.fn(async()=>({ok:true,json:async()=>({project:'Demo',revision:'A',source_file:'a.ifc',source_sha256:'test',config:{levels:[]},sheets:[]})}));
  render(<MemoryRouter><ProjectReissue/></MemoryRouter>);
  const open=screen.getByRole('button',{name:'Abrir proyecto desde emisión'});
  expect(open.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Paquete previo del proyecto'),{target:{files:[new File(['a'],'a.zip')]}});
  fireEvent.click(open);
  await screen.findByText('Demo · Revisión A');
  expect(screen.getByLabelText('Revisión de nueva emisión').value).toBe('B');
  expect(screen.getByRole('button',{name:'Revisar impacto y preparar nueva emisión'}).disabled).toBe(true);
});
