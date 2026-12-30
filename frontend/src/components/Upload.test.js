import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import axios from 'axios';
import Upload,{CabidasUnavailable} from './Upload';
jest.mock('axios');
const certificate={superficie_terreno:1250.5,altura_maxima:24,coeficiente_constructibilidad:2,porcentaje_ocupacion:60,zona:'Z-D'};
const result={compliance_status:'ESTIMACION_PRELIMINAR',professional_approval:false,zoning_compliance_verified:false,total_surface:1250.5,max_height:21,requested_floors:3,allowed_floors:3,floor_height_m:3.2,zone_type:'residencial',source_zone:'Z-D',min_dwelling_area:40,constructibility_limit_surface:2125.85,max_occupation_surface:687.775,occupation_floor_limit_surface:2063.325,max_building_surface:2063.325,constructibility_utilization:97.05882352941177,dwelling_units_max:51,input_sources:{superficie_terreno:'certificate_extracted',altura_maxima:'operator_declared',coeficiente_constructibilidad:'operator_declared',porcentaje_ocupacion:'operator_declared'},limitations:['Escenario no verificado']};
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
 await screen.findByText(/La API no devolvió una estimación preliminar completa/);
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

test('ambiguous table observation is not prefilled; operator correction and restoration remain explicit',async()=>{
 const {container}=setup();
 const data={...certificate,additional_data:{numeric_evidence:{altura_maxima:[{page:2,method:'pdf_text',status:'unresolved',literal:'ALTURA | 30',value:null,candidate_value:30,candidate_unit:''}],coeficiente_constructibilidad:[{page:2,method:'pdf_text',status:'parsed',literal:'Coeficiente: 2',value:2}]},numeric_extraction_issues:{altura_maxima:'Confirma fila y unidad.'}}};
 axios.post.mockResolvedValueOnce({data:{success:true,certificate_data:data}});
 fireEvent.change(container.querySelector('input[type=file]'),{target:{files:[new File(['fixture'],'cip.pdf',{type:'application/pdf'})]}});
 fireEvent.click(screen.getByRole('button',{name:'Extraer datos'}));
 await screen.findByRole('heading',{name:'02 · Revisar datos de origen'});
 expect(screen.getByLabelText('Altura máxima indicada (m)').value).toBe('');
 expect(screen.getByText('Confirma fila y unidad.')).toBeTruthy();
 expect(screen.getByText(/Posible valor: 30/)).toBeTruthy();
 expect(screen.getByRole('button',{name:'Calcular estimación'}).disabled).toBe(true);
 field('Altura máxima indicada (m)','30');
 field('Coeficiente de constructibilidad','1,7');
 expect(screen.getAllByText('Declaración del operador').length).toBe(2);
 fireEvent.click(screen.getByRole('button',{name:'Restaurar valor extraído'}));
 expect(screen.getByLabelText('Coeficiente de constructibilidad').value).toBe('2');
 expect(screen.getAllByText('Declaración del operador').length).toBe(1);
});

test('preliminary result tied to a different scenario is not accepted',async()=>{
 await prepare();axios.post.mockResolvedValueOnce({data:{...result,requested_floors:99}});
 fireEvent.click(screen.getByRole('button',{name:'Calcular estimación'}));
 await screen.findByText(/La API no devolvió una estimación preliminar completa/);
 expect(screen.queryByRole('button',{name:'Descargar estimación PDF'})).toBeNull();
});

test('candidate adoption requires explicit click, known units and review',async()=>{
 const {container}=setup();
 const data={...certificate,coeficiente_constructibilidad:null,altura_maxima:null,additional_data:{numeric_evidence:{
  altura_maxima:[{page:2,method:'pdf_text',status:'unresolved',literal:'ALTURA | 30',value:null,candidate_value:30,candidate_unit:'confirmar'}],
  coeficiente_constructibilidad:[{page:2,method:'pdf_text',status:'unresolved',literal:'CC | 4',value:null,candidate_value:4,candidate_unit:'coeficiente'}]
 },numeric_extraction_issues:{altura_maxima:'Confirma unidad.',coeficiente_constructibilidad:'Confirma fila.'}}};
 axios.post.mockResolvedValueOnce({data:{success:true,certificate_data:data}});
 fireEvent.change(container.querySelector('input[type=file]'),{target:{files:[new File(['fixture'],'cip.pdf',{type:'application/pdf'})]}});
 fireEvent.click(screen.getByRole('button',{name:'Extraer datos'}));
 await screen.findByRole('heading',{name:'02 · Revisar datos de origen'});
 expect(screen.getByLabelText('Coeficiente de constructibilidad').value).toBe('');
 expect(screen.getByLabelText('Altura máxima indicada (m)').value).toBe('');
 fireEvent.click(screen.getByRole('button',{name:'Copiar valor revisado'}));
 expect(screen.getByLabelText('Coeficiente de constructibilidad').value).toBe('4');
 expect(screen.getByLabelText('Altura máxima indicada (m)').value).toBe('');
 expect(screen.getByRole('button',{name:'Calcular estimación'}).disabled).toBe(true);
});

test('reviewed transfer does not assume parcel or density area basis',async()=>{
 await prepare();axios.post.mockResolvedValueOnce({data:result});
 fireEvent.click(screen.getByRole('button',{name:'Calcular estimación'}));
 await screen.findByRole('heading',{name:'Estimación preliminar',exact:true});
 fireEvent.click(screen.getByRole('button',{name:'Usar valores revisados como punto de partida'}));
 expect(screen.getByLabelText('Coeficiente de constructibilidad').value).toBe('1.7');
 expect(screen.getByLabelText('Altura máxima declarada (m)').value).toBe('21');
 expect(screen.getByLabelText('Superficie bruta del predio (m²)').value).toBe('');
 expect(screen.getByLabelText('Superficie neta tras afectaciones (m²)').value).toBe('');
});
