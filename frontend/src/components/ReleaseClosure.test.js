import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import ReleaseClosure from './ReleaseClosure';

const reviewed = {
  status: 'review_required', preview_sha256: 'preview-hash', contract_sha256: 'contract-hash',
  sources: { 'demo-cuadro.csv': { role: 'schedule', sha256: 'source-hash', mapping_sha256: 'mapping-hash' } },
  proposals: [{ proposal_id: 'proposal-hash' }],
  blockers: [],
  coverage: [
    { canonical_id: 'FX-01', role: 'schedule', field: 'modelo', old: 'MX-100', new: 'MX-200',
      unit: 'texto', observed: 'MX-100', observed_unit: 'texto', file: 'demo-cuadro.csv',
      record: 2, column: 'Modelo', status: 'proposed', proposal_id: 'proposal-hash' },
    { canonical_id: 'FX-01', role: 'spec_register', field: 'modelo', old: 'MX-100', new: 'MX-200',
      unit: 'texto', observed: 'MX-200', status: 'already_current' }
  ]
};
const approve = () => fireEvent.click(screen.getByLabelText(/Declaro que estos cambios/));
const example = () => fireEvent.click(screen.getByRole('button', { name: 'Cargar ejemplo sintético completo' }));
const checkButton = () => screen.getByRole('button', { name: 'Verificar dependencias' });
const exportButton = () => screen.getByRole('button', { name: 'Descargar copias verificadas y evidencia' });

afterEach(() => jest.restoreAllMocks());

test('synthetic onboarding requires approval; sends exact role mappings and requires preview confirmation', async () => {
  global.fetch = jest.fn(async () => ({ ok: true, json: async () => reviewed, blob: async () => new Blob(['zip']) }));
  window.URL.createObjectURL = jest.fn(() => 'blob:zip');
  window.URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  render(<ReleaseClosure/>);
  expect(checkButton().disabled).toBe(true);
  example();
  expect(screen.getByText(/Modo ejemplo sintético/)).toBeTruthy();
  expect(checkButton().disabled).toBe(true);
  approve();
  expect(checkButton().disabled).toBe(false);
  fireEvent.click(checkButton());
  await screen.findByText('1 cambios propuestos');
  const form = global.fetch.mock.calls[0][1].body;
  expect(form.getAll('files').map(f => f.name)).toEqual(['demo-cuadro.csv', 'demo-presupuesto.csv', 'demo-especificaciones.csv']);
  expect(JSON.parse(form.get('contract')).approved).toBe(true);
  expect(JSON.parse(form.get('mappings'))['demo-presupuesto.csv'].aliases).toEqual({ 'FX-01': 'P-01' });
  expect(exportButton().disabled).toBe(true);
  fireEvent.click(screen.getByLabelText(/Revisé las dependencias/));
  expect(exportButton().disabled).toBe(false);
  fireEvent.click(exportButton());
  await screen.findByText(/ZIP generado/);
  expect(JSON.parse(global.fetch.mock.calls[1][1].body.get('confirmation'))).toEqual({
    preview_sha256: 'preview-hash', approved_proposal_ids: ['proposal-hash']
  });
});

test('blocked coverage prevents export; correcting a field discards preview with no stale confirmation', async () => {
  global.fetch = jest.fn(async () => ({
    ok: true,
    json: async () => ({ ...reviewed, status: 'blocked', blockers: [{ reason: 'unit_mismatch', file: 'demo-cuadro.csv', canonical_id: 'FX-01' }] })
  }));
  render(<ReleaseClosure/>);
  example(); approve(); fireEvent.click(checkButton());
  await screen.findByText(/Emisión bloqueada/);
  expect(exportButton().disabled).toBe(true);
  expect(screen.getByLabelText(/Revisé las dependencias/).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Columna ID · Cuadro de equipos / artefactos'), { target: { value: 'Otro ID' } });
  expect(screen.queryByRole('button', { name: 'Descargar copias verificadas y evidencia' })).toBeNull();
});

test('import JSON does not inherit approval or files', async () => {
  global.fetch = jest.fn();
  render(<ReleaseClosure/>);
  fireEvent.click(screen.getByText('Importar contrato y mapeos JSON'));
  fireEvent.click(screen.getByRole('button', { name: 'Rellenar JSON de ejemplo' }));
  fireEvent.click(screen.getByRole('button', { name: 'Importar configuración' }));
  expect(screen.getByLabelText('Profesional responsable').value).toBe('Profesional DEMO');
  expect(screen.getByLabelText(/Declaro que estos cambios/).checked).toBe(false);
  approve();
  expect(checkButton().disabled).toBe(true);
  expect(global.fetch).not.toHaveBeenCalled();
});

test('changing authorized value after successful preview invalidates technical approval and review', async () => {
  global.fetch = jest.fn(async () => ({ ok: true, json: async () => reviewed }));
  render(<ReleaseClosure/>);
  example(); approve(); fireEvent.click(checkButton());
  await screen.findByText('1 cambios propuestos');
  fireEvent.click(screen.getByLabelText(/Revisé las dependencias/));
  fireEvent.change(screen.getByLabelText('Valor aprobado 1'), { target: { value: 'MX-300' } });
  expect(screen.queryByText('1 cambios propuestos')).toBeNull();
  expect(screen.getByLabelText(/Declaro que estos cambios/).checked).toBe(false);
  expect(checkButton().disabled).toBe(true);
});
