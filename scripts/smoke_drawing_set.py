"""Real browser: example house → whole set on screen → moved section → exact downloads; and a refused model."""
import io,json,os,socket,sys,threading,time,zipfile
from pathlib import Path

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect,sync_playwright

ROOT=Path(__file__).resolve().parents[1];BUILD=ROOT/'frontend/build'
sys.path.insert(0,str(ROOT/'backend'))
from main import app

app.mount('/static',StaticFiles(directory=BUILD/'static'),name='set-static')
app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='set-examples')
app.router.routes=[r for r in app.router.routes if getattr(r,'path',None)!='/']
@app.get('/')
@app.get('/juego')
def page_shell():return FileResponse(BUILD/'index.html')

def run():
    shots=os.environ.get('SCREENSHOT_DIR')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
    while not server.started:time.sleep(.05)
    base=f'http://127.0.0.1:{port}'
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            for name,width,height in (('escritorio',1440,900),('telefono',390,844)):
                page=browser.new_page(viewport={'width':width,'height':height},accept_downloads=True,device_scale_factor=2);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                fits=lambda:page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.goto(base+'/');page.get_by_role('link',name='Producir planos').click()
                expect(page.get_by_role('heading',name='Juego de planos')).to_be_visible();assert fits()
                page.get_by_role('button',name='Usar la casa de ejemplo').click()
                first=page.get_by_role('img',name='Lámina A-01: Planta Primer piso');expect(first).to_be_visible(timeout=60000);expect(first).to_be_in_viewport()
                assert first.evaluate('i=>i.complete&&i.naturalWidth>0')
                if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/juego-{name}.png',full_page=True)
                assert page.get_by_role('group',name='Láminas del juego').get_by_role('button').count()==7
                expect(page.get_by_text('149,76 m²')).to_be_visible()
                page.get_by_role('button',name='A-04 Cortes').click();expect(page.get_by_role('img',name="Corte A-A', Corte B-B'",exact=False)).to_be_visible()
                if shots:page.screenshot(path=f'{shots}/cortes-{name}.png')
                expect(page.get_by_text('5 personas')).to_be_visible()
                page.get_by_label('Cómo se cuenta').click();page.get_by_role('option',name='Por el uso de cada recinto').click()
                page.get_by_text('Revisar el uso de cada recinto').click()
                for room,use in (('101 Estar comedor','exposicion'),('201 Dormitorio 1','oficinas'),('202 Dormitorio 2','oficinas'),('203 Estudio','oficinas')):page.get_by_label('Uso de '+room).select_option(use)
                if shots:page.screenshot(path=f'{shots}/carga-{name}.png',full_page=True)
                assert fits()
                page.get_by_label("Corte B-B'").fill('2');expect(page.get_by_role('button',name='Descargar PDF completo')).to_have_count(0)
                page.get_by_role('button',name='Actualizar láminas').click()
                with page.expect_download(timeout=60000) as event:page.get_by_role('button',name='Descargar todo, con DXF').click(timeout=60000)
                with zipfile.ZipFile(io.BytesIO(Path(event.value.path()).read_bytes())) as z:
                    manifest=json.loads(z.read('manifest.json'));assert z.testzip() is None and manifest['sections']['B']['offset_m']==2 and manifest['occupancy']['persons']==18
                with page.expect_download() as event:page.get_by_role('button',name='Descargar PDF completo').click()
                assert Path(event.value.path()).read_bytes().startswith(b'%PDF-')
                page.get_by_label('Modelo IFC de arquitectura').set_input_files({'name':'roto.ifc','mimeType':'application/octet-stream','buffer':b'nada'})
                page.get_by_role('button',name='Dibujar juego de planos').click();expect(page.get_by_text('no es un IFC STEP completo',exact=False)).to_be_visible(timeout=15000)
                assert fits() and not errors,errors
                page.close()
            browser.close()
        print('PASS: example house, seven sheets and the built area on screen, moved section, exact downloads, refused model explained; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
