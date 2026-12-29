import { render, screen } from '@testing-library/react';
import Coordination from './Coordination';

test('shows the scope, explicit limitations, and disabled review until files are selected', () => {
  render(<Coordination />);
  expect(screen.getByText('Coordinación de especialidades')).toBeTruthy();
  expect(screen.getByText('Alcantarillado')).toBeTruthy();
  expect(screen.getByText('Residuos / basura')).toBeTruthy();
  expect(screen.getByText(/No es una aprobación profesional/)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Revisar paquete' }).disabled).toBe(true);
});
