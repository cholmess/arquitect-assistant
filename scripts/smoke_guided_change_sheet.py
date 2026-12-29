"""Actual Chromium guided impact links using original invented foodservice data.
No customer data, external service, plan interpretation or approval.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
from demo_foodservice_substitution import generate_inputs, run as benchmark

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app
from smoke_exact_response import ExactResponseCapture
BUILD=ROOT/'frontend'/'build'
app.mount('/static',StaticFiles(directory=BUILD/'static'),name='guided-mapping-static')
@app.get('/expediente-cambio')
def frontend():return FileResponse(BUILD/'index.html')

def sha(b):return hashlib.sha256(b).hexdigest()

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/release-ledger/build')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(120):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
            root=Path(tmp);inputs=root/'inputs';out=root/'result';generate_inputs(inputs);benchmark(inputs,out)
            options={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options);page=browser.new_page(viewport={'width':1440,'height':1000})
            page.goto(f'http://127.0.0.1:{port}/expediente-cambio')
            for label,path in [('ZIP de cierre de cambios',out/'closure.zip'),('JSON de control de entrega',out/'metadata-gate.json'),('Registro actual de láminas',inputs/'sheet-register.csv')]:page.get_by_label(label,exact=True).set_input_files(str(path))
            guide=page.get_by_role('button',name='Elegir láminas del registro actual');build=page.get_by_role('button',name='Preparar expediente de cambio',exact=True)
            use=page.get_by_role('button',name='Usar mapeo guiado confirmado');ack=page.get_by_role('checkbox',name='Revisé los vínculos declarados y los pendientes sin vínculo del alcance actual. No declaro revisión de planos ni aprobación.')
            def choose(i,j,value):page.get_by_label(f'Lámina para cambio {i} · vínculo {j}',exact=True).select_option(value)
            guide.click();page.get_by_text('Vinculación guiada · selección explícita').wait_for();assert use.is_disabled() and build.is_disabled()
            choose(1,1,'0');page.get_by_role('button',name='Añadir otra lámina al cambio 1').click();choose(1,2,'1');choose(2,1,'pending');ack.click();use.click();build.wait_for();page.wait_for_function("!Array.from(document.querySelectorAll('button')).find(x=>x.textContent==='Preparar expediente de cambio').disabled")
            with page.expect_response(lambda r:r.url.endswith('/release-ledger/build')) as e:build.click()
            m=json.loads(capture.take('/api/v1/release-ledger/build',e.value))['manifest'];assert m['status']=='blocked' and m['counts']['sheet_links']==2 and any(x['reason']=='missing_sheet_mapping' and x['canonical_id']=='SYNTH-FS-B' for x in m['blockers'])
            choose(2,1,'1');assert use.is_disabled() and build.is_disabled();page.get_by_role('button',name='Quitar vínculo 1.2').click();ack.click();use.click();page.wait_for_function("!Array.from(document.querySelectorAll('button')).find(x=>x.textContent==='Preparar expediente de cambio').disabled")
            with page.expect_response(lambda r:r.url.endswith('/release-ledger/build')) as e:build.click()
            m=json.loads(capture.take('/api/v1/release-ledger/build',e.value))['manifest'];assert m['status']=='human_drawing_review_required' and not m['professional_approval'] and m['counts']['drawing_content_reviewed']==0
            assert m['source_bindings']['mapping_csv_sha256']==sha((inputs/'change-links.csv').read_bytes())
            # Changing the current register invalidates guide, prior generated mapping and result.
            stale=root/'stale.csv';stale.write_bytes((inputs/'sheet-register.csv').read_bytes().replace(b',R2,',b',R0,'));page.get_by_label('Registro actual de láminas',exact=True).set_input_files(str(stale))
            assert build.is_disabled() and page.get_by_text('Vinculación guiada · selección explícita').count()==0
            guide.click();page.get_by_text('Las fuentes o su registro de cambios no coinciden.',exact=False).wait_for();assert page.get_by_text('Vinculación guiada · selección explícita').count()==0 and build.is_disabled()
            browser.close();print(json.dumps({'synthetic':True,'pending_link_blocked':True,'exact_csv_sha256':m['source_bindings']['mapping_csv_sha256'],'multi_link_exercised':True,'stale_sources_rejected':True,'whole_drawing_reviewed':0,'professional_approval':False}))
    finally:
        server.should_exit=True;thread.join(timeout=5)

if __name__=='__main__':run()
