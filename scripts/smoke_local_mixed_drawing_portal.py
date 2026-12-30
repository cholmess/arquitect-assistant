"""Actual local typed two-view native plan/confirmed draft/independent replay."""
import copy,hashlib,io,json,os,secrets,socket,struct,sys,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import declared_ifc_native as native
from app.core.cad_revision import sha,proposal_id
from test_declared_ifc_native import data
from smoke_exact_response import ControlledResponse
from smoke_local_drawing_portal_archive_adversarial import changed_zip,seal
from smoke_local_drawing_portal import reseal

def run():
    args,ids=data(True);name,source,inventory,declaration,template,recipe=args
    original=(source,inventory,declaration,template,recipe)
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    plans=ControlledResponse(app,'/mixed-drawing-plan');outputs=ControlledResponse(plans,'/mixed-drawing-execute')
    server=uvicorn.Server(uvicorn.Config(outputs,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            b=p.chromium.launch(**opts);page=b.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(30000);urls=[]
            page.on('request',lambda r:urls.append(r.url));page.goto(base+'/#'+token);page.locator('#mixed-panel > summary').press('Space')
            def one(k,n,raw):
                page.locator('#mixed-'+k).set_input_files({'name':n,'mimeType':'application/octet-stream','buffer':raw})
            def choose(r=recipe,i=inventory,d=declaration,s=source,t=template):
                for k,n,raw in [('recipe','recipe.json',r),('inventory','inventory.json',i),('declaration','declaration.json',d),('source',name,s),('template','office.dxf',t)]:one(k,n,raw)
            def ready():
                page.get_by_text('Cinco archivos exactos seleccionados',exact=False).wait_for();expect(page.locator('#mixed-prepare')).to_be_enabled()
            def dl(label):
                with page.expect_download() as ev:page.get_by_role('button',name=label,exact=True).click()
                return ev.value.path().read_bytes()
            def rejected_plan():
                page.locator('#mixed-prepare').click();expect(page.locator('#mixed-error')).not_to_be_empty()
                expect(page.locator('#mixed-plan-section')).to_be_hidden();expect(page.locator('#mixed-execute')).to_be_disabled()
            choose();ready();ticket=plans.arm();page.locator('#mixed-prepare').click();page.locator('#mixed-plan-section').wait_for()
            plan=dl('Descargar plan de vistas JSON exacto');assert plan==ticket.exact()==native.plan(*args)
            report=json.loads(plan);assert report['status']=='ready_for_exact_native_draft_confirmation' and len(report['sheets'])==2 and report['sheets'][1]['context_view_ids']==['A']
            assert report['geometry_proof']['views'][1]['counts']['omitted_occurrences']==1
            page.get_by_text('2 seleccionados · 1 con trazos · 1 omitidos',exact=False).wait_for()
            expect(page.locator('#mixed-execute')).to_be_disabled()
            # Exact source replacement invalidates every plan and consent.
            page.locator('#mixed-confirm').check();one('source',name,b'X'+source[1:]);page.get_by_text('Original IFC/DXF exacto no coincide',exact=False).wait_for();expect(page.locator('#mixed-plan-section')).to_be_hidden();expect(page.locator('#mixed-execute')).to_be_disabled()
            one('source',name,source);ready()
            # Hold a real successful worker response across selection change.
            held=plans.arm(hold=True)
            with page.expect_response(lambda r:r.url==base+'/mixed-drawing-plan') as event:page.locator('#mixed-prepare').click()
            assert event.value.status==200
            try:one('template','office.dxf',b'X'+template[1:]);page.get_by_text('Original IFC/DXF exacto no coincide',exact=False).wait_for()
            finally:held.release.set()
            assert held.exact()==plan;expect(page.locator('#mixed-plan-section')).to_be_hidden()
            one('template','office.dxf',template);ready()
            # Genuine plan bytes, transport only mutation and explicit rehash.
            fake={'plan':plan}
            def plan_route(route):route.fulfill(status=200,content_type='application/json',body=fake['plan'])
            page.route('**/mixed-drawing-plan',plan_route)
            def proof_mutation(x,fn):
                q=x['geometry_proof'];fn(q);q.pop('proof_sha256');q['proof_sha256']=proposal_id(q)
            for mutate in [
                lambda x:x.update(professional_approval=True),
                lambda x:x['sheets'][1].update(context_view_ids=[]),
                lambda x:x['sheets'][1]['native_component'].update(template_request_sha256='f'*64),
                lambda x:x['sheets'][1]['view_occurrence_evidence'][0]['counts'].update(omitted_occurrences=0),
                lambda x:proof_mutation(x,lambda q:q['views'][1]['counts'].update(excluded_nonopening_occurrences=0)),
                lambda x:proof_mutation(x,lambda q:q['views'][1]['selected'][0].update(step_id=999)),
                lambda x:proof_mutation(x,lambda q:q['views'][0].update(worker_view_binding_sha256='f'*64)),
                lambda x:x.update(legacy_reissue_compatible=True),
            ]:
                bad=json.loads(plan);mutate(bad);fake['plan']=reseal(bad,'confirmation_sha256');rejected_plan()
            fake['plan']=plan.replace(b'"professional_approval":false',b'"professional_approval":true,"professional_approval":false',1);rejected_plan()
            fake['plan']=plan;page.locator('#mixed-prepare').click();page.locator('#mixed-plan-section').wait_for();page.unroute('**/mixed-drawing-plan',plan_route)
            exact=outputs.arm();page.locator('#mixed-confirm').check();page.locator('#mixed-execute').click();page.locator('#mixed-result-section').wait_for()
            archive=dl('Descargar borradores de vistas ZIP');receipt=dl('Descargar recibo de vistas JSON exacto');wire=exact.exact();n=struct.unpack('>I',wire[:4])[0]
            assert receipt==wire[4:4+n] and archive==wire[4+n:] and receipt==native.verify(*args,plan,report['confirmation_sha256'],archive)
            r=json.loads(receipt);assert r['source_plan_reproduced'] is True and r['professional_approval'] is False and r['legacy_reissue_compatible'] is False
            assert r['counts']['verified_sheets']==2 and r['counts']['verified_artifacts']==4
            def change_manifest(fn):
                def mutate(parts):
                    out=[]
                    for name,value in parts:
                        if name=='manifest.json':
                            m=json.loads(value);fn(m);value=native.work.canonical(m)
                        out.append((name,value))
                    return out
                z=changed_zip(archive,mutate);q=copy.deepcopy(r)
                with zipfile.ZipFile(io.BytesIO(z)) as f:q['manifest_sha256']=sha(f.read('manifest.json'))
                return seal(q,z)
            fake_wire={'body':wire}
            def result_route(route):route.fulfill(status=200,content_type='application/octet-stream',body=fake_wire['body'])
            page.route('**/mixed-drawing-execute',result_route)
            attack=[seal({**r,'professional_approval':True},archive),seal({**r,'source_plan_reproduced':False},archive),seal({**r,'legacy_reissue_compatible':True},archive),
                    change_manifest(lambda m:m['sheets'][1].update(context_view_ids=[])),
                    change_manifest(lambda m:m['sheets'][0]['native_titleblock'].update(editable_attributes=0)),
                    change_manifest(lambda m:m.update(professional_approval=True)),
                    seal(r,changed_zip(archive,lambda p:p+[('unexpected.pdf',b'X')]))]
            for fake_wire['body'] in attack:
                page.locator('#mixed-confirm').check();page.locator('#mixed-execute').click();expect(page.locator('#mixed-error')).not_to_be_empty();expect(page.locator('#mixed-result-section')).to_be_hidden()
            fake_wire['body']=wire;page.locator('#mixed-confirm').check();page.locator('#mixed-execute').click();page.locator('#mixed-result-section').wait_for();assert dl('Descargar borradores de vistas ZIP')==archive
            page.unroute('**/mixed-drawing-execute',result_route)
            # Real blocked geometry: selected high occurrence alone emits no
            # primary traces, although explicit context has good geometry.
            d=json.loads(declaration);d['views'][1]['selected_occurrences']=[ids[2]];d=native.work.canonical(d)
            c=json.loads(recipe);c['declaration_raw']=native.work.ident(d);c=native.work.canonical(c)
            choose(r=c,d=d);ready();ticket=plans.arm();page.locator('#mixed-prepare').click();page.locator('#mixed-plan-section').wait_for();assert json.loads(ticket.exact())['status']=='blocked'
            expect(page.locator('#mixed-confirm-label')).to_be_hidden();expect(page.locator('#mixed-execute')).to_be_disabled()
            assert original==(source,inventory,declaration,template,recipe)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0') and all(x.startswith(base+'/') for x in urls) and token not in '\n'.join(urls)
            # Reuse the already generated independently verified pair in
            # another browser context; no new extraction or native worker.
            from smoke_local_mixed_drawing_portal_adversarial_extra import exercise
            from app.local_work_order_portal import ASSETS
            exercise(b,args,ids,plan,archive,r,ASSETS)
            b.close()
        print('PASS typed two mixed IFC views, selected/excluded/context and omission exact; genuine plan/ZIP/receipt independent reverify; stale source/held response, 16 rehashed/duplicate/extra attacks and blocked scope refused; no external/storage/approval.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
