"""Browser smoke: compare synthetic product revisions against actual local API."""
import json,os,socket,sys,tempfile,threading,time,zipfile
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend'/'tests')]
from main import app
from smoke_exact_response import ExactResponseCapture
from test_ifc_products import fixture,g
from test_ifc_product_delta import edit
from app.core.cad_revision import proposal_id

BUILD=ROOT/'frontend'/'build'
app.mount('/static',StaticFiles(directory=BUILD/'static'),name='smoke-delta-static')
@app.get('/productos-ifc-revision')
def frontend():return FileResponse(BUILD/'index.html')

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/ifc-product-delta/closure-draft')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'))
    worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);worker.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as temp,sync_playwright() as p:
            a=Path(temp)/'A.ifc';b=Path(temp)/'B.ifc';old=fixture();a.write_bytes(old);b.write_bytes(edit(old))
            options={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options)
            page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
            page.goto(f'http://127.0.0.1:{port}/productos-ifc-revision')
            page.get_by_label('IFC anterior de productos').set_input_files(str(a))
            page.get_by_label('IFC actual de productos').set_input_files(str(b))
            page.get_by_role('checkbox',name='Confirmo mismo marco de coordenadas; comparar también orígenes y giros válidos.').check()
            page.get_by_role('button',name='Comparar registros de productos').click()
            page.get_by_text('4 hechos con diferencias detectadas',exact=True).wait_for(timeout=20000)
            page.get_by_role('button',name='Ver evidencia').click()
            page.get_by_text('origin_m · explicit_local_origin_changed',exact=True).wait_for(timeout=10000)
            page.get_by_role('checkbox',name='He revisado el alcance y quiero exportar las diferencias y pendientes, sin asumir aprobación.').check()
            with page.expect_download(timeout=20000) as dl:
                page.get_by_role('button',name='Exportar historial de productos (CSV + evidencia JSON)').click()
            with zipfile.ZipFile(dl.value.path()) as z:
                report=json.loads(z.read('product-revision-review.json'))
                row=next(x for x in report['products'] if x['guid']==g(6))
                assert report['changed_facts']==4 and len(row['changes'])==4 and report['common_coordinates_confirmed']
                assert 'change-ledger.csv' in z.namelist() and 'unresolved-evidence.csv' in z.namelist()
            width=page.get_by_text('occurrence/attribute//OverallWidth · explicit_length_value_changed',exact=True)
            width.locator('..').get_by_role('button',name='Mapear al cierre').click()
            page.get_by_label('ID canónico de equipo').fill('EQ-01')
            page.get_by_label('Campo canónico documental').fill('width')
            page.get_by_role('combobox',name='Unidad documental').click()
            page.get_by_role('option',name='mm',exact=True).click()
            page.get_by_label('Texto anterior de celda (opcional)').fill('900.00')
            page.get_by_label('Texto nuevo de celda (opcional)').fill('1000.00')
            page.get_by_role('checkbox',name='Cuadro de equipos').check()
            page.get_by_role('checkbox',name='Presupuesto / cubicación').check()
            page.get_by_role('checkbox',name='Registro de especificaciones').check()
            page.get_by_role('checkbox',name='Confirmo este mapeo entre el dato IFC y el campo documental, incluida su representación textual (no aprobación técnica).').check()
            with page.expect_response(lambda r:r.url.endswith('/closure-draft') and r.request.method=='POST') as draft_response:
                page.get_by_role('button',name='Verificar borrador contra ambas fuentes IFC').click()
            page.get_by_text('Borrador verificado contra los dos IFC; sin aprobación.',exact=True).wait_for(timeout=30000)
            with page.expect_download(timeout=20000) as dl:
                page.get_by_role('button',name='Descargar borrador JSON para Cierre de cambios').click()
            raw=Path(dl.value.path()).read_bytes(); assert raw==capture.take('/api/v1/ifc-product-delta/closure-draft',draft_response.value)
            envelope=json.loads(raw)
            assert envelope['evidence_sha256']==proposal_id({k:v for k,v in envelope.items() if k!='evidence_sha256'})
            assert not envelope['contract']['approved'] and envelope['mappings']=={}
            assert envelope['contract']['changes']==[{'id':'EQ-01','field':'width','old':'900.00','new':'1000.00','unit':'mm','required_roles':['boq','schedule','spec_register']}]
            assert envelope['evidence']['comparison_sha256']==report['confirmation_sha256']
            page.get_by_label('Campo canónico documental').fill('new-width')
            assert page.get_by_role('button',name='Descargar borrador JSON para Cierre de cambios').count()==0
            browser.close()
            print('PASS: actual IFC product revision review, ledger ZIP, mapped unapproved closure JSON, equivalent cell format and stale selection invalidation')
    finally:
        server.should_exit=True;worker.join(timeout=8)
if __name__=='__main__':run()
