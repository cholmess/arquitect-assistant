import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import ProjectWorkflowDispatcher from './ProjectWorkflowDispatcher';
import {PARTIAL_LAUNCH} from './NativePartialOperatorGuide';

test('explicit current project and return artifact guide, no launch, storage or network',()=>{
 const store=jest.spyOn(Storage.prototype,'setItem'),onReturn=jest.fn();
 render(<MemoryRouter><ProjectWorkflowDispatcher project={{name:'Oficina B',code:'P-123'}} onReturn={onReturn}/></MemoryRouter>);
 expect(screen.getByRole('link',{name:'Ir a cierre de cambios literales'}).getAttribute('href')).toBe('/cierre-cambios');
 expect(screen.getByText(/ATTRIB DXF existentes/)).toBeTruthy();
 expect(screen.queryByText(PARTIAL_LAUNCH)).toBeNull();
 const b=screen.getByRole('button',{name:'Ver operador IFC parcial y archivos de retorno'});
 fireEvent.click(b);
 expect(b.getAttribute('aria-expanded')).toBe('true');
 expect(screen.getByText(PARTIAL_LAUNCH)).toBeTruthy();
 expect(screen.getByText(/Referencia de retorno: Oficina B · P-123/)).toBeTruthy();
 expect(screen.getByText('partial-selected-draft.zip:')).toBeTruthy();
 expect(screen.getByText('receipt.json:')).toBeTruthy();
 expect(screen.getByText(/Sólo registra metadatos/i)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Volver a requisitos y evidencias de este proyecto'}));
 expect(onReturn).toHaveBeenCalledTimes(1);
 expect(screen.queryByRole('link',{name:/operador/i})).toBeNull();
 expect(store).not.toHaveBeenCalled();store.mockRestore();
});
test('archived project is explicitly read-only and guide does not initiate work',()=>{
 render(<MemoryRouter><ProjectWorkflowDispatcher project={{name:'Archivado'}} readOnly/></MemoryRouter>);
 expect(screen.getByRole('button',{name:'Ir a cierre de cambios literales'}).disabled).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:'Ver operador IFC parcial y archivos de retorno'}));
 expect(screen.getByText(/Este proyecto no admite registrar cambios ahora/)).toBeTruthy();
});
