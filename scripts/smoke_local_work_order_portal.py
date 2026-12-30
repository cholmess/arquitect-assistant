"""Actual browser local-only work order: exact LUMEN, mandatory formula block and optional ORION originals."""
import argparse,hashlib,io,json,os,secrets,socket,struct,sys,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));sys.path.insert(0,str(ROOT/'backend/tests'))
from app.local_work_order_portal import create_app
from app.core import documentary_work_order as op,release_review_archive as replay
from test_documentary_work_order import lumen,orion
from smoke_exact_response import ExactResponseCapture

def run(orion_dir=None):
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port);capture=ExactResponseCapture(app,'/plan');server=uvicorn.Server(uvicorn.Config(capture,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True);page.set_default_timeout(30000);urls=[];page.on('request',lambda r:urls.append(r.url));page.goto(base+'/#'+token)
            page.get_by_text('Enlace de sesión cargado en esta pestaña. El operador verifica el acceso al preparar el plan.',exact=True).wait_for();assert page.url==base+'/'
            raw,files=lumen();original=files.copy()
            def choose_order(r):page.locator('#order').set_input_files({'name':'orden.json','mimeType':'application/json','buffer':r})
            def choose_sources(f):page.locator('#sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':b} for n,b in f.items()])
            def ready():page.get_by_text('Originales seleccionados:',exact=False).wait_for();assert page.get_by_role('button',name='Preparar plan de sólo lectura').is_enabled()
            def plan():
                with page.expect_response(lambda r:r.url==base+'/plan') as ev:page.get_by_role('button',name='Preparar plan de sólo lectura').click()
                emitted=capture.take('/plan',ev.value);page.locator('#plan-section').wait_for();exact=download('Descargar plan JSON exacto');assert exact==emitted;return exact
            def download(label):
                with page.expect_download() as d:page.get_by_role('button',name=label,exact=True).click()
                return d.value.path().read_bytes()
            choose_order(raw);choose_sources(files);ready();plan_raw=plan();assert plan_raw==op.plan(raw,files);assert json.loads(plan_raw)['status']=='ready_for_exact_derivative_confirmation';assert page.get_by_role('button',name='Ejecutar orden exacta confirmada').is_disabled();assert download('Descargar plan JSON exacto')==plan_raw
            assert page.get_by_text('Revisión humana de contenido: Revisión humana obligatoria',exact=True).is_visible()
            # Same-name wrong bytes must clear the previous plan/confirmation;
            # selecting the correct files again does not recover old consent.
            wrong=dict(files);first=next(iter(wrong));wrong[first]=bytes([wrong[first][0]^1])+wrong[first][1:];choose_sources(wrong);page.get_by_text('Bytes SHA distintos:',exact=False).wait_for();assert not page.locator('#plan-section').is_visible();assert page.get_by_role('button',name='Preparar plan de sólo lectura').is_disabled()
            choose_sources(files);ready();plan2=plan();assert plan2==plan_raw and page.get_by_role('button',name='Ejecutar orden exacta confirmada').is_disabled()
            page.locator('#confirm').check()
            with page.expect_response(lambda r:r.url==base+'/execute') as ev:page.get_by_role('button',name='Ejecutar orden exacta confirmada').click()
            assert ev.value.status==200;page.locator('#result-section').wait_for();r=download('Descargar recibo exacto JSON');z=download('Descargar paquete de revisión ZIP')
            receipt=json.loads(r);verified=replay.replay(z);assert receipt['run_sha256']==op.digest({k:v for k,v in receipt.items() if k!='run_sha256'}) and receipt['archive_replay_sha256']==verified['replay_sha256'];assert receipt['package']==op.ident(z) and receipt['plan_file']==op.ident(plan_raw) and verified['exact_archive_bytes_reproduced'] and receipt['counts']['drawing_content_reviewed']==0 and not receipt['professional_approval'];assert files==original
            # Mandatory hosted negative using a generated copy of public
            # fictional LUMEN (not an office source or private ORION bytes).
            from openpyxl import load_workbook
            changed=dict(original);order=json.loads(raw);name='cuadro-lumen.xlsx'
            wb=load_workbook(io.BytesIO(changed[name]),data_only=False);wb['Cuadro iluminacion']['B3']='=B4'
            buf=io.BytesIO();wb.save(buf);changed[name]=buf.getvalue()
            next(x for x in order['sources']['closure'] if x['name']==name).update(op.ident(changed[name]))
            blocked_raw=op.canonical(order);choose_order(blocked_raw);choose_sources(changed);ready();blocked=plan()
            assert blocked==op.plan(blocked_raw,changed) and json.loads(blocked)['status']=='blocked_manual_review_required'
            assert not page.locator('#confirm-label').is_visible() and page.locator('#execute').is_disabled()
            page.get_by_text('Plan bloqueado:',exact=False).wait_for()
            if orion_dir:
                raw,files=orion(orion_dir);choose_order(raw);choose_sources(files);ready();blocked=plan();assert blocked==op.plan(raw,files);assert json.loads(blocked)['status']=='blocked_manual_review_required';assert not page.locator('#confirm-label').is_visible() and page.locator('#execute').is_disabled()
                assert page.get_by_text('Plan bloqueado:',exact=False).is_visible();assert download('Descargar plan JSON exacto')==blocked
                # Explicit operational CSV alternative still must not erase the native obligation.
                o=json.loads(raw);native=o['sources']['closure'][0];name='cuadro-independiente.csv';alternative=(orion_dir/name).read_bytes();files[name]=alternative;o['sources']['closure'][0]={'name':name,**op.ident(alternative)};o['mappings'].pop(native['name']);o['mappings'][name]={'role':'schedule','delimiter':';','id_column':'Código interno','aliases':{'EQ-DOS-04':'DOS-Q4'},'fields':{'referencia_catalogo':{'value_column':'Referencia catálogo','unit_column':'Unidad dato'}}};o['manual_obligations']=[{'role':'schedule','source':native,'declaration_reference':'OE-034','reason':'Original nativo pendiente de reemisión; no sustituido.'}]
                choose_order(op.canonical(o));choose_sources(files);ready();manual=plan();assert manual==op.plan(op.canonical(o),files);mr=json.loads(manual);assert mr['steps']['literal_closure']['state']=='ready_for_exact_derivative_confirmation' and mr['steps']['manual_native_obligations']['state']=='blocked' and mr['status']=='blocked_manual_review_required'
                page.get_by_text('schedule · cuadro-controlado.xlsx · Original nativo pendiente de reemisión; no sustituido.',exact=True).wait_for();assert page.locator('#execute').is_disabled()
            assert all(u.startswith(base+'/') for u in urls) and page.evaluate('Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0');assert token not in '\n'.join(urls)
            browser.close()
        print('PASS: actual LUMEN exact plan and separate consent, same-name stale rejection, exact package/receipt independent replay; ORION blocked when supplied, zero external requests/storage; token fragment never transmitted.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':p=argparse.ArgumentParser();p.add_argument('--orion-dir',type=Path);run(p.parse_args().orion_dir)
