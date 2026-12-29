import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import CadAnnotations from './CadAnnotations';
test('CAD text anchor overlay requires source and uses explicit non-room workflow',()=>{
 render(<MemoryRouter><CadAnnotations/></MemoryRouter>);
 expect(screen.getByText(/Un texto no define un recinto/)).toBeTruthy();
 expect(screen.getByRole('button',{name:'Inspeccionar textos y unidades'}).disabled).toBe(true);
});

test('original analysis is explicit, certificate is sent only after confirmation and reset on source change',async()=>{
 const report={source_sha256:'source',confirmation_sha256:'report',units:4,dxf_version:'AC1032',graphical_entities_checked:3,
  metadata_warnings:[{kind:'invalid_owner_idbuffer',handle:'1'}],reference_warnings:[{handle:'2',target:'1',group_code:360}],
  limitations:['Review original'],anchor_layers:[{layer:'LABELS',entity_type:'TEXT',count:1}]};
 global.fetch=jest.fn(async(url)=>({ok:true,json:async()=>url.endsWith('/analysis/preview')?report:
  url.endsWith('/annotation/catalog')?{anchors:[],omitted:[]}:{sha256:'source',dxf_version:'AC1032',insunits:4,modelspace_entities:3,layers:[{name:'LABELS',entities:{TEXT:1}}]}}));
 render(<MemoryRouter><CadAnnotations/></MemoryRouter>);
 const upload=screen.getByLabelText('DXF para anclajes de texto');
 fireEvent.change(upload,{target:{files:[new File(['x'],'a.dxf')]}});
 fireEvent.click(screen.getByRole('button',{name:'Inspeccionar textos y unidades'}));
 await screen.findByText(/AC1032 · 3 entidades/);
 expect(fetch.mock.calls[0][0]).toBe('/api/v1/cad-base/inventory');
 expect(fetch.mock.calls[0][1].body.get('manifest')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:/Analizar original sin normalizar/}));
 await screen.findByText(/Solo lectura original. No repara/);
 expect(screen.queryByRole('button',{name:'Extraer puntos de texto explícitos'})).toBeNull();
 fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo solo lectura/}));
 expect(screen.getByText(/AC1032 · solo análisis original/)).toBeTruthy();
 fireEvent.mouseDown(screen.getByRole('combobox',{name:'Capa de anotaciones de referencia'}));
 fireEvent.click(await screen.findByRole('option',{name:/LABELS/}));
 fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo unidad real/}));
 fireEvent.click(screen.getByRole('button',{name:'Extraer puntos de texto explícitos'}));
 await screen.findByText(/0 puntos de texto/);
 const manifest=JSON.parse(fetch.mock.calls[2][1].body.get('manifest'));
 expect(manifest.source_analysis).toEqual({source_sha256:'source',confirmation_sha256:'report',confirm_analysis_only:true});
 fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo solo lectura/}));
 expect(screen.queryByText(/0 puntos de texto/)).toBeNull();
 expect(screen.queryByRole('button',{name:'Extraer puntos de texto explícitos'})).toBeNull();
 fireEvent.change(upload,{target:{files:[new File(['y'],'b.dxf')]}});
 expect(screen.queryByRole('checkbox',{name:/Confirmo solo lectura/})).toBeNull();
});
