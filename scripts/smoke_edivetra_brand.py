"""Production-build text brand, mobile navigation and default commercial Cabidas exclusion."""
import functools,http.server,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BUILD=ROOT/'frontend/build'
class Static(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?',1)[0] in ('/','/proyectos','/cabidas'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*a):pass

def run():
    assert (BUILD/'index.html').is_file(),'Run npm run build first.'
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Static,directory=str(BUILD)));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            b=p.chromium.launch(**opts)
            for width,height in ((390,844),(1440,900)):
                page=b.new_page(viewport={'width':width,'height':height});page.goto(base+'/proyectos');expect(page.get_by_role('heading',name='Cartera de proyectos',exact=True)).to_be_visible()
                assert page.title()=='Edivetra · Producción y control documental de arquitectura';expect(page.get_by_role('link',name='Edivetra · Cartera de proyectos')).to_be_visible();expect(page.get_by_text('The AI production agent for architecture',exact=True)).to_be_visible()
                expect(page.get_by_text('La revisión profesional sigue a cargo del equipo.',exact=False)).to_be_visible();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.get_by_role('button',name='Herramientas',exact=True).click();expect(page.get_by_role('link',name='Cabidas experimental',exact=True)).to_have_count(0)
                page.goto(base+'/cabidas');expect(page.get_by_role('heading',name='Cabidas en revisión')).to_be_visible();expect(page.locator('input[type=file]')).to_have_count(0)
                page.get_by_role('link',name='Edivetra · Cartera de proyectos').click();expect(page.get_by_role('heading',name='Cartera de proyectos',exact=True)).to_be_visible();page.close()
            b.close()
        print('PASS: Edivetra title and exact tagline, Spanish portfolio human-review boundary, desktop/mobile no horizontal overflow, Cabidas disabled by default, portfolio navigation.')
    finally:server.shutdown();server.server_close();thread.join(timeout=5)
if __name__=='__main__':run()
