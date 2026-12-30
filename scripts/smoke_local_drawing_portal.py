"""Actual lightweight synthetic IFC first-issue portal; exact and adversarial."""
import copy,hashlib,json,os,secrets,socket,struct,sys,threading,time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import drawing_production_work_order as drawing
from app.core.cad_revision import proposal_id
from test_drawing_production_work_order import scenario
from smoke_exact_response import ControlledResponse

def reseal(v,key):
    return drawing.canonical({**{k:x for k,x in v.items() if k!=key},key:proposal_id({k:x for k,x in v.items() if k!=key})})

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    plan_control=ControlledResponse(app,'/drawing-plan')
    execute_control=ControlledResponse(plan_control,'/drawing-execute')
    server=uvicorn.Server(uvicorn.Config(execute_control,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        order,files=scenario();raw=drawing.canonical(order);original=files.copy()
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            b=p.chromium.launch(**opts);page=b.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(30000);urls=[]
            page.on('request',lambda r:urls.append(r.url));page.goto(base+'/#'+token)
            page.locator('#drawing-panel > summary').press('Space')
            def choose(raw,items):
                page.locator('#drawing-order').set_input_files({'name':'orden-dibujo.json','mimeType':'application/json','buffer':raw})
                sources(items)
            def sources(items):
                page.locator('#drawing-sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':v} for n,v in items.items()])
            def ready():page.get_by_text('Originales de dibujo seleccionados:',exact=False).wait_for();expect(page.locator('#drawing-prepare')).to_be_enabled()
            def download(label):
                with page.expect_download() as ev:page.get_by_role('button',name=label,exact=True).click()
                return ev.value.path().read_bytes()
            def plan():
                ticket=plan_control.arm()
                page.locator('#drawing-prepare').click()
                page.locator('#drawing-plan-section').wait_for()
                data=download('Descargar plan de dibujo JSON exacto');assert data==ticket.exact()
                return data
            choose(raw,files);ready();planned=plan();report=json.loads(planned)
            assert planned==drawing.plan(raw,files) and report['status']=='ready_for_exact_drawing_confirmation'
            assert page.locator('#drawing-execute').is_disabled();assert page.get_by_text('Revisión profesional pendiente:',exact=False).is_visible()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            # Actual same-name substitution revokes plan and original consent.
            page.locator('#drawing-confirm').check();bad=dict(files);n=next(iter(bad));bad[n]=bytes([bad[n][0]^1])+bad[n][1:]
            sources(bad);page.get_by_text('Bytes SHA distintos:',exact=False).wait_for();expect(page.locator('#drawing-plan-section')).to_be_hidden()
            expect(page.locator('#drawing-prepare')).to_be_disabled();expect(page.locator('#drawing-execute')).to_be_disabled()
            sources(files);ready()
            # A real successful plan held at ASGI final frame cannot restore stale selection.
            held=plan_control.arm(hold=True)
            with page.expect_response(lambda r:r.url==base+'/drawing-plan') as event:page.locator('#drawing-prepare').click()
            assert event.value.status==200
            try:sources(bad);page.get_by_text('Bytes SHA distintos:',exact=False).wait_for()
            finally:held.release.set()
            assert json.loads(held.exact())['status']=='ready_for_exact_drawing_confirmation'
            expect(page.locator('#drawing-plan-section')).to_be_hidden();expect(page.locator('#drawing-execute')).to_be_disabled()
            sources(files);ready()
            # Forge real plan response with freshly recomputed digest: identity,
            # false authority, duplicate keys and sheet omission must fail.
            def forged(kind):
                def transform(actual,headers):
                    x=json.loads(actual)
                    if kind=='authority':x['professional_approval']=True
                    elif kind=='source':x['source_level_evidence'][0]['level_binding']['storey_step_id']+=1
                    elif kind=='missing_sheet':x['projection']['sheets'].pop()
                    elif kind=='duplicate':
                        # Digest may appear plausible after duplicate-key JSON.parse; strict parser must refuse before confirmation.
                        return actual.replace(b'"professional_approval":false',b'"professional_approval":true,"professional_approval":false',1),headers
                    return reseal(x,'confirmation_sha256'),headers
                return transform
            for kind in ('authority','source','missing_sheet','duplicate'):
                ticket=plan_control.arm(forged(kind));page.locator('#drawing-prepare').click();expect(page.locator('#drawing-error')).not_to_be_empty()
                assert ticket.exact() and page.locator('#drawing-plan-section').is_hidden() and page.locator('#drawing-execute').is_disabled()
            p2=plan();assert p2==planned and page.locator('#drawing-execute').is_disabled()
            # Actual rehashed result false review authority is rejected even with genuine ZIP.
            def bad_receipt(actual,headers):
                n=struct.unpack('>I',actual[:4])[0];r=json.loads(actual[4:4+n]);r['professional_approval']=True
                changed=reseal(r,'receipt_sha256')
                return struct.pack('>I',len(changed))+changed+actual[4+n:],headers
            ticket=execute_control.arm(bad_receipt);page.locator('#drawing-confirm').check();page.locator('#drawing-execute').click();expect(page.locator('#drawing-error')).not_to_be_empty()
            assert ticket.exact() and page.locator('#drawing-result-section').is_hidden()
            # Reconfirm explicitly after rejection, then use actual successful bytes.
            expect(page.locator('#drawing-confirm')).not_to_be_checked();page.locator('#drawing-confirm').check()
            ticket=execute_control.arm();page.locator('#drawing-execute').click();page.locator('#drawing-result-section').wait_for()
            zip_raw=download('Descargar borradores de dibujo ZIP');receipt=download('Descargar recibo de dibujo JSON exacto')
            wire=ticket.exact();n=struct.unpack('>I',wire[:4])[0];assert receipt==wire[4:4+n] and zip_raw==wire[4+n:]
            exact=drawing.verify(raw,files,planned,report['confirmation_sha256'],zip_raw)
            assert receipt==exact and json.loads(receipt)['counts']['verified_sheets']==2 and not json.loads(receipt)['professional_approval']
            # Actual wrong IFC storey, same physical bytes, declared wrong identity: blocked.
            blocked=copy.deepcopy(order);blocked['sources'][0]['level_bindings'][0]['storey_step_id']=123456789
            choose(drawing.canonical(blocked),files);ready();report=json.loads(plan());assert report['status']=='blocked' and report['blockers']
            expect(page.locator('#drawing-confirm-label')).to_be_hidden();expect(page.locator('#drawing-execute')).to_be_disabled();expect(page.locator('#drawing-result-section')).to_be_hidden()
            expect(page.locator('#drawing-steps')).not_to_contain_text('No fuerces una superposición')
            # Distinct authorized synthetic copy with a genuinely disjoint
            # specialty extent, not a forged warning or invalid unit.
            import ifcopenshell,ifcopenshell.api,numpy as np
            shifted=ifcopenshell.file.from_string(files['san.ifc'].decode())
            pipe=shifted.by_type('IfcPipeSegment')[0];matrix=np.eye(4);matrix[:3,3]=[500,0,2]
            ifcopenshell.api.run('geometry.edit_object_placement',shifted,product=pipe,matrix=matrix,is_si=True)
            shifted_files={**files,'san.ifc':shifted.to_string().encode()}
            shifted_order=copy.deepcopy(order);next(x for x in shifted_order['sources'] if x['identity']['name']=='san.ifc')['identity']={'name':'san.ifc',**drawing.ident(shifted_files['san.ifc'])}
            shifted_raw=drawing.canonical(shifted_order);choose(shifted_raw,shifted_files);ready();blocked_raw=plan();blocked_report=json.loads(blocked_raw)
            assert blocked_raw==drawing.plan(shifted_raw,shifted_files) and blocked_report['status']=='blocked'
            assert any(w['reason']=='empty_or_disjoint_extent_no_overlay' and w['discipline']=='alcantarillado' for l in blocked_report['projection']['levels'] for w in l['warnings'])
            extents={m['discipline']:m['extent_m'] for m in blocked_report['projection']['levels'][0]['source_models']}
            assert extents['arquitectura'] and extents['alcantarillado'] and extents['alcantarillado'][0]>extents['arquitectura'][2]
            expect(page.locator('#drawing-steps')).to_contain_text('extensión observada de alcantarillado está vacía o no intersecta la extensión de arquitectura')
            expect(page.locator('#drawing-steps')).to_contain_text('No fuerces una superposición')
            expect(page.locator('#drawing-steps')).to_contain_text('No resuelve este bloqueo ni habilita este plan')
            expect(page.locator('#drawing-confirm-label')).to_be_hidden();expect(page.locator('#drawing-execute')).to_be_disabled();expect(page.locator('#drawing-result-section')).to_be_hidden()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert files==original and page.evaluate('localStorage.length===0&&sessionStorage.length===0') and all(x.startswith(base+'/') for x in urls)
            assert token not in '\n'.join(urls)
            # Reuse the exact already verified tiny draft/plan in a separate
            # browser context, with response transport mutation only. No
            # extra geometry worker or output production here.
            from smoke_local_drawing_portal_archive_adversarial import exercise
            from app.local_work_order_portal import ASSETS
            exercise(b,planned,zip_raw,json.loads(receipt),raw,files,ASSETS)
            b.close()
        print('PASS actual IFC two-sheet plan/confirmation/draft ZIP+same verification receipt; blocked/stale/forged plan and receipt rejected; no browser storage or external requests.',flush=True)
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
