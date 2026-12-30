"""Actual native stationery profile reuse, separate new project and hostile imports."""
import copy,hashlib,io,json,secrets,socket,sys,threading,time
from pathlib import Path
import ezdxf,uvicorn
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import drawing_order_composer as core,drawing_production_work_order as drawing
from test_drawing_production_work_order import scenario
from test_drawing_order_composer import choices_from_order
from generate_mixed_native_training import make_template
from smoke_browser_options import chromium_options


def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port);requests=[]
    async def capture(scope,receive,send):
        if scope.get('path')!='/drawing-compose-preview':return await app(scope,receive,send)
        segments=[]
        async def read():
            msg=await receive()
            if msg.get('type')=='http.request':segments.append(msg.get('body',b''))
            return msg
        await app(scope,read,send)
        h=dict(scope['headers']);body=b''.join(segments);a=int(h[b'x-drawing-inventory-length']);b=int(h[b'x-drawing-choices-length']);requests.append((body[:a],body[a:a+b]))
    server=uvicorn.Server(uvicorn.Config(capture,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        template,request,placement=make_template()
        order_a,files_a=scenario();order_b,files_b=scenario()
        assert files_a['arq.ifc']!=files_b['arq.ifc'] and files_a['san.ifc']!=files_b['san.ifc']
        project_a='PROFILE-PROJECT-A';project_b='PROFILE-PROJECT-B'
        with sync_playwright() as p:
            browser=p.chromium.launch(**chromium_options());page=browser.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(40000)
            urls=[];posts=[];errors=[];page.on('request',lambda r:(urls.append(r.url),posts.append(r.url) if r.method=='POST' else None));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/#'+token)
            page.locator('#drawing-panel > summary').click();page.locator('#drawing-compose-panel > summary').click()
            def g(k,parent=None):return (parent or page.locator('#dc-guided-form')).locator(f'[data-key="{k}"]')
            def f(n,b):return {'name':n,'mimeType':'application/octet-stream','buffer':b}
            def download(selector):
                with page.expect_download() as d:page.locator(selector).click()
                return Path(d.value.path()).read_bytes()
            def inventory(sources,name,blob,mode='combined'):
                page.locator('#dc-models').set_input_files([f(n,sources[n]) for n in ('arq.ifc','san.ifc')]);page.locator('#dc-template').set_input_files(f(name,blob));page.locator('#dc-read').click();page.locator('#dc-observed').wait_for()
                page.locator('#dc-mode').select_option(mode)
                if mode=='combined':
                    page.locator('#dc-layout').select_option('TRAINING_A3')
                    for layer in ('TRAIN_FRAME','TRAIN_TITLE','TRAIN_GUIDE'):page.locator(f'#dc-layers input[value="{layer}"]').check()
                    page.locator('#dc-paper').click()
                page.locator('#dc-choices-section').wait_for();expect(page.locator('#dc-operation')).to_be_empty()
                return download('#dc-download-inventory')
            def open_profile():
                panel=page.locator('#dc-profile-panel')
                if not panel.evaluate('x=>x.open'):panel.locator(':scope > summary').click()
            def fill_project(order,project):
                cfg=order['compiler_manifest'];profile=cfg['sheet_profile']
                for k,v in [('work_order_id',project+'-ORDER'),('reference','Explicit new project common metre frame'),('project_code',project),('project_title',project),('office','Training office'),('purpose','Documentary draft')]:g(k).fill(v)
                g('confirm_common').check();g('paper').select_option('A3');g('scale').select_option('50');g('room_tags').select_option('no')
                for i,s in enumerate(order['sources']):page.locator(f'#dc-guided-form [data-key=discipline][data-source="{i}"]').select_option(s['discipline'])
                for j,l in enumerate(cfg['levels']):
                    g('add-level').click();row=page.locator('#dc-guided-form [data-level]').nth(j)
                    for k in ('level','section_z','band_bottom','band_top'):g(k,row).fill(str(l[k]))
                    for i,s in enumerate(order['sources']):
                        b=next(x for x in s['level_bindings'] if x['level']==l['level']);row.locator(f'[data-key=storey][data-source="{i}"]').select_option(str(b['storey_step_id']))
                        sh=row.locator(f'[data-sheet=true][data-source="{i}"]');fields={'sheet_id':project[-1]+str(i+1),'title':'Current '+s['discipline'],'revision':'R0' if project==project_a else 'R2','date':'2000-01-01','prepared_by':'Exercise operator'}
                        for k,v in fields.items():g(k,sh).fill(v)
            def fill_stationery():
                g('insert_handle').select_option(request['insert_handle'])
                for h in request['static_text_handles']:page.locator(f'#dc-guided-form [data-key=static_text_handle][value="{h}"]').check()
                for field in request['fields']:page.locator(f'#dc-guided-form [data-key=field_role][data-tag="{field["tag"]}"]').select_option(field['role'])
                for d in g('paper_decision').all():
                    h=d.get_attribute('data-handle');d.select_option('geometry' if h in request['paper_geometry_handles'] else 'static' if h in request['paper_static_text_handles'] else 'exclude')
                for pre,key in [('reserved','reserved_rect_mm'),('viewport','viewport_rect_mm')]:
                    for i,v in enumerate(placement[key]):g(pre+str(i)).fill(str(v))
                for j,rect in enumerate(placement['paper_reserved_rects_mm']):
                    g('add-paper-region').click()
                    for i,v in enumerate(rect):g('paper_rect'+str(i)).nth(j).fill(str(v))
                for i,v in enumerate(placement['draft_warning_insert_mm']):g('warning'+str(i)).fill(str(v))
            def reaffirm(project):
                g('sample_sheet_id').select_option(project[-1]+'1')
                for k in ('confirm_common','blank_stationery','paper_mm','confirm_reserved_area'):g(k).check()
            def review(inv,files):
                page.locator('#dc-preview').click();page.locator('#dc-confirm-section').wait_for()
                observed_inv,c=requests[-1];assert observed_inv==inv
                r=core.compose(inv,c,files);assert page.locator('#dc-preview-json').text_content().encode()==r
                return c,r
            def import_profile(blob,accepted=True):
                open_profile();page.locator('#dc-profile-import').set_input_files(f('reuse.json',blob))
                if accepted:
                    page.locator('#dc-profile-preview').wait_for();expect(page.locator('#dc-profile-apply')).to_be_enabled()
                else:
                    expect(page.locator('#dc-error')).not_to_be_empty();assert page.locator('#dc-profile-preview').is_hidden() and page.locator('#dc-profile-apply').is_disabled()
            def held_import(blob,change):
                open_profile()
                page.evaluate("""()=>{const original=File.prototype.arrayBuffer;window.__profileOriginal=original;window.__releaseHeldProfile=null;File.prototype.arrayBuffer=async function(){if(this.name==='held-profile.json')await new Promise(resolve=>window.__releaseHeldProfile=resolve);return original.call(this);};}""")
                page.locator('#dc-profile-import').set_input_files(f('held-profile.json',blob))
                for _ in range(200):
                    if page.evaluate('Boolean(window.__releaseHeldProfile)'):break
                    page.wait_for_timeout(20)
                assert page.evaluate('Boolean(window.__releaseHeldProfile)')
                try:change()
                finally:page.evaluate('()=>{window.__releaseHeldProfile();File.prototype.arrayBuffer=window.__profileOriginal;}')
                page.wait_for_timeout(100)
                expect(page.locator('#dc-profile-preview')).to_be_hidden();expect(page.locator('#dc-profile-apply')).to_be_disabled()
            files=dict(files_a);files['office.dxf']=template
            inv_a=inventory(files,'office.dxf',template);fill_project(order_a,project_a);fill_stationery();open_profile()
            # Export requires no permission or project approval and includes
            # neither these declarations nor the explicit current sheet.
            assert not g('blank_stationery').is_checked()
            raw=download('#dc-profile-export');profile=json.loads(raw)
            assert set(profile)=={'schema','template_identity','mode','catalog_sha256','request','placement','profile_sha256'}
            assert profile['template_identity']==drawing.ident(template)
            assert profile['mode']=='combined' and len(profile['request']['fields'])==6
            assert not any(x in raw for x in [project_a.encode(),b'arq.ifc',b'san.ifc',b'office.dxf',b'confirm_',b'approval',b'sample_sheet_id',b'work_order_id',b'frame_declaration',b'"value"'])
            assert profile['request']=={k:v for k,v in request.items() if not k.startswith('confirm_')}
            assert profile['placement']=={k:v for k,v in placement.items() if k!='confirm_reserved_area'}
            reaffirm(project_a);c_a,review_a=review(inv_a,files);page.locator('#dc-confirm').check()
            import_profile(raw);assert page.locator('#dc-confirm-section').is_hidden() and page.locator('#dc-compose').is_disabled()
            role=page.locator('#dc-guided-form [data-key=discipline][data-source="1"]');previous=role.input_value()
            held_import(raw,lambda:role.select_option('hvac'));role.select_option(previous)
            held_import(raw,lambda:page.locator('#dc-advanced').check());page.locator('#dc-advanced').uncheck()
            held_import(raw,lambda:page.locator('#dc-models').set_input_files([f(n,files_b[n]) for n in ('arq.ifc','san.ifc')]))
            # Exact same template bytes under a different filename, entirely
            # new IFC originals and explicit new project/sheet declarations.
            files=dict(files_b);del files['office.dxf'];files['renamed-paper.dxf']=template
            inv_b=inventory(files,'renamed-paper.dxf',template);fill_project(order_b,project_b)
            assert g('insert_handle').input_value()=='' and g('reserved0').input_value()=='' and g('sample_sheet_id').input_value()==''
            for k in ('blank_stationery','paper_mm','confirm_reserved_area','font_substitution','discard_xdata'):g(k).check()
            import_profile(raw)
            assert g('insert_handle').input_value()=='' and g('reserved0').input_value()=='' # preview never applies
            page.locator('#dc-profile-apply').click();expect(page.locator('#dc-profile-status')).to_contain_text('SIN CONFIRMAR')
            for k in ('confirm_common','blank_stationery','paper_mm','confirm_reserved_area','font_substitution','discard_xdata'):assert not g(k).is_checked()
            assert g('sample_sheet_id').input_value()=='' and g('project_code').input_value()==project_b
            assert g('paper').input_value()=='A3' and g('scale').input_value()=='50'
            assert g('insert_handle').input_value()==request['insert_handle']
            assert len(g('paper_rect0').all())==len(placement['paper_reserved_rects_mm'])
            for j,rect in enumerate(placement['paper_reserved_rects_mm']):
                for i,v in enumerate(rect):assert float(g('paper_rect'+str(i)).nth(j).input_value())==v
            # Re-export exact neutral decisions now, independently verifying
            # same template/catalogue profile despite new source and filename.
            assert download('#dc-profile-export')==raw
            reaffirm(project_b);c_b,review_b=review(inv_b,files);q_a,q_b=json.loads(c_a),json.loads(c_b)
            assert q_a['template_selection']['request']==q_b['template_selection']['request']
            assert q_a['template_selection']['placement']==q_b['template_selection']['placement']
            assert q_a['template_selection']['name']!=q_b['template_selection']['name'] and q_a['sheet_profile']!=q_b['sheet_profile']
            page.locator('#dc-confirm').check();page.locator('#dc-compose').click();page.locator('#dc-result').wait_for()
            candidate=download('#dc-download-order')
            assert candidate==core.compose(inv_b,c_b,files,json.loads(review_b)['required_template_confirmation_sha256'])
            assert not any(u.endswith(('/drawing-plan','/drawing-execute')) for u in posts)
            # Coherently re-sealed unknown keys, old values/permissions,
            # duplicates, mismatched identity/catalogue and bad placement.
            def reseal(x):
                x.pop('profile_sha256',None);x['profile_sha256']=drawing.sha(drawing.canonical(x));return drawing.canonical(x)
            hostile=[]
            for mutate in [
                lambda x:x.update(project={'old':'PRIVATE'}),
                lambda x:x['request']['fields'][0].update(value='PRIVATE-OLD'),
                lambda x:x['request'].update(confirm_blank_stationery=True),
                lambda x:x['request']['fields'][1].update(role=x['request']['fields'][0]['role']),
                lambda x:x['request']['paper_geometry_handles'].append(x['request']['paper_geometry_handles'][0]),
                lambda x:x['request']['paper_geometry_handles'].reverse(),
                lambda x:x['request']['fields'].reverse(),
                lambda x:x['request'].update(insert_handle='FFFF'),
                lambda x:x['placement'].update(viewport_rect_mm=x['placement']['reserved_rect_mm']),
                lambda x:x['template_identity'].update(bytes=x['template_identity']['bytes']+1),
                lambda x:x.update(catalog_sha256='0'*64),
            ]:
                x=copy.deepcopy(profile);mutate(x);hostile.append(reseal(x))
            hostile.append(raw.replace(b'"mode":',b'"mode":"combined","mode":',1))
            # Same mathematical coordinate but different typed lexical
            # representation must not borrow a profile digest.
            import re
            match=re.search(rb'"reserved_rect_mm":\[(\d+)',raw);assert match
            hostile.append(raw[:match.end()]+b'.0'+raw[match.end():])
            for b in hostile:import_profile(b,False)
            assert page.locator('#dc-result').is_hidden() and page.locator('#dc-confirm-section').is_hidden()
            # Different mode cannot reuse the combined profile even with
            # exact same current template bytes.
            held_import(raw,lambda:page.locator('#dc-mode').select_option('block'));inventory(files,'renamed-paper.dxf',template,'block');assert page.locator('#dc-profile-preview').is_hidden() and page.locator('#dc-profile-apply').is_disabled();import_profile(raw,False)
            # Same-name but altered actual valid template bytes; re-read new
            # catalogue and reject the old profile by identity.
            doc=ezdxf.read(io.StringIO(template.decode()));doc.header['$LTSCALE']=2
            stream=io.StringIO();doc.write(stream);changed=stream.getvalue().encode(doc.output_encoding);assert changed!=template
            # A pending profile for the old exact template must not survive
            # replacing the selected same-name template during its read.
            inventory(files,'renamed-paper.dxf',template)
            held_import(raw,lambda:page.locator('#dc-template').set_input_files(f('renamed-paper.dxf',changed)))
            inventory(files,'renamed-paper.dxf',changed);import_profile(raw,False)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
            assert all(u.startswith(base+'/') and token not in u for u in urls)
            assert page.evaluate('Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0')
            browser.close()
        print('PASS: original two-project same-byte renamed stationery profile; 6 mappings, 5 direct paper decisions, 34 numeric entries reused; exact candidate and explicit new choices; permissions/consent reset, 15 hostile imports refused and 5 held stale imports revoked, no plan/execute, no storage or external requests.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
