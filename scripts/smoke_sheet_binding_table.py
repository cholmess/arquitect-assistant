"""Actual synthetic two-sheet guided bindings, strict gate, session and same-name invalidation."""
import base64,hashlib,json,os,socket,sys,tempfile,threading,time
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright,expect
import uvicorn
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app
from smoke_exact_response import ExactResponseCapture
BUILD=ROOT/'frontend/build'
SOURCES=ROOT/'frontend/public/examples/retail-mep-pilot'

def run():
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='binding-static')
    @app.get('/proyectos')
    @app.get('/control-entrega')
    def spa():return FileResponse(BUILD/'index.html')
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/issue-gate/verify')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'))
    t=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);t.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            b=p.chromium.launch(**opts);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
            page.goto(f'http://127.0.0.1:{port}/proyectos')
            page.get_by_role('button',name='Crear primer proyecto').click()
            d=page.get_by_role('dialog');d.get_by_label('Nombre del proyecto').fill('Proyecto guía')
            d.get_by_role('button',name='Crear proyecto',exact=True).click()
            page.get_by_role('heading',name='Proyecto guía').wait_for()
            page.get_by_role('button',name='Iniciar sesión de entrega de este proyecto').click()
            page.get_by_role('button',name='Herramientas').click();page.get_by_role('link',name='Control de entrega',exact=True).click()
            page.get_by_label('Registro externo de láminas').set_input_files(SOURCES/'sheet-register.csv')
            page.get_by_role('button',name='Leer códigos esperados').click()
            page.get_by_text('2 láminas esperadas.',exact=False).wait_for(timeout=15000)
            pdf=SOURCES/'local-017-planos.pdf';dxf=SOURCES/'local-017-planos.dxf'
            page.get_by_label('Planos externos PDF DXF').set_input_files([pdf,dxf])
            guide=page.get_by_role('region',name='Tabla guiada de vínculos')
            guide.get_by_role('button',name='Abrir tabla guiada de vínculos').click()
            use=guide.get_by_role('button',name='Usar tabla guiada en el control')
            expect(use).to_be_disabled()
            def select(label,value):
                guide.get_by_label(label,exact=True).click();page.get_by_role('option',name=value,exact=True).click()
            # First create an intentionally incomplete declaration and prove gate review-required.
            select('PDF SAN-101',pdf.name);guide.get_by_label('Página PDF SAN-101').fill('1')
            select('DXF SAN-101',dxf.name)
            guide.get_by_role('button',name='Leer layouts de '+dxf.name).click()
            guide.get_by_role('combobox',name='Layout DXF SAN-101').wait_for(timeout=15000)
            select('Layout DXF SAN-101','PLANTA')
            guide.get_by_role('checkbox',name='Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.').check()
            use.click();guide.get_by_text('CSV generado activo.',exact=False).wait_for(timeout=15000)
            cfg=json.loads((SOURCES/'gate-config.json').read_text())
            for label,key in [('Caja de código PDF [x0,y0,x1,y1]','pdf_code_box'),('Caja de revisión PDF [x0,y0,x1,y1]','pdf_revision_box'),('Nombre exacto de bloque CAD','dxf_block'),('Tag de código CAD','dxf_code_tag'),('Tag de revisión CAD','dxf_revision_tag')]:
                page.get_by_label(label).fill(json.dumps(cfg[key]) if isinstance(cfg[key],list) else cfg[key])
            verify=page.get_by_role('button',name='Verificar coherencia de código y revisión')
            with page.expect_response(lambda r:r.url.endswith('/api/v1/issue-gate/verify')) as pending:verify.click()
            incomplete=json.loads(capture.take('/api/v1/issue-gate/verify',pending.value))
            assert incomplete['status']=='document_metadata_review_required'
            page.get_by_text('Paquete: revisión requerida').wait_for(timeout=15000)
            page.get_by_text('1 láminas pendientes',exact=True).wait_for()
            # Completing the table revokes previous active CSV/report and requires explicit confirmation.
            select('PDF SAN-601',pdf.name);guide.get_by_label('Página PDF SAN-601').fill('1')
            select('DXF SAN-601',dxf.name);select('Layout DXF SAN-601','DETALLE')
            guide.get_by_text('la página PDF ya pertenece a otra lámina.',exact=False).wait_for()
            expect(use).to_be_disabled();expect(verify).to_be_disabled()
            expect(page.get_by_text('Paquete: revisión requerida')).to_have_count(0)
            guide.get_by_label('Página PDF SAN-601').fill('2')
            guide.get_by_role('checkbox',name='Calcular también las huellas SHA-256 de los archivos seleccionados (opcional, no modifica el registro)').check()
            guide.get_by_role('checkbox',name='Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.').check()
            use.click();guide.get_by_text('CSV generado activo.',exact=False).wait_for(timeout=15000)
            for f in (pdf,dxf):guide.get_by_text(f.name+' · SHA-256 '+hashlib.sha256(f.read_bytes()).hexdigest(),exact=True).wait_for()
            with page.expect_response(lambda r:r.url.endswith('/api/v1/issue-gate/verify')) as event:verify.click()
            assert event.value.status==200
            report=json.loads(capture.take('/api/v1/issue-gate/verify',event.value));page.get_by_text('2 coincidencias',exact=True).wait_for(timeout=15000)
            expected=(SOURCES/'sheet-bindings.csv').read_bytes()
            assert base64.b64decode(report['bindings_source_base64'])==expected
            assert report['bindings_sha256']==hashlib.sha256(expected).hexdigest()
            assert report['status']=='document_metadata_verified'
            page.get_by_role('button',name='Usar control y registro exactos en expediente').click()
            page.get_by_text('Control y registro exactos conservados en sesión.',exact=False).wait_for()
            # Re-select same-name bytes with differing PDF content: active generated binding, report,
            # source inventory and session gate receipt must all be invalidated.
            with tempfile.TemporaryDirectory() as td:
                changed=Path(td)/pdf.name;changed.write_bytes(pdf.read_bytes()+b'\n% different byte source\n')
                page.get_by_label('Planos externos PDF DXF').set_input_files([changed,dxf])
                expect(verify).to_be_disabled()
                expect(page.get_by_text('CSV generado activo.',exact=False)).to_have_count(0)
                expect(page.get_by_text('2 coincidencias',exact=True)).to_have_count(0)
                expect(page.get_by_text('Control y registro exactos conservados en sesión.',exact=False)).to_have_count(0)
                guide.get_by_role('button',name='Abrir tabla guiada de vínculos').click()
                expect(guide.get_by_label('Página PDF SAN-101')).to_be_disabled()
                expect(guide.get_by_label('Layout DXF SAN-101')).to_be_disabled()
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            b.close()
        print('PASS: guided two-sheet literal inventory, incomplete gate pending, duplicate blocked, exact CSV bytes/hash, optional source hashes, session handoff, same-name stale cleared, mobile')
    finally:server.should_exit=True;t.join(timeout=8)
if __name__=='__main__':run()
