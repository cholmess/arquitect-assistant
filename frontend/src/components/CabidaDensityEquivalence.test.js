import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import axios from 'axios';
import CabidaDensityEquivalence from './CabidaDensityEquivalence';
jest.mock('axios');

test('density equivalence requires explicit version and dwelling confirmation, never copies legal max',async()=>{
 axios.post.mockResolvedValueOnce({data:{rule_snapshot:'OGUC-2026-10-02',status:'CONDITIONAL_EQUIVALENCE',professional_approval:false,legal_dwelling_limit:null,equivalent_dwellings_per_ha:{numerator:'1000',denominator:'7',approximate:142.857142857},unrounded_equivalent_dwelling_count:null,limitations:['No límite legal.']}});
 render(<CabidaDensityEquivalence/>);
 fireEvent.mouseDown(screen.getByRole('combobox',{name:'Unidad de densidad bruta declarada'}));
 fireEvent.click(screen.getByRole('option',{name:'Habitantes / ha bruta'}));
 const field=(label,value)=>fireEvent.change(screen.getByLabelText(label),{target:{value}});
 field('Densidad declarada','400');field('Referencia de densidad','CIP página 2');field('Fecha de referencia de densidad','2026-10-10');
 const button=screen.getByRole('button',{name:'Consultar equivalencia condicionada'});
 expect(button.disabled).toBe(true);
 fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo que selecciono/}));
 fireEvent.click(screen.getByRole('checkbox',{name:/El escenario declarado tiene destino vivienda/}));
 expect(button.disabled).toBe(false);
 fireEvent.click(button);
 await screen.findByText(/1000\/7/);
 expect(axios.post.mock.calls[0][0]).toBe('/api/v1/calculate/density-equivalence');
 expect(axios.post.mock.calls[0][1]).toEqual({rule_snapshot:'OGUC-2026-10-02',applicable_snapshot_confirmed:true,residential_dwelling_destination:true,density_unit:'gross_habitants_per_ha',density_value:400,density_evidence:{reference:'CIP página 2',date:'2026-10-10'},scenario:'base'});
 expect(screen.getByText(/No se transfiere automáticamente/)).toBeTruthy();
 field('Densidad declarada','500');expect(button.disabled).toBe(true);
});
