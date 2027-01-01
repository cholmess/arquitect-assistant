"""Real browser: an office and the company that builds; receipts, a contract, a measured change, questions with the same deadline for both."""
import os,socket,threading,time
from datetime import timedelta
from pathlib import Path

from smoke_shared_office import app,card,model,propose
import fitz
import uvicorn
from playwright.sync_api import expect,sync_playwright
from app.core import shared_client,shared_office

WINDOW='Muro poniente P1 ventana 1'
def widen(f):
    window=next(w for w in f.by_type('IfcWindow') if w.Name==WINDOW);window.OverallWidth=(window.OverallWidth or 0)+1
    for item in (window,window.FillsVoids[0].RelatingOpeningElement):
        for p in item.Representation.Representations[0].Items[0].SweptArea.OuterCurve.Points:
            x,y=p.Coordinates;p.Coordinates=(x,y+1. if y>2.5 else y)
def taller(f):next(w for w in f.by_type('IfcWall') if w.Name=='Tabique servicio P1').Representation.Representations[0].Items[0].Depth=2.2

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
            sofia=person();sofia.goto(base+'/oficina');sofia.get_by_label('Nombre de la oficina').fill('Estudio Norte');sofia.get_by_label('Tu nombre').fill('Sofía Rojas');sofia.get_by_role('button',name='Crear oficina').click()
            sofia.get_by_role('button',name='Nuevo proyecto').click();sofia.get_by_label('Nombre del proyecto').fill('Casa Los Robles');sofia.get_by_role('button',name='Crear proyecto').click()
            propose(sofia,'Modelo inicial','Proyecto de ejecución',model(lambda f:None),True);approve(sofia,'Modelo inicial',1)
            sofia.get_by_role('link',name='Sumar a la constructora').click();sofia.get_by_label('Nombre de la constructora').fill('Constructora Andes');sofia.get_by_role('button',name='Sumar a la constructora').click()
            sofia.get_by_label('Nombre de la persona').fill('Pedro Lagos');sofia.get_by_role('button',name='Crear su enlace').click();link=sofia.get_by_label('Enlace para Pedro Lagos');expect(link).to_be_visible()
            pedro=person();pedro.goto(link.input_value());pedro.get_by_role('button',name='Entrar').click();expect(pedro.get_by_role('heading',name='Nada espera tu respuesta')).to_be_visible();assert not pedro.get_by_role('link',name='Planos').count();shot(pedro,'constructora-vacia')
            sofia.get_by_role('button',name='Listo').click();sofia.get_by_role('button',name='Preparar la entrega 1').click();sofia.get_by_label('Mensaje (opcional)').fill('Planos de ejecución para construir.');sofia.get_by_role('button',name='Enviar la entrega 1').click()
            sofia.get_by_role('button',name='Proponer el plano contratado').click();sofia.get_by_role('button',name='Proponer a la constructora').click();expect(sofia.get_by_text('espera respuesta')).to_be_visible()
            # The builder sees both without reloading, and opening the page leaves a record.
            expect(pedro.get_by_role('button',name='Aceptar este plano como contratado')).to_be_visible(timeout=15000)
            for name in ('Aceptar este plano como contratado','Aceptar la entrega'):
                pedro.get_by_role('button',name=name).click();pedro.get_by_role('button',name=name).click();expect(pedro.get_by_role('button',name=name)).to_have_count(0)
            expect(pedro.get_by_text('La entrega 1 es el plano contratado.')).to_be_visible();expect(pedro.get_by_text('Pedro Lagos la abrió el')).to_be_visible()
            expect(sofia.get_by_text('Pedro Lagos la aceptó')).to_be_visible(timeout=15000)
            # Two changes, one of them with nobody behind it.
            sofia.get_by_role('link',name='Casa Los Robles').click()
            propose(sofia,'Ventana del estar más ancha','Más vista al jardín',model(widen),asked=('Marta Vidal, mandante','850.000','5'));approve(sofia,'Ventana del estar más ancha',2)
            propose(sofia,'Tabique del baño más bajo','Coordinación con la losa',model(lambda f:(widen(f),taller(f))));approve(sofia,'Tabique del baño más bajo',3)
            expect(sofia.get_by_text('Hay 2 versiones que Constructora Andes todavía no recibe.')).to_be_visible();sofia.get_by_role('link',name='Ver lo de la constructora').click()
            sofia.get_by_role('button',name='Preparar la entrega 2').click();expect(sofia.get_by_text('1 cambio no dice quién lo pidió')).to_be_visible();shot(sofia,'oficina-entrega');sofia.get_by_role('button',name='Enviar la entrega 2').click()
            expect(pedro.locator('.builder-verdict').get_by_text('no es igual al plano contratado, que es la entrega 1')).to_be_visible(timeout=90000)
            sums=pedro.locator('.builder-sums');expect(sums.get_by_role('row',name='Muros')).to_be_visible();expect(sums.get_by_role('row',name='Ventanas')).to_contain_text('+');expect(sums.get_by_role('row',name='Muros')).to_contain_text('-')
            expect(pedro.get_by_text('Marta Vidal, mandante, según declaró la oficina.')).to_be_visible();assert not pedro.get_by_text('850.000').count()
            expect(pedro.locator('.change-plan > svg')).to_be_visible(timeout=60000)
            # An objection is a question with a deadline; the office asks too.
            pedro.get_by_role('button',name='Objetar').click();pedro.get_by_label('Qué objetas').fill('La ventana nueva queda sobre la cadena. ¿Qué dintel va?');pedro.get_by_role('button',name='Enviar objeción').click();expect(pedro.get_by_text('Objetada por Pedro Lagos')).to_be_visible()
            expect(sofia.get_by_role('heading',name='¿Qué dintel va?')).to_be_visible(timeout=15000)
            sofia.get_by_role('button',name='Consultar a la constructora').click();sofia.get_by_label('Tu consulta u observación').fill('¿Qué día hormigonan el segundo piso?');sofia.get_by_role('button',name='Enviar',exact=True).click()
            theirs=pedro.locator('.office-notes article').filter(has=pedro.get_by_text('¿Qué día hormigonan'));theirs.get_by_role('button',name='Responder').click(timeout=15000);theirs.get_by_label('Tu respuesta').fill('El jueves 14.');theirs.get_by_role('button',name='Enviar',exact=True).click();expect(theirs.get_by_text('Respondida')).to_be_visible()
            # Nine days later the office has not answered.
            day=shared_office.today();shared_office.today=shared_client.today=lambda:day+timedelta(days=9)
            expect(pedro.get_by_text('Sin respuesta. Venció hace 2 días').first).to_be_visible(timeout=15000);expect(pedro.get_by_role('row',name='Estudio Norte')).to_contain_text('Mayor atraso: 2 días')
            shot(pedro,'constructora-escritorio');pedro.set_viewport_size({'width':390,'height':844});shot(pedro,'constructora-telefono');pedro.set_viewport_size({'width':1440,'height':900});shot(sofia,'oficina-constructora')
            note=sofia.locator('.office-notes article').filter(has=sofia.get_by_text('¿Qué dintel va?'));note.get_by_role('button',name='Responder').click();note.get_by_label('Tu respuesta').fill('Viga de 20 por 40, detalle 7.');note.get_by_role('button',name='Enviar',exact=True).click();expect(note.get_by_text('Respondida con 2 días de atraso')).to_be_visible()
            sofia.get_by_role('button',name='Lo que ven ambas empresas').click();expect(sofia.locator('.builder-verdict')).to_be_visible();assert not sofia.get_by_role('button',name='Aceptar la entrega').count()
            pedro.get_by_role('button',name='Aceptar la entrega').click();pedro.get_by_role('button',name='Aceptar la entrega').click();expect(pedro.get_by_text('Aceptada por Pedro Lagos').first).to_be_visible()
            with pedro.expect_download() as event:pedro.get_by_role('button',name='Informe PDF').click()
            with fitz.open(event.value.path()) as pdf:text=' '.join(''.join(x.get_text() for x in pdf).split())
            assert 'Con atraso' in text and 'Viga de 20 por 40' in text and 'huellas del historial coinciden' in text and '850.000' not in text
            if shots:Path(f'{shots}/informe-contrato.pdf').write_bytes(Path(event.value.path()).read_bytes())
            with pedro.expect_download(timeout=60000) as event:pedro.get_by_role('button',name='Descargar los planos en PDF').first.click()
            with fitz.open(event.value.path()) as pdf:assert len(pdf)>6
            expect(pedro.get_by_text('descargó los planos el').first).to_be_visible(timeout=15000)
            pedro.goto(base+'/oficina/historial');expect(pedro.get_by_role('heading',name='Casa Los Robles')).to_be_visible();assert not pedro.get_by_text('Aprobar versión').count()
            # Whoever pays reads the same comparison, and that nobody asked them.
            sofia.goto(base+'/oficina');sofia.get_by_role('link',name='Casa Los Robles').first.click();sofia.get_by_role('link',name='Compartir con el mandante').click();sofia.get_by_label('Empresa o persona que encarga el proyecto').fill('Marta Vidal');sofia.get_by_role('button',name='Compartir con el mandante').click()
            sofia.get_by_label('Nombre de la persona').fill('Marta Vidal');sofia.get_by_role('button',name='Crear su enlace').click();link=sofia.get_by_label('Enlace para Marta Vidal');expect(link).to_be_visible()
            marta=person();marta.goto(link.input_value());marta.get_by_role('button',name='Entrar').click();expect(marta.get_by_text('Constructora Andes recibió 2 cambios sin tu visto bueno')).to_be_visible();expect(marta.locator('.builder-verdict')).to_contain_text('no es igual al plano contratado')
            assert not marta.get_by_text('¿Qué dintel va?').count()
            marta.get_by_role('button',name='Ver en el plano').click();expect(marta.locator('.change-plan > svg').first).to_be_visible(timeout=60000)
            shot(marta,'mandante-contrato');marta.set_viewport_size({'width':390,'height':844});shot(marta,'mandante-contrato-telefono')
            sofia.goto(base+'/oficina/personas');expect(sofia.get_by_role('heading',name='Constructoras')).to_be_visible()
            assert not errors,errors
            browser.close()
        print('PASS: an office and its builder; receipts, an agreed contract, two measured changes, an objection answered late, report; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
