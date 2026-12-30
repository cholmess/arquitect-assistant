import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import axios from 'axios';
import Upload,{CabidasUnavailable} from './Upload';
jest.mock('axios');
const certificate={superficie_terreno:1250.5,altura_maxima:24,coeficiente_constructibilidad:2,porcentaje_ocupacion:60,zona:'Z-D'};
const result={compliance_status:'ESTIMACION_PRELIMINAR',professional_approval:false,zoning_compliance_verified:false,total_surface:1250.5,max_building_surface:1450,limitations:['Escenario no verificado']};
beforeEach(()=>jest.resetAllMocks());
function setup(){return render(<MemoryRouter><Upload/></MemoryRouter>);}
const field=(label,value)=>fireEvent.change(screen.getByLabelText(label),{target:{value}});
async function prepare(){
 const {container}=setup();
 axios.post.mockResolvedValueOnce({data:{success:true,certificate_data:certificate}});
 fireEvent.change(container.querySelector('input[type=file]'),{target:{files:[new File(['fixture'],'cip.pdf',{type:'application/pdf'})]}});
 fireEvent.click(screen.getByRole('button',{name:'Extraer datos'}));
 await screen.findByRole('heading',{name:'02 · Revisar datos de origen'});
 expect([...axios.post.mock.calls[0][1].keys()]).toEqual(['file']);
 field('Altura máxima indicada (m)','21');
 field('Coeficiente de constructibilidad','1.7');
 field('Ocupación de suelo (%)','55');
 field('Número de pisos','3');
 field('Altura supuesta por piso (m)','3.2');
 fireEvent.mouseDown(screen.getByRole('combobox',{name:'Uso de escenario'}));
 fireEvent.click(screen.getByRole('option',{name:'residencial'}));
 field('Superficie bruta supuesta por vivienda (m²)','40');
 fireEvent.click(screen.getByRole('checkbox',{name:/He revisado/}));
}
test('public route fallback has no upload or calculation controls',()=>{
 const {container}=render(<MemoryRouter><CabidasUnavailable/></MemoryRouter>);
 expect(screen.getByRole('heading',{name:'Cabidas en revisión'})).toBeTruthy();
 expect(container.querySelector('input[type=file]')).toBeNull();
});
test('real workflow submits edited inputs and invalidates old result and PDF when modified',async()=>{
 await prepare();axios.post.mockResolvedValueOnce({data:result});
 fireEvent.click(screen.getByRole('button',{name:'Calcular estimación'}));
 await screen.findByRole('heading',{name:'Estimación preliminar',exact:true});
 expect(axios.post.mock.calls[1][1]).toMatchObject({certificate_data:{superficie_terreno:1250.5,altura_maxima:21,coeficiente_constructibilidad:1.7,porcentaje_ocupacion:55},floors:3,floor_height_m:3.2,min_dwelling_area:40});
 expect(screen.getByRole('button',{name:'Descargar estimación PDF'})).toBeTruthy();
 expect(screen.queryByText('APROBADO',{exact:true})).toBeNull();
 field('Número de pisos','4');
 await waitFor(()=>expect(screen.queryByRole('button',{name:'Descargar estimación PDF'})).toBeNull());
 expect(screen.getByRole('button',{name:'Calcular estimación'}).disabled).toBe(true);
});
test('old API approval is rejected and not displayed',async()=>{
 await prepare();axios.post.mockResolvedValueOnce({data:{compliance_status:'APROBADO'}});
 fireEvent.click(screen.getByRole('button',{name:'Calcular estimación'}));
 await screen.findByText(/La API no devolvió una estimación preliminar verificable/);
 expect(screen.queryByRole('button',{name:'Descargar estimación PDF'})).toBeNull();
});

test('changing reviewed inputs aborts an in-flight report for the previous scenario',async()=>{
 await prepare();axios.post.mockResolvedValueOnce({data:result});
 fireEvent.click(screen.getByRole('button',{name:'Calcular estimación'}));
 await screen.findByRole('heading',{name:'Estimación preliminar',exact:true});
 axios.post.mockImplementationOnce(()=>new Promise(()=>{}));
 fireEvent.click(screen.getByRole('button',{name:'Descargar estimación PDF'}));
 const [url,body,options]=axios.post.mock.calls[2];
 expect(url).toBe('/api/v1/reports/generate-pdf');
 expect(body).not.toHaveProperty('calculation_result');
 expect(body.parameters.floors).toBe(3);
 expect(options.signal.aborted).toBe(false);
 field('Número de pisos','4');
 expect(options.signal.aborted).toBe(true);
 expect(screen.queryByRole('button',{name:'Descargar estimación PDF'})).toBeNull();
});
