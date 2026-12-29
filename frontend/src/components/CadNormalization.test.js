import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import CadNormalization from './CadNormalization';
test('normalization requires audit and explicit confirmation before export',async()=>{
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({status:'normalization_review_required',original_graphical_entities_verified:2,changes:[{kind:'remove_orphan_idbuffer',handle:'1'}],removed_bytes:10,limitations:['Metadata only'],confirmation_sha256:'p'})}));
 render(<MemoryRouter><CadNormalization/></MemoryRouter>);
 const audit=screen.getByRole('button',{name:'Auditar metadatos sin modificar original'});expect(audit.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('DXF para normalización'),{target:{files:[new File(['a'],'base.dxf')]}});
 fireEvent.click(audit);await screen.findByText('2 entidades gráficas verificadas');
 const exp=screen.getByRole('button',{name:'Exportar original, copia normalizada y auditoría'});expect(exp.disabled).toBe(true);
 fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo la eliminación/}));expect(exp.disabled).toBe(false);
});
