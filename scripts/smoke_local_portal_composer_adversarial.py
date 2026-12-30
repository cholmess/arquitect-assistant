"""Actual localhost browser refusals for contradictory/rehashed composition previews."""
import hashlib,json,os,re,secrets,socket,sys,threading,time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import documentary_work_order as op
from test_documentary_work_order import lumen
from test_local_portal_composer import declaration

def reseal(v):
    body={k:b for k,b in v.items() if k!='confirmation_sha256'}
    return op.canonical({**body,'confirmation_sha256':op.digest(body)})

def main():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];tok=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    server=uvicorn.Server(uvicorn.Config(create_app(hashlib.sha256(tok.encode()).hexdigest(),port=port),proxy_headers=False,access_log=False,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        raw,files=lumen();parts=declaration(raw);sel=json.loads(parts[2])
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True);page.set_default_timeout(12000)
            posts=[];page.on('request',lambda r:posts.append(r.url) if r.method=='POST' else None)
            page.goto(base+'/#'+tok);page.locator('#compose-panel > summary').click()
            page.locator('#compose-closure').set_input_files({'name':'closure-config.json','mimeType':'application/json','buffer':parts[0]})
            page.locator('#compose-gate').set_input_files({'name':'gate-config.json','mimeType':'application/json','buffer':parts[1]})
            page.locator('#compose-sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':b} for n,b in files.items()])
            page.get_by_text('Nombres y roles ya DECLARADOS en configuración',exact=False).wait_for()
            page.locator('#compose-id').fill(sel['work_order_id']);page.locator('#compose-purpose').select_option(sel['purpose'])
            page.locator('#compose-actor').fill(sel['current_authorization']['approved_by']);page.locator('#compose-reference').fill(sel['current_authorization']['approval_ref'])
            for n in sel['sources']['sheets']:page.get_by_label(n,exact=True).check()
            for id,key in [('compose-register','register'),('compose-bindings','bindings'),('compose-mapping','change_sheet_mapping')]:page.locator('#'+id).select_option(sel['sources'][key])
            page.locator('#compose-current-declared').check();page.locator('#compose-manual-declared').check()
            def route_variant(route,variant):
                r=route.fetch();v=r.json()
                if variant=='digest':v['order_raw']['sha256']='f'*64
                elif variant=='size':v['order_raw']['bytes']+=1
                elif variant=='count':v['mapped_sheet_links']=1001
                elif variant=='plausible_count':v['mapped_sheet_links']=1
                elif variant=='no_scope':v['mapped_sheet_links']=0
                elif variant=='extra_claim':v['professional_approval']=True
                elif variant=='limitations':v['limitations'][0]='Authentic professional approval verified.'
                elif variant=='duplicate':
                    body=op.canonical({k:b for k,b in v.items() if k!='confirmation_sha256'})
                    body=body.replace(b'"professional_approval_verified":false',b'"professional_approval_verified":true,"professional_approval_\\\\u0076erified":false',1)
                    # Rehash the true exact byte body, not JSON.parse-normalized semantics.
                    out=b'{"confirmation_sha256":"'+op.raw_sha(body).encode()+b'",'+body[1:]
                    route.fulfill(status=200,content_type='application/json',body=out);return
                out=reseal(v);route.fulfill(status=200,content_type='application/json',body=out)
            for variant in ('digest','size','count','plausible_count','no_scope','extra_claim','limitations','duplicate'):
                print("testing",variant,flush=True)
                def intercept(route):route_variant(route,variant)
                page.route('**/compose-preview',intercept);page.locator('#compose-preview-button').click()
                expect(page.locator("#compose-error")).to_have_text(re.compile(r".+"))
                assert page.locator('#compose-preview-section').is_hidden(),variant
                assert page.locator('#compose-button').is_disabled() and page.locator('#prepare').is_disabled(),variant
                page.unroute('**/compose-preview',intercept)
            # Delay a real response after transport, then revoke the current
            # declaration before it is released; stale success cannot enable.
            page.evaluate("""()=>{const f=window.fetch;window.__originalCompositionFetch=f;window.fetch=async(...args)=>{const r=await f(...args);if(args[0]==='/compose-preview'){await new Promise(resolve=>window.__releaseComposition=resolve);}return r;};}""")
            page.locator('#compose-preview-button').click()
            for _ in range(100):
                if page.evaluate("Boolean(window.__releaseComposition)"):break
                page.wait_for_timeout(25)
            assert page.evaluate("Boolean(window.__releaseComposition)")
            page.locator('#compose-current-declared').uncheck()
            page.evaluate("window.__releaseComposition()")
            page.wait_for_timeout(100)
            assert page.locator('#compose-preview-section').is_hidden() and page.locator('#compose-button').is_disabled()
            page.evaluate("window.fetch=window.__originalCompositionFetch")
            page.locator('#compose-current-declared').check()
            # Real unmodified candidate still accepted; composer does not run plan.
            page.locator('#compose-preview-button').click();page.locator('#compose-preview-section').wait_for()
            page.locator('#compose-confirm').check();page.locator('#compose-button').click();page.locator('#compose-result').wait_for()
            assert page.locator('#prepare').is_disabled() and all(u.endswith('/compose-preview') or u.endswith('/compose') for u in posts)
            assert page.evaluate('Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0') and tok not in page.url
            browser.close()
        print('PASS localhost: 8 coherent rehash/duplicate or false boundary variants refuse confirmation; exact candidate composes, no plan or storage.')
    finally:
        server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':main()
