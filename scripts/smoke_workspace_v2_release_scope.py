"""Actual SPA v2 release scope and v1 memory-only navigation guard, loopback only."""
import functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
V1='arquitect-assistant:project-workspace:v1';V2='arquitect-assistant:project-workspace:v2'
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ('/','/proyectos','/caso-entrega','/cierre-cambios','/control-entrega','/expediente-cambio'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass

def run():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(ROOT/'frontend/build')))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    base=f'http://127.0.0.1:{server.server_port}/proyectos'
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            fixture=json.loads((ROOT/'backend/tests/fixtures/workspace_extensions_v2.json').read_text())['portableJson']
            body=json.loads(fixture)
            selected=next(d for d in body['workspace']['projects'] if d['project']['id']==body['workspace']['selectedId'])
            name=selected['project']['name']
            other_name=next(d['project']['name'] for d in body['workspace']['projects'] if d['project']['id']!=selected['project']['id'])
            context=browser.new_context();page=context.new_page();page.goto(base)
            page.evaluate('([k,raw])=>localStorage.setItem(k,raw)',[V2,fixture]);page.reload()
            page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for()
            page.get_by_role('button',name='Iniciar sesión de entrega de este proyecto').click()
            page.get_by_role('link',name='Flujo de entrega',exact=True).first.click()
            page.get_by_text('Sesión de entrega: '+name,exact=True).wait_for()
            page.go_back()
            # Real validated same-tab v2 CAS extends the same dossier history.
            page.get_by_role('button',name='Editar proyecto',exact=True).click();dialog=page.get_by_role('dialog')
            renamed=name+' actualizado';dialog.get_by_label('Nombre del proyecto').fill(renamed);dialog.get_by_label('Motivo de edición del proyecto').fill('Cambio de nombre documental')
            dialog.get_by_role('button',name='Guardar proyecto').click();page.get_by_role('heading',name=renamed,exact=True).wait_for()
            page.get_by_role('link',name='Flujo de entrega',exact=True).first.click();page.get_by_text('Sesión de entrega: '+renamed,exact=True).wait_for()
            current_raw=page.evaluate('(k)=>localStorage.getItem(k)',V2)
            # Historical v1 storage changes must not invalidate the V2 session.
            other=context.new_page();other.goto(base);other.evaluate('(k)=>localStorage.setItem(k,"old-v1-changed")',V1)
            page.get_by_text('Sesión de entrega: '+renamed,exact=True).wait_for()
            # Actual external V2 raw change, even valid whitespace variation,
            # makes off-route session unavailable; reverting cannot resurrect.
            other.evaluate('([k,raw])=>localStorage.setItem(k,raw+" ")',[V2,current_raw])
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for()
            other.evaluate('([k,raw])=>localStorage.setItem(k,raw)',[V2,current_raw])
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for()
            page.go_back();page.get_by_role('button',name='Iniciar sesión de entrega de este proyecto').click()
            page.get_by_role('button',name='Volver a cartera').click()
            page.get_by_role('region',name=other_name,exact=True).get_by_role('button',name='Abrir proyecto').click()
            page.get_by_role('link',name='Flujo de entrega',exact=True).first.click()
            page.get_by_text('Sin sesión de entrega.',exact=False).wait_for()
            assert page.evaluate('(k)=>localStorage.getItem(k)',V1)=='old-v1-changed'
            context.close()
            # V1 memory-only changes are not persisted or implicitly bound.
            context=browser.new_context();page=context.new_page();page.goto(base)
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
            print('PASS: actual V2 project session persists monotonic validated CAS, ignores historical v1 writes, external V2 raw/selection invalidates without resurrection, V1 memory-only navigation explicitly guarded')
    finally:server.shutdown();worker.join(timeout=5)

if __name__=='__main__':run()
