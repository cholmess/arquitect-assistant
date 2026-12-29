"""Actual local production SPA + workers, invented foodservice documents only.

Explicit guide revocation, contradictory import, V2 off-route invalidation
during response, and contradictory pending+linked map cannot yield an active
receipt. No original/private documents or service deployment.
"""
import asyncio
import base64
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
from playwright.sync_api import sync_playwright,expect
from demo_foodservice_substitution import generate_inputs,run as benchmark,PDF,DXF,CFG,SHEETS

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app
from smoke_exact_response import ExactResponseCapture
BUILD=ROOT/'frontend/build'
V2='arquitect-assistant:project-workspace:v2'
app.mount('/static',StaticFiles(directory=BUILD/'static'),name='guided-qa-static')
@app.get('/proyectos')
@app.get('/control-entrega')
@app.get('/cierre-cambios')
@app.get('/expediente-cambio')
def frontend():return FileResponse(BUILD/'index.html')

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/issue-gate/verify', '/api/v1/release-ledger/build')
    hold_next=threading.Event();response_ready=threading.Event();release_response=threading.Event()
    async def delayed_app(scope,receive,send):
        # Delay the actual browser's multipart request at the ASGI response
        # boundary; route.fetch() can reconstruct multipart bodies incorrectly.
        if scope['type']!='http' or scope.get('path')!='/api/v1/issue-gate/verify' or not hold_next.is_set():
            return await capture(scope,receive,send)
        hold_next.clear()
        async def delay_final(message):
            if message['type']=='http.response.body' and not message.get('more_body',False):
                response_ready.set()
                assert await asyncio.to_thread(release_response.wait,30),'Timed out holding actual gate response'
            await send(message)
        await capture(scope,receive,delay_final)
    server=uvicorn.Server(uvicorn.Config(delayed_app,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(120):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as td,sync_playwright() as p:
            temp=Path(td);inputs=temp/'inputs';out=temp/'output';generate_inputs(inputs);benchmark(inputs,out)
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);context=browser.new_context(viewport={'width':1440,'height':1000})
            page=context.new_page();base=f'http://127.0.0.1:{port}'
            page.goto(base+'/proyectos')
            # Metadata-only deterministic v2 fixture, then actual controller
            # validates it before starting a scoped release session.
            fixture=json.loads((ROOT/'backend/tests/fixtures/workspace_extensions_v2.json').read_text())['portableJson']
            page.evaluate('([k,raw])=>localStorage.setItem(k,raw)',[V2,fixture]);page.reload()
            page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for()
            page.get_by_role('button',name='Iniciar sesión de entrega de este proyecto').click()
            page.get_by_role('button',name='Herramientas').click()
            page.get_by_role('link',name='Control de entrega',exact=True).click()
            page.get_by_text('Sesión de entrega:',exact=False).wait_for()
            page.get_by_label('Registro externo de láminas').set_input_files(inputs/'sheet-register.csv')
            page.get_by_role('button',name='Leer códigos esperados').click();page.get_by_text('2 láminas esperadas.',exact=False).wait_for()
            page.get_by_label('Planos externos PDF DXF').set_input_files([inputs/PDF,inputs/DXF])
            guide=page.get_by_role('region',name='Tabla guiada de vínculos')
            guide.get_by_role('button',name='Abrir tabla guiada de vínculos').click()
            def choose(label,value):
                guide.get_by_label(label,exact=True).click();page.get_by_role('option',name=value,exact=True).click()
            for i,(sid,_,layout) in enumerate(SHEETS,1):
                choose('PDF '+sid,PDF);guide.get_by_label('Página PDF '+sid).fill(str(i));choose('DXF '+sid,DXF)
                if i==1:
                    guide.get_by_role('button',name='Leer layouts de '+DXF).click()
                    guide.get_by_role('combobox',name='Layout DXF '+sid).wait_for()
                choose('Layout DXF '+sid,layout)
            confirm=guide.get_by_role('checkbox',name='Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.')
            use=guide.get_by_role('button',name='Usar tabla guiada en el control')
            confirm.check();use.click();guide.get_by_text('CSV generado activo.',exact=False).wait_for()
            for label,key in [('Caja de código PDF [x0,y0,x1,y1]','pdf_code_box'),('Caja de revisión PDF [x0,y0,x1,y1]','pdf_revision_box'),('Nombre exacto de bloque CAD','dxf_block'),('Tag de código CAD','dxf_code_tag'),('Tag de revisión CAD','dxf_revision_tag')]:
                page.get_by_label(label).fill(json.dumps(CFG[key]) if isinstance(CFG[key],list) else CFG[key])
            verify=page.get_by_role('button',name='Verificar coherencia de código y revisión')
            with page.expect_response(lambda r:r.url.endswith('/issue-gate/verify')) as response:verify.click()
            report=json.loads(capture.take('/api/v1/issue-gate/verify',response.value));assert report['status']=='document_metadata_verified'
            assert base64.b64decode(report['bindings_source_base64'])==(inputs/'sheet-bindings.csv').read_bytes()
            page.get_by_role('button',name='Usar control y registro exactos en expediente').click()
            page.get_by_text('Control y registro exactos conservados en sesión.',exact=False).wait_for()
            # Revocation clears generated source, old result and retained
            # control/register even though all source bytes are unchanged.
            confirm.uncheck()
            expect(verify).to_be_disabled();expect(page.get_by_text('CSV generado activo.',exact=False)).to_have_count(0)
            expect(page.get_by_text('Paquete: campos documentales coinciden')).to_have_count(0)
            page.get_by_text('JSON de control · pendiente',exact=True).wait_for()
            page.get_by_text('Registro de láminas · pendiente',exact=True).wait_for()
            confirm.check();use.click();guide.get_by_text('CSV generado activo.',exact=False).wait_for()
            # Read actual backend response, but replace exact v2 raw in another
            # tab before releasing response to this route. Old response cannot
            # repopulate a project-scoped gate or its generated CSV.
            other=context.new_page();other.goto(base+'/proyectos')
            raw=page.evaluate('(k)=>localStorage.getItem(k)',V2)
            hold_next.set()
            with page.expect_response(lambda r:r.url.endswith('/issue-gate/verify')) as delayed_event:
                verify.click()
                assert response_ready.wait(30),'Actual gate response was not produced'
                try:
                    other.evaluate('([k,raw])=>localStorage.setItem(k,raw+" ")',[V2,raw])
                    page.get_by_text('Sin sesión de entrega.',exact=False).wait_for(timeout=15000)
                finally:release_response.set()
            delayed=json.loads(capture.take('/api/v1/issue-gate/verify',delayed_event.value))
            assert delayed['status']=='document_metadata_verified'
            expect(page.get_by_text('CSV generado activo.',exact=False)).to_have_count(0)
            expect(page.get_by_text('Paquete: campos documentales coinciden')).to_have_count(0)
            expect(page.get_by_role('button',name='Usar control y registro exactos en expediente')).to_have_count(0)
            other.evaluate('([k,raw])=>localStorage.setItem(k,raw)',[V2,raw])
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for()
            # Manual ledger: a contradictory blank template row alongside
            # explicit links must not become a clean drawing-review queue.
            page.goto(base+'/expediente-cambio')
            for label,path in [('ZIP de cierre de cambios',out/'closure.zip'),('JSON de control de entrega',out/'metadata-gate.json'),('Registro actual de láminas',inputs/'sheet-register.csv')]:
                page.get_by_label(label,exact=True).set_input_files(path)
            conflict=temp/'conflict.csv';conflict.write_bytes((inputs/'change-links.csv').read_bytes()+b'SYNTH-FS-A,model_token,,\n')
            page.get_by_label('Vínculos cambio a lámina').set_input_files(conflict)
            build=page.get_by_role('button',name='Preparar expediente de cambio',exact=True)
            with page.expect_response(lambda r:r.url.endswith('/release-ledger/build')) as response:build.click()
            assert response.value.status==422
            rejected=json.loads(capture.take('/api/v1/release-ledger/build',response.value,expected_status=422))
            assert 'Vínculo pendiente duplicado o contradictorio' in json.dumps(rejected,ensure_ascii=False)
            page.get_by_text('Vínculo pendiente duplicado o contradictorio',exact=False).wait_for()
            expect(page.get_by_role('button',name='Descargar expediente JSON')).to_have_count(0)
            page.get_by_label('Vínculos cambio a lámina').set_input_files(inputs/'change-links.csv')
            with page.expect_response(lambda r:r.url.endswith('/release-ledger/build')) as response:build.click()
            m=json.loads(capture.take('/api/v1/release-ledger/build',response.value))['manifest']
            assert m['status']=='human_drawing_review_required' and not m['professional_approval'] and m['counts']['drawing_content_reviewed']==0
            # Full duplicate alias import is rejected before a UI object
            # can silently choose the final key.
            page.goto(base+'/cierre-cambios')
            page.get_by_text('Importar contrato y mapeos JSON',exact=True).click()
            original=(inputs/'closure-config.json').read_text()
            duplicate=original.replace('"SYNTH-FS-A":"Q-OLD-7"','"SYNTH-FS-A":"Q-OLD-7","\\u0053YNTH-FS-A":"Q-OLD-9"')
            if duplicate==original:
                duplicate=original.replace('"SYNTH-FS-A": "Q-OLD-7"','"SYNTH-FS-A": "Q-OLD-7","\\u0053YNTH-FS-A":"Q-OLD-9"')
            assert duplicate!=original
            # Independently prove the escaped literal decodes to exactly the
            # duplicate alias intended in this adversarial synthetic fixture.
            duplicates=[]
            def record_pairs(pairs):
                seen=set()
                for key,_ in pairs:
                    if key in seen:duplicates.append(key)
                    seen.add(key)
                return dict(pairs)
            json.loads(duplicate,object_pairs_hook=record_pairs)
            assert duplicates==['SYNTH-FS-A']
            posts=[]
            page.on('request',lambda req:posts.append(req.url) if req.method=='POST' and '/api/v1/release-closure/' in req.url else None)
            textarea=page.get_by_label('JSON de contrato y mapeos')
            textarea.fill(duplicate)
            expect(textarea).to_have_value(duplicate)
            submit=page.get_by_role('button',name='Importar configuración',exact=True)
            expect(submit).to_be_enabled()
            # A multiline auto-sizing field and accordion can reposition a
            # pointer target after paste. Explicit accessible keyboard
            # activation tests the identical user-facing import handler
            # without any coordinate/timing dependency or retries.
            submit.focus();expect(submit).to_be_focused()
            submit.press('Enter')
            try:
                page.get_by_text('Clave JSON duplicada',exact=False).wait_for()
            except Exception as exc:
                raise AssertionError('Duplicate alias import missing rejection; exact textarea='+
                    str(textarea.input_value()==duplicate)+'; visible alerts='+str(page.get_by_role('alert').all_inner_texts())) from exc
            assert not page.get_by_label('Responsable que autorizó el cambio',exact=True).input_value()
            assert not page.get_by_label('Declaro que estos cambios',exact=False).is_checked()
            preview=page.get_by_role('button',name='Verificar dependencias')
            expect(preview).to_be_disabled()
            assert not posts
            # Repeat on an already approved, successfully verified draft.
            # A rejected replacement must not leave the old authorization
            # or exact review active, even while preserving editable values.
            page.get_by_role('button',name='Cargar ejemplo sintético completo').click()
            approval=page.get_by_role('checkbox',name='Declaro que estos cambios',exact=False)
            approval.check()
            with page.expect_response(lambda r:r.url.endswith('/release-closure/preview')) as previous:
                preview.click()
            assert previous.value.status==200
            page.get_by_text('3. Revisa la cobertura y confirma',exact=True).wait_for()
            assert approval.is_checked()
            prior_posts=len(posts)
            textarea.fill(duplicate);expect(textarea).to_have_value(duplicate)
            expect(submit).to_be_enabled();submit.focus();expect(submit).to_be_focused();submit.press('Enter')
            page.get_by_text('Clave JSON duplicada',exact=False).wait_for()
            expect(approval).not_to_be_checked()
            expect(preview).to_be_disabled()
            expect(page.get_by_text('3. Revisa la cobertura y confirma',exact=True)).to_have_count(0)
            expect(page.get_by_label('Responsable que autorizó el cambio',exact=True)).to_have_value('Profesional DEMO')
            expect(page.get_by_label('ID de equipo 1',exact=True)).to_have_value('FX-01')
            assert len(posts)==prior_posts
            browser.close()
            print('PASS: actual foodservice guided gate revocation clears session receipt; V2 scope change blocks delayed report/no resurrection; pending+link HTTP422; exact valid ledger remains human review; duplicate imported alias refused and prior draft authorization revoked.')
    finally:
        server.should_exit=True;thread.join(timeout=5)

if __name__=='__main__':run()
