"""Actual source metadata/choice response substitution, without drawing or CRA."""
import copy,hashlib,json,os,secrets,socket,sys,threading,time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app import local_work_order_portal as portal
from app.core import drawing_order_composer as core,drawing_production_work_order as drawing
from app.core.cad_revision import proposal_id
from test_drawing_order_composer import choices_from_order
from test_drawing_production_work_order import scenario

def rehash_diagnostic(value):
    v=copy.deepcopy(value)
    v["required_template_confirmation_sha256"]=proposal_id({"schema":"drawing-production-composition-confirmation/v1","inventory_raw":v["inventory_raw"],"choices_raw":v["choices_raw"],"native_preview":v["template_preview"],"native_layouts":v["native_layouts"],"candidate_order_raw":v["candidate_order_raw"]})
    return drawing.canonical(v)

def exercise(browser,files,inv,choices,preview,order,asset_dir,baseline=False):
    old=portal.ASSETS;portal.ASSETS=asset_dir
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=portal.create_app(hashlib.sha256(token.encode()).hexdigest(),port=port);portal.ASSETS=old
    server=uvicorn.Server(uvicorn.Config(app,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        page=browser.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(15000);posts=[];page.on('request',lambda r:posts.append(r.url) if r.method=='POST' else None)
        page.goto(base+'/#'+token);page.locator('#drawing-panel > summary').click();page.locator('#drawing-compose-panel > summary').click()
        selected={'inventory':inv,'preview':preview,'order':order}
        page.route('**/drawing-inventory',lambda route:route.fulfill(status=200,content_type='application/json',body=selected['inventory']))
        page.route('**/drawing-compose-preview',lambda route:route.fulfill(status=200,content_type='application/json',body=selected['preview']))
        page.route('**/drawing-compose',lambda route:route.fulfill(status=200,content_type='application/json',body=selected['order']))
        f=lambda n,data=None:{'name':n,'mimeType':'application/octet-stream','buffer':files[n] if data is None else data}
        def choose():page.locator('#dc-models').set_input_files([f('arq.ifc'),f('san.ifc')]);page.locator('#dc-template').set_input_files(f('office.dxf'))
        def read():page.locator('#dc-read').click();page.locator('#dc-observed').wait_for();page.locator('#dc-mode').select_option('block');page.locator('#dc-advanced').check();page.locator('#dc-choices').fill(choices.decode())
        def compose():page.locator('#dc-preview').click();page.locator('#dc-confirm-section').wait_for();page.locator('#dc-confirm').check();page.locator('#dc-compose').click();page.locator('#dc-result').wait_for()
        wrong=json.loads(order);wrong["compiler_manifest"]["levels"][0]["section_z"]+=.1;wrong_raw=drawing.canonical(wrong);v=json.loads(preview);v['candidate_order_raw']=drawing.ident(wrong_raw);forged=rehash_diagnostic(v)
        choose()
        if baseline:
            read();selected.update(preview=forged,order=wrong_raw);compose()
            with page.expect_download() as ev:page.get_by_role('button',name='Descargar orden de dibujo JSON exacta').click()
            assert ev.value.path().read_bytes()==wrong_raw
            print('REPRO baseline: coherent forged preview/order changed approved cut with identical source hashes, downloaded.',flush=True)
            page.close();return
        # Rehashed inventory with unsupported authentication claim or
        # contradictory selectable storey flag must not become a live choice.
        for variant in ('authority','storey','catalog','cross_root'):
            x=json.loads(inv)
            if variant=='authority':x['authorship_authenticated']=True
            elif variant=='storey':x['sources'][0]['storeys'][0]['terminal_storey_guard']['status']='terminal_storey_ancestry_cycle'
            elif variant=='catalog':x['template']['catalog']['source_sha256']='f'*64
            else:
                original=x['sources'][0]['storeys'][0];parent=original['terminal_storey_guard']['aggregation_chain'][0]['parent']
                invented=copy.deepcopy(original);invented.update(step_id=parent['step_id'],guid=parent['guid'],terminal_storey_guard={'status':'unique_terminal_storey_boundary','aggregation_chain':[]})
                x['sources'][0]['storeys'].append(invented)
            x.pop('inventory_sha256');x['inventory_sha256']=proposal_id(x);selected['inventory']=drawing.canonical(x)
            page.locator('#dc-read').click();expect(page.locator('#dc-error')).not_to_be_empty();expect(page.locator('#dc-observed')).to_be_hidden()
        selected['inventory']=inv;read()
        # The altered valid order is rejected already at composition preview.
        selected.update(preview=forged,order=wrong_raw)
        page.locator('#dc-preview').click();expect(page.locator('#dc-error')).not_to_be_empty();expect(page.locator('#dc-confirm-section')).to_be_hidden()
        for variant in ('field','layout','extra_claim'):
            v=json.loads(preview)
            if variant=='layout':v['native_layouts'][0]['layout']['values']['revision']='WRONG'
            elif variant=='extra_claim':v['authorship_authenticated']=True
            else:
                attr=next(x for x in v['template_preview']['template']['entities'] if x['kind']=='ATTDEF');attr['value']='OTHER'
                n=v['template_preview'];n.pop('confirmation_sha256');n['confirmation_sha256']=proposal_id(n);v['native_template_preview_confirmation_sha256']=n['confirmation_sha256']
            selected['preview']=rehash_diagnostic(v);page.locator('#dc-preview').click();expect(page.locator('#dc-error')).not_to_be_empty();expect(page.locator('#dc-confirm-section')).to_be_hidden()
        # Completely resealed response to invalid raw legacy choices. The
        # normal server rejects duplicate/absent/wrong level bindings.
        for variant in ('duplicate_binding','wrong_alias','cross_source','missing_sheet'):
            q=json.loads(choices);candidate=json.loads(order)
            rows=q['sources'][0]['level_bindings'];other=q['sources'][1]['level_bindings'][0]
            if variant=='duplicate_binding':rows.append(copy.deepcopy(rows[0]))
            elif variant=='wrong_alias':rows[0]['level']='OTHER'
            elif variant=='cross_source':
                assert (rows[0]['storey_guid'],rows[0]['storey_step_id'])!=(other['storey_guid'],other['storey_step_id'])
                rows[0].update(storey_guid=other['storey_guid'],storey_step_id=other['storey_step_id'])
            else:
                q['sheet_profile']['sheets'].pop()
                candidate['compiler_manifest']['sheet_profile']=q['sheet_profile']
            candidate['sources'][0]['level_bindings']=rows
            qraw=drawing.canonical(q);candidate_raw=drawing.canonical(candidate)
            try:
                diagnostic=json.loads(core.compose(inv,qraw,files));assert diagnostic['status']=='choices_required'
            except ValueError:pass
            v=json.loads(preview)
            if variant=='missing_sheet':v['native_layouts'].pop()
            v['choices_raw']=drawing.ident(qraw);v['candidate_order_raw']=drawing.ident(candidate_raw)
            selected.update(preview=rehash_diagnostic(v),order=candidate_raw)
            page.locator('#dc-choices').fill(qraw.decode());page.locator('#dc-preview').click();expect(page.locator('#dc-operation')).to_be_empty(timeout=30000)
            expect(page.locator('#dc-error')).not_to_be_empty();expect(page.locator('#dc-confirm-section')).to_be_hidden();expect(page.locator('#dc-result')).to_be_hidden()
            expect(page.locator('#dc-compose')).to_be_disabled();expect(page.locator('#dc-download-order')).to_be_disabled()
        page.locator('#dc-choices').fill(choices.decode())
        # A genuine response delayed after transport cannot restore a
        # candidate after same-name selected original replacement.
        selected['preview']=preview
        page.evaluate("""()=>{const f=window.fetch;window.__originalDrawingFetch=f;window.fetch=async(...args)=>{const r=await f(...args);if(args[0]==='/drawing-compose-preview')await new Promise(resolve=>window.__releaseDrawingCompose=resolve);return r;};}""")
        page.locator('#dc-preview').click()
        for _ in range(200):
            if page.evaluate("Boolean(window.__releaseDrawingCompose)"):break
            page.wait_for_timeout(25)
        assert page.evaluate("Boolean(window.__releaseDrawingCompose)")
        page.locator('#dc-template').set_input_files(f('office.dxf',files['office.dxf']+b'\n'));page.evaluate("window.__releaseDrawingCompose();window.fetch=window.__originalDrawingFetch")
        page.wait_for_timeout(100);expect(page.locator('#dc-confirm-section')).to_be_hidden();expect(page.locator('#dc-result')).to_be_hidden();expect(page.locator('#dc-review-summary')).to_be_empty();expect(page.locator('#dc-download-preview')).to_be_disabled()
        page.locator('#dc-template').set_input_files(f('office.dxf'));read()
        # Unmodified exact preview and order, explicit handoff only.
        selected.update(preview=preview,order=order);compose()
        assert page.locator('#drawing-plan-section').is_hidden() and page.locator('#drawing-prepare').is_disabled()
        page.locator('#dc-use-order').click();page.get_by_text('Originales de dibujo seleccionados:',exact=False).wait_for();expect(page.locator('#drawing-prepare')).to_be_enabled()
        # Source-only manual reselection does not detach the composed order
        # from the composer that produced it.
        page.locator('#drawing-sources').set_input_files([f(n) for n in files])
        page.get_by_text('Originales de dibujo seleccionados:',exact=False).wait_for();expect(page.locator('#drawing-prepare')).to_be_enabled()
        page.locator('#drawing-compose-panel > summary').click();page.locator('#dc-choices').fill(choices.decode()+'\n')
        expect(page.locator('#drawing-prepare')).to_be_disabled();expect(page.locator('#drawing-plan-section')).to_be_hidden()
        # Explicitly selected independent direct runner order survives changes
        # in the separate composer form.
        page.locator('#drawing-order').set_input_files({'name':'manual-order.json','mimeType':'application/json','buffer':order})
        page.locator('#drawing-sources').set_input_files([f(n) for n in files])
        page.get_by_text('Originales de dibujo seleccionados:',exact=False).wait_for();expect(page.locator('#drawing-prepare')).to_be_enabled()
        page.locator('#dc-template').set_input_files(f('office.dxf',files['office.dxf']+b'\n'))
        expect(page.locator('#drawing-prepare')).to_be_enabled();expect(page.locator('#dc-result')).to_be_hidden()
        assert all(not u.endswith('/drawing-plan') and not u.endswith('/drawing-execute') for u in posts)
        assert page.evaluate('localStorage.length===0&&sessionStorage.length===0') and page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        print('PASS: genuine inventory/preview/order; coherent wrong order and seven false catalog/template variants and four invalid source/sheet scopes rejected; composed handoff invalidated, manually selected direct order retained, no plan/storage.',flush=True)
        page.close()
    finally:server.should_exit=True;thread.join(timeout=5)

def main():
    order,files=scenario();inv=core.inventory(['arq.ifc','san.ifc'],'office.dxf',files);choices=drawing.canonical(choices_from_order(order,inv));preview=core.compose(inv,choices,files);exact=core.compose(inv,choices,files,json.loads(preview)['required_template_confirmation_sha256'])
    with sync_playwright() as p:
        opts={'headless':True}
        if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
        b=p.chromium.launch(**opts)
        if os.getenv('BASELINE_DRAWING_COMPOSER_ASSETS'):exercise(b,files,inv,choices,preview,exact,Path(os.environ['BASELINE_DRAWING_COMPOSER_ASSETS']),baseline=True)
        exercise(b,files,inv,choices,preview,exact,portal.ASSETS);b.close()
if __name__=='__main__':main()
