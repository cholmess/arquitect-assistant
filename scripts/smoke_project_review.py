"""Real local API/frontend browser flow for internal QA console; synthetic IFC.
Run after npm run build, with Playwright and Chromium installed.
"""
import os,sys,time,threading,socket,tempfile,json,zipfile
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));sys.path.insert(0,str(ROOT/'backend'/'tests'))
from main import app
from test_anchor_drafting import room_source,ruleset,LEVELS
from app.core.anchor_drafting import catalog,schedule_to_rules
from app.api.plan_compiler import schedule_export
BUILD=ROOT/'frontend'/'build';app.mount('/static',StaticFiles(directory=BUILD/'static'),name='smoke-static-review');app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='smoke-examples-review')
@app.get('/revision-proyecto')
def frontend():return FileResponse(BUILD/'index.html')

def synthetic():
    blob=room_source();c=catalog('a.ifc',blob,LEVELS);a=c['anchors'][0];r=ruleset(c)
    rows=('level,room,discipline,symbol,template,quantity,source_ref\n'+a['level']+','+a['guid']+',electricidad,SYM,T,1,Explicit\n'+a['level']+',missing,electricidad,SYM,T,1,Explicit\n').encode()
    t={'project':'Proyecto de ensayo QA','revision':'A','scale':100,'paper':'A3','symbols':{'SYM':next(iter(r['symbols'].values()))},'templates':{'T':[{'offset_m':[0,0],'rotation_deg':0}]}}
    p=schedule_to_rules(c,rows,t);return schedule_export('a.ifc',blob,LEVELS,rows,t,p['confirmation_sha256'])

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];srv=uvicorn.Server(uvicorn.Config(app,log_level='warning'));t=threading.Thread(target=lambda:srv.run(sockets=[sock]),daemon=True);t.start()
    for _ in range(100):
        if srv.started:break
        time.sleep(.05)
    assert srv.started
    try:
        with tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
            issue=Path(tmp)/'test.zip';issue.write_bytes(synthetic());opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(viewport={'width':1440,'height':1080},accept_downloads=True)
            page.goto(f'http://127.0.0.1:{port}/revision-proyecto');page.get_by_label('ZIP de producción para revisión').set_input_files(str(issue));page.get_by_role('button',name='Analizar evidencia').click()
            page.get_by_text('Proyecto de ensayo QA · A',exact=True).wait_for(timeout=15000)
            page.get_by_role('combobox',name='Decisión documental').click();assert page.get_by_role('option',name='Revisión documental anotada').count()==0
            page.get_by_role('option',name='Corrección solicitada').click();page.get_by_label('Nota y próxima acción').fill('Solicitar identificación del recinto faltante');page.get_by_label('Responsable de corrección o seguimiento').fill('Coordinador MEP')
            page.get_by_role('checkbox',name='La nota aplica a los 1 registros del grupo. He consultado la evidencia pertinente.').check();page.get_by_role('button',name='Registrar nota').click()
            page.get_by_text('Nota registrada en esta sesión.',exact=False).wait_for(timeout=5000)
            page.get_by_role('combobox',name='Tipo de evidencia').click();page.get_by_role('option',name='Láminas',exact=True).click()
            page.get_by_role('button',name='Revisar par documental',exact=False).first.click()
            page.get_by_role('button',name='Vista previa PDF').click();img=page.get_by_role('img',name='Vista previa de lámina PDF verificada');img.wait_for(timeout=15000);page.wait_for_function("document.querySelector('img[alt=\"Vista previa de lámina PDF verificada\"]').complete && document.querySelector('img[alt=\"Vista previa de lámina PDF verificada\"]').naturalWidth>0",timeout=15000)
            with page.expect_download(timeout=15000) as dl:page.get_by_role('button',name='Descargar PDF verificado').click()
            assert dl.value.suggested_filename.endswith('.pdf') and Path(dl.value.path()).read_bytes().startswith(b'%PDF')
            page.get_by_label('Nombre del revisor (autodeclarado)').fill('QA de prueba')
            with page.expect_download(timeout=15000) as d:page.get_by_role('button',name='Exportar checklist y evidencia').click()
            with zipfile.ZipFile(d.value.path()) as z:
                r=json.loads(z.read('revision-documental.json'));assert r['professional_approval'] is False and r['state_counts']['correction_requested']==1 and r['state_counts']['pending']>=1
                assert z.read('checklist-documental.csv')
            if os.environ.get('REVIEW_SCREENSHOT'):page.screenshot(path=os.environ['REVIEW_SCREENSHOT'],full_page=True)
            page.set_viewport_size({'width':390,'height':844});assert page.locator('body').evaluate('(b)=>b.scrollWidth')<=400
            if os.environ.get('REVIEW_MOBILE_SCREENSHOT'):page.screenshot(path=os.environ['REVIEW_MOBILE_SCREENSHOT'],full_page=True)
            browser.close();print('PASS: compiled issue with blocked schedule → review group → correction note → verified PDF download → full checklist ZIP; mobile viewport no horizontal overflow.')
    finally:srv.should_exit=True;t.join(timeout=5)
if __name__=='__main__':run()
