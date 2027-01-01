"""Real default SPA novice path, keyboard and mobile; no source/metadata persistence."""
from studio_menu import open_tool
import functools,http.server,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright
BUILD=Path(__file__).resolve().parents[1]/'frontend/build'
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] in ('/','/proyectos','/caso-entrega','/cierre-cambios'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass

def run():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=BUILD))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    def visible_in_first_view(locator,height):
        box=locator.bounding_box()
        assert box and box['y']>=0 and box['y']+box['height']<=height,(box,height)
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            for width,height in ((1440,900),(390,844)):
                page=browser.new_page(viewport={'width':width,'height':height})
                page.goto(base+'/caso-entrega');demo=page.get_by_role('button',name='Iniciar ejemplo con archivos en memoria')
                demo.wait_for();visible_in_first_view(demo,height)
                project=page.get_by_role('link',name='Trabajar con mi proyecto',exact=True)
                choices=page.get_by_role('heading',name='¿Qué necesitas hacer hoy?',exact=True)
                visible_in_first_view(project,height)
                visible_in_first_view(choices,height-40 if width==390 else height)
                print(f'Flow {width}×{height}: hero={page.locator("#inicio-flujo").bounding_box()} choices={choices.bounding_box()}',flush=True)
                if os.environ.get('PORTFOLIO_SCREENSHOTS'):page.screenshot(path=f'/tmp/first-use-delivery-{width}.png')
                assert page.evaluate('localStorage.length===0&&sessionStorage.length===0')
                project.focus();page.keyboard.press('Enter')
                page.get_by_role('button',name='Crear primer proyecto').wait_for()
                guided=page.get_by_role('link',name='Probar flujo guiado',exact=True)
                visible_in_first_view(guided,height)
                assert page.evaluate('localStorage.length===0&&sessionStorage.length===0')
                guided.focus();page.keyboard.press('Enter')
                demo.wait_for();visible_in_first_view(demo,height)
                demo.focus();page.keyboard.press('Enter')
                next_action=page.get_by_role('link',name='Conservar cierre',exact=True)
                next_action.wait_for(timeout=15000)
                page.get_by_text('10 archivos sintéticos verificados por SHA-256.',exact=False).wait_for()
                visible_in_first_view(next_action,height)
                assert next_action.evaluate('(el)=>document.activeElement===el')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert page.evaluate('localStorage.length')==0
                page.keyboard.press('Enter');page.get_by_role('button',name='Abrir perfil reutilizable de oficina').wait_for()
                page.get_by_text('Si es tu primer cierre, pasa directamente al paso 1.',exact=False).wait_for()
                page.get_by_role('button',name='Abrir perfil reutilizable de oficina').click()
                dialog=page.get_by_role('dialog')
                dialog.get_by_role('button',name='Opcional: triage de una fuente antes de mapear').click()
                dialog.get_by_text('Inspección de formato (triage) · sólo lectura').wait_for()
                assert dialog.get_by_label('Fuente para triage de formato').is_visible()
                dialog.get_by_role('button',name='Cerrar y continuar con el contrato').click()
                page.get_by_text('1. Declara el cambio aprobado').wait_for()
                page.close()
            page=browser.new_page(viewport={'width':390,'height':844})
            page.goto(base+'/proyectos');page.get_by_role('button',name='Crear primer proyecto').click()
            dialog=page.get_by_role('dialog')
            dialog.get_by_label('Nombre del proyecto').fill('Proyecto nuevo')
            dialog.get_by_role('button',name='Crear proyecto',exact=True).click()
            page.get_by_role('heading',name='Proyecto nuevo').wait_for()
            page.get_by_role('button',name='Iniciar sesión de entrega de este proyecto').click()
            open_tool(page,'Flujo de entrega')
            next_action=page.get_by_role('link',name='Conservar cierre',exact=True)
            next_action.wait_for();page.evaluate('scrollTo(0,0)')
            visible_in_first_view(next_action,844)
            assert page.get_by_role('button',name='Iniciar ejemplo con archivos en memoria').count()==0
            assert page.get_by_text('Sesión: Proyecto nuevo · siguiente paso').is_visible()
            browser.close()
        print('PASS: first-view/demo keyboard, exact session next action, no persistence, explicit profile/triage, new project mobile')
    finally:server.shutdown();thread.join(timeout=5)
if __name__=='__main__':run()
