import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import axios from 'axios';
import CabidaEnvelope,{createEnvelopeRequest} from './CabidaEnvelope';
jest.mock('axios');

test('partial inputs are preserved; no defaults or invented evidence',()=>{
 expect(createEnvelopeRequest({use_category:'industrial',gross_parcel_area_m2:'2500,5',additional_height_m:'0',floor_heights_m:'3,2; 3,5',density_limit_max_dwellings:'15'},{})).toEqual({
  use_category:'industrial',gross_parcel_area_m2:2500.5,additional_height_m:0,floor_heights_m:[3.2,3.5],evidence:{}
 });
 expect(createEnvelopeRequest({use_category:'mixto',constructibility_basis:'net_parcel'},{constructibility_basis:{reference:'CIP página 2',date:'2026-01-01'}}).evidence).toEqual({constructibility_basis:{reference:'CIP página 2',date:'2026-01-01'}});
 expect(()=>createEnvelopeRequest({use_category:'residencial',floor_heights_m:'3;0'},{})).toThrow();
 expect(createEnvelopeRequest({use_category:'residencial',max_floors:''},{max_floors:{reference:'Sin límite específico',date:'2026-01-01'}},['max_floors'])).toEqual({use_category:'residencial',not_applicable:['max_floors'],evidence:{max_floors:{reference:'Sin límite específico',date:'2026-01-01'}}});
 expect(createEnvelopeRequest({use_category:'industrial',max_floors:'0'},{}).max_floors).toBe(0);
});
test('actual endpoint reports abstention and never an invented zero or PDF',async()=>{
 axios.post.mockResolvedValueOnce({data:{status:'INSUFFICIENT_DATA',professional_approval:false,zoning_compliance_verified:false,polygon_geometry_verified:false,missing_inputs:[{field:'net_parcel_area_m2',reason:'Falta superficie neta declarada.'}],active_constraints:[],limitations:['No es permiso.'],bounds:{gross_upper_bound_m2:null,computable_upper_bound_m2:null}}});
 render(<CabidaEnvelope/>);
 fireEvent.mouseDown(screen.getByRole('combobox',{name:'Uso del escenario acotado'}));
 fireEvent.click(screen.getByRole('option',{name:'industrial'}));
 fireEvent.click(screen.getByRole('button',{name:'Evaluar restricciones declaradas'}));
 await screen.findByRole('heading',{name:'Sin datos suficientes para una cota general'});
 expect(axios.post.mock.calls[0][0]).toBe('/api/v1/calculate/cabida-envelope');
 expect(axios.post.mock.calls[0][1]).toEqual({use_category:'industrial',evidence:{}});
 expect(screen.getByText(/Falta superficie neta declarada/)).toBeTruthy();
 expect(screen.getAllByText('No calculado').length).toBe(11);
 expect(screen.queryByRole('button',{name:/PDF/})).toBeNull();
});
