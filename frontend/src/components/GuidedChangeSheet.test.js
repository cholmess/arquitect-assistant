import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import GuidedChangeSheet from './GuidedChangeSheet';
const guide={changes:[{canonical_id:'FS-A',field:'model',old:'OLD',new:'NEW',unit:'text'},{canonical_id:'FS-B',field:'model',old:'A',new:'B',unit:'text'}],sheets:[{sheet_id:'A101',revision:'R2',discipline:'arquitectura'},{sheet_id:'M101',revision:'R1',discipline:'other'}]};
test('requires explicit links or pending per change and resets confirmation on edit',()=>{
 const use=jest.fn(),edit=jest.fn();render(<GuidedChangeSheet guide={guide} busy={false} onEdited={edit} onUse={use}/>);
 const button=screen.getByRole('button',{name:'Usar mapeo guiado confirmado'}),check=screen.getByRole('checkbox');expect(button.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('Lámina para cambio 1 · vínculo 1'),{target:{value:'0'}});
 fireEvent.click(screen.getByRole('button',{name:'Añadir otra lámina al cambio 1'}));
 expect(screen.getByLabelText('Lámina para cambio 1 · vínculo 2').querySelector('option[value="0"]').disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('Lámina para cambio 1 · vínculo 2'),{target:{value:'1'}});
 fireEvent.change(screen.getByLabelText('Lámina para cambio 2 · vínculo 1'),{target:{value:'pending'}});
 fireEvent.click(check);expect(button.disabled).toBe(false);fireEvent.click(button);
 expect(use).toHaveBeenCalledWith('canonical_id,field,sheet_id,sheet_revision\nFS-A,model,A101,R2\nFS-A,model,M101,R1\nFS-B,model,,\n');
 fireEvent.change(screen.getByLabelText('Lámina para cambio 2 · vínculo 1'),{target:{value:'1'}});expect(button.disabled).toBe(true);expect(edit).toHaveBeenCalled();
});
