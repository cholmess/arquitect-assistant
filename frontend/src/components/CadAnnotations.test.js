import React from 'react';
import {render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import CadAnnotations from './CadAnnotations';
test('CAD text anchor overlay requires source and uses explicit non-room workflow',()=>{
 render(<MemoryRouter><CadAnnotations/></MemoryRouter>);
 expect(screen.getByText(/Un texto no define un recinto/)).toBeTruthy();
 expect(screen.getByRole('button',{name:'Inspeccionar textos y unidades'}).disabled).toBe(true);
});
