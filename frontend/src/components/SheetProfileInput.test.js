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
