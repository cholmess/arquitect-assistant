"""Opt-in authored Tag labels in typed mixed portal; no label inference."""
import copy,hashlib,io,json,os,secrets,socket,struct,sys,threading,time,zipfile
from pathlib import Path
import fitz
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import declared_ifc_native as native
from app.core.cad_revision import sha
from test_declared_ifc_literal_tags import labelled
from smoke_exact_response import ControlledResponse
from smoke_local_drawing_portal_archive_adversarial import changed_zip,seal
from smoke_local_drawing_portal import reseal

def run():
    args,ids,cat=labelled(True);name,source,inventory,declaration,template,recipe=args
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port);plans=ControlledResponse(app,'/mixed-drawing-plan');outputs=ControlledResponse(plans,'/mixed-drawing-execute')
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
            def one(k,n,raw):page.locator('#mixed-'+k).set_input_files({'name':n,'mimeType':'application/octet-stream','buffer':raw})
            def select_recipe(raw):one('recipe','recipe.json',raw)
            def ready():page.get_by_text('Cinco archivos exactos seleccionados',exact=False).wait_for();expect(page.locator('#mixed-prepare')).to_be_enabled()
            def dl(label):
                with page.expect_download() as ev:page.get_by_role('button',name=label,exact=True).click()
                return ev.value.path().read_bytes()
            for k,n,raw in [('recipe','recipe.json',recipe),('inventory','inventory.json',inventory),('declaration','declaration.json',declaration),('source',name,source),('template','office.dxf',template)]:one(k,n,raw)
            ready();ticket=plans.arm();page.locator('#mixed-prepare').click();page.locator('#mixed-plan-section').wait_for();plan=dl('Descargar plan de vistas JSON exacto')
            assert plan==ticket.exact()==native.plan(*args);report=json.loads(plan)
            assert report['schema']==native.TAG_PLAN and report['sheets'][0]['literal_tag_labels']==[] and report['literal_tag_label_evidence']['selected_labels']==1
            label=report['sheets'][1]['literal_tag_labels'][0];assert label['tag']=='EQ-L01' and label['occurrence']==ids[1]
            page.get_by_text('EQ-L01',exact=False).first.wait_for();page.get_by_text('1 etiqueta literal declarada',exact=False).first.wait_for();expect(page.locator('#mixed-execute')).to_be_disabled()
            # Wrong tag and placement are real backend abstentions, not
            # simulated parser failures or accepted hidden geometry.
            for change in ('tag','anchor'):
                r=json.loads(recipe)
                if change=='tag':r['literal_tag_labels']['labels'][0]['tag']='INVENTED'
                else:r['literal_tag_labels']['labels'][0]['placement']={'mode':'absolute_xy','anchor_m':[999,999]}
                select_recipe(native.work.canonical(r));ready()
                with page.expect_response(lambda r:r.url==base+'/mixed-drawing-plan') as ev:page.locator('#mixed-prepare').click()
                assert ev.value.status==422;expect(page.locator('#mixed-error')).not_to_be_empty();expect(page.locator('#mixed-plan-section')).to_be_hidden();expect(page.locator('#mixed-execute')).to_be_disabled()
            select_recipe(recipe);ready()
            fake={'plan':plan}
            def plan_route(route):route.fulfill(status=200,content_type='application/json',body=fake['plan'])
            page.route('**/mixed-drawing-plan',plan_route)
            def reject_plan():
                page.locator('#mixed-prepare').click();expect(page.locator('#mixed-error')).not_to_be_empty();expect(page.locator('#mixed-plan-section')).to_be_hidden();expect(page.locator('#mixed-execute')).to_be_disabled()
            def selected(x):return x['sheets'][1]['literal_tag_labels'][0]
            mutations=[
                lambda x:x.update(schema=native.PLAN),
                lambda x:x['literal_tag_label_evidence'].update(selected_labels=0),
                lambda x:x['literal_tag_label_evidence'].update(tag_catalog_sha256='f'*64),
                lambda x:selected(x).update(tag='WRONG'),
                lambda x:selected(x).update(tag_utf8_sha256='f'*64),
                lambda x:selected(x).update(source_sha256='f'*64),
                lambda x:selected(x).update(occurrence=ids[2]),
                lambda x:selected(x)['anchor_m'].__setitem__(0,selected(x)['anchor_m'][0]+.1),
                lambda x:selected(x).update(height_m=.13),
                lambda x:selected(x).update(placement={'mode':'absolute_xy','anchor_m':[0,0]}),
                lambda x:x['sheets'][0]['literal_tag_labels'].append(copy.deepcopy(selected(x))),
                lambda x:selected(x).update(professional_approval=True),
            ]
            for mutate in mutations:
                bad=json.loads(plan);mutate(bad);fake['plan']=reseal(bad,'confirmation_sha256');reject_plan()
            fake['plan']=plan;page.locator('#mixed-prepare').click();page.locator('#mixed-plan-section').wait_for();page.unroute('**/mixed-drawing-plan',plan_route)
            exact=outputs.arm();page.locator('#mixed-confirm').check();page.locator('#mixed-execute').click();page.locator('#mixed-result-section').wait_for()
            archive=dl('Descargar borradores de vistas ZIP');receipt=dl('Descargar recibo de vistas JSON exacto');wire=exact.exact();n=struct.unpack('>I',wire[:4])[0]
            assert receipt==wire[4:4+n] and archive==wire[4+n:] and receipt==native.verify(*args,plan,report['confirmation_sha256'],archive)
            r=json.loads(receipt);assert r['schema']==native.TAG_RECEIPT and r['literal_tags_rechecked'] is True and r['counts']['verified_literal_tag_labels']==1 and r['professional_approval'] is False
            page.get_by_text('1 etiqueta literal',exact=False).last.wait_for()
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                assert json.loads(z.read('manifest.json'))['schema']==native.TAG_ARCHIVE
                with fitz.open(stream=z.read('views/E/E01.pdf'),filetype='pdf') as pdf:assert 'EQ-L01' in pdf[0].get_text() and 'EQ-H01' not in pdf[0].get_text()
                with fitz.open(stream=z.read('views/A/A01.pdf'),filetype='pdf') as pdf:assert 'EQ-L01' not in pdf[0].get_text()
            def changed_manifest(fn):
                def mutate(parts):
                    out=[]
                    for n,value in parts:
                        if n=='manifest.json':
                            m=json.loads(value);fn(m);value=native.work.canonical(m)
                        out.append((n,value))
                    return out
                z=changed_zip(archive,mutate);q=copy.deepcopy(r)
                with zipfile.ZipFile(io.BytesIO(z)) as f:q['manifest_sha256']=sha(f.read('manifest.json'))
                return seal(q,z)
            fake_wire={'body':wire}
            def result_route(route):route.fulfill(status=200,content_type='application/octet-stream',body=fake_wire['body'])
            page.route('**/mixed-drawing-execute',result_route)
            changed=copy.deepcopy(r);changed['sheets'][1]['literal_tag_labels'][0]['tag']='WRONG'
            count=copy.deepcopy(r);count['counts']['verified_literal_tag_labels']=2
            pixel=copy.deepcopy(r);pixel['sheets'][1]['native_pdf_emission']['pixel_visibility_verified']=True
            attacks=[seal(changed,archive),seal(count,archive),seal(pixel,archive),seal({**r,'literal_tags_rechecked':False},archive),
                     seal({**r,'schema':native.RECEIPT},archive),seal({**r,'professional_approval':True},archive),
                     changed_manifest(lambda m:m['sheets'][1]['literal_tag_labels'][0].update(height_m=.13)),
                     changed_manifest(lambda m:m['sheets'][1]['native_titleblock'].update(original_entities_verified=0)),
                     changed_manifest(lambda m:m.update(schema=native.ARCHIVE))]
            # Coherent reseal of a valid generated DXF, with the exact
            # selected modelspace literal removed. Geometry and ZIP remain.
            import ezdxf
            def changed_dxf(change):
                path='views/E/E01.dxf'
                with zipfile.ZipFile(io.BytesIO(archive)) as f:
                    doc=ezdxf.read(io.StringIO(f.read(path).decode()))
                label=doc.modelspace().query('TEXT')[0];change(doc,label)
                stream=io.StringIO();doc.write(stream);raw=stream.getvalue().encode(doc.output_encoding)
                q=copy.deepcopy(r);q['sheets'][1]['files'][path]=sha(raw)
                def mutate(parts):
                    out=[]
                    for name,value in parts:
                        if name==path:value=raw
                        if name=='manifest.json':
                            m=json.loads(value);m['sheets'][1]['files'][path]=sha(raw);m['sheets'][1]['native_titleblock']['output_sha256']=sha(raw);value=native.work.canonical(m)
                        out.append((name,value))
                    return out
                z=changed_zip(archive,mutate)
                with zipfile.ZipFile(io.BytesIO(z)) as f:q['manifest_sha256']=sha(f.read('manifest.json'))
                return seal(q,z)
            attacks.extend([
                changed_dxf(lambda doc,label:doc.modelspace().delete_entity(label)),
                changed_dxf(lambda doc,label:setattr(label.dxf,'text','FAKE')),
                changed_dxf(lambda doc,label:setattr(label.dxf,'insert',(1.46,1.7,0))),
                changed_dxf(lambda doc,label:label.set_xdata('ARQUITECT',[(1000,sha(source)),(1000,ids[1]['guid']),(1071,ids[1]['step_id']+1)])),
            ])
            for fake_wire['body'] in attacks:
                page.locator('#mixed-confirm').check();page.locator('#mixed-execute').click();expect(page.locator('#mixed-error')).not_to_be_empty();expect(page.locator('#mixed-result-section')).to_be_hidden()
            fake_wire['body']=wire;page.locator('#mixed-confirm').check();page.locator('#mixed-execute').click();page.locator('#mixed-result-section').wait_for();assert dl('Descargar borradores de vistas ZIP')==archive;page.unroute('**/mixed-drawing-execute',result_route)
            # Same numeric anchor, changed explicit declaration mode: stale
            # exact plan/consent revoked before fresh read-only plan.
            changed=json.loads(recipe);changed['literal_tag_labels']['labels'][0]['placement']={'mode':'absolute_xy','anchor_m':label['anchor_m']}
            select_recipe(native.work.canonical(changed));ready();expect(page.locator('#mixed-result-section')).to_be_hidden();expect(page.locator('#mixed-execute')).to_be_disabled()
            ticket=plans.arm();page.locator('#mixed-prepare').click();page.locator('#mixed-plan-section').wait_for();fresh=json.loads(ticket.exact())
            assert fresh['confirmation_sha256']!=report['confirmation_sha256'] and fresh['sheets'][1]['literal_tag_labels'][0]['anchor_m']==label['anchor_m']
            expect(page.locator('#mixed-confirm')).not_to_be_checked()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0') and all(x.startswith(base+'/') for x in urls) and token not in '\n'.join(urls)
            b.close()
        print('PASS exact opt-in authored literal Tag label, two typed native views, independent receipt/PDF proof; 12 plan and 13 receipt/manifest/DXF attacks rejected, wrong Tag/placement actual 422, changed placement declaration invalidates confirmation.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
