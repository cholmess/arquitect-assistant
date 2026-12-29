"""Actual v1 memory-only workflow navigation guard (no V2 required)."""
import functools,http.server,os,threading,json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
V1='arquitect-assistant:project-workspace:v1'
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ('/','/proyectos','/caso-entrega'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass
def run():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(ROOT/'frontend/build')))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page()
            page.goto(f'http://127.0.0.1:{server.server_port}/proyectos')
            page.get_by_role('button',name='Crear primer proyecto').click();dialog=page.get_by_role('dialog')
            dialog.get_by_label('Nombre del proyecto').fill('Base guardada');dialog.get_by_role('button',name='Crear proyecto',exact=True).click()
            page.get_by_label('Guardar metadatos en este navegador').click();page.get_by_role('dialog').get_by_role('button',name='Confirmar',exact=True).click()
            page.get_by_text('Los cambios sólo en memoria se pierden',exact=False).wait_for()
            assert page.get_by_role('button',name='Iniciar sesión de entrega de este proyecto').is_disabled()
            page.get_by_role('button',name='Editar proyecto',exact=True).click();dialog=page.get_by_role('dialog')
            dialog.get_by_label('Nombre del proyecto').fill('Cambio sólo memoria');dialog.get_by_label('Motivo de edición del proyecto').fill('Cambio demo')
            dialog.get_by_role('button',name='Guardar proyecto').click();page.get_by_role('heading',name='Cambio sólo memoria').wait_for()
            dialogs=[]
            def dismiss(d):dialogs.append(d.message);d.dismiss()
            page.once('dialog',dismiss);page.get_by_role('link',name='Flujo de entrega',exact=True).first.click()
            assert dialogs and 'Salir de Proyectos los descarta' in dialogs[0]
            page.get_by_role('heading',name='Cambio sólo memoria').wait_for()
            page.once('dialog',lambda d:d.accept());page.get_by_role('link',name='Flujo de entrega',exact=True).first.click()
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for()
            page.go_back();page.get_by_role('heading',name='Base guardada').wait_for()
            assert json.loads(page.evaluate('(k)=>localStorage.getItem(k)',V1))['projects'][0]['project']['name']=='Base guardada'
            browser.close()
            print('PASS: memory-only project CTA blocked, global flow link explicitly guarded, persisted v1 unchanged')
    finally:server.shutdown();worker.join(timeout=5)
if __name__=='__main__':run()
