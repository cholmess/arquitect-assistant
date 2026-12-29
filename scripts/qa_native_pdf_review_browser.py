"""Actual Chromium pre-confirmation mixed native PDF proof disclosure."""
import argparse,json,os,socket,sys,threading,time,tempfile
from pathlib import Path
import uvicorn
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from main import app
from app.core.native_reissue import inspect_package,PDF_REVIEW_POLICY
from app.core.native_pdf_vectors import V2,LEGACY
BUILD=ROOT/'frontend/build';app.mount('/static',StaticFiles(directory=BUILD/'static'),name='static')
@app.get('/produccion')
def spa():return FileResponse(BUILD/'index.html')

def run(p):
    first=p/'native-prior.zip';prior=inspect_package(first.read_bytes());files=[str(p/n) for n in prior['source_bindings']]
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];server=uvicorn.Server(uvicorn.Config(app,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=pw.chromium.launch(**opts);page=browser.new_page(accept_downloads=True);page.set_default_timeout(40000);page.goto(f'http://127.0.0.1:{port}/produccion');page.get_by_role('button',name='Abrir reemisión nativa local').click()
            def prepare(path,disc,rev):
                page.get_by_label('ZIP previo para reemisión nativa').set_input_files(str(path));page.get_by_role('button',name='Inventariar emisión anterior').click();page.get_by_text('ZIP inventariado:',exact=False).wait_for()
                page.get_by_label('IFC anteriores para reemisión nativa').set_input_files(files);page.get_by_label('Los IFC nuevos son los mismos archivos anteriores',exact=False).check();page.get_by_label('Plantilla original para reemisión nativa').set_input_files(str(p/'template.dxf'))
                editable=json.loads(page.get_by_label('Configuración y registro actual de reemisión (JSON)').input_value());next(s for s in editable['sheet_profile']['sheets'] if s['discipline']==disc)['revision']=rev;page.get_by_label('Configuración y registro actual de reemisión (JSON)').fill(json.dumps(editable));
                with page.expect_response(lambda r:r.url.endswith('/native-reissue/preview'),timeout=60000) as response:page.get_by_role('button',name='Verificar fuentes y comparar láminas').click()
                rr=response.value;assert rr.status==200,rr.text()
                print('preview statuses',[(a['action'],a.get('after_native_pdf_endpoint_status')) for a in rr.json()['actions']],flush=True)
                try:page.get_by_text('Tras confirmar: exigir verificación v2 de extremos al generar; todavía no generado.',exact=True).wait_for(timeout=10000)
                except Exception:
                    print('alerts',page.get_by_role('alert').all_text_contents(),flush=True);raise
                assert page.get_by_role('button',name='Descargar reemisión nativa confirmada').is_disabled()
            def export(path):
                page.get_by_role('checkbox',name='Confirmo estas acciones exactas',exact=False).check()
                with page.expect_download() as ev:page.get_by_role('button',name='Descargar reemisión nativa confirmada').click()
                ev.value.save_as(str(path));return inspect_package(path.read_bytes())
            prepare(first,'alcantarillado','R2');page.get_by_text('Tras confirmar: conservar PDF legado sin verificar extremos; no se promueve.',exact=True).wait_for();middle=Path(tmp)/'mixed.zip';m=export(middle)
            a=('Nivel 1','arquitectura');b=('Nivel 1','alcantarillado');assert m['manifest']['native_pdf_review_policy']==PDF_REVIEW_POLICY and m['sheets'][a]['native_pdf_emission']['schema']==LEGACY and m['sheets'][b]['native_pdf_emission']['schema']==V2;assert all(prior['files'][path]==m['files'][path] for path in prior['sheets'][a]['files'])
            prepare(middle,'arquitectura','R3');page.get_by_text('Tras confirmar: conservar bytes v2 re-leídos, no verificar píxeles.',exact=True).wait_for();n=export(Path(tmp)/'all-v2.zip');assert all(n['sheets'][sid]['native_pdf_emission']['schema']==V2 for sid in (a,b));assert all(m['files'][path]==n['files'][path] for path in m['sheets'][b]['files'])
            browser.close()
        print('PASS: true legacy prior mixed issue disclosure before confirmation, new v2 expected until generation; repeat v2 retained bytes exact.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':p=argparse.ArgumentParser();p.add_argument('legacy_dir',type=Path);run(p.parse_args().legacy_dir)
