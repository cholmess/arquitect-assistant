"""Optional 40-sheet visible UI stress: actual local Chromium, in-memory synthetic uploads."""
import base64
import json
import os
import socket
import threading
import time

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright,expect

from benchmark_gate_capacity import ROOT,app,CFG,PDF_NAME,DXF_NAME,CODES,TRUTH,register,bindings,pdf_source,dxf_source,validate_pairs
from smoke_exact_response import ExactResponseCapture


def run():
    build=ROOT/'frontend/build'
    assert (build/'index.html').is_file(),'Run the default optimized frontend build first.'
    app.mount('/static',StaticFiles(directory=build/'static'),name='capacity-static')
    @app.get('/control-entrega')
    def spa():return FileResponse(build/'index.html')
    route_scan='/api/v1/issue-gate/binding-candidates';route_gate='/api/v1/issue-gate/verify'
    capture=ExactResponseCapture(app,route_scan,route_gate)
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    pdf=pdf_source();dxf=dxf_source();reg=register()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(viewport={'width':1440,'height':900})
            calls=[]
            page.on('request',lambda r:calls.append(r.url) if r.method=='POST' and '/api/v1/issue-gate/' in r.url else None)
            page.goto(f'http://127.0.0.1:{port}/control-entrega')
            page.get_by_label('Registro externo de láminas').set_input_files({'name':'register.csv','mimeType':'text/csv','buffer':reg})
            page.get_by_role('button',name='Leer códigos esperados').click()
            page.get_by_text('40 láminas esperadas.',exact=False).wait_for()
            page.get_by_label('Planos externos PDF DXF').set_input_files([
                {'name':PDF_NAME,'mimeType':'application/pdf','buffer':pdf},
                {'name':DXF_NAME,'mimeType':'application/octet-stream','buffer':dxf}])
            for label,key in [('Caja de código PDF [x0,y0,x1,y1]','pdf_code_box'),('Caja de revisión PDF [x0,y0,x1,y1]','pdf_revision_box'),
                              ('Nombre exacto de bloque CAD','dxf_block'),('Tag de código CAD','dxf_code_tag'),('Tag de revisión CAD','dxf_revision_tag')]:
                v=CFG[key];page.get_by_label(label).fill(json.dumps(v) if isinstance(v,list) else v)
            candidates=page.get_by_role('region',name='Sugerencias de vínculos literales')
            verify=page.get_by_role('button',name='Verificar coherencia de código y revisión')
            started=time.monotonic()
            with page.expect_response(lambda r:r.url.endswith(route_scan),timeout=130000) as observed:
                candidates.get_by_role('button',name='Buscar vínculos literales únicos').click()
            report=json.loads(capture.take(route_scan,observed.value))
            validate_pairs(report,pdf,dxf)
            candidates.get_by_text('40 de 40 parejas literales únicas',exact=False).wait_for(timeout=30000)
            scan_seconds=round(time.monotonic()-started,3)
            expect(verify).to_be_disabled()
            assert not any(url.endswith(route_gate) for url in calls)
            started=time.monotonic()
            candidates.get_by_role('button',name='Copiar parejas únicas a un nuevo borrador de vínculos').click()
            guide=page.get_by_role('region',name='Tabla guiada de vínculos')
            # All 40 inserted pages must actually be shown with the correct
            # independent truth, not merely a banner with the total.
            for code in CODES:
                expect(guide.get_by_label('Página PDF '+code,exact=True)).to_have_value(str(TRUTH[code]['page']))
            use=guide.get_by_role('button',name='Usar tabla guiada en el control')
            expect(use).to_be_disabled();expect(verify).to_be_disabled()
            copy_seconds=round(time.monotonic()-started,3)
            guide.get_by_role('checkbox',name='Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.').check()
            use.click();guide.get_by_text('CSV generado activo.',exact=False).wait_for(timeout=30000)
            started=time.monotonic()
            with page.expect_response(lambda r:r.url.endswith(route_gate),timeout=130000) as result:verify.click()
            actual=json.loads(capture.take(route_gate,result.value))
            page.get_by_text('40 coincidencias',exact=True).wait_for(timeout=30000)
            gate_seconds=round(time.monotonic()-started,3)
            assert actual['status']=='document_metadata_verified' and actual['counts']['metadata_verified']==40
            assert base64.b64decode(actual['bindings_source_base64'])==bindings()
            assert sum(url.endswith(route_gate) for url in calls)==1
            page.set_viewport_size({'width':390,'height':844})
            mobile_no_horizontal_overflow=page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert mobile_no_horizontal_overflow,'40-row mobile horizontal overflow'
            browser.close()
            print(json.dumps({'synthetic_ui':True,'visible_unique_pairs':40,'exact_pdf_input_rows':40,
                              'exact_generated_binding_csv':True,'strict_gate_metadata_verified':40,
                              'explicit_confirmation_required':True,'scan_to_visible_seconds':scan_seconds,
                              'copy_and_check_40_rows_seconds':copy_seconds,'gate_to_visible_seconds':gate_seconds,
                              'mobile_no_horizontal_overflow':mobile_no_horizontal_overflow,'automatic_gate_requests':0}))
    finally:
        server.should_exit=True;thread.join(timeout=8)


if __name__=='__main__':run()
