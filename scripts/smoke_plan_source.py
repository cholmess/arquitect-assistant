"""Real browser: example DWG → review → whole set with its assumptions; and a sketch traced by hand."""
import io,json,os,re,socket,sys,threading,time,zipfile
from pathlib import Path

import fitz
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect,sync_playwright

ROOT=Path(__file__).resolve().parents[1];BUILD=ROOT/'frontend/build'
sys.path.insert(0,str(ROOT/'backend'))
from main import app

app.mount('/static',StaticFiles(directory=BUILD/'static'),name='source-static')
app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='source-examples')
app.router.routes=[r for r in app.router.routes if getattr(r,'path',None)!='/']
@app.get('/')
@app.get('/desde-plano')
def page_shell():return FileResponse(BUILD/'index.html')

def sketch():
    """A 6 x 4 m room drawn at 100 px per metre, 100 px from the border."""
    with fitz.open() as doc:
        page=doc.new_page(width=800,height=600);page.draw_rect(fitz.Rect(100,100,700,500),color=(.2,.2,.3),width=12);page.draw_line((400,100),(400,500),color=(.2,.2,.3),width=8)
        return page.get_pixmap().tobytes('png')

def package(page):
    with page.expect_download(timeout=60000) as event:page.get_by_role('button',name='Descargar todo').click(timeout=60000)
    z=zipfile.ZipFile(io.BytesIO(Path(event.value.path()).read_bytes()));assert z.testzip() is None
    return json.loads(z.read('arquitectura/manifest.json')),z

def from_dwg(page,base,name,shots):
    page.goto(base+'/');page.get_by_role('link',name=re.compile('Un DWG o un croquis')).click()
    page.get_by_role('button',name='Usar el plano de ejemplo').click()
    expect(page.get_by_text('9,60 × 7,20 m')).to_be_visible(timeout=30000)
    draw=page.get_by_role('button',name='Dibujar juego de planos');expect(draw).to_be_disabled()
    if shots:page.wait_for_timeout(400);page.screenshot(path=f'{shots}/plano-{name}.png',full_page=True)
    page.get_by_label('Comparé una medida que conozco y es correcta').check()
    page.get_by_label('Piso a cielo (m)').fill('2,5');page.get_by_label('Confirmo estas alturas').check()
    # A door the drawing calls 95 cm becomes 90 cm.
    page.locator('[data-item^="opening:"]').nth(5).click();page.get_by_label('Ancho (m)').fill('0,9')
    if shots:page.screenshot(path=f'{shots}/vano-{name}.png')
    draw.click()
    expect(page.get_by_role('img',name='Lámina A-01: Planta Primer piso')).to_be_visible(timeout=60000)
    expect(page.get_by_text('Supuestos sin confirmar')).to_be_visible()
    if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/laminas-{name}.png',full_page=True)
    manifest,z=package(page)
    works=json.loads(z.read('especialidades/manifest.json'));assert len(works['proposal']['families'])==5 and all(s['proposed'] for s in works['sheets'])
    states={s['text'].split(' ')[0]:s['confirmed'] for s in manifest['origin']['statements']}
    assert manifest['areas']['gross_m2']==138.24 and states['Altura'] is True and states['Cubierta'] is False,states
    with fitz.open(stream=z.read('arquitectura/juego-completo.pdf'),filetype='pdf') as pdf:
        text=' '.join(pdf[3].get_text().split());assert 'SUPUESTO, SIN CONFIRMAR' in text and 'Indicado por el arquitecto' in text and '2,50' in text,text
    page.get_by_role('button',name='Volver al plano').click();expect(page.get_by_label('Piso a cielo (m)')).to_have_value('2,5')

def from_sketch(page,base,name,shots):
    page.goto(base+'/desde-plano')
    sent=[];page.on('request',lambda r:sent.append(r.url) if r.method=='POST' else None)
    page.get_by_label('Imagen del croquis').set_input_files({'name':'croquis.png','mimeType':'image/png','buffer':sketch()})
    image=page.locator('.pe-canvas image');expect(image).to_be_visible()
    def at(x,y):  # sketch pixels to screen
        b=image.bounding_box();return b['x']+x*b['width']/800,b['y']+y*b['height']/600
    canvas=page.locator('.pe-canvas');canvas.scroll_into_view_if_needed()
    for p in ((100,100),(700,100)):page.mouse.click(*at(*p))
    page.get_by_label('Esa distancia mide (m)').fill('6');page.get_by_role('button',name='Fijar escala').click()
    canvas.scroll_into_view_if_needed();page.wait_for_timeout(200)
    for p in ((100,100),(700,102),(699,500),(100,499),(100,100),(100,100)):page.mouse.click(*at(*p));page.wait_for_timeout(60)
    for p in ((400,103),(401,497),(400,500)):page.mouse.click(*at(*p));page.wait_for_timeout(60)
    page.keyboard.press('Escape');page.get_by_role('button',name='Puerta',exact=True).click();page.mouse.click(*at(400,300))
    page.get_by_role('button',name='Ventana',exact=True).click();page.mouse.click(*at(250,100))
    page.get_by_role('button',name='Nombre',exact=True).click();page.mouse.click(*at(250,300));page.get_by_label('Nombre',exact=True).fill('Taller')
    if shots:page.screenshot(path=f'{shots}/croquis-{name}.png',full_page=True)
    assert not sent,sent  # tracing sends nothing
    page.get_by_role('button',name='Dibujar juego de planos').click()
    expect(page.get_by_role('img',name='Lámina A-01: Planta Primer piso')).to_be_visible(timeout=60000)
    manifest,_=package(page);floor=manifest['areas']['floors'][0]
    assert abs(floor['gross_m2']-6.15*4.15)<.4 and [r['name'] for r in floor['rooms']].count('Taller')==1,floor
    assert any('croquis' in s['text'] for s in manifest['origin']['statements'])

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
                for flow in (from_dwg,from_sketch):
                    flow(page,base,name,shots);assert page.evaluate('document.documentElement.scrollWidth<=innerWidth') and not errors,errors
                page.close()
            browser.close()
        print('PASS: DWG and traced sketch reach the whole set, assumptions printed and listed, sketch kept in the browser; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
