import '@testing-library/jest-dom';
import {render,screen,fireEvent,within,waitFor} from '@testing-library/react';
import OfficeNativeTitleblock from './OfficeNativeTitleblock';

const result={source_sha256:'a'.repeat(64),candidates:[{layout:'A3',insert_handle:'AB',block_name:'TEST',candidate_flat_block:true,
 field_tags:[{tag:'SHEET'}],text_labels:[{handle:'CD',text:'LÁMINA'}]}],flat_layouts:[]};
const proposed={confirmation_sha256:'b'.repeat(64),selected_geometry:1,selected_labels:1,selected_fields:1,limitations:['Revisión visual'],
 template:{paper_mm:[420,297],insertion_mm:[300,0],block_base:[0,0],entities:[
 {kind:'LINE',start:[0,0],end:[100,0],source_handle:'L'},
 {kind:'TEXT',text:'LÁMINA',height:3,insert:[0,10],halign:0,rotation:0,source_handle:'CD'},
 {kind:'ATTDEF',value:'A-001',height:3,insert:[10,10],halign:0,rotation:0,source_handle:'D'}]}};
function choose(label,name){
 fireEvent.mouseDown(screen.getByLabelText(label));
 fireEvent.click(within(screen.getByRole('listbox')).getByText(name));
}
test('native template requires explicit selection, values and fresh review on changes',async()=>{
 global.fetch=jest.fn(async url=>({ok:true,json:async()=>url.endsWith('/catalog')?result:proposed}));
 render(<OfficeNativeTitleblock/>);
 fireEvent.change(screen.getByLabelText('DXF para viñeta nativa'),{target:{files:[new File(['fixture'],'template.dxf')]}});
 fireEvent.click(screen.getByText('Inventariar viñetas de papel'));
 await screen.findByText('1 INSERT de papel · 0 layouts');
 choose('INSERT de viñeta','A3 · TEST · AB');
 fireEvent.click(screen.getByLabelText('CD · LÁMINA'));
 choose('Rol explícito SHEET','Código lámina');
 fireEvent.change(screen.getByLabelText('Nuevo valor SHEET'),{target:{value:'A-001'}});
 expect(screen.getByText('Preparar viñeta editable')).toBeDisabled();
 fireEvent.click(screen.getByLabelText('Confirmo que el layout usa mm de papel y escala nominal 1:1.'));
 fireEvent.click(screen.getByLabelText('Confirmo que las entidades seleccionadas son papelería neutra autorizada, sin firmas ni sellos.'));
 fireEvent.click(screen.getByText('Preparar viñeta editable'));
 await screen.findByLabelText('Vista aproximada de viñeta confirmable');
 expect(screen.getByText('Descargar viñeta DXF y auditoría')).toBeDisabled();
 const req=JSON.parse(global.fetch.mock.calls[1][1].body.get('request'));
 expect(req.fields).toEqual([{tag:'SHEET',role:'sheet_id',value:'A-001'}]);
 expect(req.static_text_handles).toEqual(['CD']);
 fireEvent.click(screen.getByLabelText('Confirmo esta propuesta y revisaré en CAD antes de usarla.'));
 expect(screen.getByText('Descargar viñeta DXF y auditoría')).not.toBeDisabled();
 fireEvent.change(screen.getByLabelText('Nuevo valor SHEET'),{target:{value:'A-002'}});
 await waitFor(()=>expect(screen.queryByText('Descargar viñeta DXF y auditoría')).not.toBeInTheDocument());
});

test('flat selection opts and stale field confirmation are explicit',async()=>{
 const fcat={source_sha256:'d',candidates:[],flat_layouts:[{layout:'SHEET',paper_mm:[420,297],eligible_layers:{TITLE:2}}]};
 const flat={layout:'SHEET',layer:'TITLE',entities:[{kind:'LINE',handle:'A1',start:[0,0],end:[100,0]},
 {kind:'TEXT',handle:'B1',text:'OLD_NEVER_TRANSFER',insert:[0,2]}]};
 global.fetch=jest.fn(async url=>({ok:true,json:async()=>url.endsWith('/flat-catalog')?flat:url.endsWith('/catalog')?fcat:proposed}));
 render(<OfficeNativeTitleblock/>);
 fireEvent.change(screen.getByLabelText('DXF para viñeta nativa'),{target:{files:[new File(['fixture'],'flat.dxf')]}});
 fireEvent.click(screen.getByText('Inventariar viñetas de papel'));
 await screen.findByText('0 INSERT de papel · 1 layouts');
 choose('Layout de papel','SHEET · 420 × 297 mm');
 choose('Capa de viñeta','TITLE · 2 candidatos');
 fireEvent.click(screen.getByText('Inventariar entidades de capa'));
 await screen.findByText('A1 · LINE · [0,0]');
 fireEvent.click(screen.getByLabelText('A1 · LINE · [0,0]'));
 choose('Rol explícito B1','Código lámina');
 fireEvent.change(screen.getByLabelText('Nuevo valor B1'),{target:{value:'A-101'}});
 fireEvent.click(screen.getByLabelText('Confirmo que el layout usa mm de papel y escala nominal 1:1.'));
 fireEvent.click(screen.getByLabelText('Confirmo que las entidades seleccionadas son papelería neutra autorizada, sin firmas ni sellos.'));
 fireEvent.click(screen.getByLabelText('Autorizo sustituir fuentes de los textos elegidos por Standard/txt, sujeto a revisión visual.'));
 fireEvent.click(screen.getByLabelText('Autorizo no trasladar XDATA de las entidades elegidas al DXF separado.'));
 fireEvent.click(screen.getByText('Preparar viñeta editable'));
 await screen.findByLabelText('Vista aproximada de viñeta confirmable');
 const req=JSON.parse(global.fetch.mock.calls[2][1].body.get('request'));
 expect(req.geometry_handles).toEqual(['A1']);
 expect(req.fields).toEqual([{source_handle:'B1',tag:'F_B1',role:'sheet_id',value:'A-101'}]);
 expect(req.confirm_discard_xdata).toBe(true);
 expect(req.confirm_standard_font_substitution).toBe(true);
 expect(JSON.stringify(req)).not.toContain('OLD_NEVER_TRANSFER');
});
