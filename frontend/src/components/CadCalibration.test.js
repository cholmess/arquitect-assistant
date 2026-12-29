import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import CadCalibration from './CadCalibration';
test('two reference calibration is explicitly confirmed and invalidated on edits',async()=>{
 const onConfirmed=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({m_per_raw_unit:.0254,relative_disagreement:0,reference_angle_deg:90,header_disagrees:true,factor_to_header_ratio:25.4,limitations:['Review'],confirmation_sha256:'certificate'})}));
 render(<CadCalibration file={new File(['x'],'a.dxf')} inventory={{sha256:'source',layers:[]}} onConfirmed={onConfirmed}/>);
 const button=screen.getByRole('button',{name:'Comprobar dos referencias de escala'});expect(button.disabled).toBe(true);
 for(let i=1;i<=2;i++){
   fireEvent.change(screen.getByLabelText('Handle de referencia '+i),{target:{value:String(i)}});
   fireEvent.change(screen.getByLabelText('Longitud real '+i+' (m)'),{target:{value:'2.54'}});
   fireEvent.change(screen.getByLabelText('Evidencia de longitud '+i),{target:{value:'Known reference '+i}});
 }
 fireEvent.click(button);await screen.findByText(/0.0254000 m por unidad cruda/);
 fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo ambas longitudes/}));
 expect(onConfirmed).toHaveBeenLastCalledWith(expect.objectContaining({confirmation_sha256:'certificate'}));
 fireEvent.change(screen.getByLabelText('Longitud real 1 (m)'),{target:{value:'2.5'}});
 expect(onConfirmed).toHaveBeenLastCalledWith(null);
});
