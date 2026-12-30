"""Exact combined stationery first issue from synthetic architecture IFC only."""
import copy,hashlib,io,json,os,secrets,socket,struct,sys,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import drawing_production_work_order as drawing,office_titleblock as tb
from app.core.cad_revision import sha
from test_drawing_production_work_order import scenario
from test_combined_native_stationery import combined_template
from smoke_exact_response import ControlledResponse
from smoke_local_drawing_portal import reseal
from smoke_local_drawing_portal_archive_adversarial import changed_zip,seal


def combined():
    order,files=scenario()
    order['sources']=[s for s in order['sources'] if s['discipline']=='arquitectura']
    cfg=order['compiler_manifest'];cfg['disciplines']={s['identity']['name']:s['discipline'] for s in order['sources']}
    cfg['sheet_profile']['sheets']=[s for s in cfg['sheet_profile']['sheets'] if s['discipline']=='arquitectura']
    files={k:v for k,v in files.items() if k in cfg['disciplines']}
    template,req,placement=combined_template();files['office.dxf']=template
    order['native_template']={'name':'office.dxf',**drawing.ident(template)}
    cfg['native_titleblock']={'schema':'ifc-office-template/v1','request':req,'confirmation_sha256':tb.preview(template,req)['confirmation_sha256'],'placement':placement}
    return order,files


def run():
    order,files=combined();raw=drawing.canonical(order)
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    plans=ControlledResponse(app,'/drawing-plan');outputs=ControlledResponse(plans,'/drawing-execute')
    server=uvicorn.Server(uvicorn.Config(outputs,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            b=p.chromium.launch(**opts);page=b.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(30000)
            page.goto(base+'/#'+token);page.locator('#drawing-panel > summary').press('Space')
            def choose(o,source):
                page.locator('#drawing-order').set_input_files({'name':'combined-order.json','mimeType':'application/json','buffer':drawing.canonical(o)})
                page.locator('#drawing-sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':v} for n,v in source.items()])
            def ready():
                page.get_by_text('Originales de dibujo seleccionados:',exact=False).wait_for();expect(page.locator('#drawing-prepare')).to_be_enabled()
            def dl(label):
                with page.expect_download() as ev:page.get_by_role('button',name=label,exact=True).click()
                return ev.value.path().read_bytes()
            def reject_plan():
                page.locator('#drawing-prepare').click();expect(page.locator('#drawing-error')).not_to_be_empty()
                expect(page.locator('#drawing-plan-section')).to_be_hidden();expect(page.locator('#drawing-execute')).to_be_disabled()
            choose(order,files);ready();ticket=plans.arm();page.locator('#drawing-prepare').click();page.locator('#drawing-plan-section').wait_for()
            plan=dl('Descargar plan de dibujo JSON exacto');assert plan==ticket.exact()==drawing.plan(raw,files)
            report=json.loads(plan);assert report['status']=='ready_for_exact_drawing_confirmation' and len(report['projection']['sheets'])==1
            assert page.get_by_text('Papelería combinada declarada A3',exact=False).is_visible()
            expect(page.locator('#drawing-execute')).to_be_disabled()
            layout=report['projection']['sheets'][0]['native_layout'];assert layout['schema']=='office-sheet-placement-combined/v1' and layout['values']['paper']=='A3'
            # Replay exact prior successful response over browser transport,
            # replacing only declared scope. No external sources or parser mocks.
            fake={'plan':plan}
            def plan_route(route):route.fulfill(status=200,content_type='application/json',body=fake['plan'])
            page.route('**/drawing-plan',plan_route)
            mutations=[
                lambda x:x.update(schema='office-sheet-placement/v1'),
                lambda x:x.pop('paper_reserved_rects_mm'),
                lambda x:x['paper_reserved_rects_mm'][0].__setitem__(0,8),
                lambda x:x['draft_warning_insert_mm'].__setitem__(0,21),
                lambda x:x['values'].update(paper='A2'),
                lambda x:x.update(template_request_sha256='f'*64),
                lambda x:x.update(professional_approval=True),
            ]
            for mutate in mutations:
                bad=json.loads(plan);mutate(bad['projection']['sheets'][0]['native_layout']);fake['plan']=reseal(bad,'confirmation_sha256');reject_plan()
            fake['plan']=plan;page.locator('#drawing-prepare').click();page.locator('#drawing-plan-section').wait_for();page.unroute('**/drawing-plan',plan_route)
            exact=outputs.arm();page.locator('#drawing-confirm').check();page.locator('#drawing-execute').click();page.locator('#drawing-result-section').wait_for()
            archive=dl('Descargar borradores de dibujo ZIP');receipt=dl('Descargar recibo de dibujo JSON exacto');wire=exact.exact();n=struct.unpack('>I',wire[:4])[0]
            assert receipt==wire[4:4+n] and archive==wire[4+n:]
            assert receipt==drawing.verify(raw,files,plan,report['confirmation_sha256'],archive)
            received=json.loads(receipt);assert received['counts']['verified_sheets']==1 and received['professional_approval'] is False and received['submission_performed'] is False
            # Rehash altered manifest and receipt, preserving native member
            # bytes; exact selected layout/audit still must fail independently.
            def alter_archive(mutate):
                def change(parts):
                    out=[]
                    for name,data in parts:
                        if name=='manifest.json':
                            manifest=json.loads(data)
                            for sheet in [*manifest['sheets'],*manifest['levels'][0]['sheets']]:mutate(sheet['native_titleblock'])
                            data=json.dumps(manifest,ensure_ascii=False).encode()
                        out.append((name,data))
                    return out
                bad=changed_zip(archive,change);r=copy.deepcopy(received)
                with zipfile.ZipFile(io.BytesIO(bad)) as z:r['manifest_sha256']=sha(z.read('manifest.json'))
                return seal(r,bad)
            fake_wire={'body':wire}
            def output_route(route):route.fulfill(status=200,content_type='application/octet-stream',body=fake_wire['body'])
            page.route('**/drawing-execute',output_route)
            for mutate in [
                lambda a:a.update(editable_attributes=a['editable_attributes']+1),
                lambda a:a.update(native_insert_handle=a['viewport_handle']),
                lambda a:a['content_signature_component'].update(draft_warning_insert_mm=[21,65]),
                lambda a:a['content_signature_component'].update(schema='office-sheet-placement/v1'),
                lambda a:a.update(professional_approval=True),
            ]:
                fake_wire['body']=alter_archive(mutate);page.locator('#drawing-confirm').check();page.locator('#drawing-execute').click();expect(page.locator('#drawing-error')).not_to_be_empty();expect(page.locator('#drawing-result-section')).to_be_hidden()
            fake_wire['body']=wire;page.locator('#drawing-confirm').check();page.locator('#drawing-execute').click();page.locator('#drawing-result-section').wait_for();assert dl('Descargar borradores de dibujo ZIP')==archive
            page.unroute('**/drawing-execute',output_route)
            # Explicit original-bytes and declaration invalidation.
            stale=dict(files);stale['office.dxf']=b'X'+stale['office.dxf'][1:];choose(order,stale)
            page.get_by_text('Bytes SHA distintos:',exact=False).wait_for();expect(page.locator('#drawing-plan-section')).to_be_hidden();expect(page.locator('#drawing-result-section')).to_be_hidden();expect(page.locator('#drawing-execute')).to_be_disabled()
            bad=copy.deepcopy(order);bad['compiler_manifest']['native_titleblock']['request']['declared_paper']='A2';choose(bad,files)
            page.get_by_text('Declaración de papelería combinada no coincide',exact=False).wait_for();expect(page.locator('#drawing-prepare')).to_be_disabled()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0')
            b.close()
        print('PASS combined architecture-only real native plan/ZIP/receipt exact, seven rehashed layout and five rehashed archive audit variants blocked; stale source and paper declaration rejected, no approval.')
    finally:server.should_exit=True;thread.join(timeout=5)

if __name__=='__main__':run()
