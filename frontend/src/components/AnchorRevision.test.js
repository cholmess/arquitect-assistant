import React from 'react';
import {render,screen} from '@testing-library/react';
import AnchorRevision from './AnchorRevision';

test('source reissue requires original, current, and prior recipe',()=>{
  render(<AnchorRevision/>);
  expect(screen.getByLabelText('Receta de reemisión anterior')).toBeTruthy();
  expect(screen.getByLabelText('Fuente original de reemisión')).toBeTruthy();
  expect(screen.getByLabelText('Fuente actualizada de reemisión')).toBeTruthy();
  expect(screen.getByRole('button',{name:'Comparar fuente y reproponer'}).disabled).toBe(true);
});
