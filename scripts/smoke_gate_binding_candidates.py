"""Actual two-sheet strict literal candidate scan, explicit use and fresh gate."""
import base64,hashlib,json,os,socket,sys,tempfile,threading,time
from pathlib import Path
import fitz
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from main import app
from smoke_exact_response import ExactResponseCapture
from test_issue_gate import pdf
BUILD=ROOT/'frontend/build'
SOURCES=ROOT/'frontend/public/examples/retail-mep-pilot'

def merged(*blobs):
    doc=fitz.open()
    for blob in blobs:
        with fitz.open(stream=blob,filetype='pdf') as d:doc.insert_pdf(d)
    return doc.tobytes()

def run():
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='candidate-static')
    @app.get('/control-entrega')
    def spa():return FileResponse(BUILD/'index.html')
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/issue-gate/binding-candidates', '/api/v1/issue-gate/verify')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p,tempfile.TemporaryDirectory() as td:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            b=p.chromium.launch(**opts);page=b.new_page(viewport={'width':1440,'height':900})
            page.goto(f'http://127.0.0.1:{port}/control-entrega')
            page.get_by_label('Registro externo de láminas').set_input_files(SOURCES/'sheet-register.csv')
            page.get_by_role('button',name='Leer códigos esperados').click();page.get_by_text('2 láminas esperadas.',exact=False).wait_for()
            original=SOURCES/'local-017-planos.pdf';dxf=SOURCES/'local-017-planos.dxf'
            files=page.get_by_label('Planos externos PDF DXF');files.set_input_files([original,dxf])
            candidates=page.get_by_role('region',name='Sugerencias de vínculos literales')
            scan=candidates.get_by_role('button',name='Buscar vínculos literales únicos')
            expect(scan).to_be_disabled()
            cfg=json.loads((SOURCES/'gate-config.json').read_text())
            for label,key in [('Caja de código PDF [x0,y0,x1,y1]','pdf_code_box'),('Caja de revisión PDF [x0,y0,x1,y1]','pdf_revision_box'),('Nombre exacto de bloque CAD','dxf_block'),('Tag de código CAD','dxf_code_tag'),('Tag de revisión CAD','dxf_revision_tag')]:
                page.get_by_label(label).fill(json.dumps(cfg[key]) if isinstance(cfg[key],list) else cfg[key])
            verify=page.get_by_role('button',name='Verificar coherencia de código y revisión')
            scan_times=[]
            def discover(pairs):
                started=time.monotonic()
                with page.expect_response(lambda r:r.url.endswith('/api/v1/issue-gate/binding-candidates')) as e:scan.click()
                assert e.value.status==200
                result=json.loads(capture.take('/api/v1/issue-gate/binding-candidates',e.value));assert result['unique_pairs']==pairs and result['gate_verification_performed'] is False
                candidates.get_by_text(f'{pairs} de 2 parejas literales únicas',exact=False).wait_for(timeout=20000)
                expect(verify).to_be_disabled()
                scan_times.append(round(time.monotonic()-started,3))
                return result
            def copy_and_confirm():
                candidates.get_by_role('button',name='Copiar parejas únicas a un nuevo borrador de vínculos').click()
                guide=page.get_by_role('region',name='Tabla guiada de vínculos')
                for code,num in [('SAN-101','1'),('SAN-601','2')]:
                    expect(guide.get_by_label('Página PDF '+code)).to_have_value(num)
                use=guide.get_by_role('button',name='Usar tabla guiada en el control')
                expect(use).to_be_disabled();expect(verify).to_be_disabled()
                guide.get_by_role('checkbox',name='Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.').check()
                use.click();guide.get_by_text('CSV generado activo.',exact=False).wait_for(timeout=15000)
                return guide
            r=discover(2);assert r['coverage']=={'pdf':True,'dxf':True}
            guide=copy_and_confirm()
            # Revocation must clear active candidate-derived CSV before final gate.
            guide.get_by_role('checkbox',name='Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.').uncheck()
            expect(verify).to_be_disabled()
            guide.get_by_role('checkbox',name='Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.').check()
            guide.get_by_role('button',name='Usar tabla guiada en el control').click()
            guide.get_by_text('CSV generado activo.',exact=False).wait_for()
            with page.expect_response(lambda r:r.url.endswith('/api/v1/issue-gate/verify')) as e:verify.click()
            assert e.value.status==200;actual=json.loads(capture.take('/api/v1/issue-gate/verify',e.value))
            page.get_by_text('2 coincidencias',exact=True).wait_for()
            assert base64.b64decode(actual['bindings_source_base64'])==(SOURCES/'sheet-bindings.csv').read_bytes()
            # A config change must discard candidate-derived active bindings; cannot just verify old draft.
            page.get_by_label('Tag de revisión CAD').fill('OTHER')
            expect(verify).to_be_disabled();expect(page.get_by_text('2 coincidencias',exact=True)).to_have_count(0)
            page.get_by_label('Tag de revisión CAD').fill(cfg['dxf_revision_tag'])
            discover(2)
            # Same-name replacement before copying invalidates the exact prior scan.
            changed=Path(td)/original.name
            changed.write_bytes(merged(pdf('SAN-101','A'),pdf('SAN-601','B')))
            files.set_input_files([changed,dxf])
            expect(candidates.get_by_role('button',name='Copiar parejas únicas a un nuevo borrador de vínculos')).to_have_count(0)
            r=discover(2);assert r['rows'][0]['warnings'] and r['rows'][0]['candidate']['pdf']['revision']=='A'
            candidates.get_by_text('PDF: Revisión observada distinta de la esperada',exact=True).wait_for()
            copy_and_confirm()
            with page.expect_response(lambda r:r.url.endswith('/api/v1/issue-gate/verify')) as e:verify.click()
            actual=json.loads(capture.take('/api/v1/issue-gate/verify',e.value));page.get_by_text('Paquete: revisión requerida',exact=True).wait_for()
            assert any(x['reason']=='revision_mismatch' for x in actual['sheets'][0]['issues'])
            # Duplicate literal code is not proposed, despite exact code visibility.
            changed.write_bytes(merged(pdf('SAN-101','C'),pdf('SAN-101','C')));files.set_input_files([changed,dxf])
            r=discover(0);assert r['coverage']['pdf'] and r['rows'][0]['reason']=='duplicate_literal_code'
            expect(candidates.get_by_role('button',name='Copiar parejas únicas a un nuevo borrador de vínculos')).to_be_disabled()
            # Dangerous hidden title code means uniqueness cannot be established globally.
            with fitz.open(stream=pdf('SAN-601','B'),filetype='pdf') as doc:
                doc[0].draw_rect(fitz.Rect(270,244,397,269),color=(1,1,1),fill=(1,1,1),overlay=True);hidden=doc.tobytes()
            changed.write_bytes(merged(pdf('SAN-101','C'),hidden));files.set_input_files([changed,dxf])
            r=discover(0);assert not r['coverage']['pdf']
            candidates.get_by_text('Cobertura incompleta:',exact=False).wait_for()
            page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            b.close()
            print(json.dumps({'two_sheet_candidate_controls':4,'synthetic_first_scan_ui_seconds':scan_times[0],'exact_csv_equal':True,'strict_gate_required':True,'review_revocation_tested':True,'same_name_stale_and_old_revision_blocked':True,'duplicate_and_hidden_code_abstained':True}))
    finally:server.should_exit=True;thread.join(timeout=8)
if __name__=='__main__':run()
