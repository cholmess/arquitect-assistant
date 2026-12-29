"""Browser smoke for real API + built UI using synthetic IFC products; local only."""
import io,json,os,socket,sys,tempfile,threading,time,zipfile
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend'/'tests')]
from main import app
from test_ifc_products import fixture,g

BUILD=ROOT/'frontend'/'build'
app.mount('/static',StaticFiles(directory=BUILD/'static'),name='smoke-product-static')

@app.get('/productos-ifc')
def frontend():return FileResponse(BUILD/'index.html')

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level='warning'))
    worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);worker.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as temp,sync_playwright() as p:
            path=Path(temp)/'synthetic.ifc';path.write_bytes(fixture())
            options={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options)
            page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
            page.goto(f'http://127.0.0.1:{port}/productos-ifc')
            page.get_by_label('IFC de productos').set_input_files(str(path))
            page.get_by_role('button',name='Extraer registro de productos').click()
            page.get_by_text('2 productos · IFC4',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='He revisado el alcance y quiero exportar las tablas editables y evidencia.').check()
            with page.expect_download(timeout=20000) as dl:
                page.get_by_role('button',name='Descargar producto, dimensiones, relaciones y cantidades existentes (CSV + JSON)').click()
            with zipfile.ZipFile(dl.value.path()) as z:
                r=json.loads(z.read('product-register.json'))
                assert r['coverage']['products']==2 and r['coverage']['length_facts']==4
                assert 'type-groups.csv' in z.namelist()
            page.get_by_label('Buscar nombre, tipo, recinto, nivel o GUID').fill('IfcDoor')
            page.get_by_role('button',name='Seleccionar todos los resultados con GUID único').click()
            page.get_by_role('button',name='Marcador ilustrativo (no técnico)').click()
            page.get_by_role('button',name='Asignar símbolo a selección (1)').click()
            page.get_by_label('Nivel documental para Nivel 01').fill('N1')
            page.get_by_role('checkbox',name='Confirmo coordenadas comunes, niveles y biblioteca documental (no ingeniería).').check()
            page.get_by_role('button',name='Revisar propuesta de símbolos').click()
            page.get_by_text('1 propuestas / 1 seleccionadas',exact=True).wait_for(timeout=15000)
            page.get_by_role('checkbox',name='Confirmo estas propuestas documentales; validaré el resultado en CAD/BIM.').check()
            with page.expect_download(timeout=20000) as dl:
                page.get_by_role('button',name='Exportar contrato trazable').click()
            with zipfile.ZipFile(dl.value.path()) as z:
                spec=json.loads(z.read('overlay-contract.json'));review=json.loads(z.read('overlay-review.json'))
                assert spec['source_bindings']=={'synthetic.ifc':r['source_sha256']}
                assert len(spec['operations'])==1 and review['provenance'][0]['guid']==g(6)
                assert review['provenance'][0]['rotation_evidence']['mode']=='source_upright'
            browser.close()
            print('PASS: actual IFC product register, editable CSV, explicit symbol assignment and source-bound overlay ZIP')
    finally:
        server.should_exit=True;worker.join(timeout=8)
if __name__=='__main__':run()
