"""Actual V1/V2 documentary task-plan navigation; no simulated or automatic execution."""
import functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from smoke_portfolio_first_use import activate
from smoke_workspace_v2_local import V1,V2
BUILD=Path(__file__).resolve().parents[1]/'frontend/build'
SCOPE='Alcance y autorización del cambio';SOURCE='Registro vigente de fuentes afectadas';CLOSURE='Cierre de registros afectados'
GATE='Control de metadatos de láminas afectadas';LEDGER='Expediente exacto del cambio';CONTENT='Revisión profesional del contenido afectado'
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] in ('/','/proyectos','/cierre-cambios'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass

def exercise(browser,base,durable):
    context=browser.new_context(viewport={'width':390 if durable else 1440,'height':844 if durable else 900},accept_downloads=True)
    try:
        page=context.new_page();page.set_default_timeout(20000);page.goto(base+'/proyectos')
        if durable:activate(page)
        key=V2 if durable else V1
        def raw():return page.evaluate('(k)=>localStorage.getItem(k)',key)
        def stored():
            value=json.loads(raw());return value['workspace'] if durable else value
        def click(name):page.get_by_role('button',name=name,exact=True).click()
        def create(name,first=False,template='bounded_change'):
            click('Crear primer proyecto' if first else 'Nuevo proyecto');d=page.get_by_role('dialog')
            d.get_by_label('Nombre del proyecto').fill(name);d.get_by_label('Plantilla documental inicial').select_option(template)
            d.get_by_role('button',name='Crear proyecto',exact=True).click()
            page.get_by_role('heading',name=name,exact=True).wait_for()
        create('Proyecto de cambio A',True)
        plan=page.get_by_role('region',name='Plan de trabajo del cambio')
        plan.get_by_text(SCOPE,exact=True).wait_for()
        before=raw()
        # Filtering the checklist must not prevent the plan's read-only exact item focus.
        page.get_by_label('Buscar requisito o responsable').fill('no existe nada así')
        assert page.get_by_role('region',name=SCOPE,exact=True).count()==0
        action=plan.get_by_role('button',name='Ir a completar requisito');action.press('Enter')
        scope=page.get_by_role('region',name=SCOPE,exact=True);expect(scope).to_be_focused()
        assert raw()==before
        click('Ver etapas, límites y decisiones pendientes')
        assert plan.locator('[data-workplan-step]').count()==6
        assert 'no verifica contenido' in plan.locator('[data-workplan-step=title_gate]').text_content()
        click('Ver etapas, límites y decisiones pendientes')
        page.get_by_label('Tu nombre declarado').fill('DEMO coordinador')
        def reviewed(title,data,conditional=False):
            item=page.get_by_role('region',name=title,exact=True)
            item.get_by_role('button',name='Editar requisito').click()
            d=page.get_by_role('dialog');d.get_by_label('Responsable del requisito').fill('DEMO coordinador');d.get_by_label('Revisión esperada').fill('R1');d.get_by_label('Motivo de edición').fill('Alcance declarado')
            d.get_by_role('button',name='Guardar requisito').click();d.wait_for(state='detached')
            if conditional:
                item.get_by_role('button',name='Decidir aplicabilidad').click()
                d=page.get_by_role('dialog');d.get_by_label('Decisión de aplicabilidad').select_option('applicable')
                d.get_by_label('Nombre declarado para esta decisión').fill('DEMO coordinador');d.get_by_label('Justificación de aplicabilidad').fill('Aplica al alcance ficticio')
                d.get_by_role('button',name='Confirmar registro').click();d.wait_for(state='detached')
            item.get_by_label('Adjuntar evidencia '+title).set_input_files({'name':'evidencia.txt','mimeType':'text/plain','buffer':data})
            item.get_by_text('Recibido · sin revisar',exact=True).wait_for()
            item.get_by_role('button',name='Registrar estado').click()
            d=page.get_by_role('dialog');d.get_by_label('Nota o justificación').fill('Revisión documental declarada')
            d.get_by_role('button',name='Confirmar registro').click();item.get_by_text('Revisado documentalmente',exact=True).wait_for()
        reviewed(SCOPE,b'alcance declarado ficticio');plan.get_by_text(SOURCE,exact=True).wait_for()
        reviewed(SOURCE,b'registro actual ficticio')
        plan.get_by_text(CLOSURE,exact=True).wait_for()
        before=raw();plan.get_by_role('button',name='Ir a decisión de aplicabilidad').click()
        item=page.get_by_role('region',name=CLOSURE,exact=True);expect(item).to_be_focused();assert raw()==before
        # Actual human decisions are distinct explicit guarded mutations.
        for title in (CLOSURE,GATE,LEDGER):
            item=page.get_by_role('region',name=title,exact=True);item.get_by_role('button',name='Decidir aplicabilidad').click()
            d=page.get_by_role('dialog');d.get_by_label('Decisión de aplicabilidad').select_option('applicable')
            d.get_by_label('Nombre declarado para esta decisión').fill('DEMO coordinador');d.get_by_label('Justificación de aplicabilidad').fill('Aplica al alcance ficticio')
            d.get_by_role('button',name='Confirmar registro').click();d.wait_for(state='detached')
        action=plan.get_by_role('link',name='Abrir actualizar registros literales');expect(action).to_have_attribute('href','/cierre-cambios')
        before=raw();click('Iniciar sesión de entrega de este proyecto')
        plan.get_by_text('0 archivos en memoria de esta sesión',exact=True).wait_for();assert raw()==before
        action.click();page.get_by_text('Sesión de entrega: Proyecto de cambio A',exact=True).wait_for()
        assert raw()==before
        # Same named session off-route and back; no unrequested API/operation.
        page.get_by_role('link',name='Cartera',exact=True).click()
        plan.get_by_text('0 archivos en memoria de esta sesión',exact=True).wait_for()
        assert raw()==before
        # All prior reviews are human declarations, not receipt verification.
        # Excluding a required combined-ledger input afterwards must still
        # expose incompatible scope; clicking the recommendation stays readonly.
        page.get_by_label('Tu nombre declarado').fill('DEMO coordinador')
        for title in (CLOSURE,GATE,LEDGER):reviewed(title,('Documento ficticio '+title).encode(),conditional=True)
        reviewed(CONTENT,b'Revision profesional ficticia')
        plan.get_by_text('No hay siguiente acción requerida en este plan.',exact=False).wait_for()
        item=page.get_by_role('region',name=CLOSURE,exact=True);item.get_by_role('button',name='Registrar estado').click()
        d=page.get_by_role('dialog');d.get_by_label('Acción documental').select_option('not_applicable')
        d.get_by_label('Justificación de no aplicabilidad').fill('Cambio de alcance ficticio: ya no hay registros afectados')
        d.get_by_role('button',name='Confirmar registro').click();d.wait_for(state='detached')
        plan.get_by_text(LEDGER,exact=True).wait_for();plan.get_by_text('Alcance por comprobar.',exact=False).first.wait_for()
        page.get_by_role('region',name=LEDGER,exact=True).get_by_text('Revisado documentalmente',exact=True).wait_for()
        before=raw();page.get_by_label('Buscar requisito o responsable').fill('no existe nada así')
        plan.get_by_role('button',name='Comprobar alcance del requisito').click()
        expect(page.get_by_role('region',name=LEDGER,exact=True)).to_be_focused();assert raw()==before
        click('Volver a cartera');create('Proyecto de cambio B')
        plan.get_by_text('Sin sesión vigente de este proyecto',exact=True).wait_for()
        click('Volver a cartera')
        page.get_by_role('region',name='Proyecto de cambio A',exact=True).get_by_role('button',name='Abrir proyecto').click()
        plan.get_by_text('Sin sesión vigente de este proyecto',exact=True).wait_for()
        click('Iniciar sesión de entrega de este proyecto');plan.get_by_text('0 archivos en memoria de esta sesión',exact=True).wait_for()
        click('Archivar');d=page.get_by_role('dialog');d.get_by_label('Nombre declarado para esta decisión').fill('DEMO coordinador');d.get_by_label('Motivo de archivo').fill('Archivo de prueba')
        d.get_by_role('button',name='Confirmar archivo').click();d.wait_for(state='detached')
        # An archived project may return to portfolio; explicitly reopen read-only.
        if plan.count()==0:
            button=page.get_by_text('Mostrar proyectos archivados',exact=True)
            if durable:page.get_by_role('button',name='Mostrar proyectos archivados').click()
            else:button.click()
            page.get_by_role('region',name='Proyecto de cambio A',exact=True).get_by_role('button',name='Abrir proyecto').click()
        plan.get_by_text('Proyecto archivado o edición no disponible ahora.',exact=False).wait_for()
        assert plan.get_by_role('link',name='Abrir actualizar registros literales').count()==0
        assert plan.get_by_text('Sin sesión vigente de este proyecto',exact=True).count()==1
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        print(f'PASS: V{2 if durable else 1} exact plan item focus, human review/applicability progression, tool route/no implicit storage, session switch, incompatible reviewed ledger and archive',flush=True)
    finally:context.close()

def run():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=BUILD));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            for durable in (False,True):exercise(browser,f'http://127.0.0.1:{server.server_port}',durable)
            browser.close()
    finally:server.shutdown();thread.join(timeout=5)
if __name__=='__main__':run()
