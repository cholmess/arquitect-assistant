"""Real browser: a permit file from the certificate to the answer of an acta, resumed after a reload."""
import io,json,os,socket,sys,threading,time,zipfile
from pathlib import Path

import docx
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect,sync_playwright

ROOT=Path(__file__).resolve().parents[1];BUILD=ROOT/'frontend/build'
sys.path.insert(0,str(ROOT/'backend'))
from main import app

app.mount('/static',StaticFiles(directory=BUILD/'static'),name='permit-static')
app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='permit-examples')
app.router.routes=[r for r in app.router.routes if getattr(r,'path',None)!='/']
@app.get('/')
@app.get('/expediente')
@app.get('/desde-plano')
def page_shell():return FileResponse(BUILD/'index.html')

def run():
    shots=os.environ.get('SCREENSHOT_DIR')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
    while not server.started:time.sleep(.05)
    base=f'http://127.0.0.1:{port}'
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            for name,width,height in (('escritorio',1440,900),('telefono',390,844)):
                page=browser.new_context(viewport={'width':width,'height':height},accept_downloads=True,device_scale_factor=2).new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                fits=lambda:page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                def shot(part,full=True):
                    if shots:page.wait_for_timeout(300);page.screenshot(path=f'{shots}/expediente-{part}-{name}.png',full_page=full)
                row=lambda n:page.get_by_role('article',name=f'Observación {n}',exact=True)
                page.goto(base+'/');page.get_by_role('link',name='Expediente',exact=True).click()
                expect(page.get_by_role('heading',name='Expediente municipal')).to_be_visible();assert fits()
                page.get_by_role('button',name='Usar un expediente ficticio').click()
                expect(page.get_by_role('heading',name='Ventana de Dormitorio 2')).to_be_visible(timeout=90000)
                expect(page.get_by_text('Distanciamiento en el deslinde poniente (lado 4-1)')).to_be_visible();assert fits();shot('revision')
                # Nothing changes until it is approved; one move answers the distance and the height plane.
                move=page.get_by_label('Desplazar la casa 1,40 m hacia el oriente');expect(move).to_have_count(2);move.first.check();expect(move.nth(1)).to_be_checked()
                page.get_by_label('Nombrar el recinto').fill('Pasillo')
                page.get_by_role('button',name='Aplicar 2 correcciones').click()
                expect(page.get_by_role('heading',name='Distanciamiento en el deslinde poniente (lado 4-1)')).to_have_count(0,timeout=90000)
                expect(page.get_by_text('ahora se llama «Pasillo»',exact=False)).to_be_visible(timeout=60000)
                page.get_by_role('tab',name='Proyecto').click();expect(page.get_by_label('Retiro izquierdo (m)')).to_have_value('4');expect(page.get_by_label('Altura máxima (m)')).to_have_value('9');assert fits();shot('proyecto')
                page.get_by_role('tab',name='Láminas y documentos').click();expect(page.get_by_role('link',name='Descargar Word')).to_have_count(4);change=page.get_by_role('region',name='Qué cambió');expect(change.get_by_text('Recinto 205 ahora es Pasillo')).to_be_visible();expect(change.get_by_text('A-01 Emplazamiento')).to_be_visible();expect(page.get_by_text('Electricidad',exact=True).first).to_be_visible();assert fits();shot('laminas')
                page.get_by_role('tab',name='Acta de observaciones').click();page.get_by_role('button',name='Usar un acta ficticia').click()
                expect(row(10)).to_be_visible(timeout=30000);expect(row(1).get_by_text('Se puede corregir')).to_be_visible();expect(row(3).get_by_text('Se puede aclarar')).to_be_visible();assert fits();shot('acta')
                row(1).get_by_label('Desplazar la casa 0,50 m hacia el norte').check()
                row(2).get_by_label('Abrir una ventana',exact=False).first.check()
                row(7).get_by_label('Escribir el propietario').fill('Persona Ficticia')
                row(8).get_by_role('button',name='Ya lo tengo, lo adjunto').click()
                page.get_by_role('button',name='Aplicar 3 correcciones y responder').click()
                expect(row(1).get_by_text('Corregida',exact=True)).to_be_visible(timeout=90000);expect(row(2).get_by_text('Corregida',exact=True)).to_be_visible();expect(row(7).get_by_text('Corregida',exact=True)).to_be_visible()
                expect(row(8).get_by_text('Con documento')).to_be_visible();expect(row(4).get_by_text('Pendiente',exact=True)).to_be_visible();expect(page.get_by_text('13-02-2027')).to_be_visible();assert fits();shot('respuesta')
                with page.expect_download() as event:page.get_by_role('button',name='Descargar la respuesta en Word').click()
                blob=Path(event.value.path()).read_bytes();text='\n'.join(q.text for q in docx.Document(io.BytesIO(blob)).paragraphs)
                assert 'Mide 5,00 m y se exigen 5,00 m' in text and 'PENDIENTE' in text
                if shots:(Path(shots)/'respuesta.docx').write_bytes(blob)
                with page.expect_download() as event:page.get_by_role('button',name='Descargar los planos corregidos').click()
                with zipfile.ZipFile(event.value.path()) as z:
                    assert z.testzip() is None;review=json.loads(z.read('expediente/revision.json'))
                    assert review['count']['corregir']==0 and 'expediente/documentos/cuadro-normativo.docx' in z.namelist()
                    listing=docx.Document(io.BytesIO(z.read('expediente/documentos/listado-de-documentos-y-planos.docx'))).tables[1].columns[0].cells
                    drawn=[s['code'] for part in ('expediente','especialidades') for s in json.loads(z.read(part+'/manifest.json'))['sheets']]
                    assert [c.text for c in listing][1:]==drawn and len(drawn)==21,drawn
                page.get_by_role('tab',name='Láminas y documentos').click();expect(page.get_by_text('Nada. Las láminas que descargaste siguen vigentes.')).to_be_visible();page.get_by_role('tab',name='Acta de observaciones').click()
                # Weeks later: the file is still here.
                page.wait_for_timeout(900);page.reload();page.get_by_role('button',name='Continuar').click()
                expect(row(10)).to_be_visible(timeout=90000);page.get_by_role('button',name='Redactar la respuesta').click();expect(row(1).get_by_text('Corregida',exact=True)).to_be_visible(timeout=30000)
                assert fits() and not errors,errors
                page.context.close()
            browser.close()
    finally:server.should_exit=True;thread.join(5)
    print('PASS: permit file browser smoke')

if __name__=='__main__':run()
