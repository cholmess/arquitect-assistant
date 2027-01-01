"""Real browser: an office presents changes and a fee plan; its client approves, objects, and reads what each payment still lacks."""
import os,re,socket,threading,time
from datetime import timedelta
from pathlib import Path

from smoke_shared_office import app,card,lower,model,propose
import fitz
import ifcopenshell
import uvicorn
from playwright.sync_api import expect,sync_playwright
from app.core import shared_client,shared_office

def without_sewer(f):
    for e in list(f.by_type('IfcDistributionElement')):
        systems=' '.join(g.RelatingGroup.Name or '' for g in getattr(e,'HasAssignments',()) or () if g.is_a('IfcRelAssignsToGroup'))
        if re.search('alcant|sanit|lluvia|ventil',systems+' '+(e.Name or ''),re.I):f.remove(e)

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
            def person(width=1440,height=900):
                page=browser.new_context(viewport={'width':width,'height':height},accept_downloads=True,device_scale_factor=2,locale='es-CL').new_page();page.set_default_timeout(20000);page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());return page
            def approve(page,title,number):
                card(page,title).get_by_role('button',name='Revisar y decidir').click();page.get_by_role('button',name=f'Aprobar versión {number}').click();expect(page.get_by_role('heading',name=f'Versión vigente: {number}')).to_be_visible(timeout=30000)
            sofia=person();sofia.goto(base+'/oficina');sofia.get_by_label('Nombre de la oficina').fill('Estudio Norte');sofia.get_by_label('Tu nombre').fill('Sofía Rojas');sofia.get_by_role('button',name='Crear oficina').click()
            sofia.get_by_role('button',name='Nuevo proyecto').click();sofia.get_by_label('Nombre del proyecto').fill('Casa Los Robles');sofia.get_by_label('Próxima entrega').fill('Ingreso a la DOM');sofia.get_by_label('Fecha de entrega').fill((shared_office.today()+timedelta(days=20)).isoformat());sofia.get_by_role('button',name='Crear proyecto').click()
            propose(sofia,'Modelo inicial','Anteproyecto',model(without_sewer),True);approve(sofia,'Modelo inicial',1)
            # Share it, and invite the person who answers for the client.
            sofia.get_by_role('link',name='Compartir con el mandante').click();sofia.get_by_label('Empresa o persona que encarga el proyecto').fill('Inmobiliaria Sur');shot(sofia,'oficina-compartir');sofia.get_by_role('button',name='Compartir con el mandante').click()
            sofia.get_by_label('Nombre de la persona').fill('Marta Vidal');sofia.get_by_role('button',name='Crear su enlace').click();link=sofia.get_by_label('Enlace para Marta Vidal');expect(link).to_be_visible()
            marta=person();marta.goto(link.input_value());marta.get_by_role('button',name='Entrar').click();expect(marta.get_by_role('heading',name='Nada espera tu respuesta')).to_be_visible()
            assert not marta.get_by_role('link',name='Planos').count();shot(marta,'mandante-vacio')
            sofia.get_by_role('button',name='Listo').click()
            # First delivery and the fee plan.
            sofia.get_by_role('button',name='Preparar la entrega 1').click();sofia.get_by_label('Mensaje (opcional)').fill('Este es el anteproyecto completo. Revisa sobre todo la distribución del primer piso.');sofia.get_by_role('button',name='Presentar la entrega 1').click();expect(sofia.get_by_role('heading',name='El mandante está al día')).to_be_visible(timeout=30000)
            sofia.get_by_role('button',name='Proponer el plan de pagos').click()
            for n,(title,amount,needs,paper) in enumerate((('Anteproyecto','120',['Plantas','Cortes','Elevaciones'],''),('Expediente municipal','180,5',['Emplazamiento','Alcantarillado'],'Comprobante de ingreso a la DOM'))):
                if n:sofia.get_by_role('button',name='Agregar otro pago').click()
                item=sofia.get_by_role('group',name=f'Pago {n+1}');item.get_by_label('Nombre').fill(title);item.get_by_label('Monto, en UF').fill(amount)
                for need in needs:item.get_by_label(need,exact=True).check()
                if paper:item.get_by_role('button',name='Agregar un documento').click();item.get_by_label('Documento que debe recibir').fill(paper)
            shot(sofia,'oficina-plan');sofia.get_by_role('button',name='Enviar el plan al mandante').click();expect(sofia.get_by_text('El plan de pagos espera respuesta')).to_be_visible()
            # The client sees both without reloading.
            expect(marta.get_by_role('heading',name='Espera tu respuesta')).to_be_visible(timeout=15000);expect(marta.get_by_role('heading',name='Plan de pagos propuesto')).to_be_visible(timeout=15000)
            for name in ('Aceptar el plan','Dar mi visto bueno'):
                marta.get_by_role('button',name=name).click();marta.get_by_role('button',name=name).click();expect(marta.get_by_role('button',name=name)).to_have_count(0)
            expect(marta.get_by_role('heading',name='Plan de pagos acordado')).to_be_visible()
            # Two changes reach the client in one delivery, each with its own price.
            names=[w.Name for w in ifcopenshell.file.from_string(model(without_sewer)['buffer'].decode()).by_type('IfcWall')]
            sofia.get_by_role('link',name='Casa Los Robles').click()
            one,two=lower(2.2,names[0]),lower(2.4,names[1])
            for number,title,change,who,cost,delay in ((2,'Antepecho más bajo',one,'Marta Vidal','850000','5'),(3,'Muro del estar más bajo',lambda f:(one(f),two(f)),'','','')):
                sofia.get_by_role('button',name='Proponer un cambio').click();sofia.get_by_label('Modelo con tus cambios').set_input_files(model(lambda f:(without_sewer(f),change(f))));sofia.get_by_label('Qué cambiaste').fill(title);sofia.get_by_label('Por qué').fill('Más vista al jardín')
                sofia.get_by_label('Quién lo pidió').fill(who);sofia.get_by_label('Costo, en pesos').fill(cost);sofia.get_by_label(re.compile('[Dd]ías|Plazo')).first.fill(delay);sofia.get_by_role('button',name='Enviar propuesta').click();expect(sofia.get_by_role('heading',name=title,exact=True)).to_be_visible(timeout=60000);approve(sofia,title,number)
            expect(sofia.get_by_text('Hay 2 versiones sin presentar a Inmobiliaria Sur.')).to_be_visible();sofia.get_by_role('link',name='Ver lo del mandante').click()
            sofia.get_by_role('button',name='Preparar la entrega 2').click();shot(sofia,'oficina-entrega');sofia.get_by_role('button',name='Presentar la entrega 2').click();expect(sofia.get_by_role('heading',name='El mandante está al día')).to_be_visible(timeout=30000)
            sofia.get_by_role('button',name='Presentar un estado de pago').click();sofia.get_by_label('Qué cobras').click();sofia.get_by_role('option',name='Expediente municipal').click();expect(sofia.get_by_label('Monto, en UF')).to_have_value('180,5');sofia.get_by_role('button',name='Presentar',exact=True).click()
            expect(marta.get_by_role('heading',name='Expediente municipal')).to_be_visible(timeout=15000)
            expect(marta.get_by_text('Alcantarillado: la entrega 2 no trae láminas')).to_be_visible(timeout=90000);expect(marta.get_by_text('Comprobante de ingreso a la DOM: no figura como entregado.')).to_be_visible()
            expect(marta.locator('.client-change .change-plan')).to_have_count(2,timeout=90000)
            # Each change stands beside its own drawing, with its sizes and seen from the front.
            one_=marta.locator('.client-change').filter(has=marta.get_by_role('heading',name='Antepecho más bajo'));expect(one_.get_by_text('a 2,20 m').first).to_be_visible();expect(one_.get_by_role('img',name='visto de frente')).to_have_count(1);expect(one_.locator('.cf-now text')).to_have_text('2,20 m');shot(marta,'mandante-escritorio')
            marta.set_viewport_size({'width':390,'height':844});shot(marta,'mandante-telefono');marta.set_viewport_size({'width':1440,'height':900})
            change=marta.locator('.client-change').filter(has=marta.get_by_role('heading',name='Antepecho más bajo'));change.get_by_role('button',name='Dar mi visto bueno').click();change.get_by_role('button',name='Dar mi visto bueno').click();expect(change.get_by_text('Visto bueno de Marta Vidal')).to_be_visible()
            change=marta.locator('.client-change').filter(has=marta.get_by_role('heading',name='Muro del estar más bajo'));change.get_by_role('button',name='Objetar').click();change.get_by_label('Qué objetas').fill('Nadie me dijo cuánto cuesta');change.get_by_role('button',name='Enviar objeción').click();expect(change.get_by_text('Objetado por Marta Vidal')).to_be_visible()
            pay=marta.locator('.client-payment').first;pay.get_by_role('button',name='Objetar').click();pay.get_by_label('Qué objetas').fill('Falta el alcantarillado');pay.get_by_role('button',name='Enviar objeción').click();expect(pay.get_by_text('Objetado por Marta Vidal')).to_be_visible()
            marta.get_by_role('button',name='Hacer una pregunta').click();marta.get_by_label('Tu pregunta').fill('¿Se alcanza a ingresar antes de marzo?');marta.get_by_role('button',name='Enviar pregunta').click();expect(marta.get_by_role('heading',name='¿Se alcanza')).to_be_visible()
            # The office answers the objection and charges what was delivered.
            expect(sofia.get_by_text('Marta Vidal objetó: Nadie me dijo')).to_be_visible(timeout=15000);sofia.get_by_role('button',name='Responder y volver a presentar').click();sofia.get_by_label('Tu respuesta').fill('No tiene costo: se compensa con el cambio anterior.');sofia.get_by_label('Costo, en pesos').fill('0');sofia.get_by_label('Días de plazo').fill('0');sofia.get_by_role('button',name='Volver a presentar',exact=True).click()
            expect(marta.get_by_text('Sofía Rojas respondió:')).to_be_visible(timeout=15000);change.get_by_role('button',name='Dar mi visto bueno').click();change.get_by_role('button',name='Dar mi visto bueno').click();expect(marta.get_by_role('heading',name='Nada espera tu respuesta')).to_be_visible(timeout=15000)
            sofia.get_by_role('button',name='Presentar un estado de pago').click();sofia.get_by_role('button',name='Presentar',exact=True).click();expect(marta.get_by_text('Cumple con todo lo acordado para este pago.')).to_be_visible(timeout=15000);shot(marta,'mandante-cumple')
            marta.get_by_role('button',name='Dar mi conformidad').click();marta.get_by_role('button',name='Dar mi conformidad').click();marta.get_by_role('button',name='Registrar que lo pagué').click();marta.get_by_role('button',name='Registrar',exact=True).click();expect(marta.get_by_text('Pagado el')).to_be_visible()
            with marta.expect_download() as event:marta.get_by_role('button',name='Informe PDF').click()
            with fitz.open(event.value.path()) as pdf:text=' '.join(''.join(x.get_text() for x in pdf).split())
            assert 'Falta el alcantarillado' in text and 'UF 120' in text and 'huellas del historial coinciden' in text
            if shots:Path(f'{shots}/informe-mandante.pdf').write_bytes(Path(event.value.path()).read_bytes())
            with marta.expect_download(timeout=60000) as event:marta.get_by_role('button',name='Descargar los planos en PDF').first.click()
            with fitz.open(event.value.path()) as pdf:assert len(pdf)>6
            # Ten days later nobody has answered the question, and both sides can read it.
            day=shared_office.today();shared_office.today=shared_client.today=lambda:day+timedelta(days=10)
            expect(marta.get_by_text('La oficina no respondió a tiempo 1 pregunta.')).to_be_visible(timeout=15000);marta.get_by_text('Historial del proyecto').click();expect(marta.get_by_text('Venció sin respuesta')).to_be_visible();shot(marta,'mandante-historial')
            sofia.get_by_role('button',name='Como lo ve el mandante').click();expect(sofia.get_by_role('heading',name='Plan de pagos acordado')).to_be_visible();assert not sofia.get_by_role('button',name='Dar mi visto bueno').count();shot(sofia,'oficina-vista-previa')
            # What belongs to the office stays there.
            marta.goto(base+'/oficina/historial');expect(marta.get_by_role('heading',name='Casa Los Robles')).to_be_visible();assert not marta.get_by_text('Aprobar versión').count() and not marta.get_by_role('link',name='Personas').count()
            sofia.get_by_role('button',name='Lo que preparas').click();shot(sofia,'oficina-mandante');sofia.get_by_role('button',name='Dejar de compartir el proyecto').click()
            expect(marta.get_by_text('no te comparte ningún proyecto')).to_be_visible(timeout=15000)
            assert not errors,errors
            browser.close()
        print('PASS: an office and its client; two changes, an objection answered, payments against what was delivered, an unanswered question, report; desktop and mobile')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
