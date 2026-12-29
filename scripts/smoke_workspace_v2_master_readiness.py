"""Actual V2 master/project coordination reporting on two synthetic projects."""
import functools,hashlib,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
V1='arquitect-assistant:project-workspace:v1';V2='arquitect-assistant:project-workspace:v2'
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False)
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ('/','/proyectos'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass

def run():
    raw=json.loads((ROOT/'backend/tests/fixtures/workspace_extensions_v2.json').read_text())['portableJson']
    fixture=json.loads(raw);body={k:v for k,v in fixture.items() if k!='sha256'};body['workspace']['selectedId']=None
    starting=canonical({**body,'sha256':hashlib.sha256(canonical(body).encode()).hexdigest()})
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(ROOT/'frontend/build')))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            context=browser.new_context(viewport={'width':1440,'height':1000},accept_downloads=True)
            # Fixed synthetic cutoff after both declared contractual dates, no
            # production clock or date mutation; actual UI uses local civil day.
            context.add_init_script("""(()=>{const D=Date,c='2027-03-01T12:00:00.000Z';globalThis.Date=class extends D{constructor(...a){super(...(a.length?a:[c]));}static now(){return D.parse(c);}}})()""")
            page=context.new_page();page.goto(f'http://127.0.0.1:{server.server_port}/proyectos')
            page.evaluate('([k,raw])=>localStorage.setItem(k,raw)',[V2,starting]);page.reload()
            panel=page.get_by_role('region',name='Coordinación documental V2 del portafolio')
            panel.get_by_text('2 proyectos activos incluidos',exact=False).wait_for(timeout=15000)
            panel.get_by_text('Proyecto Ñ antiguo',exact=True).wait_for()
            panel.get_by_text('Local Ñ nuevo',exact=True).wait_for()
            assert panel.get_by_text('Referencia externa',exact=True).count()==0
            assert panel.get_by_text('Hito emisión ñ · Aceptación externa declarada vigente',exact=True).count()==1
            assert panel.get_by_text('0/2 preparados respecto del grafo · 2 bloqueados',exact=False).count()==1
            assert page.evaluate('(k)=>localStorage.getItem(k)',V2)==starting
            with page.expect_download() as event:panel.get_by_role('button',name='Exportar coordinación V2 HTML').click()
            report=Path(event.value.path()).read_text()
            assert 'No forman parte del porcentaje' in report and 'Local Ñ nuevo' in report and 'Proyecto Ñ antiguo' in report
            assert page.evaluate('(k)=>localStorage.getItem(k)',V2)==starting and page.evaluate('(k)=>localStorage.getItem(k)',V1) is None
            # Direct graph root-blocker link opens exact project and dependency card.
            action=panel.get_by_role('button',name='Abrir Dependencias · Local Ñ nuevo · Planos del proyecto')
            action.click();page.get_by_role('heading',name='Local Ñ nuevo',exact=True).wait_for()
            page.get_by_text('Preparación vigente: 0/2 documentos vinculados',exact=True).wait_for()
            page.wait_for_function("document.activeElement?.id==='dependency-item-ex_plans'")
            after_nav=json.loads(page.evaluate('(k)=>localStorage.getItem(k)',V2))
            assert after_nav['workspace']['projects']==body['workspace']['projects'] and after_nav['extensions']==body['extensions']
            # Revoke actual old milestone acceptance with new evidence on
            # the current submitted checklist item; no fabricated decision.
            page.get_by_role('button',name='Volver a cartera').click()
            page.get_by_role('region',name='Proyecto Ñ antiguo',exact=True).get_by_role('button',name='Abrir proyecto').click()
            page.get_by_label('Tu nombre declarado').fill('Ana')
            item=page.get_by_role('region',name='Registro de documentos y láminas')
            item.get_by_label('Adjuntar evidencia Registro de documentos y láminas').set_input_files({'name':'registro-nuevo.csv','mimeType':'text/csv','buffer':b'new synthetic register'})
            item.get_by_text('Recibido · sin revisar',exact=True).wait_for()
            page.get_by_role('button',name='Volver a cartera').click()
            panel=page.get_by_role('region',name='Coordinación documental V2 del portafolio')
            panel.get_by_text('Hito emisión ñ · No preparado documentalmente · Declaraciones históricas desactualizadas · Fecha vencida sin presentación vigente',exact=True).wait_for()
            assert panel.get_by_text('Hito emisión ñ · Aceptación externa declarada vigente',exact=True).count()==0
            amended=page.evaluate('(k)=>localStorage.getItem(k)',V2)
            with page.expect_download() as event:panel.get_by_role('button',name='Exportar coordinación V2 HTML').click()
            assert 'Fecha vencida sin presentación vigente' in Path(event.value.path()).read_text()
            assert page.evaluate('(k)=>localStorage.getItem(k)',V2)==amended
            # Exact milestone focus and scoped project report.
            panel.get_by_role('button',name='Abrir Hitos contractuales · Proyecto Ñ antiguo · Hito emisión ñ').click()
            page.get_by_text('Hito emisión ñ · detalle',exact=True).wait_for()
            page.get_by_text('Referencias anteriores desactualizadas:',exact=False).first.wait_for()
            page.get_by_role('button',name='Tablero, calendario e informes').click()
            scoped=page.get_by_role('region',name='Coordinación documental V2 del proyecto');scoped.get_by_text('1 proyecto activo incluido',exact=False).wait_for()
            assert scoped.get_by_text('Local Ñ nuevo',exact=True).count()==0
            # Archive one project: no readiness/action leakage to master.
            page.get_by_role('button',name='Volver a cartera').click()
            page.get_by_role('region',name='Local Ñ nuevo',exact=True).get_by_role('button',name='Archivar',exact=True).click()
            d=page.get_by_role('dialog');d.get_by_label('Nombre declarado para esta decisión').fill('Ana');d.get_by_label('Motivo de archivo').fill('Fuera de cartera activa');d.get_by_role('button',name='Confirmar archivo').click()
            panel=page.get_by_role('region',name='Coordinación documental V2 del portafolio')
            panel.get_by_text('1 proyecto activo incluido · 1 archivado excluido',exact=False).wait_for()
            assert panel.get_by_text('Local Ñ nuevo',exact=True).count()==0
            assert panel.get_by_role('button',name='Abrir Dependencias · Local Ñ nuevo · Planos del proyecto').count()==0
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
            if os.environ.get('V2_MASTER_SCREENSHOT'):page.screenshot(path=os.environ['V2_MASTER_SCREENSHOT'],full_page=True)
            before=page.evaluate('(k)=>localStorage.getItem(k)',V2)
            panel.get_by_text('1 proyecto activo incluido',exact=False).wait_for()
            assert page.evaluate('(k)=>localStorage.getItem(k)',V2)==before
            # A raw external change makes old observed readiness unavailable.
            other=context.new_page();other.goto(page.url);other.evaluate('([k,raw])=>localStorage.setItem(k,raw+" ")',[V2,before])
            panel.get_by_text('No se muestran métricas ni exportación de una copia desactualizada.',exact=False).wait_for()
            assert panel.get_by_role('button',name='Exportar coordinación V2 HTML').is_disabled()
            assert panel.get_by_text('Próximas acciones',exact=True).count()==0
            browser.close()
            print('PASS: actual two-project V2 master/project readiness, stale upstream graph, revoked milestone/current dates, exact action focus, archived exclusion, no report/export mutation, 390px')
    finally:server.shutdown();worker.join(timeout=5)
if __name__=='__main__':run()
