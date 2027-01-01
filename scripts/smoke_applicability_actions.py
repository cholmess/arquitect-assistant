"""Actual checklist applicability decisions and project/portfolio navigation; V1 desktop and V2 mobile."""
import functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from smoke_workspace_v2_local import Handler,V1,V2

ROOT=Path(__file__).resolve().parents[1]
FIRST='Expediente exacto del cambio'
SECOND='Cierre de registros afectados'
SCOPE='Alcance y autorización del cambio'

def exercise(browser,base,durable):
    context=browser.new_context(viewport={'width':390 if durable else 1440,'height':844 if durable else 1000},accept_downloads=True)
    page=context.new_page();page.goto(base);page.set_default_timeout(20000)
    def click(name,role='button'):page.get_by_role(role,name=name,exact=True).click()
    def create(name,first=False):
        click('Crear primer proyecto' if first else 'Nuevo proyecto')
        d=page.get_by_role('dialog');d.get_by_label('Nombre del proyecto').fill(name)
        d.get_by_label('Plantilla documental inicial').select_option('bounded_change')
        d.get_by_role('button',name='Crear proyecto',exact=True).click()
        page.get_by_role('heading',name=name,exact=True).wait_for()
    def add_evidence(title,data):
        page.get_by_label('Tu nombre declarado').fill('DEMO coordinador')
        item=page.get_by_role('region',name=title,exact=True)
        item.get_by_role('button',name='Editar requisito').click()
        d=page.get_by_role('dialog');d.get_by_label('Responsable del requisito').fill('DEMO responsable')
        d.get_by_label('Revisión esperada').fill('R1');d.get_by_label('Fecha objetivo del requisito').fill('2027-01-05')
        d.get_by_label('Motivo de edición').fill('Alcance y revisión ficticios')
        d.get_by_role('button',name='Guardar requisito').click()
        item.get_by_label('Adjuntar evidencia '+title).set_input_files({'name':'recibido.txt','mimeType':'text/plain','buffer':data})
        item.get_by_text('Recibido · sin revisar',exact=True).wait_for()
        item.get_by_text('Aplicabilidad por confirmar',exact=True).wait_for()
    create('Proyecto A ficticio',True);add_evidence(FIRST,b'A1');add_evidence(SECOND,b'A2')
    click('Volver a cartera');create('Proyecto B ficticio')
    click('Volver a cartera')
    if durable:
        legacy=page.evaluate('(k)=>localStorage.getItem(k)',V1)
        click('Activar cartera v2 local')
        d=page.get_by_role('dialog');d.get_by_label('Nombre declarado para migración').fill('DEMO coordinador')
        d.get_by_role('button',name='Preparar migración y respaldo').click()
        d.get_by_text('2 proyectos y 0 registros de extensión preparados.',exact=True).wait_for(timeout=20000)
        with page.expect_download():d.get_by_role('button',name='Descargar respaldo completo v1 y sesión').click()
        d.get_by_role('checkbox',name='Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.').check()
        d.get_by_role('button',name='Activar v2 sin modificar v1').click()
        page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for(timeout=20000)
        assert page.evaluate('(k)=>localStorage.getItem(k)',V1)==legacy
    key=V2 if durable else V1
    def state():
        raw=json.loads(page.evaluate('(k)=>localStorage.getItem(k)',key))
        return raw['workspace'] if durable else raw
    def project(name):return next(d for d in state()['projects'] if d['project']['name']==name)
    def get_item(name,id):return next(i for i in project(name)['items'] if i['id']==id)
    all_before=state()['projects']
    # Portfolio link selects the specific named project and pending filter,
    # not a decision or scope mutation on its requirements.
    page.get_by_text('Informe de la cartera',exact=True).click()
    click('Abrir decisiones de aplicabilidad pendientes de Proyecto A ficticio')
    page.get_by_role('heading',name='Proyecto A ficticio',exact=True).wait_for()
    page.get_by_text('Mostrando requisitos con aplicabilidad pendiente, primero los que tienen evidencia vigente.',exact=False).wait_for()
    assert page.get_by_role('region',name=SCOPE,exact=True).count()==0
    assert state()['projects']==all_before
    assert page.get_by_role('region',name=FIRST,exact=True).bounding_box()['y']<page.get_by_role('region',name='Control de metadatos de láminas afectadas',exact=True).bounding_box()['y']
    # Normal Checklist tab must exit the project-specific drill-down, not
    # leave hidden nonconditional requirements behind on the mounted view.
    click('Checklist y evidencias')
    expect(page.get_by_role('region',name=SCOPE,exact=True)).to_have_count(1)
    assert state()['projects']==all_before
    # The report/calendar have the same derived count; direct report action
    # returns to the checklist filter instead of allowing a status edit there.
    click('Tablero, calendario e informes');page.get_by_text('Aplicabilidad pendiente: 3 requeridos · 0 opcionales.',exact=False).wait_for()
    click('Kanban','tab');assert page.get_by_text('Acción documental: Confirmar aplicabilidad con responsable o justificar N/A',exact=True).count()>=3
    click('Calendario','tab');page.get_by_text('Calendario de hitos y entregables',exact=True).wait_for()
    due=page.get_by_role('row').filter(has_text=FIRST)
    assert due.get_by_text('Aplicabilidad pendiente',exact=True).count()==1
    assert due.get_by_text('DEMO responsable',exact=True).count()==1 and due.get_by_text('Rev. R1',exact=True).count()==1
    click('Abrir decisiones pendientes en checklist')
    page.get_by_text('Mostrando requisitos con aplicabilidad pendiente',exact=False).wait_for()
    assert state()['projects']==all_before
    def decide(title,choice,reason):
        item=page.get_by_role('region',name=title,exact=True)
        item.get_by_role('button',name='Decidir aplicabilidad').click()
        d=page.get_by_role('dialog')
        decision=d.get_by_label('Decisión de aplicabilidad')
        expect(decision).to_have_value('')
        expect(d.get_by_role('button',name='Confirmar registro')).to_be_disabled()
        d.get_by_label('Nombre declarado para esta decisión').fill('DEMO coordinador')
        decision.select_option(choice)
        expect(d.get_by_role('button',name='Confirmar registro')).to_be_disabled()
        d.get_by_label('Justificación de aplicabilidad' if choice=='applicable' else 'Justificación de no aplicabilidad').fill(reason)
        d.get_by_role('button',name='Confirmar registro').click()
        d.wait_for(state='detached')
        expect(item).to_have_count(0)
    # Cancel is explicitly a no-op.
    first=page.get_by_role('region',name=FIRST,exact=True)
    first.get_by_role('button',name='Decidir aplicabilidad').click()
    d=page.get_by_role('dialog');expect(d.get_by_label('Decisión de aplicabilidad')).to_have_value('')
    d.get_by_role('button',name='Cancelar').click();assert state()['projects']==all_before
    old=get_item('Proyecto A ficticio','change_dossier')
    old_other=get_item('Proyecto A ficticio','tabular_closure')
    decide(FIRST,'applicable','Corresponde al alcance documental ficticio declarado')
    after=get_item('Proyecto A ficticio','change_dossier')
    assert after['status']=='received' and after['evidence']==old['evidence'] and after['review'] is None and after['submission'] is None and after['applicabilityDecision']['reason']
    decide(SECOND,'not_applicable','Se excluye expresamente del alcance documental ficticio vigente')
    after_na=get_item('Proyecto A ficticio','tabular_closure')
    assert after_na['status']=='not_applicable' and after_na['evidence']==old_other['evidence'] and after_na['review'] is None and after_na['submission'] is None and after_na['na']['reason']
    a=project('Proyecto A ficticio');assert len(a['history'])==len(all_before[0]['history'])+2
    assert project('Proyecto B ficticio')==next(d for d in all_before if d['project']['name']=='Proyecto B ficticio')
    click('Quitar filtro');page.get_by_role('region',name=FIRST,exact=True).get_by_text('Recibido · sin revisar',exact=True).wait_for()
    assert page.get_by_role('region',name=SECOND,exact=True).get_by_text('No aplica · justificado',exact=True).count()==1
    click('Tablero, calendario e informes')
    page.get_by_text('Aplicabilidad pendiente: 1 requeridos · 0 opcionales.',exact=False).wait_for()
    # Existing derived review denominator reflects only the explicit N/A;
    # the received item remains not reviewed and progress is still zero.
    page.get_by_text('0%',exact=True).first.wait_for()
    click('Volver a cartera')
    page.get_by_text('Informe de la cartera',exact=True).click()
    click('Abrir decisiones de aplicabilidad pendientes de Proyecto B ficticio')
    page.get_by_role('heading',name='Proyecto B ficticio',exact=True).wait_for()
    assert project('Proyecto A ficticio')==a
    assert page.get_by_text('Mostrando requisitos con aplicabilidad pendiente',exact=False).count()==1
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    # Actual second-tab mutation while a pending decision dialog is open.
    # No status/actor/evidence edit may enter the stale selected project.
    target=page.get_by_role('region',name=FIRST,exact=True)
    target.get_by_role('button',name='Decidir aplicabilidad').click()
    d=page.get_by_role('dialog')
    d.get_by_label('Nombre declarado para esta decisión').fill('DEMO stale operator')
    d.get_by_label('Decisión de aplicabilidad').select_option('applicable')
    d.get_by_label('Justificación de aplicabilidad').fill('Stale decision must not be recorded')
    expect(d.get_by_role('button',name='Confirmar registro')).to_be_enabled()
    before_conflict=project('Proyecto B ficticio')
    other=context.new_page();other.goto(base);other.get_by_role('heading',name='Proyecto B ficticio',exact=True).wait_for()
    other.get_by_role('button',name='Volver a cartera',exact=True).click()
    other.get_by_role('button',name='Nuevo proyecto',exact=True).click()
    o=other.get_by_role('dialog');o.get_by_label('Nombre del proyecto').fill('Proyecto C ficticio')
    o.get_by_role('button',name='Crear proyecto',exact=True).click()
    other.get_by_role('heading',name='Proyecto C ficticio',exact=True).wait_for()
    expect(d.get_by_role('button',name='Confirmar registro')).to_be_disabled()
    d.get_by_text('La copia actual no admite cambios.',exact=False).wait_for()
    d.get_by_role('button',name='Cancelar').click()
    expect(target.get_by_role('button',name='Decidir aplicabilidad')).to_be_disabled()
    assert project('Proyecto B ficticio')==before_conflict
    other.close()
    if durable:assert page.evaluate('(k)=>localStorage.getItem(k)',V1)==legacy
    print(('V2 mobile' if durable else 'V1 desktop')+': exact project/portfolio filter, cancel no mutation, explicit aplica/N/A evidence preserved, no review/submission, denominator and project isolation PASS')
    context.close()

def run():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(ROOT/'frontend/build')))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            for durable in (False,True):exercise(browser,f'http://127.0.0.1:{server.server_port}/proyectos',durable)
            browser.close()
    finally:server.shutdown();thread.join(timeout=5)
if __name__=='__main__':run()
