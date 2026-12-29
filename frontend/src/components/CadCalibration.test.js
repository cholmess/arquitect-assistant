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

test('calibration propagates confirmed original-analysis certificate',async()=>{
 const onConfirmed=jest.fn(),certificate={source_sha256:'source',confirmation_sha256:'original-report',confirm_analysis_only:true};
 global.fetch=jest.fn(async(url)=>({ok:true,json:async()=>url.endsWith('/lines')?{lines:[],total_lines:0}:{m_per_raw_unit:.0254,relative_disagreement:0,reference_angle_deg:90,header_disagrees:false,limitations:['Review'],confirmation_sha256:'scale-certificate'}}));
 render(<CadCalibration file={new File(['x'],'a.dxf')} inventory={{sha256:'source',layers:[{name:'REF',entities:{LINE:2}}]}} sourceAnalysis={certificate} onConfirmed={onConfirmed}/>);
 expect(screen.getByText(/Calibración en lectura original confirmada/)).toBeTruthy();
 fireEvent.mouseDown(screen.getByRole('combobox',{name:'Capa de líneas de control'}));
 fireEvent.click(await screen.findByRole('option',{name:/REF/}));
 fireEvent.click(screen.getByRole('button',{name:'Listar líneas de referencia'}));
 await screen.findByText(/0 líneas planas/);
 expect(JSON.parse(fetch.mock.calls[0][1].body.get('source_analysis'))).toEqual(certificate);
 for(let i=1;i<=2;i++){
   fireEvent.change(screen.getByLabelText('Handle de referencia '+i),{target:{value:String(i)}});
   fireEvent.change(screen.getByLabelText('Longitud real '+i+' (m)'),{target:{value:'2.54'}});
   fireEvent.change(screen.getByLabelText('Evidencia de longitud '+i),{target:{value:'Known reference '+i}});
 }
 fireEvent.click(screen.getByRole('button',{name:'Comprobar dos referencias de escala'}));await screen.findByText(/0.0254000 m por unidad cruda/);
 expect(JSON.parse(fetch.mock.calls[1][1].body.get('request')).source_analysis).toEqual(certificate);
 fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo ambas longitudes/}));
 expect(onConfirmed).toHaveBeenLastCalledWith(expect.objectContaining({request:expect.objectContaining({source_analysis:certificate}),confirmation_sha256:'scale-certificate'}));
});
