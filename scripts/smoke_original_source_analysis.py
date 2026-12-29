"""Real local browser smoke, synthetic owner-invalid DXF. Requires built frontend and Chromium."""
import io,json,os,socket,sys,tempfile,threading,time,zipfile
from pathlib import Path
import ezdxf
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app
from app.core.cad_base import read_document

def run():
    build=ROOT/'frontend'/'build'
    app.mount('/static',StaticFiles(directory=build/'static'))
    @app.get('/cad-anotaciones')
    def frontend():return FileResponse(build/'index.html')
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as td,sync_playwright() as p:
            d=ezdxf.new('R2018');d.units=4;d.layers.new('LABELS')
            d.objects.new_entity('IDBUFFER',dxfattribs={'owner':'0'})
            d.modelspace().add_text('Source anchor',dxfattribs={'insert':(100,50),'height':2,'layer':'LABELS','extrusion':(0,0,-1)})
            handles=[d.modelspace().add_line((0,0),end).dxf.handle for end in [(100,0),(0,50)]]
            path=Path(td)/'base.dxf';d.saveas(path);source=path.read_bytes()
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'))
            page=browser.new_page(accept_downloads=True)
            page.goto(f'http://127.0.0.1:{port}/cad-anotaciones')
            page.get_by_label('DXF para anclajes de texto').set_input_files(str(path))
            page.get_by_role('button',name='Inspeccionar textos y unidades').click()
            page.get_by_text('DXF requiere reparación',exact=False).wait_for()
            page.get_by_role('button',name='Analizar original sin normalizar (opcional)').click()
            page.get_by_text('Solo lectura original. No repara',exact=False).wait_for()
            assert page.get_by_role('button',name='Extraer puntos de texto explícitos').count()==0
            page.get_by_role('checkbox',name='Confirmo solo lectura',exact=False).check()
            page.get_by_role('checkbox',name='Calibrar escala',exact=False).check()
            page.get_by_role('combobox',name='Capa de líneas de control').click();page.get_by_role('option',name='0 (2)',exact=True).click()
            page.get_by_role('button',name='Listar líneas de referencia').click()
            page.get_by_text('2 líneas planas',exact=False).wait_for()
            for i,(handle,length) in enumerate(zip(handles,['2.54','1.27']),1):
                page.get_by_label(f'Handle de referencia {i}').fill(handle)
                page.get_by_label(f'Longitud real {i} (m)').fill(length)
                page.get_by_label(f'Evidencia de longitud {i}').fill(f'Independent fixture length {i}')
            page.get_by_role('button',name='Comprobar dos referencias de escala').click()
            page.get_by_text('0.0254000 m por unidad cruda').wait_for()
            page.get_by_role('checkbox',name='Confirmo ambas longitudes',exact=False).check()
            page.get_by_role('combobox',name='Capa de anotaciones de referencia').click();page.get_by_role('option',name='LABELS (1 textos)').click()
            page.get_by_role('checkbox',name='Confirmo unidad real',exact=False).check()
            page.get_by_role('button',name='Extraer puntos de texto explícitos').click()
            page.get_by_text('1 puntos de texto',exact=False).wait_for()
            page.get_by_role('checkbox',name='Source anchor',exact=False).check()
            page.get_by_role('button',name='Usar marcador ilustrativo').click()
            page.get_by_label('Fuente de decisión de overlay').fill('Explicit test marker')
            page.get_by_label('Offset X (m)').fill('0.254')
            page.get_by_role('button',name='Proponer símbolos separados').click()
            page.get_by_text('1 posiciones documentales',exact=False).wait_for()
            page.get_by_role('checkbox',name='Confirmo referencias y posiciones explícitas',exact=False).check()
            with page.expect_download() as dl:
                page.get_by_role('button',name='Exportar overlay separado y original').click()
            with zipfile.ZipFile(dl.value.path()) as z:
                assert z.read('original/base.dxf')==source
                assert not any(n.startswith('normalizado/') for n in z.namelist())
                overlay=read_document(z.read('overlays/electricidad.dxf'))
                assert tuple(overlay.modelspace().query('INSERT')[0].dxf.insert)[:2]==(-90.,50.)
                report=json.loads(z.read('overlay-review.json'))['proposal']['source_analysis']
                assert len(report['metadata_warnings'])==1
            page.get_by_role('checkbox',name='Confirmo solo lectura',exact=False).uncheck()
            assert page.get_by_role('button',name='Exportar overlay separado y original').count()==0
            browser.close()
            print('PASS: strict refusal, opt-in report, calibration/annotation confirmations, original bytes, negative-extrusion raw WCS overlay and revocation')
    finally:
        server.should_exit=True;thread.join(timeout=10)

if __name__=='__main__':run()
