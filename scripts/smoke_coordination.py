"""Optional local browser smoke test against a real backend + built frontend.
Run from repo root after npm run build: python scripts/smoke_coordination.py
Requires Playwright Python and Chromium. Only synthetic drawings; local loopback.
"""
import io, os
import sys
import tempfile
import threading
import time
from pathlib import Path

import fitz
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app

BUILD=ROOT/'frontend'/'build'
app.mount('/static',StaticFiles(directory=BUILD/'static'),name='smoke-static')
app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='smoke-examples')
@app.get('/coordinacion')
@app.get('/emisiones')
@app.get('/cad')
@app.get('/cuadros')
@app.get('/reemision')
@app.get('/produccion')
@app.get('/contrato')
@app.get('/anclajes')
@app.get('/cad-base')
def frontend():
    return FileResponse(BUILD/'index.html')


def pdf(path, code, offset, reference=None):
    with fitz.open() as doc:
        p=doc.new_page(width=400,height=400)
        p.insert_text((15,25),f'PLANO: {code}')
        p.insert_text((15,45),'REV: A')
        if reference:
            p.insert_text((15,60),f'VER PLANO {reference}')
        p.draw_rect(fitz.Rect(70+offset,70,250+offset,250),width=2)
        p.draw_line(fitz.Point(70+offset,70),fitz.Point(250+offset,250),width=2)
        doc.save(path)


def navigate_tool(page, label):
    # Exercise the grouped navigation used by the portfolio dashboard.
    page.get_by_role('button',name='Herramientas').click()
    page.get_by_role('navigation',name='Herramientas de trabajo').get_by_role('link',name=label,exact=True).click()


def run():
    # Uvicorn on a private test socket; no public deployment.
    import socket
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(100):
        if server.started: break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as temp, sync_playwright() as p:
            a,b=Path(temp)/'arq.pdf',Path(temp)/'ele.pdf';pdf(a,'ARQ-101',0);pdf(b,'ELE-101',20)
            options={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):
                options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options)
            page=browser.new_page(viewport={'width':1440,'height':1000})
            page.goto(f'http://127.0.0.1:{port}/coordinacion')
            page.locator('input[type=file]').set_input_files([str(a),str(b)])
            selectors=page.get_by_role('combobox')
            selectors.nth(0).click();page.get_by_role('option',name='Arquitectura').click()
            selectors.nth(1).click();page.get_by_role('option',name='Electricidad').click()
            page.get_by_role('button',name='Revisar paquete').click()
            page.get_by_text('Registro de láminas',exact=True).wait_for(timeout=15000)
            page.get_by_role('combobox',name='Plano base (azul)').click();page.get_by_role('option',name='arq.pdf',exact=False).click()
            page.get_by_role('combobox',name='Especialidad a comparar (naranja)').click();page.get_by_role('option',name='ele.pdf',exact=False).click()
            page.get_by_role('button',name='Preparar vistas').click()
            for name,points in [('Vista Base',[(.175,.175),(.625,.175),(.175,.625)]),('Vista Especialidad',[(.225,.175),(.675,.175),(.225,.625)])]:
                img=page.get_by_role('img',name=name);img.wait_for(timeout=10000);img.scroll_into_view_if_needed()
                bounds=img.bounding_box();assert bounds and bounds['width']>100
                for x,y in points:
                    img.click(position={'x':bounds['width']*x,'y':bounds['height']*y})
            page.get_by_role('button',name='Comprobar alineación y superponer').click()
            overlay=page.get_by_role('img',name='Superposición visual de plano base azul y especialidad naranja')
            overlay.wait_for(timeout=15000)
            assert overlay.get_attribute('src').startswith('data:image/png;base64,')
            revised=Path(temp)/'arq-nuevo.pdf'; pdf(revised,'ARQ-101',20)
            consultant=Path(temp)/'ele-ref.pdf'; pdf(consultant,'ELE-101',0,'ARQ-101')
            navigate_tool(page,'Emisiones')
            page.get_by_label('Emisión base',exact=True).set_input_files([str(a),str(consultant)])
            page.get_by_label('Emisión nueva',exact=True).set_input_files([str(revised),str(consultant)])
            for label, discipline in [('Especialidad Emisión base 1','Arquitectura'),('Especialidad Emisión base 2','Electricidad'),('Especialidad Emisión nueva 1','Arquitectura'),('Especialidad Emisión nueva 2','Electricidad')]:
                page.get_by_role('combobox',name=label).click()
                page.get_by_role('option',name=discipline).click()
            page.get_by_role('button',name='Comparar paquetes').click()
            page.get_by_text('ELE-101 → ARQ-101',exact=True).wait_for(timeout=15000)
            page.get_by_text('Evidencia: VER PLANO ARQ-101',exact=True).wait_for()
            with page.expect_download() as download:
                page.get_by_role('button',name='Exportar comparación JSON').click()
            import json
            exported=json.loads(Path(download.value.path()).read_text())
            assert len(exported['reference_review_queue'])==1
            assert exported['changes'][0]['status']=='difference_detected'
            sys.path.insert(0,str(ROOT/'backend'/'tests'))
            from test_cad_revision import drawing
            import zipfile
            dxf=Path(temp)/'rooms.dxf'
            dxf.write_bytes(drawing([('R-01','Bodega'),('R-02','Bodega')]))
            navigate_tool(page,'CAD')
            page.get_by_label('Archivos DXF').set_input_files(str(dxf))
            page.get_by_label('ID 1',exact=True).fill('R-01')
            page.get_by_label('Valor anterior 1').fill('Bodega')
            page.get_by_label('Valor nuevo 1').fill('Archivo')
            page.get_by_role('button',name='Generar propuestas').click()
            check=page.get_by_role('checkbox',name='rooms.dxf · R-01 · Bodega → Archivo')
            check.wait_for(timeout=15000)
            check.check()
            with page.expect_download() as download:
                page.get_by_role('button',name='Descargar copias seleccionadas (1)').click()
            with zipfile.ZipFile(download.value.path()) as z:
                changed=z.read('copies/01.dxf')
                pairs=[(x,y) for x,y in zip(dxf.read_bytes().splitlines(),changed.splitlines()) if x!=y]
                assert pairs==[(b'Bodega',b'Archivo')]
            from test_schedule_revision import drawing as schedule_drawing,A,B
            baseline=Path(temp)/'old.csv';baseline.write_bytes(A)
            current=Path(temp)/'new.csv';current.write_bytes(B)
            special=Path(temp)/'san.dxf';special.write_bytes(schedule_drawing('RECINTO','COD','NOMBRE',[('R-01','Bodega'),('R-02','Sala')]))
            navigate_tool(page,'Cuadros')
            page.get_by_label('Cuadro anterior CSV').set_input_files(str(baseline))
            page.get_by_label('Cuadro nuevo CSV').set_input_files(str(current))
            page.get_by_label('DXF de especialidades').set_input_files(str(special))
            page.get_by_role('button',name='Detectar cambios y sugerir esquemas').click()
            page.get_by_role('button',name='Usar RECINTO / COD / NOMBRE (2 pares)').click()
            page.get_by_role('button',name='Confirmar esquemas y generar propuestas').click()
            check=page.get_by_role('checkbox',name='san.dxf · R-01 → R-01 · Bodega → Archivo')
            check.wait_for(timeout=15000);check.check()
            with page.expect_download() as download:
                page.get_by_role('button',name='Descargar copias seleccionadas (1)').click()
            with zipfile.ZipFile(download.value.path()) as z:
                changed=z.read('copies/01.dxf')
                assert [(x,y) for x,y in zip(special.read_bytes().splitlines(),changed.splitlines()) if x!=y]==[(b'Bodega',b'Archivo')]
                assert json.loads(z.read('review.json'))['source_delta']['added_ids']==['R-04']
            from test_ifc_source import A as IFC_A,B as IFC_B
            ia=Path(temp)/'arq-a.ifc';ia.write_bytes(IFC_A)
            ib=Path(temp)/'arq-b.ifc';ib.write_bytes(IFC_B)
            el=Path(temp)/'ele.dxf';el.write_bytes(schedule_drawing('RECINTO','COD','NOMBRE',[('R-01','Bodega'),('R-02','Sala')]))
            sa=Path(temp)/'san-prefix.dxf';sa.write_bytes(schedule_drawing('ROOM','KEY','TEXT',[('SAN-01','Bodega'),('SAN-02','Sala')]))
            page.get_by_label('Cuadro anterior CSV').set_input_files(str(ia))
            page.get_by_label('Cuadro nuevo CSV').set_input_files(str(ib))
            page.get_by_label('DXF de especialidades').set_input_files([str(el),str(sa)])
            page.get_by_role('button',name='Detectar cambios y sugerir esquemas').click()
            page.get_by_role('button',name='Usar RECINTO / COD / NOMBRE (2 pares)').click()
            page.get_by_label('Bloque 2').fill('ROOM')
            page.get_by_label('Tag ID 2').fill('KEY')
            page.get_by_label('Tag etiqueta 2').fill('TEXT')
            page.get_by_label('Prefijo fuente 2').fill('R-')
            page.get_by_label('Prefijo local 2').fill('SAN-')
            assert not page.get_by_role('button',name='Confirmar esquemas y generar propuestas').is_enabled()
            page.get_by_role('checkbox',name='Confirmo que Name es el ID de recinto y LongName la etiqueta autorizada de arquitectura.').check()
            page.get_by_role('button',name='Confirmar esquemas y generar propuestas').click()
            page.get_by_role('checkbox',name='ele.dxf · R-01 → R-01 · Bodega → Archivo').check(timeout=15000)
            page.get_by_role('checkbox',name='san-prefix.dxf · R-01 → SAN-01 · Bodega → Archivo').check()
            with page.expect_download() as download:
                page.get_by_role('button',name='Descargar copias seleccionadas (2)').click()
            with zipfile.ZipFile(download.value.path()) as z:
                for i,original in enumerate([el,sa],1):
                    changed=z.read(f'copies/{i:02}.dxf')
                    assert [(x,y) for x,y in zip(original.read_bytes().splitlines(),changed.splitlines()) if x!=y]==[(b'Bodega',b'Archivo')]
                assert json.loads(z.read('review.json'))['source_delta']['kind']=='ifc_space_name_longname'
            reissue_zip=Path(temp)/'review.zip';reissue_zip.write_bytes(Path(download.value.path()).read_bytes())
            from test_reissue import pdf as reissue_pdf
            ep=Path(temp)/'ele.pdf';ep.write_bytes(reissue_pdf('R-01 Archivo'))
            sp=Path(temp)/'san.pdf';sp.write_bytes(reissue_pdf('SAN-01 Bodega'))
            navigate_tool(page,'Reemisión')
            page.get_by_label('ZIP de revisión CAD').set_input_files(str(reissue_zip))
            page.get_by_role('button',name='Releer copia CAD y selección').click()
            page.get_by_label('Impresiones PDF').set_input_files([str(ep),str(sp)],timeout=15000)
            for file,pdfname in [('ele.dxf','ele.pdf'),('san-prefix.dxf','san.pdf')]:
                page.get_by_role('combobox',name='PDF de '+file).click()
                page.get_by_role('option',name=pdfname).click()
            page.get_by_role('button',name='Contrastar impresiones y preparar paquete').click()
            page.get_by_text('Par nuevo localizado (texto nativo): 1',exact=True).wait_for(timeout=15000)
            page.get_by_text('Par anterior localizado: 1',exact=True).wait_for()
            with page.expect_download() as reissue_download:
                page.get_by_role('button',name='Descargar paquete para revisión humana').click()
            with zipfile.ZipFile(reissue_download.value.path()) as z:
                assert z.read('cad/revision.zip')==reissue_zip.read_bytes()
                review=json.loads(z.read('reissue-review.json'))
                assert review['summary']=={'new_pair_found':1,'old_pair_found':1}
                assert review['status']=='human_review_required'
            print('PASS: verified CAD archive + independent PDF inputs → stale text pair flagged → human-review package')
            print('PASS: IFC STEP revisions → two specialties with distinct conventions → explicit identity confirmation → exact editable copies')
            from test_plan_compiler import inputs
            plan_inputs,_=inputs()
            plan_paths=[]
            for name,blob in plan_inputs:
                model=Path(temp)/name;model.write_bytes(blob);plan_paths.append(str(model))
            navigate_tool(page,'Producción IFC')
            page.get_by_label('Modelos IFC para planos').set_input_files(plan_paths)
            for name,discipline in [('arq.ifc','Arquitectura'),('san.ifc','Alcantarillado')]:
                page.get_by_role('combobox',name='Especialidad '+name).click()
                page.get_by_role('option',name=discipline,exact=True).click()
            page.get_by_role('checkbox',name='Confirmo que los IFC comparten las coordenadas del proyecto y que puedo usar su geometría.').check()
            page.get_by_role('combobox',name='Escala').click()
            page.get_by_role('option',name='1:50',exact=True).click()
            with page.expect_download(timeout=30000) as plan_download:
                page.get_by_role('button',name='Generar paquete de planos PDF + DXF').click()
            with zipfile.ZipFile(plan_download.value.path()) as z:
                result=json.loads(z.read('manifest.json'))
                assert len(result['sheets'])==2 and result['status']=='documentary_draft_review_required'
                assert 'planos/alcantarillado.dxf' in z.namelist() and 'planos/arquitectura.pdf' in z.namelist()
            print('PASS: actual IFC geometry → architecture section + specialty projection → layered DXF, PDF and provenance package')
            navigate_tool(page,'Producción por contrato')
            page.get_by_role('button',name='Probar ejemplo sintético A → B').click()
            page.get_by_text('ejemplo-A.json',exact=True).wait_for()
            page.get_by_role('button',name='Revisar operaciones y láminas').click()
            page.get_by_text('4 láminas · 16 operaciones',exact=True).wait_for(timeout=15000)
            page.get_by_role('combobox',name='Vista previa de lámina').click()
            page.get_by_role('option',name='N1 · electricidad',exact=True).click()
            page.get_by_role('img',name='Vista previa documental de lámina').wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo estas operaciones como decisiones documentales a representar, no aprobación técnica.').check()
            with page.expect_download() as contract_download:
                page.get_by_role('button',name='Generar todas las láminas PDF + DXF').click()
            with zipfile.ZipFile(contract_download.value.path()) as z:
                assert 'planos/N1/alcantarillado.dxf' in z.namelist() and 'planos/N1/residuos.pdf' in z.namelist()
            page.get_by_role('button',name='Comparar revisiones').click()
            page.get_by_text('N1 · electricidad · Regenerar',exact=True).wait_for(timeout=15000)
            page.get_by_text('N1 · arquitectura · Conservar lámina anterior',exact=True).wait_for()
            page.get_by_role('checkbox',name='Confirmo el delta documental actual.').check()
            with page.expect_download() as delta_download:
                page.get_by_role('button',name='Regenerar solo láminas afectadas').click()
            with zipfile.ZipFile(delta_download.value.path()) as z:
                assert 'planos/N1/electricidad.dxf' in z.namelist() and 'planos/N1/arquitectura.dxf' not in z.namelist()
            print('PASS: design contract → four editable discipline sheets → visual preview → approved delta → one selectively regenerated sheet')
            page.get_by_role('button',name='Cargar orden de ejemplo').click()
            page.get_by_role('button',name='Interpretar orden y proponer delta').click()
            page.get_by_text('ELE-002 · translate',exact=True).wait_for(timeout=15000)
            page.get_by_text('ELE-003 · replace_path',exact=True).wait_for()
            page.get_by_role('checkbox',name='Confirmo las operaciones propuestas como documentación, no diseño técnico.').check()
            with page.expect_download() as order_download:
                page.get_by_role('button',name='Exportar láminas afectadas y nuevo contrato').click()
            with zipfile.ZipFile(order_download.value.path()) as z:
                assert 'planos/N1/electricidad.dxf' in z.namelist() and 'planos/N1/arquitectura.dxf' not in z.namelist()
                order=json.loads(z.read('change-order-review.json'))
                assert len(order['evidence'])==2 and order['evidence'][0]['after']['at']==[7.7,2.2]
            print('PASS: controlled language → explicit change plan → confirmation → selectively regenerated native CAD artifacts')
            overlay={'schema':'draft-contract/v1','project':'Hybrid','revision':'A','units':'m','paper':'A3','scale':50,'levels':['N1'],
                     'symbols':{'DEV':[{'kind':'circle','center':[0,0],'radius':.1}]},'operations':[
                       {'id':'E1','level':'N1','discipline':'electricidad','kind':'symbol','symbol':'DEV','at':[1,0.1],'rotation_deg':0,'source_ref':'Explicit fixture point'},
                       {'id':'E2','level':'N1','discipline':'electricidad','kind':'route','points':[[1,0.1],[2,0.1]],'closed':False,'source_ref':'Explicit fixture path'}]}
            cfile=Path(temp)/'overlay.json';cfile.write_text(json.dumps(overlay))
            navigate_tool(page,'Producción IFC')
            page.get_by_label('Modelos IFC para planos').set_input_files(plan_paths[0])
            page.get_by_role('combobox',name='Especialidad arq.ifc').click()
            page.get_by_role('option',name='Arquitectura',exact=True).click()
            page.get_by_role('checkbox',name='Confirmo que los IFC comparten las coordenadas del proyecto y que puedo usar su geometría.').check()
            page.get_by_label('Nombre, nivel 1').fill('N1')
            page.get_by_role('combobox',name='Escala').click()
            page.get_by_role('option',name='1:50',exact=True).click()
            page.get_by_text('Viñeta y registro de tu oficina (opcional)',exact=True).click()
            page.get_by_label('Contrato documental superpuesto').set_input_files(str(cfile))
            page.get_by_role('button',name='Revisar contrato de superposición').click()
            page.get_by_role('checkbox',name='Confirmo operaciones documentales y sus coordenadas comunes con los IFC.').check(timeout=15000)
            with page.expect_download(timeout=30000) as hybrid_download:
                page.get_by_role('button',name='Generar paquete de planos PDF + DXF').click()
            with zipfile.ZipFile(hybrid_download.value.path()) as z:
                result=json.loads(z.read('manifest.json'))
                assert 'planos/electricidad.dxf' in z.namelist() and result['overlay_spec_sha256']
                assert next(s for s in result['sheets'] if s['discipline']=='electricidad')['overlay_operation_ids']==['E1','E2']
            print('PASS: architecture IFC + explicit design operations for a new specialty → hybrid editable package')

            from test_anchor_drafting import room_source
            anchor_model=Path(temp)/'anchor.ifc';anchor_model.write_bytes(room_source())
            navigate_tool(page,'Anclajes')
            page.get_by_label('IFC para anclajes').set_input_files(str(anchor_model))
            from test_sheet_profile import profile as sheet_profile
            profile_file=Path(temp)/'office-profile.json';profile_file.write_text(json.dumps(sheet_profile()))
            page.get_by_label('Perfil de láminas de oficina').set_input_files(str(profile_file))
            page.get_by_role('button',name='Aplicar registro de oficina').click()
            page.get_by_text('2 registros aplicados. Si modificas el texto, aplica de nuevo antes de generar.',exact=True).wait_for()
            page.get_by_role('button',name='Extraer catálogo de recintos').click()
            page.get_by_text('2 anclajes · 0 registros omitidos',exact=True).wait_for(timeout=15000)
            page.get_by_role('button',name='Seleccionar visibles').click()
            page.get_by_role('button',name='Usar símbolo ilustrativo').click()
            page.get_by_label('Fuente de decisión aprobada').fill('Explicit fixture schedule')
            page.get_by_role('button',name='Proponer colocaciones ancladas').click()
            page.get_by_text('2/2 colocaciones propuestas; 0 bloqueadas',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo estas colocaciones documentales y revisaré su validez profesional.').check()
            with page.expect_download(timeout=30000) as anchored_download:
                page.get_by_role('button',name='Producir paquete IFC + símbolos').click()
            with zipfile.ZipFile(anchored_download.value.path()) as z:
                assert 'planos/electricidad.dxf' in z.namelist() and json.loads(z.read('anchor-review.json'))['proposed']==2
                assert 'E101' in z.read('sheet-register.csv').decode('utf-8-sig') and json.loads(z.read('manifest.json'))['sheet_profile_sha256']
            print('PASS: explicitly applied office sheet profile → native DXF title data and CSV register (no official approval)')
            print('PASS: IFC rooms → selected anchors → one explicit symbol rule → verified hybrid CAD/PDF')
            recipe_file=Path(temp)/'recipe.json'
            with zipfile.ZipFile(anchored_download.value.path()) as z:recipe_file.write_bytes(z.read('reissue-recipe.json'))
            revised_model=Path(temp)/'anchor-rev.ifc';revised_model.write_bytes(anchor_model.read_bytes()+b'\n')
            navigate_tool(page,'Reemisión anclada')
            page.get_by_label('Receta de reemisión anterior').set_input_files(str(recipe_file))
            page.get_by_label('Fuente original de reemisión').set_input_files(str(anchor_model))
            page.get_by_label('Fuente actualizada de reemisión').set_input_files(str(revised_model))
            page.get_by_role('button',name='Comparar fuente y reproponer').click()
            page.get_by_text('2 anteriores · 2 propuestas actuales',exact=True).wait_for(timeout=30000)
            page.get_by_role('checkbox',name='Confirmo los cambios documentales propuestos y conservaré las láminas anteriores no afectadas.').check()
            with page.expect_download(timeout=30000) as revision_download:
                page.get_by_role('button',name='Exportar reemisión revisada').click()
            with zipfile.ZipFile(revision_download.value.path()) as z:
                assert not any(n.endswith('.dxf') for n in z.namelist())
                assert len(json.loads(z.read('reissue-review.json'))['sheet_delta'])==2
            print('PASS: previous IFC recipe + revised source → content-equivalent sheet preservation → verified reissue audit')
            navigate_tool(page,'Emisión completa')
            page.get_by_label('ZIP de emisión previa').set_input_files(anchored_download.value.path())
            page.get_by_label('ZIP delta de reemisión').set_input_files(revision_download.value.path())
            page.get_by_role('button',name='Verificar inventario y preparar paquete').click()
            page.get_by_text('2 láminas activas (par DXF/PDF por lámina)',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo el inventario documental y conservaré el historial; no es una aprobación profesional.').check()
            with page.expect_download() as complete_download:
                page.get_by_role('button',name='Exportar paquete documental cotejado').click()
            with zipfile.ZipFile(complete_download.value.path()) as z,zipfile.ZipFile(anchored_download.value.path()) as old:
                assert z.read('planos/electricidad.dxf')==old.read('planos/electricidad.dxf')
                assert json.loads(z.read('assembly-review.json'))['active_sheets']==2
            print('PASS: prior issue + delta → verified byte-exact carry-forward → complete issue with lineage')
            navigate_tool(page,'Proyecto')
            page.get_by_label('Paquete previo del proyecto').set_input_files(anchored_download.value.path())
            page.get_by_role('button',name='Abrir proyecto desde emisión').click()
            page.get_by_text('Proyecto documental · Revisión A',exact=True).wait_for(timeout=15000)
            page.get_by_label('IFC original del proyecto').set_input_files(str(anchor_model))
            page.get_by_label('IFC revisado del proyecto').set_input_files(str(revised_model))
            page.get_by_role('button',name='Revisar impacto y preparar nueva emisión').click()
            page.get_by_text('2 Conservar',exact=True).wait_for(timeout=30000)
            page.get_by_role('checkbox',name='Confirmo el impacto y el paquete documental; conservaré la emisión anterior y revisaré profesionalmente.').check()
            with page.expect_download(timeout=30000) as integrated_download:
                page.get_by_role('button',name='Generar paquete de revisión del alcance declarado').click()
            with zipfile.ZipFile(integrated_download.value.path()) as z,zipfile.ZipFile(anchored_download.value.path()) as old:
                assert z.read('planos/arquitectura.pdf')==old.read('planos/arquitectura.pdf')
                assert json.loads(z.read('reissue-recipe.json'))['source_file']=='anchor-rev.ifc'
            print('PASS: project prior issue → exact source config → new IFC → one confirmed full issue without manual recipe extraction')
            navigate_tool(page,'Anclajes')
            page.get_by_label('IFC para anclajes').set_input_files(str(anchor_model))
            page.get_by_role('button',name='Extraer catálogo de recintos').click()
            page.get_by_text('2 anclajes · 0 registros omitidos',exact=True).wait_for(timeout=15000)
            schedule_csv=Path(temp)/'schedule.csv'
            schedule_csv.write_text('level,room,discipline,symbol,template,quantity,source_ref\nN1,R1,electricidad,DEV,TWO,2,Explicit fixture\nN1,R2,electricidad,DEV,TWO,2,Explicit fixture\n')
            templates_file=Path(temp)/'templates.json'
            templates_file.write_text(json.dumps({'project':'Demo','revision':'A','scale':50,'paper':'A3','symbols':{'DEV':[{'kind':'circle','center':[0,0],'radius':.1}]},'templates':{'TWO':[{'offset_m':[-.5,0],'rotation_deg':0},{'offset_m':[.5,0],'rotation_deg':0}]}}))
            page.get_by_label('Cuadro de equipos CSV').set_input_files(str(schedule_csv))
            page.get_by_label('Biblioteca de plantillas JSON').set_input_files(str(templates_file))
            page.get_by_role('button',name='Proponer documentación por cuadro').click()
            page.get_by_text('4/4 colocaciones · 2 reglas agrupadas',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo los datos y plantillas aportados para estos borradores documentales.').check()
            with page.expect_download(timeout=30000) as sched_download:
                page.get_by_role('button',name='Exportar paquete generado desde cuadro').click()
            with zipfile.ZipFile(sched_download.value.path()) as z:
                assert z.read('source-schedule.csv')==schedule_csv.read_bytes() and json.loads(z.read('schedule-review.json'))['proposed']==4
            print('PASS: room equipment schedule + placement templates → grouped rules → native editable hybrid package')

            from test_cad_base import base_drawing
            cad_source=Path(temp)/'cad-source.dxf';cad_source.write_bytes(base_drawing())
            navigate_tool(page,'Producción CAD')
            page.get_by_label('DXF arquitectónico base').set_input_files(str(cad_source))
            page.get_by_role('button',name='Inspeccionar capas y unidades').click()
            page.get_by_role('checkbox',name='Confirmo unidades y que las capas seleccionadas representan recintos.').check(timeout=15000)
            page.get_by_role('combobox',name='Capa de límites de recintos').click()
            page.get_by_role('option',name='ROOMS (2 cerradas)').click()
            page.get_by_role('combobox',name='Capa de identidad').click()
            page.get_by_role('option',name='LABELS (0 cerradas)').click()
            page.get_by_role('button',name='Extraer recintos CAD').click()
            page.get_by_text('2 recintos elegibles · 0 omisiones',exact=True).wait_for(timeout=15000)
            page.get_by_role('button',name='Seleccionar todos los recintos elegibles').click()
            page.get_by_role('button',name='Símbolo ilustrativo',exact=True).click()
            page.get_by_label('Fuente de decisión CAD').fill('Explicit fixture list')
            page.get_by_role('button',name='Proponer colocaciones sobre CAD').click()
            page.get_by_text('2/2 colocaciones propuestas',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo las colocaciones documentales, no aprobación técnica.').check()
            with page.expect_download(timeout=30000) as cad_download:
                page.get_by_role('button',name='Exportar copias CAD verificadas').click()
            with zipfile.ZipFile(cad_download.value.path()) as z:
                assert z.read('original/base.dxf')==cad_source.read_bytes()
                assert json.loads(z.read('review.json'))['outputs'][0]['added_modelspace_entities']==2
            print('PASS: existing millimetre DXF rooms → selected native symbols → copy verified without altering original')
            from test_cad_normalization import orphan_drawing
            orphan=Path(temp)/'orphan.dxf';orphan.write_bytes(orphan_drawing())
            page.get_by_role('link',name='Normalizar DXF con metadatos huérfanos',exact=True).click()
            page.get_by_label('DXF para normalización').set_input_files(str(orphan))
            page.get_by_role('button',name='Auditar metadatos sin modificar original').click()
            page.get_by_text('1 entidades gráficas verificadas',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo la eliminación de los metadatos listados y conservaré el archivo original.').check()
            with page.expect_download(timeout=30000) as normal_download:
                page.get_by_role('button',name='Exportar original, copia normalizada y auditoría').click()
            with zipfile.ZipFile(normal_download.value.path()) as z:
                assert z.read('original/base.dxf')==orphan.read_bytes()
                assert json.loads(z.read('normalization-review.json'))['status']=='normalization_review_required'
            print('PASS: orphan metadata DXF → isolated audit → explicit confirmation → byte-surgical normalized copy')
            page.get_by_role('link',name='Continuar con overlay separado de anotaciones').click()
            page.get_by_label('DXF para anclajes de texto').set_input_files(str(cad_source))
            page.get_by_role('button',name='Inspeccionar textos y unidades').click()
            page.get_by_role('combobox',name='Capa de anotaciones de referencia').click()
            page.get_by_role('option',name='LABELS (2 textos)').click()
            page.get_by_role('checkbox',name='Confirmo unidad real de dibujo y coordenadas WCS.').check()
            page.get_by_role('button',name='Extraer puntos de texto explícitos').click()
            page.get_by_text('2 puntos de texto · 0 omitidos',exact=True).wait_for(timeout=15000)
            page.get_by_role('button',name='Seleccionar puntos visibles').click()
            page.get_by_role('button',name='Usar marcador ilustrativo').click()
            page.get_by_label('Fuente de decisión de overlay').fill('Explicit fixture markers')
            page.get_by_role('button',name='Proponer símbolos separados').click()
            page.get_by_text('2 posiciones documentales sin verificación de recinto',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo referencias y posiciones explícitas; revisaré el overlay alineado en CAD.').check()
            with page.expect_download(timeout=30000) as annotation_download:
                page.get_by_role('button',name='Exportar overlay separado y original').click()
            with zipfile.ZipFile(annotation_download.value.path()) as z:
                assert z.read('original/base.dxf')==cad_source.read_bytes()
                assert json.loads(z.read('overlay-review.json'))['outputs'][0]['modelspace_entities']==2
            print('PASS: explicit CAD labels → selected points → separate native overlay, original bytes unchanged')
            from test_cad_scale import example
            scale_source,scale_rules,_=example();scale_file=Path(temp)/'scale.dxf';scale_file.write_bytes(scale_source)
            page.get_by_label('DXF para anclajes de texto').set_input_files(str(scale_file))
            page.get_by_role('button',name='Inspeccionar textos y unidades').click()
            page.get_by_role('checkbox',name='Calibrar escala mediante dos longitudes independientes (cabecera no fiable).').check()
            for i,r in enumerate(scale_rules['references'],1):
                page.get_by_label(f'Handle de referencia {i}').fill(r['handle'])
                page.get_by_label(f'Longitud real {i} (m)').fill(str(r['length_m']))
                page.get_by_label(f'Evidencia de longitud {i}').fill(r['source_ref'])
            page.get_by_role('button',name='Comprobar dos referencias de escala').click()
            page.get_by_text('0.0254000 m por unidad cruda',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo ambas longitudes conocidas y sus referencias para esta escala de trabajo.').check()
            page.get_by_role('combobox',name='Capa de anotaciones de referencia').click()
            page.get_by_role('option',name='LABELS (1 textos)').click()
            page.get_by_role('checkbox',name='Confirmo unidad real de dibujo y coordenadas WCS.').check()
            page.get_by_role('button',name='Extraer puntos de texto explícitos').click()
            page.get_by_text('1 puntos de texto · 0 omitidos',exact=True).wait_for(timeout=15000)
            page.get_by_role('button',name='Seleccionar puntos visibles').click()
            page.get_by_role('button',name='Usar marcador ilustrativo').click()
            page.get_by_label('Fuente de decisión de overlay').fill('Known fixture decision')
            page.get_by_label('Offset X (m)').fill('0.254')
            page.get_by_role('button',name='Proponer símbolos separados').click()
            page.get_by_text('1 posiciones documentales sin verificación de recinto',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo referencias y posiciones explícitas; revisaré el overlay alineado en CAD.').check()
            with page.expect_download(timeout=30000) as scale_download:
                page.get_by_role('button',name='Exportar overlay separado y original').click()
            with zipfile.ZipFile(scale_download.value.path()) as z:
                proof=json.loads(z.read('overlay-review.json'))
                assert abs(proof['outputs'][0]['m_per_raw_unit']-.0254)<1e-9
                assert proof['outputs'][0]['source_insunits']==4
            print('PASS: disagreeing DXF unit header → two independent scale references → explicit confirmation → overlay in source coordinates')
            from test_issue_gate import pdf as gate_pdf,dxf as gate_dxf,reg as gate_reg,BIND as gate_bind
            gate_register=Path(temp)/'register.csv';gate_register.write_bytes(gate_reg())
            gate_binding=Path(temp)/'bindings.csv';gate_binding.write_bytes(gate_bind)
            gate_p=Path(temp)/'a.pdf';gate_p.write_bytes(gate_pdf())
            gate_d=Path(temp)/'a.dxf';gate_d.write_bytes(gate_dxf())
            navigate_tool(page,'Control de entrega')
            page.get_by_label('Registro externo de láminas').set_input_files(str(gate_register))
            page.get_by_role('button',name='Leer códigos esperados').click()
            page.get_by_text('1 láminas esperadas.',exact=False).wait_for(timeout=15000)
            page.get_by_label('Vínculos de páginas y layouts').set_input_files(str(gate_binding))
            page.get_by_label('Planos externos PDF DXF').set_input_files([str(gate_p),str(gate_d)])
            page.get_by_role('button',name='Vista de página').click()
            page.get_by_alt_text('Vista de viñeta PDF').wait_for(timeout=15000)
            page.get_by_label('Caja de código PDF [x0,y0,x1,y1]').fill('[0.68,0.79,0.99,0.9]')
            page.get_by_label('Caja de revisión PDF [x0,y0,x1,y1]').fill('[0.68,0.90,0.99,0.99]')
            page.get_by_role('button',name='Inspeccionar atributos').click()
            page.get_by_text('SHEET: A101',exact=True).wait_for(timeout=15000)
            page.get_by_label('Nombre exacto de bloque CAD').fill('TITLE')
            page.get_by_label('Tag de código CAD').fill('SHEET')
            page.get_by_label('Tag de revisión CAD').fill('REV')
            page.get_by_role('button',name='Verificar coherencia de código y revisión').click()
            page.get_by_text('1 coincidencias',exact=True).wait_for(timeout=15000)
            with page.expect_download() as gate_report_download:
                page.get_by_role('button',name='Descargar reporte con evidencia y hashes').click()
            assert json.loads(Path(gate_report_download.value.path()).read_text())['status']=='document_metadata_verified'
            print('PASS: independent external PDF/DXF title fields + authoritative register → mapped metadata acceptance evidence')
            navigate_tool(page,'Cierre de cambios')
            page.get_by_role('button',name='Cargar ejemplo sintético completo').click()
            page.get_by_role('checkbox',name='Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check()
            page.get_by_role('button',name='Verificar dependencias').click()
            page.get_by_text('2 cambios propuestos',exact=True).wait_for(timeout=15000)
            page.get_by_text('1 ya coinciden',exact=True).wait_for()
            page.get_by_role('checkbox',name='Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.').check()
            with page.expect_download() as closure_download:
                page.get_by_role('button',name='Descargar copias verificadas y evidencia').click()
            with zipfile.ZipFile(closure_download.value.path()) as z:
                assert 'closure-evidence.json' in z.namelist()
                assert any(n.endswith('demo-cuadro.csv') and b'FX-01,MX-200' in z.read(n) for n in z.namelist())
            print('PASS: approved equipment change across independent schedule/BOQ/spec register → complete source-bound closure copies')
            page.get_by_role('button',name='Cargar ejemplo Office: DOCX + XLSX + CSV').click()
            page.get_by_text('demo-eett.docx',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check()
            page.get_by_role('button',name='Verificar dependencias').click()
            page.get_by_text('3 cambios propuestos',exact=True).wait_for(timeout=30000)
            page.get_by_role('checkbox',name='Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.').check()
            with page.expect_download(timeout=30000) as office_download:
                page.get_by_role('button',name='Descargar copias verificadas y evidencia').click()
            import openpyxl
            from docx import Document
            with zipfile.ZipFile(office_download.value.path()) as z:
                assert 'closure-evidence.json' in z.namelist()
                wb=openpyxl.load_workbook(io.BytesIO(z.read('copies/demo-equipos.xlsx')))
                assert any(cell.value=='MX-B' for row in wb.active for cell in row)
                doc=Document(io.BytesIO(z.read('copies/demo-eett.docx')))
                assert any(cell.text=='MX-B' for table in doc.tables for row in table.rows for cell in row.cells)
                assert b'FX-01;MX-B' in z.read('copies/demo-presupuesto.csv')
            print('PASS: native Office demo → independently authored XLSX DOCX CSV → complete closure and independent native reread')
            page.get_by_role('button',name='Cargar ejemplo Office + DXF nativo').click()
            page.get_by_text('demo-equipos.dxf',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check()
            page.get_by_role('button',name='Verificar dependencias').click()
            page.get_by_text('4 cambios propuestos',exact=True).wait_for(timeout=30000)
            page.get_by_text('Layout Model · INSERT',exact=False).wait_for(timeout=10000)
            page.get_by_role('checkbox',name='Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.').check()
            with page.expect_download(timeout=30000) as mixed_download:
                page.get_by_role('button',name='Descargar copias verificadas y evidencia').click()
            from app.core.release_ledger import closure_contents
            proof,verified=closure_contents(Path(mixed_download.value.path()).read_bytes())
            assert proof['status']=='verified_declared_mixed_closure' and not verified['blockers'] and not verified['proposals']
            assert 'demo-equipos.dxf' in proof['native_dxf_sources']
            print('PASS: Office + actual native DXF browser demo → exact approved ATTRIB copies → independent source/destination byte proof')
            browser.close()
            print('PASS: actual CSV revisions and heterogeneous DXF → schema suggestion → human confirmation → byte-preserving copy')
            print('PASS: actual DXF upload → preview → individual approval → verified editable DXF ZIP')
            print('PASS: two actual PDF packages → revision compare → evidenced reference queue → JSON download')
            print('PASS: synthetic PDFs → actual preflight API → page previews → 3 anchors → real alignment overlay in Chromium')
    finally:
        server.should_exit=True;thread.join(timeout=5)

if __name__=='__main__':run()
