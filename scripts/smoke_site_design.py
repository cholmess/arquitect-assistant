"""Real browser: a commission in words → measured proposals → moved by hand → chosen → drawings with the lot."""
import io,json,os,socket,sys,threading,time,zipfile
from pathlib import Path

import fitz
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect,sync_playwright

ROOT=Path(__file__).resolve().parents[1];BUILD=ROOT/'frontend/build'
sys.path.insert(0,str(ROOT/'backend'));os.environ.pop('ANTHROPIC_API_KEY',None)
from main import app

app.mount('/static',StaticFiles(directory=BUILD/'static'),name='design-static')
app.router.routes=[r for r in app.router.routes if getattr(r,'path',None)!='/']
@app.get('/')
@app.get('/desde-terreno')
def page_shell():return FileResponse(BUILD/'index.html')

def idle(page):expect(page.get_by_role('status')).to_have_count(0,timeout=120000)

def flow(page,base,name,shots,draw):
    page.goto(base+'/');page.get_by_role('link',name='Un terreno y un programa').click()
    page.get_by_label('Tu mensaje').fill('Terreno de 40 x 30 m en Viña del Mar. Quiero 4 casas de 3 dormitorios, 2 pisos, 1 estacionamiento por vivienda. Antejardín 3 m, calle de 12 m entre líneas oficiales. Ocupación de suelo 0,5 y constructibilidad 1.')
    page.get_by_role('button',name='Enviar').click()
    expect(page.get_by_role('button',name='Elegir esta propuesta')).to_be_enabled(timeout=120000);idle(page)
    row=page.get_by_role('row').filter(has=page.get_by_role('rowheader',name='Viviendas',exact=True));expect(row.get_by_role('cell').last).to_have_text('4')
    block=page.locator('.lot-building').first;block.focus()
    with page.expect_response('**/site-design/evaluate') as moved:page.keyboard.press('ArrowRight')
    assert moved.value.ok;idle(page)
    if shots:page.screenshot(path=f'{shots}/terreno-{name}.png',full_page=True)
    page.get_by_role('button',name='Elegir esta propuesta').click()
    if not draw:return
    page.get_by_role('button',name='Hacer los planos').click()
    expect(page.get_by_role('img',name='Lámina A-01').first).to_be_visible(timeout=240000)
    if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/terreno-laminas-{name}.png',full_page=True)
    with page.expect_download(timeout=60000) as event:page.get_by_role('button',name='Descargar todo').click(timeout=60000)
    z=zipfile.ZipFile(io.BytesIO(Path(event.value.path()).read_bytes()));assert z.testzip() is None
    json.loads(z.read('arquitectura/manifest.json'))
    with fitz.open(stream=z.read('arquitectura/juego-completo.pdf'),filetype='pdf') as pdf:text=' '.join(p.get_text() for p in pdf).lower()
    assert 'emplazamiento' in text and 'estacionamiento' in text
    page.get_by_role('button',name='Volver a la propuesta').click();expect(page.get_by_role('button',name='Hacer los planos')).to_be_visible()

def run():
    shots=os.environ.get('SCREENSHOT_DIR')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
    while not server.started:time.sleep(.05)
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            for name,width,height,draw in (('escritorio',1440,900,True),('telefono',390,844,False)):
                page=browser.new_page(viewport={'width':width,'height':height},accept_downloads=True,device_scale_factor=2);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                flow(page,f'http://127.0.0.1:{port}',name,shots,draw)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth') and not errors,errors
                page.close()
            browser.close()
        print('PASS: a commission in words becomes measured proposals, moved and chosen by hand, and drawings with the lot; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
