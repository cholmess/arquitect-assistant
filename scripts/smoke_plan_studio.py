"""Real browser: start page → example house → compiled sheets on screen → exact ZIP; and a stopped engine."""
import io,os,re,socket,sys,threading,time,zipfile
from pathlib import Path

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect,sync_playwright

ROOT=Path(__file__).resolve().parents[1];BUILD=ROOT/'frontend/build'
sys.path.insert(0,str(ROOT/'backend'))
from main import app

app.mount('/static',StaticFiles(directory=BUILD/'static'),name='studio-static')
app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='studio-examples')
app.router.routes=[r for r in app.router.routes if getattr(r,'path',None)!='/']
@app.get('/')
@app.get('/produccion')
@app.get('/recorrido')
def page_shell():return FileResponse(BUILD/'index.html')

def run():
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
    while not server.started:time.sleep(.05)
    base=f'http://127.0.0.1:{port}'
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            for width,height in ((1440,900),(390,844)):
                page=browser.new_page(viewport={'width':width,'height':height},accept_downloads=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                fits=lambda:page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.goto(base+'/');expect(page.get_by_role('heading',name='Qué cambió, quién lo pidió y cuánto cuesta')).to_be_visible()
                expect(page.get_by_role('img',name='Ventana del estar hasta la esquina',exact=False)).to_be_visible();assert fits()
                page.get_by_role('link',name='Ver un proyecto completo').click();expect(page.get_by_text('Proyecto ficticio',exact=True)).to_be_visible();assert fits()
                page.get_by_role('button',name=re.compile('Cocina abierta al pasillo')).click();expect(page.get_by_role('img',name='Cocina abierta al pasillo, Primer piso',exact=False)).to_be_visible();assert fits()
                page.goto(base+'/produccion?ejemplo=casa-patio')
                expect(page.get_by_text('Todo listo.')).to_be_visible(timeout=15000)
                generate=page.get_by_role('button',name='Generar paquete de planos PDF + DXF');generate.click()
                expect(page.get_by_text('ZIP generado con 3 láminas',exact=False)).to_be_visible(timeout=60000)
                expect(page.get_by_role('img',name='Lámina generada: Arquitectura',exact=False)).to_be_in_viewport()
                page.get_by_role('button',name='Alcantarillado',exact=True).click()
                sheet=page.get_by_role('img',name='Lámina generada: Alcantarillado',exact=False);expect(sheet).to_be_visible();assert sheet.locator('path[stroke="#1f3fbf"]').count()==3
                with page.expect_download() as event:page.get_by_role('button',name='Descargar DXF y PDF').click()
                with zipfile.ZipFile(io.BytesIO(Path(event.value.path()).read_bytes())) as z:assert z.testzip() is None and sum(n.endswith(('.dxf','.pdf')) for n in z.namelist())==6
                # Editing an input withdraws the drawing that no longer matches it.
                page.get_by_label('Corte (m), nivel 1').fill('1.5');expect(page.get_by_text('ZIP generado',exact=False)).to_have_count(0)
                page.route('**/api/v1/plan-compiler/generate',lambda route:route.fulfill(status=502,content_type='text/html',body='<html>'))
                generate.click();expect(page.get_by_text('El motor de planos no responde.',exact=False)).to_be_visible()
                assert fits() and not errors,errors
                page.close()
            browser.close()
        print('PASS: start page, example house, on-screen sheets, exact download, stale drawing withdrawn, stopped engine explained; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
