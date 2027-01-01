"""Real browser, four people at once: two architects change the same house, a partner joins both, a manager follows it."""
import os,re,socket,sys,tempfile,threading,time
from datetime import timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BUILD=Path(os.environ.get('BUILD_DIR',ROOT/'frontend/build'))
os.environ['ARCHITECT_SHARED_OFFICE_DIR']=tempfile.mkdtemp(prefix='oficina-');os.environ.pop('ARCHITECT_SHARED_OFFICE_SETUP_SHA256',None)
sys.path.insert(0,str(ROOT/'backend'))
import fitz
import ifcopenshell
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect,sync_playwright
from app.core import shared_office
from main import app

app.mount('/static',StaticFiles(directory=BUILD/'static'),name='source-static')
app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='source-examples')
app.router.routes=[r for r in app.router.routes if getattr(r,'path',None)!='/']
@app.get('/')
@app.get('/oficina')
@app.get('/oficina/{rest:path}')
def page_shell(rest=''):return FileResponse(BUILD/'index.html')

HOUSE=(ROOT/'frontend/public/examples/casa-dos-pisos/casa-especialidades.ifc').read_text()
def model(change):
    f=ifcopenshell.file.from_string(HOUSE);change(f);return {'name':'casa.ifc','mimeType':'application/x-step','buffer':f.to_string().encode()}
def wall(f,name):return next(w for w in f.by_type('IfcWall') if w.Name==name)
def lower(depth,name):
    def change(f):wall(f,name).Representation.Representations[0].Items[0].Depth=depth
    return change
def both(*steps):return lambda f:[s(f) for s in steps]
def room(f):next(s for s in f.by_type('IfcSpace') if 'ormitorio' in (s.LongName or s.Name)).Name='Estudio'

def propose(page,title,reason,file,first=False,asked=None):
    page.get_by_role('button',name='Subir el modelo' if first else 'Proponer un cambio').click()
    page.get_by_label('Modelo con tus cambios').set_input_files(file)
    page.get_by_label('Qué cambiaste').fill(title);page.get_by_label('Por qué').fill(reason)
    if asked:
        page.get_by_label('Quién lo pidió').fill(asked[0]);page.get_by_label('Costo, en pesos').fill(asked[1]);page.get_by_label('Días de plazo').fill(asked[2])
    page.get_by_role('button',name='Enviar propuesta').click()
    expect(page.get_by_role('heading',name=title,exact=True)).to_be_visible(timeout=60000)
def card(page,title):return page.locator('article.office-row').filter(has=page.get_by_role('heading',name=title,exact=True))

def run():
    shots=os.environ.get('SCREENSHOT_DIR')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
    while not server.started:time.sleep(.05)
    base=f'http://127.0.0.1:{port}';errors=[]
    def shot(page,name,full=True):
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),name
        if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/{name}.png',full_page=full)
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            def person(width=1440,height=900):
                page=browser.new_context(viewport={'width':width,'height':height},accept_downloads=True,device_scale_factor=2,locale='es-CL').new_page();page.set_default_timeout(20000);page.on('pageerror',lambda e:errors.append(str(e)));return page
            sofia=person();sofia.goto(base+'/');sofia.get_by_role('link',name='Oficina',exact=True).click();shot(sofia,'crear')
            sofia.get_by_label('Nombre de la oficina').fill('Estudio Norte');sofia.get_by_label('Tu nombre').fill('Sofía Rojas');sofia.get_by_role('button',name='Crear oficina').click()
            sofia.get_by_role('link',name='Personas').click();people={}
            for name,role in (('Ana Díaz','Arquitecto'),('Benjamín Soto','Arquitecto'),('Gerardo Muñoz','Gerente general')):
                sofia.get_by_label('Nombre').fill(name);sofia.get_by_label('Rol',exact=True).click();sofia.get_by_role('option',name=role).click()
                sofia.get_by_role('button',name='Crear enlace').click();link=sofia.get_by_label(f'Enlace para {name}');expect(link).to_be_visible()
                page=people[name.split()[0]]=person(*((390,844) if name.startswith('Gerardo') else ()));page.goto(link.input_value());page.get_by_role('button',name='Entrar').click();expect(page.get_by_role('heading',name='Estudio Norte')).to_be_visible()
            shot(sofia,'personas')
            ana,ben,boss=people['Ana'],people['Benjamín'],people['Gerardo']
            sofia.get_by_role('link',name='Volver a la oficina').click();sofia.get_by_role('button',name='Nuevo proyecto').click()
            sofia.get_by_label('Nombre del proyecto').fill('Casa Los Robles');sofia.get_by_label('Próxima entrega').fill('Ingreso a la DOM');sofia.get_by_label('Fecha de entrega').fill((shared_office.today()-timedelta(days=3)).isoformat())
            sofia.get_by_role('button',name='Crear proyecto').click();expect(sofia.get_by_role('heading',name='Falta el primer modelo')).to_be_visible()
            propose(sofia,'Modelo inicial','Anteproyecto aprobado por el cliente',model(lambda f:None),True)
            sofia.get_by_role('button',name='Revisar y decidir').click();sofia.get_by_role('button',name='Aprobar versión 1').click();expect(sofia.get_by_role('heading',name='Versión vigente: 1')).to_be_visible()
            for page in (ana,ben):page.get_by_role('link',name='Casa Los Robles').click(timeout=15000)
            # Both start from version 1. One wall is changed by both.
            names=[w.Name for w in ifcopenshell.file.from_string(HOUSE).by_type('IfcWall')]
            propose(ana,'Antepecho más bajo','El cliente pidió más vista al jardín',model(both(lower(2.2,names[0]),lower(2.2,names[1]))),asked=('Mandante','1.240.000','5'))
            expect(card(ana,'Antepecho más bajo').get_by_text('Lo pidió: Mandante')).to_be_visible();expect(card(ana,'Antepecho más bajo').get_by_role('img',name='Antepecho más bajo, Primer piso',exact=False)).to_be_visible(timeout=60000)
            propose(ben,'Dormitorio pasa a estudio','Cambió el programa',model(both(lower(2.4,names[0]),room)))
            expect(card(ben,'Dormitorio pasa a estudio').get_by_text('la propuesta de Ana Díaz')).to_be_visible(timeout=15000)
            # An observation with a deadline, which nobody answers in time.
            notes=card(ben,'Antepecho más bajo');notes.get_by_role('button',name='Hacer una observación').click()
            ben.get_by_label('Observación').fill('El antepecho queda a menos de 95 cm. ¿Lo revisó el calculista?');expect(ben.get_by_label('Plazo en días corridos')).to_have_value('7');ben.get_by_role('button',name='Enviar observación').click()
            expect(notes.get_by_text('Responde Ana Díaz hasta')).to_be_visible()
            expect(card(sofia,'Antepecho más bajo').get_by_text('Cambian las láminas')).to_be_visible(timeout=90000)
            shot(sofia,'proyecto')
            first=card(sofia,'Antepecho más bajo');first.get_by_role('button',name='Revisar y decidir').click();expect(first.get_by_text('1 observación sin responder')).to_be_visible();first.get_by_role('button',name='Aprobar versión 2').click()
            expect(sofia.get_by_role('heading',name='Versión vigente: 2')).to_be_visible(timeout=30000)
            second=card(sofia,'Dormitorio pasa a estudio');second.get_by_role('button',name='Revisar y decidir').click();expect(second.get_by_text('Un elemento cambió')).to_be_visible(timeout=30000)
            expect(second.get_by_role('button',name='Falta elegir en 1 elemento')).to_be_disabled();second.get_by_label(re.compile('Propuesta de Benjamín')).check();shot(sofia,'conflicto')
            second.get_by_role('button',name='Aprobar versión 3').click();expect(sofia.get_by_role('heading',name='Versión vigente: 3')).to_be_visible(timeout=30000)
            expect(sofia.locator('.office-sum').get_by_text('$1.240.000')).to_be_visible();expect(sofia.locator('.office-sum').get_by_text('1 cambio no lo declara')).to_be_visible()
            # Ana sees it without reloading, and her file has the work of both.
            expect(ana.get_by_role('heading',name='Versión vigente: 3')).to_be_visible(timeout=15000)
            with ana.expect_download() as event:ana.get_by_role('button',name='Descargar IFC').first.click()
            f=ifcopenshell.open(event.value.path());height=lambda n:wall(f,n).Representation.Representations[0].Items[0].Depth
            assert (height(names[0]),height(names[1]))==(2.4,2.2) and 'Estudio' in {s.Name for s in f.by_type('IfcSpace')}
            # Nine days later.
            day=shared_office.today();shared_office.today=lambda:day+timedelta(days=9)
            expect(boss.get_by_role('heading',name='Nadie respondió a tiempo')).to_be_visible(timeout=15000);expect(boss.get_by_text('Venció hace 2 días')).to_be_visible();shot(boss,'gerencia-telefono')
            boss.set_viewport_size({'width':1440,'height':900});shot(boss,'gerencia')
            with boss.expect_download() as event:boss.get_by_role('button',name='Descargar informe PDF').click()
            with fitz.open(event.value.path()) as pdf:text=' '.join(''.join(x.get_text() for x in pdf).split())
            assert 'Venció sin respuesta' in text and 'huellas del historial coinciden' in text
            if shots:Path(f'{shots}/informe.pdf').write_bytes(Path(event.value.path()).read_bytes())
            boss.get_by_role('link',name='Casa Los Robles').first.click();expect(boss.get_by_role('heading',name='Versiones')).to_be_visible();assert not boss.get_by_role('button',name='Descargar IFC').count()
            ana.get_by_role('button',name='Responder').click();ana.get_by_label('Tu respuesta').fill('Sí, y se agregó una baranda.');ana.get_by_role('button',name='Enviar',exact=True).click();expect(ana.get_by_text('Respondida')).to_be_visible()
            shot(ana,'proyecto-arquitecta');ana.set_viewport_size({'width':390,'height':844});shot(ana,'proyecto-telefono')
            sofia.goto(base+'/oficina/historial');expect(sofia.get_by_text('con 2 días de atraso')).to_be_visible();expect(sofia.get_by_text('todas coinciden')).to_be_visible();shot(sofia,'historial')
            ana.set_viewport_size({'width':1440,'height':900});ana.get_by_role('button',name='Dibujar sus planos').click();expect(ana.get_by_role('img',name=re.compile('Lámina A-01'))).to_be_visible(timeout=90000)
            assert not errors,errors
            browser.close()
        print('PASS: two architects, a partner and a manager on one project; joined changes, one decision, an unanswered observation written down, report; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
