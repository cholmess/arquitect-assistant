"""Actual no-JSON ordinary native operator flow on original synthetic sources."""
import copy,hashlib,io,json,secrets,socket,sys,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import drawing_order_composer as core,drawing_production_work_order as drawing
from test_drawing_order_composer import choices_from_order
from test_drawing_production_work_order import scenario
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
        h=dict(scope['headers']);body=b''.join(segments);a=int(h[b'x-drawing-inventory-length']);b=int(h[b'x-drawing-choices-length'])
        requests.append((body[:a],body[a:a+b]))
    server=uvicorn.Server(uvicorn.Config(capture,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        order,original=scenario();files=original.copy()
        with sync_playwright() as p:
            browser=p.chromium.launch(**chromium_options());page=browser.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(45000)
            posts=[];urls=[];errors=[];page.on('request',lambda r:(urls.append(r.url),posts.append(r.url) if r.method=='POST' else None));page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(base+'/#'+token);page.locator('#drawing-panel > summary').click();page.locator('#drawing-compose-panel > summary').click()
            def f(n):return {'name':n,'mimeType':'application/octet-stream','buffer':files[n]}
            def download(selector):
                with page.expect_download() as d:page.locator(selector).click()
                return Path(d.value.path()).read_bytes()
            def select_mode(mode,layout=None,layers=None):
                page.locator('#dc-models').set_input_files([f('arq.ifc'),f('san.ifc')]);page.locator('#dc-template').set_input_files(f('office.dxf'));page.locator('#dc-read').click();page.locator('#dc-observed').wait_for()
                page.locator('#dc-mode').select_option(mode)
                if mode!='block':
                    page.locator('#dc-layout').select_option(layout)
                    for layer in layers:page.locator(f'#dc-layers input[value="{layer}"]').check()
                    page.locator('#dc-paper').click()
                page.locator('#dc-choices-section').wait_for();expect(page.locator('#dc-operation')).to_be_empty()
                assert not page.locator('#dc-advanced').is_checked() and page.locator('#dc-choices').is_hidden()
                raw=download('#dc-download-inventory');observed=json.loads(raw)
                unit_summary=page.locator('#dc-unit-summary')
                for src in observed['sources']:
                    u=src['unit_evidence'];assert u['prefix']=='MILLI' and u['name']=='METRE' and u['metres_per_unit']==0.001
                    expect(unit_summary).to_contain_text(src['identity']['name']+' · Unidad IFC observada: MILLI METRE (IfcSIUnit) · factor informado: 1 unidad = 0.001 m.')
                expect(unit_summary).to_contain_text('Niveles, corte y banda se declaran en metros')
                expect(unit_summary).to_contain_text('ni se acredita alineación o marco común')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                return raw
            def control(k,parent=None):return (parent or page.locator('#dc-guided-form')).locator(f'[data-key="{k}"]')
            def fill(q,mode,demonstrate=False):
                g=page.locator('#dc-guided-form');profile=q['sheet_profile'];tpl=q['template_selection'];req=tpl['request'];place=tpl['placement']
                assert control('work_order_id').input_value()=='' and control('paper').input_value()=='' and control('sample_sheet_id').input_value()==''
                if demonstrate:
                    group=page.locator('#dc-guided-form > div > details').first;group.locator('summary').first.press('Space');assert not group.evaluate('e=>e.open')
                    expect(group.locator('summary').first).to_contain_text('decisiones pendientes')
                    before=len(requests);page.locator('#dc-preview').click();expect(page.locator('#dc-error')).to_contain_text('Completa');assert len(requests)==before
                    assert group.evaluate('e=>e.open');expect(control('work_order_id')).to_be_focused()
                for k,v in [('work_order_id',q['work_order_id']),('reference',q['frame_declaration']['reference']),('project_code',profile['project_code']),('project_title',profile['project_title']),('office',profile['office']),('purpose',profile['purpose'])]:control(k).fill(v)
                control('confirm_common').check();control('paper').select_option(q['paper']);control('scale').select_option(str(q['scale']));control('room_tags').select_option('yes' if q['room_tags'] else 'no')
                for i,s in enumerate(q['sources']):
                    e=g.locator(f'[data-key=discipline][data-source="{i}"]');assert e.input_value()=='';e.select_option(s['discipline'])
                for j,l in enumerate(q['levels']):
                    control('add-level').click();row=g.locator('[data-level]').nth(j)
                    for k in ('level','section_z','band_bottom','band_top'):control(k,row).fill(str(l[k]))
                    for i,s in enumerate(q['sources']):
                        binding=next(b for b in s['level_bindings'] if b['level']==l['level']);e=row.locator(f'[data-key=storey][data-source="{i}"]');assert e.input_value()=='';assert binding['storey_guid'] in e.text_content();e.select_option(str(binding['storey_step_id']))
                        sheet=next(x for x in profile['sheets'] if x['level']==l['level'] and x['discipline']==s['discipline']);frow=row.locator(f'[data-sheet=true][data-source="{i}"]')
                        for k in ('sheet_id','title','revision','date','prepared_by'):control(k,frow).fill(sheet[k])
                if demonstrate:
                    # A second level has distinct explicitly blank bindings and
                    # blank sheet metadata; removing it revokes earlier review.
                    control('add-level').click();new=g.locator('[data-level]').last
                    assert new.locator('[data-key=storey]').first.input_value()=='' and new.locator('[data-key=sheet_id]').first.input_value()==''
                    control('remove-level',new).click();assert g.locator('[data-level]').count()==len(q['levels'])
                control('sample_sheet_id').select_option(tpl['sample_sheet_id'])
                if mode!='flat':
                    control('insert_handle').select_option(req['insert_handle'])
                    for x in req['static_text_handles']:g.locator(f'[data-key=static_text_handle][value="{x}"]').check()
                    for field in req['fields']:g.locator(f'[data-key=field_role][data-tag="{field["tag"]}"]').select_option(field['role'])
                if mode in ('flat','combined'):
                    for d in g.locator('[data-key=paper_decision]').all():
                        handle=d.get_attribute('data-handle')
                        if mode=='combined':
                            val='geometry' if handle in req['paper_geometry_handles'] else 'static' if handle in req['paper_static_text_handles'] else 'exclude'
                        else:
                            val='geometry' if handle in req['geometry_handles'] else 'static' if handle in req['static_text_handles'] else 'field' if any(f['source_handle']==handle for f in req['fields']) else 'exclude'
                        d.select_option(val)
                        if val=='field':
                            field=next(f for f in req['fields'] if f['source_handle']==handle);g.locator(f'[data-key=flat_tag][data-handle="{handle}"]').fill(field['tag']);g.locator(f'[data-key=flat_role][data-handle="{handle}"]').select_option(field['role'])
                    if req['confirm_standard_font_substitution']:control('font_substitution').check()
                    if req['confirm_discard_xdata']:control('discard_xdata').check()
                for prefix,key in [('reserved','reserved_rect_mm'),('viewport','viewport_rect_mm')]:
                    for i,v in enumerate(place[key]):control(prefix+str(i)).fill(str(v))
                if mode=='combined':
                    for j,rect in enumerate(place['paper_reserved_rects_mm']):
                        control('add-paper-region').click()
                        for i,v in enumerate(rect):control('paper_rect'+str(i)).nth(j).fill(str(v))
                    for i,v in enumerate(place['draft_warning_insert_mm']):control('warning'+str(i)).fill(str(v))
                for k in ('blank_stationery','paper_mm','confirm_reserved_area'):control(k).check()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                if demonstrate:
                    def reject(e,set_bad):
                        old=e.input_value();before=len(posts);set_bad(e);page.locator('#dc-preview').click()
                        expect(page.locator('#dc-error')).not_to_be_empty();assert len(posts)==before
                        (e.select_option(old) if e.evaluate("e=>e.tagName==='SELECT'") else e.fill(old))
                    reject(g.locator('[data-key=discipline][data-source="1"]'),lambda e:e.select_option('arquitectura'))
                    role=g.locator('[data-key=field_role]').filter(has=page.locator('option[value=revision]')).all()
                    rev=next(e for e in role if e.input_value()=='revision')
                    reject(rev,lambda e:e.select_option(''))
                    reject(control('reserved0'),lambda e:e.fill(''))
                    reject(control('band_bottom').first,lambda e:e.evaluate("e=>{e.value='1e-999';e.dispatchEvent(new Event('input',{bubbles:true}));}"))
                    row=g.locator('[data-level]').first;detail=row.locator('xpath=../..');before=len(posts)
                    low=control('band_bottom',row);old=low.input_value();low.fill('')
                    detail.locator('summary').first.press('Space');assert not detail.evaluate('e=>e.open')
                    expect(detail.locator('summary').first).to_contain_text('Nivel 1')
                    expect(detail.locator('summary').first).to_contain_text('decisiones pendientes')
                    page.locator('#dc-preview').click();expect(page.locator('#dc-error')).to_contain_text('banda inferior');assert len(posts)==before
                    assert detail.evaluate('e=>e.open');expect(low).to_be_focused();low.fill(old)
                    detail.locator('summary').first.press('Space');expect(detail.locator('summary').first).to_contain_text('sin verificar')
                    detail.locator('summary').first.press('Enter');assert detail.evaluate('e=>e.open')
                    assert low.input_value()==old and page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                # Shared portable neutral profile roundtrip in all three
                # stationery modes; explicit current approvals must be new.
                panel=page.locator('#dc-profile-panel')
                if not panel.evaluate('x=>x.open'):panel.locator(':scope > summary').click()
                profile=download('#dc-profile-export')
                page.locator('#dc-profile-import').set_input_files({'name':'profile.json','mimeType':'application/json','buffer':profile})
                page.locator('#dc-profile-preview').wait_for();page.locator('#dc-profile-apply').click();expect(page.locator('#dc-profile-status')).to_contain_text('SIN CONFIRMAR')
                for k in ('confirm_common','blank_stationery','paper_mm','confirm_reserved_area'):assert not control(k).is_checked();control(k).check()
                control('sample_sheet_id').select_option(tpl['sample_sheet_id'])
                if mode in ('flat','combined'):
                    assert not control('font_substitution').is_checked() and not control('discard_xdata').is_checked()
                    if req['confirm_standard_font_substitution']:control('font_substitution').check()
                    if req['confirm_discard_xdata']:control('discard_xdata').check()
                assert download('#dc-profile-export')==profile
                if mode=='flat':
                    # Actual same profile on self-exported tiny coordinate;
                    # no implicit coordinate normalization on import/apply.
                    old=control('reserved1').input_value();control('reserved1').fill('0.00001');tiny=download('#dc-profile-export')
                    page.locator('#dc-profile-import').set_input_files({'name':'tiny.json','mimeType':'application/json','buffer':tiny})
                    expect(page.locator('#dc-profile-import')).to_be_enabled(timeout=30000)
                    page.locator('#dc-profile-preview').wait_for();page.locator('#dc-profile-apply').click();expect(page.locator('#dc-profile-status')).to_contain_text('SIN CONFIRMAR')
                    assert float(control('reserved1').input_value())==.00001 and download('#dc-profile-export')==tiny
                    control('reserved1').fill(old);control('reserved1').blur()
                    # Flat tags are new literal identifiers entering HTML text
                    # controls. A terminal LF must never be silently stripped.
                    hostile=json.loads(profile);field=hostile['request']['fields'][0];field['tag']+='\n'
                    hostile.pop('profile_sha256');hostile['profile_sha256']=drawing.sha(drawing.canonical(hostile));hostile=drawing.canonical(hostile)
                    page.locator('#dc-profile-import').set_input_files({'name':'hostile.json','mimeType':'application/json','buffer':hostile})
                    expect(page.locator('#dc-profile-import')).to_be_enabled(timeout=30000)
                    expect(page.locator('#dc-error')).not_to_be_empty();expect(page.locator('#dc-profile-preview')).to_be_hidden();expect(page.locator('#dc-profile-apply')).to_be_disabled()
                    # Explicitly restore the original profile and consent.
                    page.locator('#dc-profile-import').set_input_files({'name':'profile.json','mimeType':'application/json','buffer':profile})
                    page.locator('#dc-profile-preview').wait_for();page.locator('#dc-profile-apply').click();expect(page.locator('#dc-profile-status')).to_contain_text('SIN CONFIRMAR')
                    for k in ('confirm_common','blank_stationery','paper_mm','confirm_reserved_area'):control(k).check()
                    control('sample_sheet_id').select_option(tpl['sample_sheet_id'])
                    if req['confirm_standard_font_substitution']:control('font_substitution').check()
                    if req['confirm_discard_xdata']:control('discard_xdata').check()

            def compose_preview(inv,q):
                page.locator('#dc-preview').click();page.locator('#dc-confirm-section').wait_for()
                in_raw,choices_raw=requests[-1];assert in_raw==inv
                assert json.loads(choices_raw)==q,(json.loads(choices_raw),q)
                preview=core.compose(inv,choices_raw,files)
                assert page.locator('#dc-preview-json').text_content().encode()==preview
                summary=page.locator('#dc-review-summary')
                expect(summary).to_contain_text(q['sheet_profile']['project_code'])
                for src in q['sources']:
                    expect(summary).to_contain_text(src['discipline']+' · '+src['name'])
                    for binding in src['level_bindings']:
                        expect(summary).to_contain_text('STEP '+str(binding['storey_step_id'])+' · GUID '+binding['storey_guid'])
                for sheet in q['sheet_profile']['sheets']:
                    expect(summary).to_contain_text('Lámina '+sheet['sheet_id']+' · REV '+sheet['revision']+' · '+sheet['title'])
                expect(summary).to_contain_text(drawing.sha(files['office.dxf']))
                expect(summary).to_contain_text('Pendiente: plan de geometría y alcance real')
                assert page.locator('#dc-preview-json').is_hidden() and page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert download('#dc-download-preview')==preview
                page.locator('#dc-preview-json').locator('xpath=..').locator('summary').first.press('Enter')
                expect(page.locator('#dc-preview-json')).to_be_visible()
                assert page.locator('#dc-preview-json').text_content().encode()==preview
                page.locator('#dc-preview-json').locator('xpath=..').locator('summary').first.press('Space')
                assert page.locator('#dc-compose').is_disabled() and page.locator('#drawing-plan-section').is_hidden()
                return choices_raw,preview
            def compose(inv,q,execute=False):
                c,preview=compose_preview(inv,q);page.locator('#dc-confirm').check()
                # An edit after review hides/revokes the confirmed candidate.
                project=control('office');old=project.input_value();project.fill(old+' edit');assert page.locator('#dc-confirm-section').is_hidden() and page.locator('#dc-compose').is_disabled();expect(page.locator('#dc-review-summary')).to_be_empty();expect(page.locator('#dc-download-preview')).to_be_disabled();project.fill(old)
                c,preview=compose_preview(inv,q);page.locator('#dc-confirm').check();page.locator('#dc-compose').click();page.locator('#dc-result').wait_for()
                out=download('#dc-download-order');assert out==core.compose(inv,c,files,json.loads(preview)['required_template_confirmation_sha256'])
                if execute:
                    assert not any(u.endswith('/drawing-execute') for u in posts)
                    page.locator('#dc-use-order').click();expect(page.locator('#drawing-prepare')).to_be_enabled();assert page.locator('#drawing-plan-section').is_hidden()
                    page.locator('#drawing-prepare').click();page.locator('#drawing-plan-section').wait_for()
                    plan=download('#drawing-download-plan');assert plan==drawing.plan(out,files) and page.locator('#drawing-execute').is_disabled()
                    page.locator('#drawing-confirm').check();page.locator('#drawing-execute').click();page.locator('#drawing-result-section').wait_for()
                    archive=download('#drawing-download-package');receipt=download('#drawing-download-receipt')
                    assert receipt==drawing.verify(out,files,plan,json.loads(plan)['confirmation_sha256'],archive)
                    r=json.loads(receipt);assert r['counts']['verified_sheets']==2 and r['counts']['verified_artifacts']==4 and not r['professional_approval']
                    with zipfile.ZipFile(io.BytesIO(archive)) as z:assert len([n for n in z.namelist() if n.endswith(('.pdf','.dxf'))])==4
                    page.locator('#drawing-compose-panel > summary').click()
                return out
            inv=select_mode('block');q=choices_from_order(order,inv);fill(q,'block',True);compose(inv,q,True)
            # Same-name template replacement clears old guided decisions.
            from test_combined_native_stationery import combined_template
            blob,req,place=combined_template();files['office.dxf']=blob
            page.locator('#dc-template').set_input_files(f('office.dxf'));assert page.locator('#dc-choices-section').is_hidden() and page.locator('#dc-confirm-section').is_hidden()
            inv=select_mode('combined','PAPER',['0','GUIDE']);q=choices_from_order(order,inv)
            req.pop('source_sha256');req.pop('declared_paper');req['fields']=[{k:v for k,v in f.items() if k!='value'} for f in req['fields']]
            q['template_selection']['request']=req;q['template_selection']['placement']=place
            fill(q,'combined');compose(inv,q)
            # Optional raw fallback is explicit; exporting form choices is not consent.
            page.locator('#dc-form-to-json').click();assert page.locator('#dc-advanced').is_checked() and page.locator('#dc-choices').is_visible()
            assert json.loads(page.locator('#dc-choices').input_value())==q and page.locator('#dc-result').is_hidden()
            from test_office_titleblock import flat_fixture
            import ezdxf
            blob,req=flat_fixture();doc=ezdxf.read(io.StringIO(blob.decode()));layout=doc.layouts.get('SHEET')
            for tag,role,pt in [('REV','revision',(230,25)),('SCALE','scale',(300,25))]:
                e=layout.add_text('PRIVATE_OLD',height=2.5,dxfattribs={'insert':pt,'layer':'TITLE'});req['fields'].append({'source_handle':e.dxf.handle,'tag':tag,'role':role,'value':'OLD'})
            stream=io.StringIO();doc.write(stream);files['office.dxf']=stream.getvalue().encode(doc.output_encoding)
            inv=select_mode('flat','SHEET',['TITLE']);q=choices_from_order(order,inv);req.pop('source_sha256');req['fields']=[{k:v for k,v in f.items() if k!='value'} for f in req['fields']]
            q['template_selection']['request']=req;q['template_selection']['placement']['reserved_rect_mm']=[195,2,415,50]
            fill(q,'flat');compose(inv,q)
            assert not errors,errors
            assert all(u.startswith(base+'/') and token not in u for u in urls)
            assert page.evaluate('Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0')
            browser.close()
        assert original['arq.ifc']==files['arq.ifc'] and original['san.ifc']==files['san.ifc']
        print('PASS: ordinary 2-source no-JSON guided block, combined and flat exact compositions; block separate plan and independent native receipt, 2 sheets/4 artifacts; no inferred scope or approval; stale edits/replacement revoked, raw fallback explicit, mobile no overflow/network/storage.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
