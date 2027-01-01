"""Real browser: one model → architecture and specialties on one screen → moved section → one exact download; and models that lack or refuse something."""
import hashlib,io,json,os,socket,sys,threading,time,zipfile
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
                page.goto(base+'/');page.get_by_role('link',name='Dibujar mis planos').click()
                expect(page.get_by_role('heading',name='Planos',exact=True)).to_be_visible();assert fits()
                page.get_by_role('button',name='Usar la casa de ejemplo').click()
                first=page.get_by_role('img',name='Lámina A-01: Planta Primer piso');expect(first).to_be_visible(timeout=60000);expect(first).to_be_in_viewport()
                assert first.evaluate('i=>i.complete&&i.naturalWidth>0')
                everything=page.get_by_role('button',name='Descargar todo');expect(everything).to_be_visible(timeout=60000)
                if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/planos-{name}.png',full_page=True)
                assert page.get_by_role('group',name='Arquitectura').get_by_role('button').count()==7
                assert page.get_by_role('group',name='Agua potable').get_by_role('button').count()==3
                expect(page.get_by_text('149,76 m²')).to_be_visible()
                page.get_by_role('button',name='AL-01 Alcantarillado, Primer piso').click();drains=page.get_by_role('img',name='Lámina AL-01',exact=False);expect(drains).to_be_visible();expect(drains).to_be_in_viewport(ratio=.8)
                if shots:page.screenshot(path=f'{shots}/alcantarillado-{name}.png')
                page.get_by_role('button',name='A-04 Cortes').click();expect(page.get_by_role('img',name="Corte A-A'; Corte B-B'",exact=False)).to_be_visible()
                if shots:page.screenshot(path=f'{shots}/cortes-{name}.png')
                expect(page.get_by_text('5 personas')).to_be_visible()
                page.get_by_label('Cómo se cuenta').click();page.get_by_role('option',name='Por el uso de cada recinto').click()
                page.get_by_text('Revisar el uso de cada recinto').click()
                for room,use in (('101 Estar comedor','exposicion'),('201 Dormitorio 1','oficinas'),('202 Dormitorio 2','oficinas'),('203 Estudio','oficinas')):page.get_by_label('Uso de '+room).select_option(use)
                if shots:page.screenshot(path=f'{shots}/carga-{name}.png',full_page=True)
                assert fits()
                page.get_by_label("Corte B-B'").fill('2');expect(everything).to_have_count(0)
                page.get_by_role('button',name='Actualizar láminas').click()
                with page.expect_download(timeout=60000) as event:everything.click(timeout=60000)
                with zipfile.ZipFile(io.BytesIO(Path(event.value.path()).read_bytes())) as z:
                    assert z.testzip() is None
                    drawn={k:json.loads(z.read(k+'/manifest.json')) for k in ('arquitectura','especialidades')}
                    assert drawn['arquitectura']['sections']['B']['offset_m']==2 and drawn['arquitectura']['occupancy']['persons']==18 and len(drawn['especialidades']['sheets'])==14
                    for folder,manifest in drawn.items():
                        assert all(hashlib.sha256(z.read(f'{folder}/{k}')).hexdigest()==v for k,v in manifest['files'].items())
                with page.expect_download() as event:page.get_by_role('link',name='Sólo el PDF de especialidades').click()
                assert Path(event.value.path()).read_bytes().startswith(b'%PDF-')
                page.get_by_role('button',name='Agregar terreno').click();expect(page.get_by_text('Completa las medidas del terreno.')).to_be_visible()
                page.get_by_role('button',name='Usar un terreno de ejemplo').click();expect(page.get_by_role('img',name='El edificio en su terreno')).to_be_visible();assert fits()
                if shots:page.locator('.site-form').screenshot(path=f'{shots}/terreno-{name}.png')
                page.get_by_role('button',name='Actualizar láminas').click();expect(page.get_by_role('button',name='A-01 Emplazamiento')).to_be_visible(timeout=60000)
                assert page.get_by_role('group',name='Arquitectura').get_by_role('button').count()==9
                page.get_by_role('button',name='A-02 Rasantes y distanciamientos').click();expect(page.get_by_role('img',name='Lámina A-02',exact=False)).to_be_visible();expect(everything).to_be_visible()
                if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/rasantes-{name}.png',full_page=True)
                model=page.get_by_label('Modelo IFC');draw=page.get_by_role('button',name='Dibujar los planos')
                model.set_input_files(BUILD/'examples/casa-dos-pisos/casa-dos-pisos.ifc');draw.click()
                # Nothing but architecture: the installations are proposed, and redone when the energy or a room changes.
                expect(page.get_by_role('heading',name='Instalaciones propuestas')).to_be_visible(timeout=60000);expect(everything).to_be_visible()
                assert page.get_by_role('group',name='Electricidad').get_by_role('button').count()==3
                page.get_by_role('button',name='EL-01 Electricidad, Primer piso, propuesta').click();expect(page.get_by_role('img',name='Lámina EL-01',exact=False)).to_be_visible()
                if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/propuesta-{name}.png',full_page=True)
                with page.expect_download() as event:page.get_by_role('link',name='Descargar la propuesta en IFC').click()
                assert b'IFCOUTLET' in Path(event.value.path()).read_bytes()
                page.get_by_label('Cocina y agua caliente').click();page.get_by_role('option',name='Eléctricas').click()
                page.get_by_text('Revisar qué es cada recinto').click();page.get_by_label('Qué es 203 Estudio').select_option('dormitorio');assert fits()
                page.get_by_role('button',name='Actualizar láminas').click();expect(everything).to_be_visible(timeout=60000)
                expect(page.get_by_role('group',name='Gas')).to_have_count(0)
                page.get_by_label('Proponer las que el modelo no trae').uncheck();page.get_by_role('button',name='Actualizar láminas').click()
                expect(page.get_by_text('sólo trae arquitectura',exact=False)).to_be_visible(timeout=60000);expect(everything).to_be_visible()
                model.set_input_files({'name':'roto.ifc','mimeType':'application/octet-stream','buffer':b'nada'})
                draw.click();expect(page.get_by_text('no es un IFC STEP completo',exact=False)).to_be_visible(timeout=15000)
                page.goto(base+'/especialidades');expect(page).to_have_url(base+'/juego')
                assert fits() and not errors,errors
                page.close()
            browser.close()
        print('PASS: one model, twenty-one sheets on one screen, moved section, site plan from a declared lot, one exact download, proposed installations for an architecture-only model, refused models explained; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
