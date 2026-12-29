"""Real local production SPA + FastAPI worker, no external source uploads."""
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from smoke_exact_response import ExactResponseCapture
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app
from app.core import issue_gate as gate
from app.core.gate_source_reverification import reverify
from app.core.release_ledger import checked_hash
from tests.test_gate_source_reverification import inputs, repack, OLD

BUILD=ROOT/'frontend/build'
app.mount('/static',StaticFiles(directory=BUILD/'static'),name='reverify-smoke-static')
@app.get('/control-entrega')
def frontend():
    return FileResponse(BUILD/'index.html')


def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/issue-gate/reverify')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(200):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as td,sync_playwright() as pw:
            tmp=Path(td)
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=pw.chromium.launch(**opts)
            page=browser.new_page(viewport={'width':390,'height':844},accept_downloads=True)
            calls=[]
            page.on('request',lambda r:calls.append(r.url) if r.url.endswith('/issue-gate/reverify') else None)
            page.goto(f'http://127.0.0.1:{port}/control-entrega')
            open_panel=page.get_by_role('button',name='Releer recibo con originales exactos (opcional)')
            open_panel.click()
            verify=page.get_by_role('button',name='Releer originales y reproducir recibo')
            assert not verify.is_enabled()
            initial_storage=page.evaluate('[JSON.stringify(localStorage),JSON.stringify(sessionStorage)]')

            def pick(receipt,register,docs):
                (tmp/'receipt.json').write_bytes(receipt);(tmp/'register.csv').write_bytes(register)
                for name,data in docs:(tmp/name).write_bytes(data)
                page.get_by_label('Recibo para relectura').set_input_files(str(tmp/'receipt.json'))
                page.get_by_label('Registro para relectura').set_input_files(str(tmp/'register.csv'))
                page.get_by_label('Originales para relectura').set_input_files([str(tmp/n) for n,_ in docs])
                assert verify.is_enabled()

            receipt,register,docs=inputs()
            pick(receipt,register,docs)
            assert not calls
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            with page.expect_response(lambda r:r.url.endswith('/issue-gate/reverify')) as response:verify.click()
            good=response.value;assert good.status==200
            page.get_by_text('Reporte estricto reproducido con los bytes suministrados',exact=True).wait_for()
            page.get_by_text('Coinciden los campos documentales del alcance declarado; no es aprobación.',exact=False).wait_for()
            with page.expect_download() as download:
                page.get_by_role('button',name='Descargar prueba exacta de relectura JSON').click()
            download.value.save_as(tmp/'proof.json')
            emitted=capture.take('/api/v1/issue-gate/reverify',good)
            downloaded=(tmp/'proof.json').read_bytes()
            assert downloaded==emitted
            proof=json.loads(downloaded)
            checked_hash(proof,'proof_sha256')
            assert proof==reverify(receipt,register,docs)
            assert proof['report_semantically_reproduced'] and not proof['professional_approval']

            receipt,register,docs=inputs(attack=True)
            pick(receipt,register,docs)
            assert page.get_by_text('Reporte estricto reproducido con los bytes suministrados',exact=True).count()==0
            verify.click()
            page.get_by_text('El control reproducido sigue con revisión requerida; no resuelve sus pendientes.',exact=False).wait_for()

            def forged(r):
                sheet=r['sheets'][0]
                for field,wanted in (('code','A101'),('revision','B')):
                    e=sheet['evidence']['pdf'][field]
                    e.pop('detail',None);e.update(status='observed',value=wanted,visibility=gate.STRICT_PDF_VISIBILITY)
                sheet['issues']=[];sheet['status']='metadata_verified'
                r['counts']['metadata_verified']=1;r['counts']['review_required']=0
                r['status']='document_metadata_verified'
            pick(repack(receipt,forged),register,docs)
            with page.expect_response(lambda r:r.url.endswith('/issue-gate/reverify')) as response:verify.click()
            assert response.value.status==422
            page.get_by_text('No se reprodujo el recibo',exact=True).wait_for()
            assert page.get_by_role('button',name='Descargar prueba exacta de relectura JSON').count()==0

            pick((OLD/'gate.json').read_bytes(),register,docs);verify.click()
            page.get_by_text('No se reprodujo el recibo',exact=True).wait_for()
            page.get_by_text('Sólo se admite un recibo de control PDF/DXF con política estricta vigente. Repite controles históricos.',exact=False).wait_for()
            page.get_by_role('button',name='Cerrar y descartar relectura').click()
            open_panel.click();assert not verify.is_enabled()
            assert not page.get_by_text('No se reprodujo el recibo',exact=True).count()
            assert page.evaluate('[JSON.stringify(localStorage),JSON.stringify(sessionStorage)]')==initial_storage
            assert len(calls)==4
            browser.close()
            print('PASS: explicit source replay, exact downloaded proof, blocked replay, forged receipt HTTP422, legacy rejected, mobile, no storage changes.')
    finally:
        server.should_exit=True;thread.join(timeout=5)

if __name__=='__main__':run()
