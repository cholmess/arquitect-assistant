"""Actual default browser V1 and opt-in V2 onboarding, ordering, keyboard and safe copy controls."""
import functools,http.server,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
BUILD=Path(__file__).resolve().parents[1]/'frontend/build'
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] in ('/','/proyectos'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass

def in_view(el,height):
    box=el.bounding_box()
    assert box and box['y']>=0 and box['y']+box['height']<=height,(el.inner_text(),box,height)

def precedes(first,second):
    assert first.evaluate('(el,selector)=>!!(el.compareDocumentPosition(document.querySelector(selector))&Node.DOCUMENT_POSITION_FOLLOWING)', '#configuracion-cartera')
    assert second.is_visible()

def activate(page):
    page.get_by_role('button',name='Activar cartera v2 local').click()
    d=page.get_by_role('dialog');d.get_by_label('Nombre declarado para migración').fill('Auditor sintético')
    d.get_by_role('button',name='Preparar migración y respaldo').click()
    with page.expect_download() as event:d.get_by_role('button',name='Descargar respaldo completo v1 y sesión').click()
    assert Path(event.value.path()).stat().st_size>0
    d.get_by_role('checkbox',name='Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.').check()
    d.get_by_role('button',name='Activar v2 sin modificar v1').click()
    page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for(timeout=15000)
    d.wait_for(state='detached',timeout=15000)
    page.evaluate('scrollTo(0,0)')

def create(page,button,name):
    btn=page.get_by_role('button',name=button,exact=True)
    btn.focus();page.keyboard.press('Enter')
    d=page.get_by_role('dialog');d.get_by_label('Nombre del proyecto').fill(name)
    d.get_by_role('button',name='Crear proyecto',exact=True).click()
    page.get_by_role('heading',name=name,exact=True).wait_for(timeout=15000)

def run():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=BUILD))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}/proyectos'
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            for version in (1,2):
                for width,height in ((1440,900),(390,844)):
                    page=browser.new_page(viewport={'width':width,'height':height},accept_downloads=True)
                    page.goto(base);page.get_by_role('button',name='Crear primer proyecto').wait_for()
                    if version==2:activate(page)
                    first=page.get_by_role('button',name='Crear primer proyecto',exact=True)
                    imp=page.get_by_role('button',name='Importar proyecto o cartera' if version==1 else 'Importar cartera o proyecto JSON',exact=True)
                    sample=page.get_by_role('button',name='Crear proyecto de ejemplo')
                    guided=page.get_by_role('link',name='Probar flujo guiado',exact=True)
                    for el in (first,imp,guided,sample):in_view(el,height-40 if width==390 else height)
                    assert page.get_by_role('button',name='Nuevo proyecto',exact=True).count()==0
                    assert page.get_by_role('button',name='Cartera de proyectos',exact=True).count()==0
                    # Keyboard import opens actual native selector, and cancelling never edits metadata.
                    before=page.evaluate('JSON.stringify(localStorage)')
                    expect(imp).to_be_enabled()
                    for key in ('Space','Enter'):
                        imp.focus()
                        expect(imp).to_be_focused()
                        # Locator.press focuses the real native button immediately
                        # before the trusted keyboard event, not a stale page focus.
                        with page.expect_file_chooser() as chooser:imp.press(key)
                        chooser.value.set_files([])
                        assert page.evaluate('JSON.stringify(localStorage)')==before
                    print(f'PASS: V{version} {width}×{height} keyboard Space and Enter native chooser',flush=True)
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    if os.environ.get('PORTFOLIO_SCREENSHOTS'):page.screenshot(path=f'/tmp/portfolio-empty-v{version}-{width}.png')
                    create(page,'Crear primer proyecto','Oficina A')
                    page.get_by_role('button',name='Volver a cartera').click()
                    create(page,'Nuevo proyecto','Oficina B')
                    page.get_by_role('button',name='Volver a cartera').click()
                    page.get_by_role('heading',name='Cartera de proyectos').wait_for()
                    page.evaluate('scrollTo(0,0)')
                    a=page.get_by_role('region',name='Oficina A',exact=True);b=page.get_by_role('region',name='Oficina B',exact=True)
                    a.wait_for();b.wait_for()
                    assert 'revisad' in a.inner_text().lower() and 'bloqueos' in a.inner_text().lower()
                    settings=page.get_by_role('region',name='Configuración y copias locales',exact=True)
                    for card in (a,b):precedes(card,settings)
                    assert a.bounding_box()['y']<height
                    if version==2:
                        precedes(page.get_by_role('heading',name='Coordinación documental V2'),settings)
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    if os.environ.get('PORTFOLIO_SCREENSHOTS'):page.screenshot(path=f'/tmp/portfolio-two-v{version}-{width}.png')
                    jump=page.get_by_role('link',name='Configuración y copias locales',exact=True)
                    jump.focus();page.keyboard.press('Enter')
                    assert settings.evaluate('el=>document.activeElement===el')
                    with page.expect_download() as event:settings.get_by_role('button',name='Exportar cartera JSON' if version==1 else 'Exportar cartera v2 JSON',exact=True).click()
                    assert Path(event.value.path()).stat().st_size>0
                    if version==1:
                        settings.get_by_role('button',name='Eliminar copia guardada').click()
                        d=page.get_by_role('dialog');d.get_by_text('Elimina la copia de metadatos persistida',exact=False).wait_for()
                        d.get_by_role('button',name='Cancelar').click()
                    else:
                        settings.get_by_role('button',name='Exportar base v1 (rollback)').click()
                        d=page.get_by_role('dialog');d.get_by_text('NO contiene dependencias ni hitos v2',exact=False).wait_for()
                        d.get_by_role('button',name='Cancelar').click()
                    page.close()
            browser.close()
        print('PASS: empty and two-project portfolios V1/V2 desktop/mobile, native keyboard file chooser, settings focus and confirmed copy safeguards')
    finally:server.shutdown();thread.join(timeout=5)
if __name__=='__main__':run()
