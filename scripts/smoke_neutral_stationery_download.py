"""Real built SPA download → explicit dedicated selected-large native draft.

Public original neutral stationery and synthetic padded IFC only. All network
requests restricted to in-process loopback servers; no deployment/storage.
"""
import functools,hashlib,http.server,io,json,os,runpy,secrets,socket,sys,tempfile,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from test_declared_ifc_views import fixture
from app import local_large_selected_portal as portal
from app.core import large_selected_ifc_native as native
from app.core.office_sheet_composition import DRAFT


def sha(raw):return hashlib.sha256(raw).hexdigest()


class SPA(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?',1)[0] in ('/','/proyectos'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass


def run():
    checker=runpy.run_path(str(ROOT/'scripts/check_neutral_stationery_download.py'))
    static=checker['verify_directory'](ROOT/'frontend/public');assert checker['verify_directory'](ROOT/'frontend/build')==static
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(SPA,directory=str(ROOT/'frontend/build')))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
    try:
        with tempfile.TemporaryDirectory(prefix='neutral-browser-proof-') as tmp,sync_playwright() as pw:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=pw.chromium.launch(**opts)
            try:
                ctx=browser.new_context(viewport={'width':390,'height':844},accept_downloads=True);external=[];posts=[];errors=[]
                def guard(route):
                    if route.request.url.startswith(base+'/'):route.continue_()
                    else:external.append(route.request.url);route.abort()
                ctx.route('**/*',guard);page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:posts.append(r.url) if r.method=='POST' else None)
                page.goto(base+'/proyectos');page.get_by_role('button',name='Crear primer proyecto').click(timeout=15000)
                dialog=page.get_by_role('dialog');dialog.get_by_label('Nombre del proyecto').fill('Proyecto sintético neutro');dialog.get_by_label('Código del proyecto').fill('NEUTRAL-DEMO');dialog.get_by_label('Responsable del proyecto').fill('Operador de prueba');dialog.get_by_role('button',name='Crear proyecto',exact=True).click()
                page.get_by_role('heading',name='Proyecto sintético neutro').wait_for(timeout=15000)
                page.get_by_text('Herramientas para este proyecto',exact=True).click()
                guide=page.get_by_role('button',name='Preparar borradores de planos IFC en el operador local');assert guide.get_attribute('aria-expanded')=='false';guide.click()
                link=page.get_by_role('link',name='Descargar papelería neutra de borrador (ZIP)');link.wait_for();assert link.get_attribute('href')=='/'+checker['RELATIVE'].as_posix()+'/'+checker['NAME'] and link.get_attribute('download')==checker['NAME']
                before_store=page.evaluate('JSON.stringify(Object.entries(localStorage).sort())');before_posts=list(posts);before_url=page.url
                assert page.get_by_text('Si no tienes viñeta de oficina:',exact=False).is_visible()
                with page.expect_download() as event:link.click()
                dl=event.value;assert dl.suggested_filename==checker['NAME'];path=Path(tmp)/checker['NAME'];dl.save_as(path);actual=path.read_bytes()
                assert checker['verify'](actual)==static and actual==(ROOT/'frontend/public'/checker['RELATIVE']/checker['NAME']).read_bytes()
                assert page.url==before_url and page.evaluate('JSON.stringify(Object.entries(localStorage).sort())')==before_store and posts==before_posts and not external and not errors
                ctx.close()
                # Manual source selection from the actual downloaded ZIP (not a
                # separately generated template or copied production source).
                with zipfile.ZipFile(io.BytesIO(actual)) as z:
                    manifest=json.loads(z.read('manifest.json'));entry=next(t for t in manifest['templates'] if t['compatible_route']=='block_only');template=z.read(entry['name'])
                    assert not manifest['operator_confirmation_performed'] and not manifest['professional_approval'] and sha(template)==entry['sha256']
                    selected_path=Path(tmp)/entry['name'];selected_path.write_bytes(template)
                report=run_portal(browser,Path(tmp),entry,selected_path)
                print(json.dumps({'exact_spa_download_sha256':sha(actual),'download_bytes':len(actual),'source_only_members':len(static['members']),
                                  'no_auto_upload_or_project_mutation':True,'selected_template_from_download':entry['name'],'selected_template_sha256':sha(template),**report},indent=2))
            finally:browser.close()
    finally:server.shutdown();server.server_close();thread.join(timeout=5)


def run_portal(browser,tmp,entry,template_path):
    raw,floor,wall,gear,high,upstairs=fixture();raw+=b' '*(17*1024**2);name='Source selections.ifc';source=tmp/name;source.write_bytes(raw)
    template=template_path.read_bytes();portal.ASSETS=ROOT/'backend/app/local_large_selected_portal_assets'
    token=secrets.token_urlsafe(32);sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen(128);port=sock.getsockname()[1];base=f'http://127.0.0.1:{port}'
    app=portal.create_app(sha(token.encode()),port=port);server=uvicorn.Server(uvicorn.Config(app,log_level='error',proxy_headers=False,access_log=False));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        ctx=browser.new_context(viewport={'width':390,'height':844},accept_downloads=True)
        try:
            calls=[];external=[];errors=[]
            def guard(route):
                if route.request.url.startswith(base+'/'):route.continue_()
                else:external.append(route.request.url);route.abort()
            ctx.route('**/*',guard);page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:calls.append(r.url.removeprefix(base)) if r.method=='POST' else None)
            page.goto(base+'/#'+token);page.get_by_text('Sesión local de selección parcial habilitada.',exact=True).wait_for()
            assert page.url==base+'/' and calls==[] and page.locator('#source').is_disabled();page.locator('#permission').check();page.locator('#source').set_input_files(str(source));page.locator('#template').set_input_files(str(template_path));assert calls==[]
            page.locator('#inventory-read').click();page.locator('#selection').wait_for(timeout=90000);assert calls==['/inventory','/template-inventory']
            page.locator('#storey').select_option(str(floor['step_id']));assert page.locator('#occurrences input:checked').count()==0
            for item in (wall,high):page.locator(f'#occurrences input[data-step="{item["step_id"]}"]').check()
            assert '2 seleccionadas' in page.locator('#selection-count').inner_text()
            inputs={'view-id':'AR','role':'selected-authored','plane':'1.2','bottom':'0','top':'3','frame':'Synthetic SI no transform','recipe-id':'NEUTRAL-STATIONERY-SMOKE','project-code':'SYN-27','project-title':'Centro sintético de prueba','office':'Taller sintético','level':'Ground','sheet-id':'N-A01','title':'Corte parcial de muro','revision':'R1','date':'2000-01-01','prepared-by':'Equipo documental'}
            p=entry['placement_candidate'];inputs.update({f'{prefix}-{i}':str(v) for prefix,rect in [('reserved',p['reserved_rect_mm']),('viewport',p['viewport_rect_mm'])] for i,v in enumerate(rect)})
            for k,v in inputs.items():page.locator('#'+k).fill(v)
            for k,v in {'palette':'arquitectura','mode':'section','paper':'A3','scale':'50','insert':'0'}.items():page.locator('#'+k).select_option(v)
            selection=entry['selection_candidate'];assert selection['schema']=='office-native-titleblock/v1' and not selection['confirm_blank_stationery']
            assert page.locator('#mapping select').count()==12 and page.locator('#mapping input[data-handle]:checked').count()==0
            assert selection['layout'] in page.locator('#insert-summary').inner_text() and selection['insert_handle'] in page.locator('#insert-summary').inner_text()
            for f in selection['fields']:
                control=page.locator(f'select[data-tag="{f["tag"]}"]');assert control.input_value()=='';control.select_option(f['role'])
            for handle in selection['static_text_handles']:page.locator(f'#mapping input[data-handle="{handle}"]').check()
            for k in ['frame-confirm','partial','neutral','mm','reserved']:
                assert not page.locator('#'+k).is_checked();page.locator('#'+k).check()
            assert calls==['/inventory','/template-inventory'] and page.locator('#prepare').is_disabled()
            def wait_result(selector,seconds):
                end=time.monotonic()+seconds
                while time.monotonic()<end:
                    if page.locator(selector).is_visible():return
                    if page.locator('#error').text_content():raise AssertionError(page.locator('#error').inner_text())
                    page.wait_for_timeout(100)
                raise AssertionError('Timed out '+selector+' '+page.locator('#operation').text_content())
            page.locator('#template-preview').click();wait_result('#preview-section',90);assert page.locator('#prepare').is_disabled();page.locator('#preview-confirm').check();page.locator('#prepare').click();wait_result('#plan-section',150)
            assert page.locator('#execute').is_disabled();page.locator('#confirm').check();page.locator('#execute').click();wait_result('#result-section',180)
            downloaded={}
            for key in ('inventory','declaration','recipe','plan','zip','receipt'):
                with page.expect_download() as event:page.locator('#download-'+key).click()
                downloaded[key]=Path(event.value.path()).read_bytes()
            recipe=json.loads(downloaded['recipe']);plan=json.loads(downloaded['plan']);receipt=json.loads(downloaded['receipt'])
            assert recipe['native_template']=={'name':entry['name'],**native.work.ident(template)}
            assert recipe['native_titleblock']['request']['source_sha256']==entry['sha256']
            assert {x['role'] for x in recipe['native_titleblock']['request']['fields']}=={x['role'] for x in selection['fields']}
            assert plan['status']=='ready_for_exact_selected_native_confirmation' and plan['geometry_proof']['counts']['selected']==2 and plan['geometry_proof']['counts']['selected_omitted']==1
            assert receipt['counts']=={'verified_sheets':1,'verified_artifacts':2,'source_tagged_segments':8}
            assert receipt['source_plan_reproduced'] and receipt['source_tagged_endpoints_rechecked'] and not receipt['professional_approval'] and not receipt['submission_performed'] and not receipt['legacy_reissue_compatible']
            assert native.verify(name,raw,downloaded['inventory'],downloaded['declaration'],template,downloaded['recipe'],downloaded['plan'],plan['confirmation_sha256'],downloaded['zip'])==downloaded['receipt']
            import ezdxf,fitz
            with zipfile.ZipFile(io.BytesIO(downloaded['zip'])) as z:
                doc=ezdxf.read(io.StringIO(z.read('views/AR/N-A01.dxf').decode()));ins,=doc.layouts.get('LAMINA').query('INSERT');assert len(ins.attribs)==12
                attrs={a.dxf.tag:a.dxf.text for a in ins.attribs};assert attrs['PURPOSE']==native.PARTIAL_SCOPE and attrs['SHEET_ID']=='N-A01' and attrs['SCALE']=='1:50'
                assert all([v.value for v in e.get_xdata('ARQUITECT')]==[sha(raw),wall['guid'],wall['step_id']] for e in doc.modelspace()) and len(doc.modelspace())==8
                with fitz.open(stream=z.read('views/AR/N-A01.pdf'),filetype='pdf') as pdf:
                    text=pdf[0].get_text();assert native.PARTIAL_SCOPE in text and 'N-A01' in text and DRAFT in text and 'EDIVETRA | BORRADOR DOCUMENTAL' in text
            assert calls==['/inventory','/template-inventory','/template-preview','/plan','/execute'],calls
            assert not external and not errors
            return {'native_receipt_exact_reverified':True,'native_archive_sha256':sha(downloaded['zip']),'native_receipt_sha256':sha(downloaded['receipt']),
                    'ifc_bytes':len(raw),'source_tagged_segments':8,'editable_fields':12,'selected':2,'omitted':1,'explicit_portal_posts':calls,'professional_approval':False,'external_requests':0}
        finally:ctx.close()
    finally:server.should_exit=True;thread.join(timeout=10);sock.close()


if __name__=='__main__':run()
