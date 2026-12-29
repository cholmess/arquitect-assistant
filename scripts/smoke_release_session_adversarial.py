"""Actual browser/project-route handoff adversarial smoke. Synthetic files only."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from smoke_exact_response import ExactResponseCapture
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app
BUILD=ROOT/'frontend/build'
DEMO=ROOT/'frontend/public/examples/retail-mep-pilot'
LOCAL='arquitect-assistant:project-workspace:v1'
app.mount('/static',StaticFiles(directory=BUILD/'static'),name='handoff-qa-static')
app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='handoff-qa-examples')
@app.get('/proyectos')
@app.get('/caso-entrega')
@app.get('/control-entrega')
def spa():return FileResponse(BUILD/'index.html')

def get_raw(page):return page.evaluate('(k)=>localStorage.getItem(k)',LOCAL)
def project(page,name):
    page.get_by_role('button',name='Crear primer proyecto').click()
    dialog=page.get_by_role('dialog');dialog.get_by_label('Nombre del proyecto').fill(name)
    dialog.get_by_role('button',name='Crear proyecto',exact=True).click()
    page.get_by_role('heading',name=name).wait_for()
    item=page.get_by_role('region',name='Registro de documentos y láminas')
    item.get_by_role('button',name='Editar requisito').click()
    dialog=page.get_by_role('dialog');dialog.get_by_label('Responsable del requisito').fill('Auditor')
    dialog.get_by_label('Revisión esperada').fill('A');dialog.get_by_label('Motivo de edición').fill('Alcance sintético')
    dialog.get_by_role('button',name='Guardar requisito').click()

def life(page,kind):
    page.get_by_role('button',name=kind,exact=True).click()
    dialog=page.get_by_role('dialog');dialog.get_by_label('Nombre declarado para esta decisión').fill('Auditor')
    archive=kind=='Archivar';dialog.get_by_label('Motivo de archivo' if archive else 'Motivo de restauración').fill('Prueba sintética')
    dialog.get_by_role('button',name='Confirmar archivo' if archive else 'Confirmar restauración').click()

def gate_inputs(page):
    config=json.loads((DEMO/'gate-config.json').read_text())
    for label,path in [('Registro externo de láminas','sheet-register.csv'),('Vínculos de páginas y layouts','sheet-bindings.csv')]:
        page.get_by_label(label).set_input_files(str(DEMO/path))
    page.get_by_label('Planos externos PDF DXF').set_input_files([str(DEMO/'local-017-planos.pdf'),str(DEMO/'local-017-planos.dxf')])
    for label,key in [('Caja de código PDF [x0,y0,x1,y1]','pdf_code_box'),('Caja de revisión PDF [x0,y0,x1,y1]','pdf_revision_box'),
                      ('Prefijo exacto de código PDF','pdf_code_prefix'),('Prefijo exacto de revisión PDF','pdf_revision_prefix'),
                      ('Nombre exacto de bloque CAD','dxf_block'),('Tag de código CAD','dxf_code_tag'),('Tag de revisión CAD','dxf_revision_tag')]:
        value=config[key];page.get_by_label(label,exact=True).fill(json.dumps(value) if isinstance(value,list) else value)

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,"/api/v1/issue-gate/verify")
    server=uvicorn.Server(uvicorn.Config(capture,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(120):
        if server.started:break
        time.sleep(.05)
    assert server.started
    origin=f'http://127.0.0.1:{port}'
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);context=browser.new_context(viewport={'width':1440,'height':1000})
            context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
            page=context.new_page();page.goto(origin+'/proyectos');project(page,'Proyecto handoff A')
            page.get_by_role('button',name='Iniciar sesión de entrega de este proyecto').click()
            page.get_by_role('link',name='Flujo de entrega').first.click()
            page.get_by_role('link',name='Abrir control de entrega').click()
            page.get_by_text('Sesión de entrega: Proyecto handoff A',exact=True).wait_for()
            gate_inputs(page)
            with page.expect_response(lambda r:r.url.endswith('/issue-gate/verify') and r.request.method=='POST',timeout=90000) as event:
                page.get_by_role('button',name='Verificar coherencia de código y revisión').click()
            assert event.value.status==200
            raw=capture.take("/api/v1/issue-gate/verify",event.value)
            page.get_by_role('button',name='Usar control y registro exactos en expediente').click()
            page.get_by_text('JSON de control · en sesión',exact=True).wait_for(timeout=15000)
            assert hashlib.sha256(raw).hexdigest() in page.get_by_text('JSON de control:',exact=False).inner_text()
            # Page stays in release route. Another tab edits ordinary metadata
            # on the same selected active dossier: handoff must remain.
            other=context.new_page();other.goto(origin+'/proyectos')
            other.get_by_role('button',name='Editar proyecto').click()
            dialog=other.get_by_role('dialog');dialog.get_by_label('Nombre del proyecto').fill('Proyecto handoff A renombrado')
            dialog.get_by_label('Motivo de edición del proyecto').fill('Nombre corregido')
            dialog.get_by_role('button',name='Guardar proyecto').click()
            page.get_by_text('Sesión de entrega: Proyecto handoff A renombrado',exact=True).wait_for()
            expect(page.get_by_text('JSON de control · en sesión',exact=True)).to_be_visible()
            print('PASS actual source SHA retained across legitimate same-project metadata append',flush=True)

            # Actual second verify response delayed AFTER backend success,
            # while selected project is archived from another tab.
            page.evaluate("""()=>{const real=window.fetch.bind(window);window.qaGateReady=false;
              window.fetch=async (...args)=>{const response=await real(...args);
              if(String(args[0]).endsWith('/issue-gate/verify')){await new Promise(resolve=>{window.qaReleaseGate=resolve;window.qaGateReady=true;});}
              return response;};}""")
            with page.expect_response(lambda r:r.url.endswith('/issue-gate/verify') and r.request.method=='POST',timeout=90000) as event:
                page.get_by_role('button',name='Verificar coherencia de código y revisión').click()
            assert event.value.status==200
            page.wait_for_function('window.qaGateReady===true',timeout=10000)
            life(other,'Archivar')
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for(timeout=10000)
            page.evaluate('window.qaReleaseGate()')
            expect(page.get_by_role('button',name='Usar control y registro exactos en expediente')).to_have_count(0)
            expect(page.get_by_text('Resultado del control documental',exact=True)).to_have_count(0)
            assert json.loads(get_raw(page))['projects'][0]['project']['archivedAt']
            life(other,'Restaurar')
            other.get_by_role('button',name='Archivar',exact=True).wait_for()
            expect(page.get_by_text('Sin sesión de entrega.',exact=False)).to_be_visible()
            print('PASS cross-route archive invalidates real pending backend response; restore cannot revive',flush=True)

            # Generic evidence hashing paused across actual route unmount;
            # delayed result cannot append a receipt to persisted project.
            page.goto(origin+'/proyectos')
            before=get_raw(page)
            page.evaluate("""()=>{const real=crypto.subtle.digest.bind(crypto.subtle);window.qaHashReady=false;
              crypto.subtle.digest=async (...args)=>{const result=await real(...args);
              await new Promise(resolve=>{window.qaReleaseHash=resolve;window.qaHashReady=true;});return result;};}""")
            marker=b'SYNTHETIC-DELAYED-EVIDENCE'
            page.get_by_label('Adjuntar evidencia Registro de documentos y láminas').set_input_files({'name':'delayed.txt','mimeType':'text/plain','buffer':marker})
            page.wait_for_function('window.qaHashReady===true')
            page.get_by_role('link',name='Flujo de entrega').first.click()
            page.get_by_role('link',name='Abrir control de entrega').wait_for()
            page.evaluate('window.qaReleaseHash()')
            page.wait_for_timeout(200)
            assert get_raw(page)==before
            print('PASS delayed actual browser SHA cannot append after route unmount',flush=True)

            # V1 opt-out leaves only the unsaved memory view: do not
            # start a project-scoped handoff that would disappear on route unmount.
            page.goto(origin+'/proyectos')
            page.get_by_label('Guardar metadatos en este navegador').click()
            page.get_by_role('dialog').get_by_role('button',name='Confirmar').click()
            expect(page.get_by_role('button',name='Iniciar sesión de entrega de este proyecto')).to_be_disabled()
            expect(page.get_by_text('Los cambios sólo en memoria se pierden',exact=False)).to_be_visible()
            page.get_by_role('link',name='Flujo de entrega').first.click()
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for()
            other.get_by_role('button',name='Editar proyecto').click()
            dialog=other.get_by_role('dialog');dialog.get_by_label('Nombre del proyecto').fill('Otra decisión de copia guardada')
            dialog.get_by_label('Motivo de edición del proyecto').fill('Cambio externo')
            dialog.get_by_role('button',name='Guardar proyecto').click()
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for(timeout=10000)
            print('PASS memory opt-out blocks project handoff, manual workflow stays available, external historical write does not create scope',flush=True)
            browser.close()
    finally:server.should_exit=True;thread.join(timeout=8)
if __name__=='__main__':run()
