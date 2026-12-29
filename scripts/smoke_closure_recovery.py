"""Actual source-only fictional office, explicit download+retain and recovery.

No configuration is imported, no prepared mapping CSV is supplied, and no
source bytes are persisted in project storage. Test-only literal choices.
"""
import csv,io,json,os,socket,threading,time,tempfile,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
from smoke_release_session import app,sha,ExactResponseCapture,BUILD
from fastapi.responses import FileResponse
from check_office_from_scratch import verify,STATIC_ZIP
from app.core.release_ledger import checked_hash
from openpyxl import load_workbook
from docx import Document

@app.get('/proyectos')
def workspace():return FileResponse(BUILD/'index.html')

def run():
    files=verify(STATIC_ZIP.read_bytes())
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/release-closure/export','/api/v1/issue-gate/verify','/api/v1/release-ledger/build')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p,tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for n,b in files.items():(root/n).write_bytes(b)
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
            page.set_default_timeout(25000);base=f'http://127.0.0.1:{port}'
            posts=[];page.on('request',lambda r:posts.append(r.url) if r.method=='POST' else None)
            def click(name,role='button'):page.get_by_role(role,name=name,exact=True).click()
            def fill(label,value):page.get_by_label(label,exact=True).fill(value)
            def select(label,choice):
                page.get_by_role('combobox',name=label).click()
                click(choice,'option')
            def enter_project(first=True):
                page.goto(base+'/proyectos') if first else None
                if first:
                    click('Crear primer proyecto');d=page.get_by_role('dialog')
                    d.get_by_label('Nombre del proyecto').fill('LUMEN prueba de recuperación')
                    d.get_by_label('Plantilla documental inicial').select_option('bounded_change')
                    d.get_by_role('button',name='Crear proyecto',exact=True).click()
                page.get_by_role('heading',name='LUMEN prueba de recuperación').wait_for()
                click('Iniciar sesión de entrega de este proyecto')
                page.get_by_role('link',name='Flujo de entrega',exact=True).first.click()
            enter_project()
            click('Abrir cierre de cambios','link')
            fill('Responsable que autorizó el cambio','Coordinación DEMO Lumen')
            fill('Referencia de aprobación','DEMO-LUM-12-REV')
            for label,v in [('ID de equipo','LUM-CTRL-08'),('Campo','modelo_controlador'),('Valor anterior','DEMO-PRISMA-4'),('Valor aprobado','DEMO-PRISMA-5'),('Unidad','text')]:fill(label+' 1',v)
            bindings=[
              ('Cuadro de equipos / artefactos','cuadro-lumen.xlsx','Identificador punto','Modelo equipo','Unidad modelo','LUM-EQ-08'),
              ('Presupuesto / cubicación','cotizacion-lumen.csv','Linea proveedor','Referencia ofertada','Unidad modelo','COM-81'),
              ('Registro de especificaciones','especificacion-lumen.docx','Codigo ficha','Referencia modelo','Unidad','FIC-008')]
            for role,name,idcol,valuecol,unitcol,alias in bindings:
                page.get_by_label('Archivo '+role,exact=True).set_input_files(root/name)
                if name.endswith('.xlsx'):
                    fill('Hoja XLSX · '+role,'Cuadro iluminacion');fill('Fila de encabezados · '+role,'2')
                if name.endswith('.csv'):select('Separador · '+role,'Punto y coma (;)')
                fill('Columna ID · '+role,idcol);fill('Columna valor modelo_controlador · '+role,valuecol)
                select('Tipo unidad modelo_controlador · '+role,'Columna de unidad')
                fill('Columna unidad modelo_controlador · '+role,unitcol)
                fill('Alias local LUM-CTRL-08 · '+role,alias)
            click('Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).','checkbox')
            click('Verificar dependencias');page.get_by_text('3 cambios propuestos',exact=True).wait_for()
            click('Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.','checkbox')
            # A fabricated successful export cannot be retained/down­loaded.
            fake_export=lambda route:route.fulfill(status=200,content_type='application/zip',body=b'not a ZIP')
            page.route('**/api/v1/release-closure/export',fake_export)
            click('Descargar y conservar ZIP exacto en esta sesión')
            page.get_by_text('El ZIP de cierre o su recibo no coincide',exact=False).wait_for()
            page.get_by_text('ZIP de cierre · pendiente',exact=True).wait_for()
            page.unroute('**/api/v1/release-closure/export',fake_export)
            click('Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.','checkbox')
            # Download only intentionally leaves the session pending. Explicit
            # combined action must retain and download the SAME produced bytes.
            direct=os.environ.get('CLOSURE_DIRECT_COMBINED')=='1'
            with page.expect_response(lambda r:r.url.endswith('/release-closure/export')) as response,page.expect_download() as first:
                click('Descargar y conservar ZIP exacto en esta sesión' if direct else 'Descargar copias verificadas y evidencia')
            raw=first.value.path().read_bytes()
            assert raw==capture.take('/api/v1/release-closure/export',response.value)
            if not direct:
                page.get_by_text('La copia descargada aún no está conservada en la sesión.',exact=False).wait_for()
                page.get_by_text('ZIP de cierre · pendiente',exact=True).wait_for()
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                rows=list(csv.DictReader(io.StringIO(z.read('copies/cotizacion-lumen.csv').decode()),delimiter=';'))
                assert rows[0]['Referencia ofertada']=='DEMO-PRISMA-4' and rows[1]['Referencia ofertada']=='DEMO-PRISMA-5'
                ws=load_workbook(io.BytesIO(z.read('copies/cuadro-lumen.xlsx'))).active
                assert (ws['B3'].value,ws['B4'].value,ws['D3'].value)==('DEMO-PRISMA-5','DEMO-PRISMA-4',2)
                t=Document(io.BytesIO(z.read('copies/especificacion-lumen.docx'))).tables[0]
                assert (t.cell(1,1).text,t.cell(2,1).text)==('DEMO-PRISMA-4','DEMO-PRISMA-5')
            if not direct:
                before=len(posts)
                with page.expect_download() as both:click('Descargar y conservar ZIP exacto en esta sesión')
                assert both.value.path().read_bytes()==raw and len(posts)==before
            page.get_by_text('ZIP exacto conservado en esta sesión.',exact=False).wait_for()
            page.get_by_text('ZIP de cierre · en sesión',exact=True).wait_for()
            assert page.get_by_text(sha(raw),exact=False).count()>0
            # Explicitly end and start a fresh same-project session. Recover
            # the downloaded receipt after independently retaining the gate.
            click('Cerrar sesión y borrar archivos')
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for()
            page.get_by_role('button',name='Herramientas').click()
            click('Mis proyectos','link') if page.get_by_role('link',name='Mis proyectos',exact=True).count() else page.goto(base+'/proyectos')
            enter_project(False)
            click('Abrir control de entrega','link')
            page.get_by_label('Registro externo de láminas').set_input_files(root/'registro-emision.csv')
            click('Leer códigos esperados');page.get_by_text('2 láminas esperadas.',exact=False).wait_for()
            page.get_by_label('Planos externos PDF DXF').set_input_files([root/'laminas-lumen.pdf',root/'laminas-lumen.dxf'])
            for label,value in [('Caja de código PDF [x0,y0,x1,y1]','[0.62,0.79,0.99,0.90]'),('Caja de revisión PDF [x0,y0,x1,y1]','[0.62,0.90,0.99,0.99]'),('Prefijo exacto de código PDF','CODIGO'),('Prefijo exacto de revisión PDF','REV'),('Nombre exacto de bloque CAD','MARCO_ENTREGA'),('Tag de código CAD','CODIGO'),('Tag de revisión CAD','REVISION')]:
                fill(label,value)
            click('Buscar vínculos literales únicos');page.get_by_text('2 de 2 parejas literales únicas',exact=False).wait_for()
            click('Copiar parejas únicas a un nuevo borrador de vínculos')
            click('Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.','checkbox')
            click('Usar tabla guiada en el control');page.get_by_text('CSV generado activo.',exact=False).wait_for()
            with page.expect_response(lambda r:r.url.endswith('/issue-gate/verify')) as response:click('Verificar coherencia de código y revisión')
            gate_raw=capture.take('/api/v1/issue-gate/verify',response.value)
            assert json.loads(gate_raw)['counts']['metadata_verified']==2
            click('Usar control y registro exactos en expediente');click('Siguiente: expediente de cambio','link')
            click('Usar archivos de esta sesión (reemplaza selección)')
            chosen={'name':'cierre-documental.zip','mimeType':'application/zip','buffer':raw}
            page.get_by_label('ZIP de cierre de cambios',exact=True).set_input_files(chosen)
            page.get_by_text('Falta conservar el ZIP de cierre en esta sesión.',exact=False).wait_for()
            # Intercept a plausible response echoing the true ZIP SHA while inventing its receipt.
            # It must not expose recovery confirmation or retain any bytes.
            def forged_template(route):
                response=route.fetch();body=response.json();body['receipt_sha256']='f'*64
                route.fulfill(response=response,json=body)
            page.route('**/api/v1/release-ledger/template',forged_template)
            click('Elegir láminas del registro actual')
            page.get_by_text('El ZIP de cierre o su recibo no coincide',exact=False).wait_for()
            expect(page.get_by_role('region',name='Recuperar cierre descargado')).to_have_count(0)
            page.get_by_text('ZIP de cierre · pendiente',exact=True).wait_for()
            page.unroute('**/api/v1/release-ledger/template',forged_template)
            click('Elegir láminas del registro actual')
            page.get_by_text('Vinculación guiada · selección explícita').wait_for()
            recovery=page.get_by_role('region',name='Recuperar cierre descargado')
            recover=recovery.get_by_role('button',name='Conservar ZIP descargado en esta sesión')
            expect(recover).to_be_disabled()
            recovery.get_by_role('checkbox').check();expect(recover).to_be_enabled()
            # Selecting the same filename again (even exact bytes) revokes old
            # consent and server guide; no automatic recovery.
            page.get_by_label('ZIP de cierre de cambios',exact=True).set_input_files(chosen)
            expect(recovery).to_have_count(0)
            page.get_by_text('ZIP de cierre · pendiente',exact=True).wait_for()
            click('Elegir láminas del registro actual')
            expect(recover).to_be_disabled()
            # Select both affected sheets before import, as the blind user did.
            page.get_by_label('Lámina para cambio 1 · vínculo 1').select_option('0')
            click('Añadir otra lámina al cambio 1')
            page.get_by_label('Lámina para cambio 1 · vínculo 2').select_option('1')
            click('Revisé los vínculos declarados y los pendientes sin vínculo del alcance actual. No declaro revisión de planos ni aprobación.','checkbox')
            click('Usar mapeo guiado confirmado')
            retain=page.get_by_role('button',name='Preparar y conservar expediente exacto en sesión')
            keep=page.get_by_role('button',name='Conservar mapeo exacto en sesión')
            expect(retain).to_be_disabled();expect(keep).to_be_disabled()
            # Even valid visible files do not silently adopt into the session.
            page.get_by_text('ZIP de cierre · pendiente',exact=True).wait_for()
            recovery.get_by_role('checkbox').check();expect(recover).to_be_enabled()
            recover.click();page.get_by_text('ZIP descargado releído y conservado explícitamente en esta sesión.',exact=False).wait_for()
            page.get_by_text('ZIP de cierre · en sesión',exact=True).wait_for()
            expect(keep).to_be_enabled();expect(retain).to_be_disabled()
            page.get_by_text('El mapeo seleccionado aún no está conservado.',exact=False).wait_for()
            keep.click();expect(retain).to_be_enabled()
            with page.expect_response(lambda r:r.url.endswith('/release-ledger/build')) as response:retain.click()
            body=json.loads(capture.take('/api/v1/release-ledger/build',response.value));manifest=body['manifest'];checked_hash(manifest,'manifest_sha256')
            assert manifest['status']=='human_drawing_review_required' and manifest['counts']['drawing_content_reviewed']==0 and not manifest['professional_approval']
            assert manifest['source_bindings']['closure_archive_sha256']==sha(raw) and manifest['source_bindings']['gate_json_sha256']==sha(gate_raw)
            page.get_by_text('Recibo original conservado solo en la memoria de esta sesión.',exact=False).wait_for()
            click('Ir al proyecto y elegir requisito para adjuntar','link')
            page.get_by_role('heading',name='LUMEN prueba de recuperación').wait_for()
            def stored():
                return page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1')).projects[0]")
            prior=stored();target=next(i for i in prior['items'] if i['id']=='change_dossier')
            assert target['status']=='missing' and not target['evidence']
            page.get_by_label('Tu nombre declarado').fill('Coordinación DEMO Lumen')
            item=page.get_by_role('region',name='Expediente exacto del cambio')
            item.get_by_role('button',name='Editar requisito').click()
            dialog=page.get_by_role('dialog')
            dialog.get_by_label('Revisión esperada').fill('DEMO-LUM-12-REV')
            dialog.get_by_label('Motivo de edición').fill('Revisión declarada en ejercicio ficticio')
            dialog.get_by_role('button',name='Guardar requisito').click()
            item.get_by_role('button',name='Inspeccionar recibo JSON').click()
            click('Inspeccionar expediente de esta sesión')
            page.get_by_text('Hash y estructura coherentes',exact=True).wait_for(timeout=20000)
            click('Adjuntar como recibido')
            page.get_by_text('Recibo adjuntado como recibido.',exact=False).wait_for(timeout=15000)
            page.get_by_role('dialog').get_by_role('button',name='Cerrar',exact=True).click()
            item.get_by_text('Recibido · sin revisar',exact=True).wait_for()
            after=stored();target=next(i for i in after['items'] if i['id']=='change_dossier')
            human=next(i for i in after['items'] if i['id']=='content_review')
            assert target['status']=='received' and target['review'] is None and target['submission'] is None and target['applicabilityDecision'] is None
            assert target['evidence'][0]['sha256']==sha(body['manifest_json'].encode()) and human['status']=='missing'
            assert all((root/n).read_bytes()==f for n,f in files.items())
            assert page.evaluate("!JSON.stringify(localStorage).includes('source_bindings')")
            page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            browser.close()
            print('PASS: exact closure recovery, forged ZIP/template/selected-file changes refused, explicit received-only checklist attachment, no human approval.')
    finally:server.should_exit=True;thread.join(timeout=8)
if __name__=='__main__':run()
