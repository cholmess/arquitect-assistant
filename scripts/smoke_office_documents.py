"""Real browser: what two people kept each in their own browser ends up in one list, and they keep working on it together."""
import json,os,re,socket,sys,tempfile,threading,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BUILD=Path(os.environ.get('BUILD_DIR',ROOT/'frontend/build'))
os.environ['ARCHITECT_SHARED_OFFICE_DIR']=tempfile.mkdtemp(prefix='oficina-');os.environ.pop('ARCHITECT_SHARED_OFFICE_SETUP_SHA256',None)
sys.path.insert(0,str(ROOT/'backend'))
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect,sync_playwright
from main import app

app.mount('/static',StaticFiles(directory=BUILD/'static'),name='source-static')
app.router.routes=[r for r in app.router.routes if getattr(r,'path',None)!='/']
@app.get('/')
@app.get('/proyectos')
@app.get('/caso-entrega')
@app.get('/oficina')
@app.get('/oficina/{rest:path}')
def page_shell(rest=''):return FileResponse(BUILD/'index.html')

# The office reads what the others did every 8 seconds, longer than the default wait.
expect.set_options(timeout=20000)
V1,V2='arquitect-assistant:project-workspace:v1','arquitect-assistant:project-workspace:v2'
# A portfolio with dependencies and a milestone, as the browser saved it.
KEPT=json.loads((ROOT/'backend/tests/fixtures/workspace_extensions_v2.json').read_bytes())['portableJson']
OWN=json.loads(KEPT)['workspace']['projects'][0]['project']['name']

def create(page,name,owner,due):
    page.get_by_role('button',name=re.compile('^(Nuevo proyecto|Crear primer proyecto)$')).click()
    page.get_by_label('Nombre del proyecto').fill(name);page.get_by_label('Responsable del proyecto').fill(owner);page.get_by_label('Fecha objetivo del proyecto').fill(due)
    page.get_by_role('dialog').get_by_role('button',name='Crear proyecto').click();expect(page.get_by_role('heading',name=name,exact=True)).to_be_visible()
    page.get_by_role('button',name='Volver a cartera').click()
def add(page,title,owner):
    page.get_by_role('button',name='Agregar requisito').click();page.get_by_label('Nombre del requisito').fill(title);page.get_by_label('Responsable del requisito').fill(owner)
    page.get_by_role('dialog').get_by_role('button',name=re.compile('^Guardar')).click();expect(page.get_by_role('dialog')).to_have_count(0)
def row(page,name):return page.locator('.office-table tbody tr').filter(has=page.get_by_role('link',name=name,exact=True))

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
                page=browser.new_context(viewport={'width':width,'height':height},device_scale_factor=2,locale='es-CL').new_page();page.set_default_timeout(20000);page.on('pageerror',lambda e:errors.append(str(e)));return page
            sofia=person();sofia.goto(base+'/proyectos')
            create(sofia,'Casa Los Robles','Ana Díaz','2027-03-12');create(sofia,'Local Providencia','Sofía Rojas','2027-02-05')
            before=sofia.evaluate('k=>localStorage.getItem(k)',V1)
            sofia.goto(base+'/oficina');sofia.get_by_label('Nombre de la oficina').fill('Estudio Norte');sofia.get_by_label('Tu nombre').fill('Sofía Rojas');sofia.get_by_role('button',name='Crear oficina').click()
            expect(row(sofia,'Casa Los Robles')).to_contain_text('Sólo en este navegador');shot(sofia,'1-antes')
            sofia.get_by_role('button',name='Pasar 2 proyectos a la oficina').click()
            expect(sofia.get_by_text('Sólo en este navegador')).to_have_count(0)
            expect(row(sofia,'Casa Los Robles')).to_contain_text(re.compile('0 de [0-9]+ revisados'));expect(row(sofia,'Casa Los Robles')).to_contain_text('12 mar');expect(row(sofia,'Casa Los Robles')).to_contain_text('Ana Díaz')
            # The browser still has exactly what it had, and there is one address for the list.
            assert sofia.evaluate('k=>localStorage.getItem(k)',V1)==before
            sofia.goto(base+'/proyectos');expect(sofia).to_have_url(base+'/oficina')
            sofia.goto(base+'/proyectos?copias=1');expect(sofia.get_by_role('heading',name='Ya en la oficina')).to_be_visible()
            sofia.get_by_role('button',name='Ver copia de Casa Los Robles').click();expect(sofia.get_by_text('Esta copia queda como respaldo')).to_be_visible();expect(sofia.get_by_role('button',name='Agregar requisito')).to_be_disabled()
            sofia.get_by_role('link',name='Oficina',exact=True).click()
            # Ana had her own portfolio, with dependencies and milestones.
            sofia.get_by_role('link',name='Personas').click();sofia.get_by_label('Nombre').fill('Ana Díaz');sofia.get_by_role('button',name='Crear enlace').click();link=sofia.get_by_label('Enlace para Ana Díaz');expect(link).to_be_visible()
            ana=person(390,844);ana.goto(base+'/');ana.evaluate('([k,v])=>localStorage.setItem(k,v)',[V2,KEPT]);ana.goto(link.input_value());ana.get_by_role('button',name='Entrar').click()
            expect(row(ana,OWN)).to_contain_text('Sólo en este navegador');shot(ana,'2-telefono')
            sofia.get_by_role('link',name='Volver a la oficina').click();sofia.get_by_role('button',name='Nuevo proyecto').click();sofia.get_by_label('Nombre del proyecto').fill('Edificio Sur');sofia.get_by_role('button',name='Crear proyecto').click()
            expect(sofia.get_by_role('heading',name='Edificio Sur')).to_be_visible()
            ana.reload();ana.get_by_role('button',name=f'Pasar {OWN} a la oficina').click();expect(ana.get_by_role('button',name='Pasar a la oficina',exact=True).first).to_be_disabled();ana.get_by_label('Dónde queda').click();ana.get_by_role('option',name='Edificio Sur').click();shot(ana,'3-telefono-pasar')
            ana.get_by_role('button',name='Pasar a la oficina',exact=True).first.click();expect(row(ana,OWN)).to_have_count(0)
            row(ana,'Edificio Sur').get_by_role('link',name=re.compile('revisados')).click();expect(ana.get_by_role('heading',name='Documentos',exact=True)).to_be_visible()
            ana.get_by_role('button',name='Qué depende de qué').click();expect(ana.get_by_text(re.compile('Relaciones declaradas'))).to_be_visible();shot(ana,'4-telefono-dependencias',False)
            ana.get_by_role('button',name='Hitos del contrato').click();expect(ana.get_by_text('Registro portable')).to_have_count(0);assert ana.evaluate('k=>localStorage.getItem(k)',V2)==KEPT
            # Both work on the same list: each change carries its author, and nobody overwrites anybody.
            sofia.get_by_role('link',name='Estudio Norte').click();row(sofia,'Casa Los Robles').get_by_role('link',name=re.compile('revisados')).click()
            ana.goto(base+'/oficina');row(ana,'Casa Los Robles').get_by_role('link',name=re.compile('revisados')).click()
            add(ana,'Informe de mecánica de suelos','Ana Díaz');expect(sofia.get_by_text('Informe de mecánica de suelos').first).to_be_visible();expect(sofia.get_by_text('Queda a nombre de Sofía Rojas')).to_be_visible();shot(sofia,'5-documentos',False)
            sofia.get_by_role('button',name='Editar requisito').last.click();ana.get_by_role('button',name='Editar requisito').last.click()
            for page,owner in ((ana,'Benjamín Soto'),(sofia,'Otra persona')):
                page.get_by_label('Responsable del requisito').fill(owner);page.get_by_label('Motivo de edición').fill('Cambio de encargado')
            save=lambda page:page.get_by_role('dialog').get_by_role('button',name=re.compile('^Guardar')).click()
            save(ana);expect(ana.get_by_role('dialog')).to_have_count(0);save(sofia);expect(sofia.get_by_role('dialog').get_by_role('alert').last).to_contain_text(re.compile('cambió mientras|mientras trabajabas'))
            sofia.get_by_role('button',name='Cancelar').click();expect(sofia.get_by_text('Benjamín Soto').first).to_be_visible();expect(sofia.get_by_text('Otra persona')).to_have_count(0)
            # A delivery session belongs to the project of the office and comes back to it.
            sofia.get_by_role('button',name='Iniciar sesión de entrega').click();expect(sofia.get_by_role('button',name='Reiniciar sesión de entrega')).to_be_visible()
            sofia.get_by_role('link',name='Casa Los Robles').click();sofia.get_by_role('link',name='Estudio Norte').click()
            sofia.get_by_role('link',name='Historial').click();expect(sofia.get_by_text('pasó a la oficina el proyecto «Casa Los Robles»')).to_be_visible();expect(sofia.get_by_text('agregó «Informe de mecánica de suelos»')).to_be_visible();shot(sofia,'6-historial')
            sofia.get_by_role('link',name='Volver a la oficina').click();expect(row(sofia,'Edificio Sur')).to_be_visible();shot(sofia,'7-una-lista')
            ana.goto(base+'/oficina');expect(row(ana,'Edificio Sur')).to_be_visible();shot(ana,'8-telefono-una-lista')
            assert not errors,errors
            browser.close()
    finally:server.should_exit=True;thread.join(10)
    print('Una sola lista: traspaso v1 y v2 sin pérdida, trabajo simultáneo y copia local intacta.')
if __name__=='__main__':run()
