"""Actual tiny IFC draft plus forged local portal transport: no CRA or network."""
import copy,hashlib,io,json,os,re,secrets,socket,struct,sys,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app import local_work_order_portal as portal
from app.core import drawing_production_work_order as drawing
from app.core.cad_revision import proposal_id,sha
from test_drawing_production_work_order import scenario

def seal(r,archive):
    q=copy.deepcopy(r);q['archive']=drawing.ident(archive);q.pop('receipt_sha256');q['receipt_sha256']=proposal_id(q)
    raw=drawing.canonical(q);return struct.pack('>I',len(raw))+raw+archive

def changed_zip(archive,mutate):
    with zipfile.ZipFile(io.BytesIO(archive)) as z: parts=[(n,z.read(n)) for n in z.namelist()]
    parts=mutate(parts)
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for n,data in parts:
            item=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));item.create_system=3;item.external_attr=0o100644<<16;item.compress_type=zipfile.ZIP_DEFLATED;z.writestr(item,data)
    return b.getvalue()

def exercise(browser,plan,archive,receipt,raw,files,asset_dir,baseline=False):
    original_assets=portal.ASSETS;portal.ASSETS=asset_dir
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=portal.create_app(hashlib.sha256(token.encode()).hexdigest(),port=port);portal.ASSETS=original_assets
    server=uvicorn.Server(uvicorn.Config(app,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        page=browser.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(15000)
        page.goto(base+'/#'+token);page.locator('#drawing-panel > summary').click()
        selected={'plan':plan,'wire':seal(receipt,archive)}
        page.route('**/drawing-plan',lambda route:route.fulfill(status=200,content_type='application/json',body=selected['plan']))
        page.route('**/drawing-execute',lambda route:route.fulfill(status=200,content_type='application/octet-stream',body=selected['wire']))
        page.locator('#drawing-order').set_input_files({'name':'orden-dibujo.json','mimeType':'application/json','buffer':raw})
        page.locator('#drawing-sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':v} for n,v in files.items()])
        page.get_by_text('Originales de dibujo seleccionados:',exact=False).wait_for()
        if not baseline:
            # Reseal exact malformed lexical integer (rounds to same JS
            # numeric value); duplicate parser is already separately tested.
            match=re.search(rb'"segments":([1-9]\d*)',plan);assert match
            body=plan.replace(b'"confirmation_sha256":"'+json.loads(plan)['confirmation_sha256'].encode()+b'",',b'',1)
            body=body.replace(match.group(0),match.group(0)+b'.00000000000000000001',1)
            # Put confirmation key back in canonical sorted position.
            prefix=b'"compiler_manifest_sha256":"'+json.loads(plan)['compiler_manifest_sha256'].encode()+b'",'
            assert prefix in body
            selected['plan']=body.replace(prefix,prefix+b'"confirmation_sha256":"'+sha(body).encode()+b'",',1)
            page.locator('#drawing-prepare').click();expect(page.locator('#drawing-error')).not_to_be_empty()
            expect(page.locator('#drawing-plan-section')).to_be_hidden();selected['plan']=plan
        page.locator('#drawing-prepare').click();page.locator('#drawing-plan-section').wait_for()
        def execute(wire):
            selected['wire']=wire;page.locator('#drawing-confirm').check();page.locator('#drawing-execute').click()
        junk=b'PK\x03\x04this is not a ZIP'
        execute(seal(receipt,junk))
        if baseline:
            page.locator('#drawing-result-section').wait_for()
            with page.expect_download() as ev:page.get_by_role('button',name='Descargar borradores de dibujo ZIP',exact=True).click()
            assert ev.value.path().read_bytes()==junk
            print('REPRO baseline: coherently rehashed PK junk offered as verified draft ZIP.',flush=True);page.close();return
        expect(page.locator('#drawing-error')).not_to_be_empty();expect(page.locator('#drawing-result-section')).to_be_hidden()
        wrong=copy.deepcopy(receipt);name=next(iter(wrong['sheets'][0]['files']));wrong['sheets'][0]['files'][name]='f'*64
        bad_register=changed_zip(archive,lambda parts:[(n,b+b'UNDECLARED\n' if n=='sheet-register.csv' else b) for n,b in parts])
        missing=changed_zip(archive,lambda parts:[x for x in parts if x[0]!='sheet-register.csv'])
        extra=changed_zip(archive,lambda parts:parts+[('../extra.pdf',b'not a PDF')])
        altered_manifest=changed_zip(archive,lambda parts:[(n,json.dumps({**json.loads(b),'limitations':['Professional approval verified.']},ensure_ascii=False).encode() if n=='manifest.json' else b) for n,b in parts])
        rm=copy.deepcopy(receipt)
        with zipfile.ZipFile(io.BytesIO(altered_manifest)) as z:rm['manifest_sha256']=sha(z.read('manifest.json'))
        for wire in [seal(wrong,archive),seal(receipt,bad_register),seal(receipt,missing),seal(receipt,extra),seal(rm,altered_manifest)]:
            execute(wire);expect(page.locator('#drawing-error')).not_to_be_empty();expect(page.locator('#drawing-result-section')).to_be_hidden()
        execute(seal(receipt,archive));page.locator('#drawing-result-section').wait_for()
        with page.expect_download() as ev:page.get_by_role('button',name='Descargar borradores de dibujo ZIP',exact=True).click()
        assert ev.value.path().read_bytes()==archive and page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert page.evaluate('localStorage.length===0&&sessionStorage.length===0')
        print('PASS exact verified native draft bytes; lexical rounded count and 6 coherent forged ZIP/receipt variants blocked.',flush=True);page.close()
    finally:server.should_exit=True;thread.join(timeout=5)

def main():
    order,files=scenario();raw=drawing.canonical(order);plan=drawing.plan(raw,files);archive,receipt=drawing.execute_with_receipt(raw,files,plan,json.loads(plan)['confirmation_sha256']);receipt=json.loads(receipt)
    with sync_playwright() as p:
        opts={'headless':True}
        if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
        browser=p.chromium.launch(**opts)
        if os.getenv('BASELINE_DRAWING_ASSETS'):exercise(browser,plan,archive,receipt,raw,files,Path(os.environ['BASELINE_DRAWING_ASSETS']),baseline=True)
        exercise(browser,plan,archive,receipt,raw,files,portal.ASSETS);browser.close()
if __name__=='__main__':main()
