"""Real browser: the structural engineer and the inspector of the works, each with their page, their reviews and their deadlines."""
import os,socket,threading,time
from datetime import timedelta

from smoke_shared_office import app,card,model,propose
from smoke_shared_builder import widen
import fitz
import uvicorn
from playwright.sync_api import expect,sync_playwright
from app.core import shared_client,shared_office

def rename(f):next(s for s in f.by_type('IfcSpace')).LongName='Estudio'

def run():
    shots=os.environ.get('SCREENSHOT_DIR')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
    while not server.started:time.sleep(.05)
    base=f'http://127.0.0.1:{port}';errors=[]
    def shot(page,name):
        page.evaluate('scrollTo(0,0)');page.wait_for_timeout(300)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),name
        if shots:page.screenshot(path=f'{shots}/{name}.png',full_page=True)
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            def person():
                page=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True,device_scale_factor=2,locale='es-CL').new_page();page.set_default_timeout(20000);page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());return page
            def approve(page,title,number):
                card(page,title).get_by_role('button',name='Revisar y decidir').click();page.get_by_role('button',name=f'Aprobar versión {number}').click();expect(page.get_by_role('heading',name=f'Versión vigente: {number}')).to_be_visible(timeout=30000)
            def join(section,name):
                section.get_by_label('Nombre de la persona').fill(name);section.get_by_role('button',name='Crear su enlace').click();link=sofia.get_by_label(f'Enlace para {name}');expect(link).to_be_visible()
                page=person();page.goto(link.input_value());page.get_by_role('button',name='Entrar').click();expect(page.get_by_role('heading',name='Casa Los Robles')).to_be_visible();sofia.get_by_role('button',name='Listo').click();return page
            sofia=person();sofia.goto(base+'/oficina');sofia.get_by_label('Nombre de la oficina').fill('Estudio Norte');sofia.get_by_label('Tu nombre').fill('Sofía Rojas');sofia.get_by_role('button',name='Crear oficina').click()
            sofia.get_by_role('button',name='Nuevo proyecto').click();sofia.get_by_label('Nombre del proyecto').fill('Casa Los Robles');sofia.get_by_role('button',name='Crear proyecto').click()
            propose(sofia,'Modelo inicial','Proyecto de ejecución',model(lambda f:None),True);approve(sofia,'Modelo inicial',1)
            sofia.get_by_role('link',name='Sumar al calculista').click();sofia.get_by_label('Nombre del calculista o de su oficina').fill('Cálculo Austral');sofia.get_by_role('button',name='Sumar al calculista').click()
            elena=join(sofia,'Elena Soto');assert not elena.get_by_role('link',name='Planos').count()
            sofia.get_by_role('button',name='Preparar la revisión 1').click();sofia.get_by_role('button',name='Enviar la revisión 1').click()
            elena.get_by_role('button',name='Revisada sin observaciones').click(timeout=15000);elena.get_by_role('button',name='Revisada sin observaciones').click();expect(elena.get_by_text('Sin observaciones, por Elena Soto')).to_be_visible()
            # One change touches the structure and the other does not: the model tells them apart.
            sofia.get_by_role('link',name='Casa Los Robles').click()
            propose(sofia,'Ventana del estar más ancha','Más vista al jardín',model(widen));approve(sofia,'Ventana del estar más ancha',2)
            propose(sofia,'Dormitorio pasa a estudio','Uso nuevo',model(lambda f:(widen(f),rename(f))));approve(sofia,'Dormitorio pasa a estudio',3)
            expect(sofia.get_by_text('no ha revisado 1 cambio que toca o puede tocar la estructura: Ventana del estar más ancha.')).to_be_visible();sofia.get_by_role('link',name='Ver lo del calculista').click()
            expect(sofia.get_by_text('No toca la estructura, según el modelo')).to_be_visible();shot(sofia,'oficina-calculista');sofia.get_by_role('button',name='Preparar la revisión 2').click();sofia.get_by_role('button',name='Enviar la revisión 2').click()
            expect(elena.locator('.change-plan > svg').first).to_be_visible(timeout=60000);expect(elena.locator('.engineer-verdict')).to_contain_text('cambió 1 elemento')
            elena.get_by_role('button',name='Observar').click();elena.get_by_label('Qué observas').fill('El vano nuevo necesita otro dintel. ¿Qué carga baja ahí?');elena.get_by_role('button',name='Enviar observación').click();expect(elena.get_by_text('Observada por Elena Soto')).to_be_visible()
            # The works: a builder, and an inspector who reads their page.
            sofia.get_by_role('link',name='Casa Los Robles').click();sofia.get_by_role('link',name='Sumar a la constructora').click();sofia.get_by_label('Nombre de la constructora').fill('Constructora Andes');sofia.get_by_role('button',name='Sumar a la constructora').click()
            pedro=join(sofia,'Pedro Lagos');sofia.get_by_label('Nombre de la empresa o del ITO').fill('Inspecciones Maipo');sofia.get_by_role('button',name='Sumar al ITO').click()
            ivan=join(sofia.get_by_role('region',name='Quién entra por Inspecciones Maipo'),'Iván Mora')
            sofia.get_by_role('button',name='Preparar la entrega 1').click();sofia.get_by_role('button',name='Enviar la entrega 1').click()
            ivan.get_by_role('button',name='Observar').click(timeout=15000);assert not ivan.get_by_role('button',name='Aceptar la entrega').count()
            ivan.get_by_label('Qué observas').fill('Falta el recubrimiento de la losa del primer piso.');ivan.get_by_label('Debe responder').click();ivan.get_by_role('option',name='Pedro Lagos, de Constructora Andes').click();ivan.get_by_role('button',name='Enviar observación').click();expect(ivan.get_by_text('Observada por Iván Mora')).to_be_visible()
            note=pedro.locator('.office-notes article').filter(has=pedro.get_by_text('Falta el recubrimiento'));note.get_by_role('button',name='Responder').click(timeout=15000);note.get_by_label('Tu respuesta').fill('Se corrige el lunes.');note.get_by_role('button',name='Enviar',exact=True).click();expect(note.get_by_text('Respondida')).to_be_visible()
            pedro.get_by_role('button',name='Hacer una consulta').click();pedro.get_by_label('Tu consulta u observación').fill('¿Cuándo recibes la enfierradura?');pedro.get_by_label('Debe responder').click();pedro.get_by_role('option',name='Iván Mora').click();pedro.get_by_role('button',name='Enviar',exact=True).click()
            expect(ivan.get_by_role('heading',name='¿Cuándo recibes la enfierradura?')).to_be_visible(timeout=15000)
            # Nine days later: the same rule for the office, the builder, the engineer and the inspector.
            day=shared_office.today();shared_office.today=shared_client.today=lambda:day+timedelta(days=9)
            expect(ivan.get_by_role('row',name='Inspecciones Maipo, ITO')).to_contain_text('Mayor atraso: 2 días',timeout=15000);expect(elena.get_by_role('row',name='Estudio Norte')).to_contain_text('Mayor atraso: 2 días',timeout=15000)
            shot(elena,'calculista-escritorio');shot(ivan,'ito-escritorio');shot(sofia,'oficina-ito')
            for page,name in ((elena,'calculista-telefono'),(ivan,'ito-telefono')):page.set_viewport_size({'width':390,'height':844});shot(page,name);page.set_viewport_size({'width':1440,'height':900})
            for page,words in ((elena,('Revisión estructural','Ventana del estar más ancha','No reemplaza la memoria de cálculo')),(ivan,('Inspecciones Maipo (ITO)','Falta el recubrimiento'))):
                with page.expect_download() as event:page.get_by_role('button',name='Informe PDF').click()
                with fitz.open(event.value.path()) as pdf:text=' '.join(''.join(x.get_text() for x in pdf).split())
                assert all(w in text for w in words),text[:900]
                if shots and page is elena:open(f'{shots}/informe-calculista.pdf','wb').write(open(event.value.path(),'rb').read())
            sofia.goto(base+'/oficina/personas')
            for title in ('Constructoras','Calculistas','ITO'):expect(sofia.get_by_role('heading',name=title,exact=True)).to_be_visible()
            assert not errors,errors
            browser.close()
        print('PASS: an engineer who gets what touches the structure and an inspector of the works; observations, deadlines for all, reports; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
