"""Real browser, two offices: each teaches its own plans and details, and the same lot ends in a different project for each."""
import json,os,socket,threading,time
from pathlib import Path

from smoke_shared_office import app,page_shell
from office_flat_dxf import flat
import uvicorn
from playwright.sync_api import expect,sync_playwright

for path in ('/desde-terreno','/desde-plano'):app.get(path)(page_shell)
LOT='Terreno de 60 x 50 m en Viña del Mar. Quiero 16 departamentos de 2 dormitorios, hasta 4 pisos, 1 estacionamiento por vivienda. Antejardín 3 m, calle de 12 m entre líneas oficiales. Ocupación de suelo 0,5 y constructibilidad 1,5.'

def idle(page):expect(page.get_by_role('status')).to_have_count(0,timeout=60000)
def found(page):return page.locator('.lot-building polygon').evaluate_all('l=>l.map(p=>p.getAttribute("points"))')

def design(page,base):
    page.goto(base+'/desde-terreno');page.get_by_label('Tu mensaje').fill(LOT);page.get_by_role('button',name='Enviar').click()
    expect(page.get_by_role('button',name='Elegir esta propuesta')).to_be_enabled(timeout=60000);idle(page);return found(page)

def run():
    shots=os.environ.get('SCREENSHOT_DIR')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
    while not server.started:time.sleep(.05)
    base=f'http://127.0.0.1:{port}';errors=[]
    def shot(page,name):
        for width,kind in ((1440,'escritorio'),(390,'telefono')):
            page.set_viewport_size({'width':width,'height':900});page.evaluate('scrollTo(0,0)');page.wait_for_timeout(250)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(name,kind)
            if shots:page.screenshot(path=f'{shots}/{name}-{kind}.png',full_page=True)
        page.set_viewport_size({'width':1440,'height':900})
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            def office(name,person):
                page=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True,device_scale_factor=2 if shots else 1,locale='es-CL').new_page();page.set_default_timeout(20000);page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
                page.goto(base+'/oficina');page.get_by_label('Nombre de la oficina').fill(name);page.get_by_label('Tu nombre').fill(person);page.get_by_role('button',name='Crear oficina').click();expect(page.get_by_role('link',name='Memoria')).to_be_visible();return page
            north,south=office('Estudio Norte','Sofía Rojas'),office('Estudio Sur','Raúl Pinto')
            # Both start the same.
            plain=design(north,base);assert design(south,base)==plain
            # North draws its flat and keeps it.
            north.goto(base+'/desde-plano');north.get_by_label('Plano DWG o DXF').set_input_files({'name':'tipo-norte.dxf','mimeType':'application/dxf','buffer':flat()})
            north.get_by_label('Comparé una medida').check();north.get_by_text('Guardar como planta tipo de la oficina').click();north.get_by_label('Nombre de la planta').fill('Tipo Norte');north.get_by_role('button',name='Guardar en la oficina').click()
            north.get_by_role('link',name='memoria de la oficina').click();expect(north.get_by_role('img',name='Tipo Norte')).to_be_visible()
            for label,value in (('Fondo de terrazas','1,8'),('Altura libre, de piso a cielo','2,6')):
                north.get_by_role('button',name=f'Definir {label}').click();north.get_by_label(f'{label} (m)').fill(value);north.get_by_role('button',name='Guardar',exact=True).click();expect(north.get_by_role('button',name=f'Cambiar {label}')).to_be_visible()
            north.get_by_label('Agregar una corrección').fill('Acotar los vanos desde el eje del muro.');north.get_by_role('button',name='Agregar').click();expect(north.get_by_role('heading',name='Acotar los vanos')).to_be_visible()
            shot(north,'memoria-norte')
            with north.expect_download() as event:north.get_by_role('button',name='Descargar todo').click()
            kept=json.loads(Path(event.value.path()).read_text());assert kept['plantas'][0]['name']=='Tipo Norte' and len(kept['detalles'])==2
            # South corrects the same twice: asked, and kept only after saying yes.
            south.get_by_label('Ancho del estar (m)').fill('5');south.get_by_label('Ancho del estar (m)').press('Enter')
            south.get_by_label('Fondo (m)').fill('7,4');south.get_by_label('Fondo (m)').press('Enter')
            south.get_by_label('Nombre de esta planta').fill('Estar ancho');south.get_by_role('button',name='Guardar en la oficina').click();expect(south.get_by_label('Planta tipo',exact=True)).to_have_text('Estar ancho');idle(south)
            south.get_by_text('Detalles',exact=True).click();south.get_by_label('Antepecho de ventanas (m)').fill('0,6');south.get_by_label('Antepecho de ventanas (m)').press('Enter')
            key=south.evaluate("localStorage.getItem('edivetra:oficina')");said=south.request.post(base+'/api/v1/shared-office/memory/seen',headers={'Authorization':f'Bearer {key}'},data={'work':'otro-encargo','style':{'details':{'sill_m':.6}}});assert said.ok,said.text()
            south.get_by_role('button',name='Ver qué cabe').click();south.get_by_role('button',name='Elegir esta propuesta').click(timeout=60000)
            south.get_by_role('button',name='Hacer los planos').click();south.get_by_role('button',name='Volver a la propuesta').click(timeout=60000)
            expect(south.get_by_text('ya se usó en 2 encargos')).to_be_visible()
            south.goto(base+'/oficina');south.get_by_role('link',name='Memoria (1)').click();expect(south.get_by_text('Tipo Norte')).to_have_count(0);expect(south.get_by_role('button',name='Cambiar Antepecho de ventanas')).to_have_count(0)
            shot(south,'memoria-sur');south.get_by_role('button',name='Recordar',exact=True).click();expect(south.get_by_role('button',name='Cambiar Antepecho de ventanas')).to_be_visible()
            # The same lot, in the words of each one.
            ends=[]
            for page,name,plan in ((north,'norte','Tipo Norte'),(south,'sur','Estar ancho')):
                page.evaluate('sessionStorage.clear()');ends.append(design(page,base));expect(page.get_by_label('Planta tipo',exact=True)).to_have_text(plan);expect(page.get_by_role('img',name=plan)).to_be_visible();shot(page,f'terreno-{name}')
            assert ends[0]!=ends[1] and plain not in ends
            # Erased, a new commission starts from the beginning again.
            north.goto(base+'/oficina/memoria');north.get_by_role('button',name='Borrar Tipo Norte').click();expect(north.get_by_text('Todavía no hay.')).to_be_visible()
            north.evaluate('sessionStorage.clear()');design(north,base);expect(north.get_by_label('Planta tipo',exact=True)).to_have_text('De partida')
            assert not errors,errors
            browser.close()
        print('PASS: two offices, each with its own memory, get different projects on the same lot; nothing kept without a yes, erased and downloaded; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
