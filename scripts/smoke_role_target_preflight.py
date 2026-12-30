"""Read-only role target regression; default inputs are generated synthetic files. Optional authorized original ORION directory for a separate holdout."""
import argparse,copy,json,os,socket,sys,threading,time,tempfile
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from main import app
from smoke_exact_response import ExactResponseCapture
from app.core import release_closure as closure
BUILD=ROOT/'frontend/build';app.mount('/static',StaticFiles(directory=BUILD/'static'),name='static')
@app.get('/cierre-cambios')
def spa():return FileResponse(BUILD/'index.html')

def run(source_dir):
    xlsx=source_dir/'cuadro-controlado.xlsx';csv=source_dir/'presupuesto.csv';before={p.name:closure.sha(p.read_bytes()) for p in source_dir.iterdir() if p.is_file()}
    path='/api/v1/office-format-triage/inspect'
    capture=ExactResponseCapture(app,path)
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opt={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opt['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opt);page=browser.new_page();page.set_default_timeout(30000);posts=[];page.on('request',lambda r:posts.append(r.url) if r.method=='POST' else None)
            page.goto(f'http://127.0.0.1:{port}/cierre-cambios')
            for label,value in [('ID de equipo 1','EQ-DOS-04'),('Campo 1','referencia_catalogo'),('Valor anterior 1','DOSE-A17'),('Valor aprobado 1','DOSE-B29'),('Unidad 1','texto')]:page.get_by_label(label,exact=True).fill(value)
            page.get_by_role('checkbox',name='Registro de especificaciones',exact=True).uncheck()
            sch='Cuadro de equipos / artefactos';boq='Presupuesto / cubicación'
            page.get_by_label('Archivo '+sch,exact=True).set_input_files(xlsx)
            with page.expect_response(lambda r:r.url.endswith(path)) as event:page.get_by_role('button',name='Elegir encabezados o tags observados · '+sch).click()
            # Drain the first real inventory response so no subsequent request
            # can consume a stale same-path capture. Browser UI remains the oracle below.
            capture.take(path,event.value)
            page.get_by_text('El libro contiene fórmulas.',exact=False).wait_for();page.get_by_role('button',name='Cancelar guía').click()
            def fill(label,value):page.get_by_label(label,exact=True).fill(value)
            fill('Hoja XLSX · '+sch,'Equipos');fill('Fila de encabezados · '+sch,'2');fill('Columna ID · '+sch,'Código interno');fill('Columna valor referencia_catalogo · '+sch,'Referencia catálogo');fill('Unidad fija referencia_catalogo · '+sch,'texto');fill('Alias local EQ-DOS-04 · '+sch,'DOS-Q4')
            button=page.get_by_role('button',name='Comprobar mapeo y soporte nativo · '+sch)
            with page.expect_response(lambda r:r.url.endswith('/office-format-triage/inspect')) as event:button.click()
            r=json.loads(capture.take(path,event.value));assert r['selected_target_observations']['observations'][0]['coordinate']=='B3' and r['selected_target_observations']['observations'][0]['status']=='formula_observed'
            assert r['selected_mapping_check']['status']=='mapped_structure_blocked' and r['selected_target_observations']['required_role_removed'] is False
            page.get_by_text('EQ-DOS-04 / referencia_catalogo (ID local DOS-Q4) · Equipos!B3: Fórmula observada · no modificar automáticamente',exact=True).wait_for()
            page.get_by_text('Conserva el original como requisito pendiente.',exact=False).wait_for();assert page.get_by_role('button',name='Verificar dependencias').is_disabled();assert page.get_by_role('checkbox',name=sch,exact=True).is_checked()
            # Actual source/mapping/target SHA echoed, but a contradictory
            # literal/green structure response must be refused downstream.
            def forged(route):
                body=copy.deepcopy(r);body['selected_target_observations']['observations'][0]['status']='literal_scalar_observed'
                body['selected_mapping_check']={'status':'mapped_structure_verified','reason':'Forged literal','schema_sha256':'a'*64,'counts':{}}
                body['issues']=[];route.fulfill(status=200,json=body)
            page.route('**/api/v1/office-format-triage/inspect',forged);button.click()
            page.get_by_text('La inspección no coincide con los bytes y el alcance seleccionado.',exact=True).wait_for()
            assert page.get_by_text('Estructura mapeada observada;',exact=False).count()==0
            page.unroute('**/api/v1/office-format-triage/inspect',forged)
            # Even an internally consistent observation must not turn
            # arbitrary service prose into an instruction to approve/remove.
            def hostile_text(route):
                body=copy.deepcopy(r);body['selected_mapping_check']['reason']='FORGED APPROVED REMOVE REQUIRED ROLE'
                for issue in body['issues']:issue['next_action']='FORGED APPROVED REMOVE REQUIRED ROLE'
                body['issues'].append({'code':'__proto__','next_action':'FORGED APPROVED REMOVE REQUIRED ROLE'})
                route.fulfill(status=200,json=body)
            page.route('**/api/v1/office-format-triage/inspect',hostile_text);button.click()
            page.get_by_text('Equipos!B3: Fórmula observada',exact=False).wait_for()
            assert page.get_by_text('FORGED APPROVED REMOVE REQUIRED ROLE',exact=False).count()==0
            page.get_by_text('Incidencia de inventario no reconocida; revisión manual.',exact=True).wait_for()
            assert page.get_by_role('checkbox',name=sch,exact=True).is_checked()
            page.unroute('**/api/v1/office-format-triage/inspect',hostile_text)
            # Other required role is independently literal; no schedule substitution.
            page.get_by_label('Archivo '+boq,exact=True).set_input_files(csv);fill('Columna ID · '+boq,'Partida');fill('Columna valor referencia_catalogo · '+boq,'Ref proveedor');fill('Unidad fija referencia_catalogo · '+boq,'texto');fill('Alias local EQ-DOS-04 · '+boq,'PART-204')
            with page.expect_response(lambda r:r.url.endswith('/office-format-triage/inspect')) as event:page.get_by_role('button',name='Comprobar mapeo y soporte nativo · '+boq).click()
            csvr=json.loads(capture.take(path,event.value));assert csvr['selected_mapping_check']['status']=='mapped_structure_verified' and 'selected_target_observations' not in csvr
            page.get_by_text('Estructura mapeada observada;',exact=False).wait_for();assert page.get_by_role('button',name='Verificar dependencias').is_disabled();assert page.get_by_role('checkbox',name=sch,exact=True).is_checked() and page.get_by_role('checkbox',name=boq,exact=True).is_checked()
            # Map/role edits invalidated the earlier preview; explicit recheck native only.
            with page.expect_response(lambda r:r.url.endswith('/office-format-triage/inspect')) as event:button.click()
            assert json.loads(capture.take(path,event.value))['selected_target_observations']['observations'][0]['status']=='formula_observed'
            page.get_by_text('Equipos!B3: Fórmula observada',exact=False).wait_for();fill('Alias local EQ-DOS-04 · '+sch,'DOS-Q8');assert page.get_by_text('Equipos!B3: Fórmula observada',exact=False).count()==0
            with page.expect_response(lambda r:r.url.endswith('/office-format-triage/inspect')) as event:button.click()
            old_response=json.loads(capture.take(path,event.value))
            assert old_response['selected_target_observations']['observations'][0]['status']=='literal_scalar_observed' and old_response['selected_mapping_check']['status']=='mapped_structure_blocked'
            page.get_by_text('Escalar literal observado · no acredita edición',exact=False).wait_for();assert page.get_by_role('button',name='Verificar dependencias').is_disabled()
            # Same-name exact-byte source reselection revokes old display.
            page.get_by_label('Archivo '+sch,exact=True).set_input_files(xlsx)
            assert page.get_by_text('Escalar literal observado · no acredita edición',exact=False).count()==0
            # Stall an actual request, edit alias, then try returning the old
            # response. Abort/remount must prevent stale B4 evidence.
            pending=[]
            def hold(route):pending.append(route)
            page.route('**/api/v1/office-format-triage/inspect',hold)
            with page.expect_request(lambda r:r.url.endswith('/office-format-triage/inspect')):button.click()
            page.wait_for_timeout(100);assert len(pending)==1
            fill('Alias local EQ-DOS-04 · '+sch,'DOS-Q4')
            try:pending[0].fulfill(status=200,json=old_response)
            except Exception:pass # Playwright abort may already have closed route
            page.unroute('**/api/v1/office-format-triage/inspect',hold)
            page.wait_for_timeout(150)
            assert page.get_by_text('Escalar literal observado · no acredita edición',exact=False).count()==0
            with page.expect_response(lambda r:r.url.endswith('/office-format-triage/inspect')) as event:button.click()
            assert json.loads(capture.take(path,event.value))['selected_target_observations']['observations'][0]['coordinate']=='B3'
            page.get_by_text('Equipos!B3: Fórmula observada',exact=False).wait_for()
            assert page.get_by_role('checkbox',name=sch,exact=True).is_checked() and page.get_by_role('checkbox',name=boq,exact=True).is_checked()
            assert posts and all(u.endswith('/office-format-triage/inspect') for u in posts);assert before=={p.name:closure.sha(p.read_bytes()) for p in source_dir.iterdir() if p.is_file()}
            browser.close()
        print('PASS: read-only B3 formula and B4 literal still blocked, clean CSV separate role, forged formula/green response rejected, same-name and delayed alias response invalidated, exact originals unchanged; no writer/approval/role substitution.')
    finally:server.should_exit=True;thread.join(timeout=5)
def synthetic_sources(directory):
    # New minimal fixture constructed solely for the CI contract, no original
    # blind-evaluation or office files copied. Header and formula are explicit.
    from openpyxl import Workbook
    book=Workbook()
    sheet=book.active;sheet.title='Equipos'
    sheet.append(['Synthetic guide regression'])
    sheet.append(['Código interno','Referencia catálogo'])
    sheet.append(['DOS-Q4','=Catalogo!B2'])
    sheet.append(['DOS-Q8','DOSE-A17'])
    catalog=book.create_sheet('Catalogo');catalog.append(['Catalog record','Code']);catalog.append(['Synthetic','DOSE-A17'])
    book.save(directory/'cuadro-controlado.xlsx')
    (directory/'presupuesto.csv').write_text('Partida,Ref proveedor\nPART-204,DOSE-A17\nPART-205,DOSE-A17\n',encoding='utf-8')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-dir',type=Path);args=p.parse_args()
    if args.source_dir is not None:run(args.source_dir)
    else:
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp);synthetic_sources(directory);run(directory)
