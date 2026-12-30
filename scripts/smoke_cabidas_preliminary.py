"""Real loopback browser→CIP worker→scenario→PDF, fictional document only.

Build a SEPARATE non-commercial SPA:
  cd frontend && REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL=true BUILD_PATH=build-cabidas npm run build
  cd .. && python scripts/smoke_cabidas_preliminary.py
Do not deploy this experimental build.
"""
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import fitz
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app

BUILD=ROOT/'frontend'/'build-cabidas'


def synthetic_cip(path):
    with fitz.open() as doc:
        page=doc.new_page()
        lines=['CERTIFICADO DE INFORMACIONES PREVIAS','Municipalidad ficticia para ensayo',
               'Rol: 123-45','Comuna: Ficticia','Zona: DEMO',
               'Superficie del terreno: 1.250,50 m2','Altura máxima: 24 m',
               'Coeficiente de constructibilidad: 2,0','Porcentaje de ocupación: 60%']
        for index,line in enumerate(lines):
            page.insert_text((50,60+24*index),line,fontsize=12)
        doc.save(path)


def run():
    assert (BUILD/'index.html').is_file(),'Build the separate experimental SPA first.'
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='cabidas-smoke-static')
    @app.get('/cabidas')
    def frontend():
        return FileResponse(BUILD/'index.html')
    sock=socket.socket();sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
    srv=uvicorn.Server(uvicorn.Config(app,log_level='warning'))
    thread=threading.Thread(target=lambda:srv.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(100):
        if srv.started:break
        time.sleep(.05)
    assert srv.started
    try:
        with tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
            file=Path(tmp)/'cip-ficticio.pdf';synthetic_cip(file)
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
            page.goto(f'http://127.0.0.1:{port}/cabidas')
            page.locator('input[type=file]').set_input_files(str(file))
            with page.expect_response(lambda r:r.url.endswith('/upload/certificate') and r.request.method=='POST',timeout=60000) as res:
                page.get_by_role('button',name='Extraer datos').click()
            assert res.value.status==200,res.value.text()
            assert res.value.json()['certificate_data']['superficie_terreno']==1250.5
            expect(page.get_by_label('Superficie del terreno (m²)')).to_have_value('1250.5')
            for label,value in [('Altura máxima indicada (m)','21'),('Coeficiente de constructibilidad','1.7'),('Ocupación de suelo (%)','55'),('Número de pisos','2'),('Altura supuesta por piso (m)','3.2')]:
                page.get_by_label(label).fill(value)
            page.get_by_role('combobox',name='Uso de escenario').click()
            page.get_by_role('option',name='residencial').click()
            page.get_by_label('Superficie bruta supuesta por vivienda (m²)').fill('40')
            page.get_by_role('checkbox',name='He revisado los datos de origen y los supuestos de este escenario. Entiendo que no es una aprobación.').check()
            with page.expect_response(lambda r:r.url.endswith('/calculate/cabida') and r.request.method=='POST') as res:
                page.get_by_role('button',name='Calcular estimación').click()
            assert res.value.status==200,res.value.text()
            result=res.value.json()
            assert result['compliance_status']=='ESTIMACION_PRELIMINAR'
            assert result['professional_approval'] is False and result['zoning_compliance_verified'] is False
            assert abs(result['max_building_surface']-1250.5*.55*2)<.01,result
            assert result['input_sources']['altura_maxima']=='operator_declared'
            expect(page.get_by_role('heading',name='Estimación preliminar',exact=True)).to_be_visible()
            with page.expect_download(timeout=30000) as dl:
                page.get_by_role('button',name='Descargar estimación PDF').click()
            raw=Path(dl.value.path()).read_bytes()
            with fitz.open(stream=raw,filetype='pdf') as report:
                txt=' '.join(p.get_text() for p in report).lower()
            assert 'preliminar' in txt and '21' in txt and '1,7' in txt.replace('1.7','1,7'),txt
            assert 'aprobado' not in txt,txt
            page.get_by_label('Número de pisos').fill('3')
            expect(page.get_by_role('button',name='Descargar estimación PDF')).to_have_count(0)
            expect(page.get_by_role('button',name='Calcular estimación')).to_be_disabled()
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            browser.close()
            print('PASS: real CIP extraction with Chilean thousands/decimals, explicit overrides/readback, preliminary arithmetic, server-recalculated PDF, stale result removed, mobile.')
    finally:
        srv.should_exit=True;thread.join(timeout=5)

if __name__=='__main__':run()
