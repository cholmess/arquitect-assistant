"""Actual local browser compose → separate plan → execute, no external requests."""
import argparse,hashlib,json,os,secrets,socket,sys,threading,time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));sys.path.insert(0,str(ROOT/'backend/tests'))
from app.local_work_order_portal import create_app
from app.core import documentary_work_order as op,documentary_work_order_composer as composer,release_review_archive as replay
from test_documentary_work_order import lumen,orion
from test_local_portal_composer import declaration

def run(orion_dir=None):
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];tok=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}';app=create_app(hashlib.sha256(tok.encode()).hexdigest(),port=port);server=uvicorn.Server(uvicorn.Config(app,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True);page.set_default_timeout(30000);posts=[];urls=[];page.on('request',lambda r:(urls.append(r.url),posts.append(r.url) if r.method=='POST' else None));page.goto(base+'/#'+tok)
            page.locator('#compose-panel > summary').click()
            def choose(parts,files):
                page.locator('#compose-closure').set_input_files({'name':'closure-config.json','mimeType':'application/json','buffer':parts[0]});page.locator('#compose-gate').set_input_files({'name':'gate-config.json','mimeType':'application/json','buffer':parts[1]});page.locator('#compose-sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':b} for n,b in files.items()]);page.get_by_text('Nombres y roles ya DECLARADOS en configuración',exact=False).wait_for();assert page.locator('#compose-actor').input_value()=='' and page.locator('#compose-reference').input_value()==''
            def fill(s):
                page.locator('#compose-id').fill(s['work_order_id']);page.locator('#compose-purpose').select_option(s['purpose']);page.locator('#compose-actor').fill(s['current_authorization']['approved_by']);page.locator('#compose-reference').fill(s['current_authorization']['approval_ref'])
                for n in s['sources']['sheets']:page.get_by_label(n,exact=True).check()
                for id,key in [('compose-register','register'),('compose-bindings','bindings'),('compose-mapping','change_sheet_mapping')]:page.locator('#'+id).select_option(s['sources'][key])
                for row in s['manual_obligations']:
                    page.locator('#compose-add-obligation').click();field=page.locator('#compose-manual fieldset').last
                    for k,v in row.items():
                        elem=field.locator(f'[data-key="{k}"]');elem.select_option(v) if k in ('role','source') else elem.fill(v)
                page.locator('#compose-manual-declared').check();page.locator('#compose-current-declared').check();assert page.locator('#compose-preview-button').is_enabled()
            def download(id):
                with page.expect_download() as ev:page.locator('#'+id).click()
                return ev.value.path().read_bytes()
            def preview():
                page.locator('#compose-preview-button').click();page.locator('#compose-preview-section').wait_for();assert page.locator('#compose-button').is_disabled();return download('compose-download-selection')
            def composed():
                page.locator('#compose-confirm').check();page.locator('#compose-button').click();page.locator('#compose-result').wait_for();return download('compose-download-order')
            raw,files=lumen();parts=declaration(raw);s=json.loads(parts[2]);choose(parts,files);fill(s);sel=preview();expected,p= composer.compose_candidate_bytes(parts[0],parts[1],sel,files);assert json.loads(page.locator('#compose-preview-json').text_content())==p;expected_selection=json.loads(parts[2]);expected_selection['sources']['closure']=list(json.loads(parts[0])['mappings']);assert sel==op.canonical(expected_selection)
            assert not page.locator('#plan-section').is_visible() and page.locator('#prepare').is_disabled()
            # Edit current reference after preview; old composition confirmation disappears.
            page.locator('#compose-reference').fill('WRONG');assert not page.locator('#compose-preview-section').is_visible();page.locator('#compose-manual-declared').check();page.locator('#compose-current-declared').check();page.locator('#compose-preview-button').click();page.get_by_text('Responsable y referencia actuales deben coincidir exactamente',exact=False).wait_for();assert posts==[base+'/compose-preview']
            page.locator('#compose-reference').fill(s['current_authorization']['approval_ref']);page.locator('#compose-manual-declared').check();page.locator('#compose-current-declared').check();assert preview()==sel
            # Same-name changed source removes the prior candidate and both declarations.
            wrong=dict(files);n='cotizacion-lumen.csv';wrong[n]=wrong[n].replace(b'DEMO-NEBLINA-2',b'DEMO-NEBLINA-X');assert wrong[n]!=files[n]
            page.locator('#compose-sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':b} for n,b in wrong.items()]);assert not page.locator('#compose-preview-section').is_visible() and page.locator('#compose-preview-button').is_disabled()
            page.locator('#compose-sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':b} for n,b in files.items()]);fill(s);assert preview()==sel
            assert composed()==expected and page.locator('#prepare').is_disabled();page.locator('#compose-use-order').click();page.get_by_text('Orden compuesta seleccionada.',exact=False).wait_for();assert not page.locator('#plan-section').is_visible();assert posts==[base+'/compose-preview']*3+[base+'/compose']
            page.locator('#prepare').click();page.locator('#plan-section').wait_for();plan=download('download-plan');assert plan==op.plan(expected,files) and page.locator('#execute').is_disabled();page.locator('#confirm').check();page.locator('#execute').click();page.locator('#result-section').wait_for();z=download('download-package');receipt=json.loads(download('download-receipt'));assert receipt['package']==op.ident(z) and receipt['archive_replay_sha256']==replay.replay(z)['replay_sha256'] and not receipt['professional_approval']
            if orion_dir:
                raw,files=orion(orion_dir);parts=declaration(raw,synthetic=True);c,g,s=map(json.loads,parts);native=s['sources']['closure'][0];name='cuadro-independiente.csv';files[name]=(orion_dir/name).read_bytes();s['sources']['closure'][0]=name;c['mappings'].pop(native);c['mappings'][name]={'role':'schedule','delimiter':';','id_column':'Código interno','aliases':{'EQ-DOS-04':'DOS-Q4'},'fields':{'referencia_catalogo':{'value_column':'Referencia catálogo','unit_column':'Unidad dato'}}};s['manual_obligations']=[{'role':'schedule','source':native,'declaration_reference':'OE-034','reason':'Original nativo pendiente.'}];parts=[op.canonical(x) for x in (c,g,s)]
                page.locator('#compose-panel > summary').click();choose(parts,files);assert not page.locator('#plan-section').is_visible();fill(s);sel=preview();expected,p=composer.compose_candidate_bytes(parts[0],parts[1],sel,files);expected_selection=json.loads(parts[2]);expected_selection['sources']['closure']=list(json.loads(parts[0])['mappings']);assert sel==op.canonical(expected_selection) and p['order']['manual_obligations'][0]['source']['name']==native
                assert composed()==expected;page.locator('#compose-use-order').click();page.get_by_text('Orden compuesta seleccionada.',exact=False).wait_for();page.locator('#prepare').click();page.locator('#plan-section').wait_for();blocked=download('download-plan');assert blocked==op.plan(expected,files) and json.loads(blocked)['status']=='blocked_manual_review_required' and page.locator('#execute').is_disabled()
            assert all(u.startswith(base+'/') for u in urls) and tok not in '\n'.join(urls) and page.evaluate('Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0');browser.close()
        print('PASS: explicit current actor/ref and filename choices; exact LUMEN composer candidate/order match independent pure core; stale declaration clears confirmation; separate plan/execute and archive replay; no external requests/storage.')
        if orion_dir:print('PASS: ORION manual-native obligation retained and plan blocked.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':p=argparse.ArgumentParser();p.add_argument('--orion-dir',type=Path);run(p.parse_args().orion_dir)
