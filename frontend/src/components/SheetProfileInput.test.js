import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import SheetProfileInput from './SheetProfileInput';
test('office register is explicit and requires apply',()=>{
 const onApply=jest.fn();
 render(<SheetProfileInput levels={[{level:'N1'}]} disciplines={['arquitectura','electricidad']} onApply={onApply}/>);
 fireEvent.click(screen.getByRole('button',{name:'Preparar plantilla editable'}));
 expect(onApply).not.toHaveBeenCalled();
 const p=JSON.parse(screen.getByLabelText('Registro y viñeta JSON').value);
 expect(p.sheets).toHaveLength(2);
 fireEvent.click(screen.getByRole('button',{name:'Aplicar registro de oficina'}));
 expect(onApply).toHaveBeenCalledWith(p);
});

test('distinct specialty identifiers preserve legacy HVAC and avoid collisions',()=>{
 const onApply=jest.fn(),roles=['arquitectura','hvac','calefaccion','ventilacion','gas','telecomunicaciones'];
 render(<SheetProfileInput levels={[{level:'N1'}]} disciplines={roles} onApply={onApply}/>);
 fireEvent.click(screen.getByRole('button',{name:'Preparar plantilla editable'}));
 const p=JSON.parse(screen.getByLabelText('Registro y viñeta JSON').value);
 expect(p.sheets.map(x=>x.discipline)).toEqual(roles);expect(new Set(p.sheets.map(x=>x.sheet_id)).size).toBe(6);
 expect(p.sheets.find(x=>x.discipline==='hvac').sheet_id).toMatch(/HVAC/);
 for(const [role,code] of Object.entries({calefaccion:'CAL',ventilacion:'VEN',gas:'GAS',telecomunicaciones:'TEL'}))expect(p.sheets.find(x=>x.discipline===role).sheet_id).toContain(code);
 fireEvent.click(screen.getByRole('button',{name:'Aplicar registro de oficina'}));expect(onApply).toHaveBeenCalledWith(p);
});
