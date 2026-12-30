"""Fresh synthetic ambient-cookie and unpermitted-read checks on local routes."""
import hashlib,secrets,socket,sys,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
from smoke_browser_options import chromium_options
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from app.local_work_order_portal import create_app

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port);seen=[]
    async def capture(scope,receive,send):
        if scope.get('method')=='POST':
            headers=dict(scope['headers']);seen.append((scope['path'],headers))
        return await app(scope,receive,send)
    server=uvicorn.Server(uvicorn.Config(capture,proxy_headers=False,access_log=False,log_level='warning',lifespan='off'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            b=p.chromium.launch(**chromium_options());page=b.new_page(viewport={'width':390,'height':844});page.set_default_timeout(30000)
            # Fresh synthetic context only. An unrelated ambient loopback
            # cookie is deliberately seeded; no actual user browser data.
            page.context.add_cookies([{'name':'qa_unrelated_loopback','value':'SYNTHETIC_ONLY','url':base+'/'}])
            urls=[];page.on('request',lambda r:urls.append(r.url))
            page.add_init_script("""window.__reads=[];const original=File.prototype.arrayBuffer;File.prototype.arrayBuffer=function(){window.__reads.push(this.name);return original.call(this)};""")
            page.goto(base+'/#'+token);assert page.url==base+'/'
            page.locator('#readiness-panel > summary').click();page.locator('#readiness-add').click()
            row=page.locator('#readiness-inputs > fieldset').first
            row.locator('[data-key=name]').fill('denied.csv');row.locator('[data-key=role]').fill('declared');row.locator('[data-key=purpose]').select_option('other')
            f=row.locator('[data-key=file]');expect(f).to_be_disabled()
            # Force a synthetic file into the disabled input to challenge
            # the browser's explicit permission guard, not an actual grant.
            f.evaluate("""e=>{const d=new DataTransfer();d.items.add(new File(['SYNTHETIC_DENIED_ONLY'],'denied.csv'));e.files=d.files;e.dispatchEvent(new Event('change',{bubbles:true}));}""")
            page.locator('#readiness-run').click();expect(page.locator('#readiness-error')).to_contain_text('sin permiso')
            assert page.evaluate('window.__reads.length===0') and not seen
            f.evaluate("""e=>{e.value='';e.dispatchEvent(new Event('change',{bubbles:true}));}""")
            page.locator('#readiness-run').click();expect(page.locator('#readiness-result')).to_be_visible();assert page.evaluate('window.__reads.length===0')
            assert 'permission_pending' in page.locator('#readiness-json').text_content()
            page.locator('#drawing-panel > summary').click();page.locator('#drawing-compose-panel > summary').click()
            with zipfile.ZipFile(ROOT/'frontend/public/examples/native-training/aurora-ordinario-fuentes.zip') as z:
                files={n:z.read(n) for n in ('arq-aurora.ifc','san-aurora.ifc','papel-aurora.dxf')}
            def upload(n):return {'name':n,'mimeType':'application/octet-stream','buffer':files[n]}
            page.locator('#dc-models').set_input_files([upload('arq-aurora.ifc'),upload('san-aurora.ifc')]);page.locator('#dc-template').set_input_files(upload('papel-aurora.dxf'))
            page.locator('#dc-read').click();expect(page.locator('#dc-observed')).to_be_visible()
            assert [x[0] for x in seen]==['/source-readiness','/drawing-inventory']
            for path,h in seen:
                assert h[b'authorization']==b'Bearer '+token.encode() and h[b'origin']==base.encode()
                assert b'referer' not in h
                assert b'cookie' not in h,path
            assert page.evaluate('localStorage.length===0&&sessionStorage.length===0&&location.hash===""')
            assert all(u.startswith(base+'/') and token not in u for u in urls)
            b.close()
        print('PASS synthetic ambient-cookie isolation, permission-denied source never read/uploaded, explicit local inventory, same-origin Authorization only, no URL/storage/external transfer.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
