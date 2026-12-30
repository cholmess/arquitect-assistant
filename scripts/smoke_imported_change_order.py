"""Real default SPA + local API, synthetic official-MCP structured order preview only."""
import hashlib
import io
import struct
import zipfile
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
from urllib.parse import urlparse

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright, expect
from smoke_exact_response import ExactResponseCapture

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app
from app.core.imported_change_order import OUTPUT_CAP

BUILD=ROOT/'frontend/build'
FIXTURE=ROOT/'frontend/src/components/fixtures/importedChangeOrder.json'
IMPORT='/api/v1/plan-compiler/order/import-preview'
CONTROLLED='/api/v1/plan-compiler/order/preview'
EXPORT='/api/v1/plan-compiler/order/import-export'

def digest(raw):return hashlib.sha256(raw).hexdigest()

def run():
    fixture=json.loads(FIXTURE.read_text());baseline=fixture['baseline'].encode();order=fixture['order'].encode()
    expected=fixture['response'].encode()
    assert digest(expected)==fixture['sha256']
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='smoke-import-static')
    @app.get('/contrato')
    def frontend():return FileResponse(BUILD/'index.html')
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];origin=f'http://127.0.0.1:{port}'
    capture=ExactResponseCapture(app,IMPORT,EXPORT,max_bytes=OUTPUT_CAP)
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with sync_playwright() as pw:
            options={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=pw.chromium.launch(**options);page=browser.new_page(viewport={'width':1280,'height':900},accept_downloads=True)
            external=[];posts=[];downloads=[]
            def route_request(route):
                url=route.request.url
                if not url.startswith(origin+'/'):
                    external.append(urlparse(url).scheme);route.abort();return
                if route.request.method=='POST':posts.append(urlparse(url).path)
                route.continue_()
            page.route('**/*',route_request);page.on('download',lambda event:downloads.append(event.suggested_filename))
            page.add_init_script('''(()=>{const original=window.fetch.bind(window);window.fetch=async(...args)=>{const response=await original(...args);if(window.__holdImported && String(args[0]).endsWith('/order/import-preview')){window.__importAwaiting=true;await new Promise(resolve=>window.__releaseImported=resolve);window.__importAwaiting=false;}return response;};})()''')
            page.goto(origin+'/contrato');page.get_by_text('Orden de cambio documental',exact=True).wait_for()
            def file(raw,name):return {'name':name,'mimeType':'application/json','buffer':raw}
            base_input=page.get_by_label('Contrato base JSON',exact=True);order_input=page.get_by_label('Orden JSON seleccionada',exact=True)
            permit=page.get_by_role('checkbox',name='Autorizo leer y revisar estos dos archivos seleccionados')
            preview=page.get_by_role('button',name='Revisar orden JSON exacta');review=page.get_by_text('E-1 · translate',exact=True)
            def absent_exports():
                assert page.get_by_role('button',name='Exportar láminas afectadas y nuevo contrato').count()==0
                assert page.get_by_role('checkbox',name='Confirmo las operaciones propuestas como documentación, no diseño técnico.').count()==0
                assert page.get_by_role('button',name='Ver borrador').count()==0
                assert page.get_by_role('button',name='Generar delta nativo verificado').count()==0
                assert page.get_by_role('button',name='Descargar delta nativo ZIP').count()==0
            base_input.set_input_files(file(baseline,'base.json'));page.get_by_role('button',name='Importar orden JSON (solo revisión)').click()
            order_input.set_input_files(file(order,'order.json'));expect(preview).to_be_disabled();assert not posts
            page.get_by_label('SHA-256 de contrato base (opcional)').fill(digest(baseline));page.get_by_label('SHA-256 de orden (opcional)').fill(digest(order));permit.check();expect(preview).to_be_enabled();assert not posts
            with page.expect_response(lambda r:r.url==origin+IMPORT and r.request.method=='POST') as response:
                preview.click()
            def exact_review(response):
                raw=capture.take(IMPORT,response)
                assert raw==expected and response.headers['x-order-review-sha256']==digest(raw)
                return json.loads(raw)
            p=exact_review(response.value);assert p['baseline_raw']=={'bytes':len(baseline),'sha256':digest(baseline)} and p['order_raw']=={'bytes':len(order),'sha256':digest(order)}
            assert p['preview_only'] and not any(p[k] for k in ('professional_approval','execution_performed','derivatives_written'))
            expect(review).to_be_visible();expect(page.get_by_text("Orden importada en revisión únicamente. No habilita confirmación ni exportación automáticamente.",exact=True)).to_be_visible();absent_exports()
            assert posts==[IMPORT] and not downloads
            # Hold an actual backend response after upload. Same-name order
            # replacement revokes consent and late raw result cannot revive UI.
            page.evaluate('window.__holdImported=true')
            with page.expect_response(lambda r:r.url==origin+IMPORT and r.request.method=='POST') as response:preview.click()
            page.wait_for_function('window.__importAwaiting===true');exact_review(response.value)
            order_input.set_input_files(file(order+b' ','order.json'));expect(permit).not_to_be_checked();expect(preview).to_be_disabled();expect(review).to_have_count(0)
            page.evaluate('window.__holdImported=false;window.__releaseImported()');page.wait_for_function('window.__importAwaiting===false');expect(review).to_have_count(0);absent_exports()
            # A separately authorized fresh order may be reviewed. Changing the
            # baseline while its response is pending invalidates order selection.
            order_input.set_input_files(file(order,'order.json'));permit.check();page.evaluate('window.__holdImported=true')
            with page.expect_response(lambda r:r.url==origin+IMPORT and r.request.method=='POST') as response:preview.click()
            page.wait_for_function('window.__importAwaiting===true');exact_review(response.value)
            base_input.set_input_files(file(baseline+b' ','base.json'));expect(page.get_by_text('Sin orden seleccionada',exact=True)).to_be_visible();expect(preview).to_be_disabled();expect(permit).not_to_be_checked()
            page.evaluate('window.__holdImported=false;window.__releaseImported()');page.wait_for_function('window.__importAwaiting===false');expect(review).to_have_count(0);absent_exports()
            # A new exact review, then a distinct human action and checkbox.
            base_input.set_input_files(file(baseline,'base.json'));order_input.set_input_files(file(order,'order.json'));permit.check()
            with page.expect_response(lambda r:r.url==origin+IMPORT and r.request.method=='POST') as response:preview.click()
            exact_review(response.value);expect(review).to_be_visible();absent_exports()
            page.get_by_role('button',name='Elegir generación de copia nativa revisada').click()
            generate=page.get_by_role('button',name='Generar delta nativo verificado');expect(generate).to_be_disabled()
            page.get_by_role('checkbox',name='Confirmo generar copia documental de esta revisión exacta').check();expect(generate).to_be_enabled()
            with page.expect_response(lambda r:r.url==origin+EXPORT and r.request.method=='POST',timeout=120000) as response:generate.click()
            rx=response.value;frame=capture.take(EXPORT,rx);assert digest(frame)==rx.headers['x-order-export-sha256']
            n=struct.unpack('>I',frame[:4])[0];receipt_raw=frame[4:4+n];archive=frame[4+n:];receipt=json.loads(receipt_raw)
            assert receipt['archive']=={'bytes':len(archive),'sha256':digest(archive)} and receipt['native_delta_replayed'] is True and receipt['complete_issue'] is False
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                assert set(z.namelist())==set(receipt['members'])
                for name in z.namelist():
                    data=z.read(name);assert receipt['members'][name]=={'bytes':len(data),'sha256':digest(data)}
            with page.expect_download() as event:page.get_by_role('button',name='Descargar delta nativo ZIP').click()
            assert Path(event.value.path()).read_bytes()==archive
            with page.expect_download() as event:page.get_by_role('button',name='Descargar recibo exacto JSON').click()
            assert Path(event.value.path()).read_bytes()==receipt_raw
            base_input.set_input_files(file(baseline+b' ','base.json'));expect(review).to_have_count(0);absent_exports()
            # Explicitly switch to the independent existing controlled workflow.
            base_input.set_input_files(file(baseline,'base.json'));page.get_by_role('button',name='Instrucciones controladas',exact=True).click()
            page.get_by_label('Instrucciones controladas',exact=True).fill('MOVE E-1 DX 0.25 DY 0.5');page.get_by_label('Referencia de la decisión').fill('Synthetic legacy control')
            with page.expect_response(lambda r:r.url==origin+CONTROLLED and r.request.method=='POST') as response:
                page.get_by_role('button',name='Interpretar orden y proponer delta').click()
            assert response.value.status==200;expect(review).to_be_visible();expect(page.get_by_role('button',name='Exportar láminas afectadas y nuevo contrato')).to_be_disabled()
            assert posts==[IMPORT,IMPORT,IMPORT,IMPORT,EXPORT,CONTROLLED] and downloads==['delta-orden-importada.zip','recibo-delta-orden-importada.json'] and not external,(posts,downloads,external)
            browser.close()
        print('Actual synthetic MCP browser handoff: exact raw preview, consent, two late stale responses, explicit verified native delta + exact downloads, separate legacy preview PASS')
    finally:server.should_exit=True;thread.join(10);sock.close()

if __name__=='__main__':run()
