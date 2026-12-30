"""Use one actual verified typed draft and cached local browser responses."""
import copy,hashlib,io,json,os,secrets,socket,sys,threading,time,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app import local_work_order_portal as portal
from app.core import declared_ifc_native as native
from app.core.cad_revision import sha,proposal_id
from test_declared_ifc_native import data
from smoke_local_drawing_portal_archive_adversarial import changed_zip,seal
from smoke_local_drawing_portal import reseal

def change_artifact(archive,receipt,path,contents):
    r=copy.deepcopy(receipt);manifest=None
    with zipfile.ZipFile(io.BytesIO(archive)) as z:manifest=json.loads(z.read('manifest.json'))
    for m in manifest['sheets']:
        if path in m['files']:
            m['files'][path]=sha(contents)
            if path.endswith('.dxf'):m['native_titleblock']['output_sha256']=sha(contents)
    for q in r['sheets']:
        if path in q['files']:q['files'][path]=sha(contents)
    mraw=native.work.canonical(manifest);r['manifest_sha256']=sha(mraw)
    changed=changed_zip(archive,lambda ps:[(n,contents if n==path else mraw if n=='manifest.json' else b) for n,b in ps])
    return seal(r,changed)

def exercise(browser,args,ids,plan,archive,receipt,asset_dir,baseline=False):
    name,source,inventory,declaration,template,recipe=args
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
        page.goto(base+'/#'+token);page.locator('#mixed-panel > summary').click()
        selected={'plan':plan,'wire':seal(receipt,archive)}
        page.route('**/mixed-drawing-plan',lambda route:route.fulfill(status=200,content_type='application/json',body=selected['plan']))
        page.route('**/mixed-drawing-execute',lambda route:route.fulfill(status=200,content_type='application/octet-stream',body=selected['wire']))
        def choose(r=recipe,i=inventory,d=declaration):
            for k,n,raw in [('recipe','recipe.json',r),('inventory','inventory.json',i),('declaration','declaration.json',d),('source',name,source),('template','office.dxf',template)]:
                page.locator('#mixed-'+k).set_input_files({'name':n,'mimeType':'application/octet-stream','buffer':raw})
        def ready():page.get_by_text('Cinco archivos exactos seleccionados',exact=False).wait_for()
        def prepare():page.locator('#mixed-prepare').click();page.locator('#mixed-plan-section').wait_for()
        def execute(wire):selected['wire']=wire;page.locator('#mixed-confirm').check();page.locator('#mixed-execute').click()
        q=json.loads(plan);q['geometry_proof']['worker_scope']['whole_source_triangles']=0;q['geometry_proof'].pop('proof_sha256');q['geometry_proof']['proof_sha256']=proposal_id(q['geometry_proof']);zero=reseal(q,'confirmation_sha256')
        q=json.loads(plan)
        for sh in q['sheets']:sh['extent_m']=[-100.,-100.,100.,100.];sh['native_component']['view_center_m']=[0.,0.]
        huge=reseal(q,'confirmation_sha256')
        fake_pdf=change_artifact(archive,receipt,'views/A/A01.pdf',b'not a PDF')
        fake_dxf=change_artifact(archive,receipt,'views/A/A01.dxf',b'not a DXF')
        if baseline:
            choose();ready();selected['plan']=zero;prepare();expect(page.locator('#mixed-confirm-label')).to_be_visible();print('REPRO baseline: emitted view accepted zero whole-source triangles',flush=True)
            selected['plan']=huge;prepare();expect(page.locator('#mixed-confirm-label')).to_be_visible();print('REPRO baseline: oversized geometry extent accepted for confirmed scale/viewport',flush=True)
            selected['plan']=plan;prepare();execute(fake_pdf);page.locator('#mixed-result-section').wait_for()
            print('REPRO baseline: resealed archive with non-PDF native member offered for download',flush=True);page.close();return
        # A lexically floating scale is not an integer recipe declaration,
        # even if JavaScript would normalize it to the same number.
        wrong_scale=recipe.replace(b'"scale":50',b'"scale":50.0',1);assert wrong_scale!=recipe
        choose(r=wrong_scale);expect(page.locator('#mixed-error')).not_to_be_empty();expect(page.locator('#mixed-prepare')).to_be_disabled();assert not posts
        # Fake unique GUID on a different unselected original occurrence,
        # with all three declaration hashes coherently resealed.
        i=json.loads(inventory);wall,gear,high,upstairs=ids
        next(x for x in i['nonopening_elements'] if x['step_id']==upstairs['step_id'])['guid']=wall['guid']
        i.pop('inventory_sha256');i['inventory_sha256']=proposal_id(i);iraw=native.work.canonical(i)
        d=json.loads(declaration);d['inventory_sha256']=i['inventory_sha256'];draw=native.work.canonical(d)
        r=json.loads(recipe);r['inventory_raw']=native.work.ident(iraw);r['declaration_raw']=native.work.ident(draw);rraw=native.work.canonical(r)
        choose(rraw,iraw,draw);expect(page.locator('#mixed-error')).not_to_be_empty();expect(page.locator('#mixed-prepare')).to_be_disabled();assert not posts
        choose();ready()
        for fake in (zero,huge):
            selected['plan']=fake;page.locator('#mixed-prepare').click();expect(page.locator('#mixed-error')).not_to_be_empty();expect(page.locator('#mixed-plan-section')).to_be_hidden();expect(page.locator('#mixed-execute')).to_be_disabled()
        selected['plan']=plan;prepare()
        for wire in (fake_pdf,fake_dxf):
            execute(wire);expect(page.locator('#mixed-error')).not_to_be_empty();expect(page.locator('#mixed-result-section')).to_be_hidden()
        execute(seal(receipt,archive));page.locator('#mixed-result-section').wait_for()
        with page.expect_download() as ev:page.get_by_role('button',name='Descargar borradores de vistas ZIP').click()
        assert ev.value.path().read_bytes()==archive and page.evaluate('document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0')
        print('PASS: genuine typed draft, duplicate source GUID, impossible zero-triangle/extent plans and false native member envelopes refused.',flush=True);page.close()
    finally:server.should_exit=True;thread.join(timeout=5)

def main():
    args,ids=data(True);plan=native.plan(*args);archive,receipt=native.execute_with_receipt(*args,plan,json.loads(plan)['confirmation_sha256']);receipt=json.loads(receipt)
    with sync_playwright() as p:
        opts={'headless':True}
        if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
        browser=p.chromium.launch(**opts)
        if os.getenv('BASELINE_MIXED_ASSETS'):exercise(browser,args,ids,plan,archive,receipt,Path(os.environ['BASELINE_MIXED_ASSETS']),baseline=True)
        exercise(browser,args,ids,plan,archive,receipt,portal.ASSETS);browser.close()
if __name__=='__main__':main()
