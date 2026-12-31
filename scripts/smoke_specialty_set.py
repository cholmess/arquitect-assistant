"""Real browser: example house → sheets by specialty on screen → exact downloads; and an architecture-only model."""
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
@app.get('/especialidades')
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
                page.goto(base+'/');page.get_by_role('link',name='Dibujar especialidades').click()
                expect(page.get_by_role('heading',name='Planos de especialidades')).to_be_visible();assert fits()
                page.get_by_role('button',name='Usar la casa de ejemplo').click()
                first=page.get_by_role('img',name='Lámina E-01: Fundaciones');expect(first).to_be_visible(timeout=60000)
                assert first.evaluate('i=>i.complete&&i.naturalWidth>0')
                assert page.get_by_role('group',name='Agua potable').get_by_role('button').count()==3
                page.get_by_role('button',name='AL-01 Alcantarillado, Primer piso').click();expect(page.get_by_role('img',name='Lámina AL-01',exact=False)).to_be_visible()
                if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/especialidades-{name}.png',full_page=True)
                with page.expect_download() as event:page.get_by_role('button',name='Descargar todo, con DXF y cantidades').click()
                with zipfile.ZipFile(io.BytesIO(Path(event.value.path()).read_bytes())) as z:
                    assert z.testzip() is None and len(json.loads(z.read('manifest.json'))['sheets'])==14 and 'cubicacion.csv' in z.namelist()
                with page.expect_download() as event:page.get_by_role('button',name='Descargar PDF completo').click()
                assert Path(event.value.path()).read_bytes().startswith(b'%PDF-')
                page.get_by_label('Modelo IFC con especialidades').set_input_files(BUILD/'examples/casa-dos-pisos/casa-dos-pisos.ifc')
                page.get_by_role('button',name='Dibujar especialidades').click();expect(page.get_by_text('sólo trae arquitectura',exact=False)).to_be_visible(timeout=30000)
                assert fits() and not errors,errors
                page.close()
            browser.close()
        print('PASS: example house, fourteen sheets by specialty, exact downloads, architecture-only model explained; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
