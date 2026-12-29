"""Real cold decision TXT, browser-local exact receipt and independent CLI replay."""
import json,os,socket,sys,threading,time,zipfile,subprocess,tempfile
from pathlib import Path
import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from app.core import decision_source_binding as core, office_literal_reverify as replay
from tests.test_decision_source_binding import fixture,NAME
BUILD=ROOT/'frontend/build';app=FastAPI();app.mount('/static',StaticFiles(directory=BUILD/'static'),name='static')
@app.get('/cierre-cambios')
def spa():return FileResponse(BUILD/'index.html')

def run():
    source,contract,_=fixture();sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];server=uvicorn.Server(uvicorn.Config(app,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            params={'headless':True}
            if os.getenv('CHROMIUM_PATH'):params['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**params);page=browser.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(15000);posts=[];requests=[]
            page.on('request',lambda req:(requests.append(req.url) if req.url.startswith(('http://','https://')) else None,posts.append(req.url) if req.method=='POST' else None))
            page.add_init_script("""(() => {const original=crypto.subtle.digest.bind(crypto.subtle); window.qaBlockDigest=false; window.qaReleaseDigest=null; crypto.subtle.digest=(...args)=>{if(!window.qaBlockDigest)return original(...args);window.qaBlockDigest=false;return new Promise(resolve=>{window.qaReleaseDigest=()=>{window.qaReleaseDigest=null;original(...args).then(resolve)};});};})()""")
            page.goto(f'http://127.0.0.1:{port}/cierre-cambios')
            for label,k in [('Responsable que autorizó el cambio','approved_by'),('Referencia de aprobación','approval_ref')]:page.get_by_label(label,exact=True).fill(contract[k])
            for label,k in [('ID de equipo 1','id'),('Campo 1','field'),('Valor anterior 1','old'),('Valor aprobado 1','new'),('Unidad 1','unit')]:page.get_by_label(label,exact=True).fill(contract['changes'][0][k])
            page.get_by_role('checkbox',name='Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check()
            page.get_by_role('button',name='Opcional: vincular fuente escrita de decisión').click();page.wait_for_load_state('networkidle');initial_requests=len(requests)
            def choose(s):page.get_by_label('TXT original de decisión documental').set_input_files({'name':NAME,'mimeType':'text/plain','buffer':s});page.get_by_label('Decisión original numerada').wait_for()
            def select():
                for label,n in [('Línea de responsable declarado',3),('Línea de referencia declarada',2),('Línea de cambio 1: LUM-CTRL-08 / modelo_controlador',5)]:page.get_by_label(label,exact=True).fill(str(n))
                page.get_by_role('button',name='Comprobar literales seleccionados').click()
            def receipt(s):
                select();assert page.get_by_role('button',name='Preparar recibo literal local').is_disabled();page.get_by_role('checkbox',name='Declaro que revisé la relación entre estos literales y la decisión completa (no es aprobación autenticada).').check();page.get_by_role('button',name='Preparar recibo literal local').click();page.get_by_role('button',name='Descargar recibo literal JSON').wait_for()
                out=[]
                for label in ['Descargar recibo literal JSON','Descargar selección JSON','Descargar contrato exacto JSON']:
                    with page.expect_download() as d:page.get_by_role('button',name=label).click()
                    out.append(d.value.path().read_bytes())
                r,m,c=out;assert json.loads(c)==contract;assert r==replay.canonical(core.bind(NAME,s,c,m));assert core.verify(NAME,s,c,m,r)==json.loads(r);assert json.loads(r)['authorization_semantically_verified'] is False;assert json.loads(r)['selected_literal_count']==7
                # Real independent CLI receives the exact downloaded bytes,
                # not an in-process-only replay or reconstructed JSON.
                with tempfile.TemporaryDirectory() as folder:
                    root=Path(folder);files={NAME:s,'decision-binding.json':r,'decision-selection.json':m,'decision-contract.json':c}
                    for name,data in files.items():(root/name).write_bytes(data)
                    verified=subprocess.run([sys.executable,str(ROOT/'scripts/decision_source_binding.py'),str(root/NAME),str(root/'decision-contract.json'),str(root/'decision-selection.json'),'--verify',str(root/'decision-binding.json')],capture_output=True,timeout=15)
                    assert verified.returncode==0,verified.stderr
                    assert all((root/name).read_bytes()==data for name,data in files.items())
            relation=page.get_by_role('checkbox',name='Declaro que revisé la relación entre estos literales y la decisión completa (no es aprobación autenticada).')
            make=page.get_by_role('button',name='Preparar recibo literal local')
            download=page.get_by_role('button',name='Descargar recibo literal JSON')
            def block_make():
                select();relation.check();page.evaluate('window.qaBlockDigest=true');make.click();page.wait_for_function('window.qaReleaseDigest!==null')
            def release_digest():page.evaluate('window.qaReleaseDigest()');page.wait_for_timeout(100)
            choose(source);block_make();relation.uncheck();release_digest()
            assert make.is_disabled() and download.count()==0
            choose(source);block_make();choose(source);release_digest();assert download.count()==0 and relation.count()==0
            # Same-name exact-byte selection resets all prior consent; actual
            # new selection and explicit confirmation still work.
            receipt(source)
            assert page.get_by_role('button',name='Verificar dependencias').is_disabled()
            changed=source.replace(b'DEMO-PRISMA-4 pasa a DEMO-PRISMA-5',b'NO cambiar DEMO-PRISMA-5 a DEMO-PRISMA-4')
            choose(changed);assert page.get_by_role('button',name='Descargar recibo literal JSON').count()==0;receipt(changed);assert page.get_by_text('7 literales exactos observados. Revisión humana requerida',exact=False).is_visible()
            bad=source.replace(b'DEMO-PRISMA-4 pasa',b'DEMO-PRISMA-40 pasa');choose(bad);select();page.get_by_text('Literal ausente o ambiguo en la línea seleccionada: DEMO-PRISMA-4').wait_for();assert page.get_by_role('button',name='Descargar recibo literal JSON').count()==0
            choose(source);receipt(source)
            choose(source);block_make();page.get_by_label('Valor aprobado 1',exact=True).fill('DEMO-OTHER');release_digest()
            assert download.count()==0 and page.get_by_label('Decisión original numerada').count()==0
            # Unicode astral codepoints before and inside selected values,
            # signed comma/point decimals, CRLF and safe literal rendering.
            contract['approved_by']='Coordinación 🧪';contract['approval_ref']='REF-Ñ'
            contract['changes'][0].update(old='-4,25',new='-3.5',unit='mm')
            for label,k in [('Responsable que autorizó el cambio','approved_by'),('Referencia de aprobación','approval_ref')]:page.get_by_label(label,exact=True).fill(contract[k])
            for label,k in [('Valor anterior 1','old'),('Valor aprobado 1','new'),('Unidad 1','unit')]:page.get_by_label(label,exact=True).fill(contract['changes'][0][k])
            page.get_by_role('checkbox',name='Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check()
            mixed=('Cabecera 🧪\r\nReferencia: REF-Ñ\r\nResponsable: Coordinación 🧪\r\nNota completa.\r\n'
                   '🧪 LUM-CTRL-08 modelo_controlador -4,25 a -3.5 mm <img src="/qa-source-leak" onerror="window.qaInjected=true"> '+'X'*3500+'\r\n').encode()
            choose(mixed);receipt(mixed)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth&&!window.qaInjected')
            assert page.get_by_role('button',name='Verificar dependencias').is_disabled()
            page.get_by_label('TXT original de decisión documental').set_input_files({'name':NAME,'mimeType':'text/plain','buffer':b'x'*(128*1024+1)})
            page.get_by_text('Selecciona un TXT UTF-8 simple de hasta 128 KiB.').wait_for()
            assert download.count()==0 and page.get_by_label('Decisión original numerada').count()==0
            assert len(requests)==initial_requests,requests[initial_requests:]
            assert not posts;assert page.evaluate('Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0');browser.close()
        print('PASS: exact LUMEN and CRLF Unicode/signed decimals, negated/reversed review-only, exact three JSON Python replay, delayed hash consent/source/contract revocation, bounded text safe mobile; zero network/storage/writer.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
