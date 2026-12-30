"""Actual synthetic source-readiness transfer; no source bytes written/stored."""
import hashlib,json,secrets,socket,sys,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
from smoke_browser_options import chromium_options
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    server=uvicorn.Server(uvicorn.Config(app,proxy_headers=False,access_log=False,log_level='warning',lifespan='off'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with zipfile.ZipFile(ROOT/'frontend/public/examples/native-training/aurora-ordinario-fuentes.zip') as z:
            files={n:z.read(n) for n in ('arq-aurora.ifc','san-aurora.ifc','papel-aurora.dxf')}
        with sync_playwright() as p:
            b=p.chromium.launch(**chromium_options());page=b.new_page(viewport={'width':390,'height':844});page.set_default_timeout(45000)
            posts=[];urls=[];errors=[];page.on('request',lambda r:(urls.append(r.url),posts.append(r.url) if r.method=='POST' else None));page.on('pageerror',lambda e:errors.append(str(e)))
            page.add_init_script("""window.reads=[];window.firstRefs=new Map();const ar=File.prototype.arrayBuffer;
                File.prototype.arrayBuffer=function(){const first=firstRefs.get(this.name);reads.push({name:this.name,same:!first||first===this});if(!first)firstRefs.set(this.name,this);
                if(window.holdName===this.name){window.held=true;return new Promise(resolve=>window.releaseRead=()=>resolve(ar.call(this)))}
                return ar.call(this).then(b=>{if(window.corruptName===this.name)new Uint8Array(b)[0]^=1;return b})};""")
            page.goto(base+'/#'+token);page.locator('#readiness-panel > summary').click()
            def upload(n):return {'name':n,'mimeType':'application/octet-stream','buffer':files[n]}
            def declare(name,purpose,allowed):
                page.locator('#readiness-add').click();r=page.locator('#readiness-inputs > fieldset').nth(page.locator('#readiness-inputs > fieldset').count()-1)
                r.locator('[data-key=name]').fill(name);r.locator('[data-key=role]').fill('synthetic-role');r.locator('[data-key=purpose]').select_option(purpose)
                if allowed:r.locator('[data-key=permission]').check();r.locator('[data-key=file]').set_input_files(upload(name))
                return r
            arq=declare('arq-aurora.ifc','ifc_model',True);san=declare('san-aurora.ifc','ifc_model',True);paper=declare('papel-aurora.dxf','paper_template',True);denied=declare('denied.ifc','ifc_model',False)
            def diagnose():
                page.locator('#readiness-run').click();expect(page.locator('#readiness-handoff')).to_be_visible();expect(page.locator('#readiness-operation')).to_be_empty()
            def select(mode,names):
                page.locator('#readiness-handoff-mode').select_option(mode)
                for n in files:page.locator(f'#readiness-handoff-files input[data-source="{n}"]').set_checked(n in names)
            all_names=list(files);mixed_names=[all_names[0],all_names[2]]
            def transfer(mode,names):
                select(mode,names);pre=len(posts);reads=page.evaluate('reads.length');page.locator('#readiness-handoff-use').click()
                assert len(posts)==pre and page.evaluate('reads.length')==reads
                prefix='dc' if mode=='ordinary' else 'mc';status=page.locator(f'#{prefix}-readiness-origin')
                for n in names:
                    expect(status).to_contain_text(n);expect(status).to_contain_text(hashlib.sha256(files[n]).hexdigest())
                return prefix
            diagnose();assert page.locator('#readiness-handoff-files input').count()==3
            assert page.evaluate('reads.map(x=>x.name)')==all_names
            assert json.loads(page.locator('#readiness-json').text_content())['exact_source_hashes_observed']==3
            expect(page.locator('#readiness-handoff-use')).to_be_disabled()
            select('mixed',all_names);expect(page.locator('#readiness-handoff-use')).to_be_disabled()
            # Ordinary exact File references only. Explicit new inventory.
            transfer('ordinary',all_names);expect(page.locator('#dc-read')).to_be_enabled();expect(page.locator('#dc-observed')).to_be_hidden()
            assert page.locator('#dc-models').evaluate('x=>x.files.length')==0 and page.locator('#dc-template').evaluate('x=>x.files.length')==0
            page.locator('#dc-read').click();expect(page.locator('#dc-observed')).to_be_visible();expect(page.locator('#dc-operation')).to_be_empty()
            inv=json.loads(page.locator('#dc-inventory-json').text_content())
            assert {r['identity']['sha256'] for r in inv['sources']}=={hashlib.sha256(files[n]).hexdigest() for n in all_names[:2]}
            assert all(r['same'] for r in page.evaluate('reads'))
            assert len(posts)==2 and posts[-1].endswith('/drawing-inventory')
            # Same-name replacement invalidates current inventory, handoff and composer.
            files[all_names[0]]+=b'\n';arq.locator('[data-key=file]').set_input_files(upload(all_names[0]))
            expect(page.locator('#readiness-handoff')).to_be_hidden();expect(page.locator('#dc-read')).to_be_disabled();expect(page.locator('#dc-observed')).to_be_hidden()
            diagnose();transfer('ordinary',all_names)
            # Changed underlying bytes at independent reread: hold at local pin, no request.
            page.evaluate("window.corruptName='arq-aurora.ifc'");pre=len(posts);page.locator('#dc-read').click()
            expect(page.locator('#dc-error')).to_contain_text('distintos del diagnóstico');assert len(posts)==pre
            page.evaluate('window.corruptName=null')
            # Held file read blocks transfer/other operation. Revocation cancels
            # inherited selection before any subsequent read or upload.
            page.evaluate("window.holdName='arq-aurora.ifc';window.held=false");page.locator('#dc-read').click();page.wait_for_function('window.held')
            expect(page.locator('#readiness-handoff-use')).to_be_disabled();expect(page.locator('#readiness-run')).to_be_disabled()
            pre=len(posts);reads=page.evaluate('reads.length')
            arq.locator('[data-key=permission]').uncheck();page.evaluate('window.holdName=null;window.releaseRead()');page.wait_for_timeout(250)
            assert len(posts)==pre and page.evaluate('reads.length')==reads
            expect(page.locator('#dc-read')).to_be_disabled();expect(page.locator('#readiness-handoff')).to_be_hidden()
            arq.locator('[data-key=permission]').check();arq.locator('[data-key=file]').set_input_files(upload(all_names[0]));diagnose()
            # Explicit mixed selection requires independent Tag catalogue decision.
            transfer('mixed',mixed_names);expect(page.locator('#mc-read')).to_be_disabled()
            page.locator('#mc-tags').select_option('no');expect(page.locator('#mc-read')).to_be_enabled()
            page.locator('#mc-read').click();expect(page.locator('#mc-observed')).to_be_visible();expect(page.locator('#mc-operation')).to_be_empty()
            assert posts[-1].endswith('/mixed-inventory')
            # First manual replacement drops all inherited refs; completing
            # the independent manual selection allows a new inventory.
            page.locator('#mc-source').set_input_files(upload(all_names[0]));expect(page.locator('#mc-read')).to_be_disabled();expect(page.locator('#mc-readiness-origin')).to_be_empty()
            page.locator('#mc-template').set_input_files(upload(all_names[2]));page.locator('#mc-tags').select_option('no');expect(page.locator('#mc-read')).to_be_disabled();page.locator('#mc-manual-permission').check();expect(page.locator('#mc-read')).to_be_enabled()
            paper.locator('[data-key=permission]').uncheck();expect(page.locator('#mc-read')).to_be_enabled();expect(page.locator('#readiness-handoff')).to_be_hidden()
            page.locator('#mc-read').click();expect(page.locator('#mc-observed')).to_be_visible()
            # No plan/output or automatic authorisation anywhere.
            for s in ('#drawing-prepare','#mixed-prepare','#prepare','#drawing-execute','#mixed-execute'):expect(page.locator(s)).to_be_disabled()
            assert not errors,errors
            assert 'denied.ifc' not in page.evaluate('reads.map(x=>x.name)')
            assert page.evaluate('localStorage.length===0&&sessionStorage.length===0&&location.hash===""')
            assert all(u.startswith(base+'/') and token not in u for u in urls)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            # Separate original-only synthetic fixture with publicly defined
            # exact contract choices; actual candidate and plan before revoke.
            from test_drawing_production_work_order import scenario
            from test_drawing_order_composer import choices_from_order
            order,files=scenario();all_names=list(files)
            page.close();page=b.new_page(viewport={'width':390,'height':844});page.set_default_timeout(45000)
            page.on('request',lambda r:(urls.append(r.url),posts.append(r.url) if r.method=='POST' else None));page.on('pageerror',lambda e:errors.append(str(e)))
            page.add_init_script('window.reads=[];const ar=File.prototype.arrayBuffer;File.prototype.arrayBuffer=function(){reads.push(this.name);return ar.call(this)};')
            page.goto(base+'/#'+token);page.locator('#readiness-panel > summary').click()
            arq=declare('arq.ifc','ifc_model',True);san=declare('san.ifc','ifc_model',True);paper=declare('office.dxf','paper_template',True)
            diagnose();transfer('ordinary',all_names);page.locator('#dc-read').click();expect(page.locator('#dc-observed')).to_be_visible();expect(page.locator('#dc-operation')).to_be_empty()
            inventory=page.locator('#dc-inventory-json').text_content().encode()
            q=choices_from_order(order,inventory);page.locator('#dc-mode').select_option('block')
            page.locator('#dc-advanced').check();page.locator('#dc-choices').fill(json.dumps(q))
            page.locator('#dc-preview').click();expect(page.locator('#dc-confirm-section')).to_be_visible(timeout=45000)
            page.locator('#dc-confirm').check();page.locator('#dc-compose').click();expect(page.locator('#dc-result')).to_be_visible(timeout=45000)
            page.locator('#dc-use-order').click();expect(page.locator('#drawing-prepare')).to_be_enabled(timeout=45000)
            # Source-only runner reselection retains composed-order provenance;
            # it is not a new independent order and must still stale on revoke.
            page.locator('#drawing-sources').set_input_files([upload(n) for n in files]);expect(page.locator('#drawing-prepare')).to_be_enabled(timeout=45000)
            page.locator('#drawing-prepare').click();expect(page.locator('#drawing-plan-section')).to_be_visible(timeout=45000)
            page.locator('#drawing-confirm').check();expect(page.locator('#drawing-execute')).to_be_enabled()
            pre=len(posts);paper.locator('[data-key=permission]').uncheck()
            for id_ in ('#dc-read','#dc-download-order','#drawing-prepare','#drawing-execute'):expect(page.locator(id_)).to_be_disabled()
            expect(page.locator('#drawing-plan-section')).to_be_hidden();expect(page.locator('#drawing-plan-json')).to_be_empty();expect(page.locator('#dc-result')).to_be_hidden()
            page.locator('#drawing-execute').evaluate('x=>x.click()')
            assert len(posts)==pre and not any(x.endswith('/drawing-execute') for x in posts)
            assert not errors,errors
            b.close()
        print('PASS actual readiness→ordinary and mixed explicit File-reference transfer; independent hashes/inventory, denied never read, stale same-name/permission/in-flight read canceled, partial manual independent only after complete, no auto plan/network/storage.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
