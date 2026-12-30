"""Exact synthetic inventory, explicit choices, separate template confirmation and separate drawing plan."""
import copy,hashlib,json,secrets,socket,sys,threading,time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import drawing_order_composer as core,drawing_production_work_order as drawing
from test_drawing_order_composer import choices_from_order
from test_drawing_production_work_order import scenario
from smoke_exact_response import ControlledResponse
from smoke_browser_options import chromium_options

def run():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port);inv_ctl=ControlledResponse(app,'/drawing-inventory');preview_ctl=ControlledResponse(inv_ctl,'/drawing-compose-preview');server=uvicorn.Server(uvicorn.Config(preview_ctl,proxy_headers=False,access_log=False,log_level='warning'));t=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);t.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        order,files=scenario();inv=core.inventory(['arq.ifc','san.ifc'],'office.dxf',files);choices=choices_from_order(order,inv);choice=drawing.canonical(choices)
        with sync_playwright() as p:
            b=p.chromium.launch(**chromium_options());page=b.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(45000);posts=[];urls=[];page.on('request',lambda r:(urls.append(r.url),posts.append(r.url) if r.method=='POST' else None));page.goto(base+'/#'+token);page.locator('#drawing-panel > summary').click();page.locator('#drawing-compose-panel > summary').click()
            f=lambda n,data=None:{'name':n,'mimeType':'application/octet-stream','buffer':files[n] if data is None else data}
            def choose():page.locator('#dc-models').set_input_files([f('arq.ifc'),f('san.ifc')]);page.locator('#dc-template').set_input_files(f('office.dxf'))
            def inventory():
                page.locator('#dc-read').click();page.locator('#dc-observed').wait_for();page.locator('#dc-mode').select_option('block');page.locator('#dc-advanced').check();expect(page.locator('#dc-preview')).to_be_enabled()
            def download(label):
                with page.expect_download() as d:page.get_by_role('button',name=label,exact=True).click()
                return Path(d.value.path()).read_bytes()
            choose();inventory();assert download('Descargar inventario exacto JSON')==inv;assert choices['sources'][0]['level_bindings'][0]['storey_guid'] in page.locator('#dc-storeys').text_content();assert 'insert_handle' in page.locator('#dc-blocks').text_content();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),page.evaluate('[...document.querySelectorAll("*")].filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>[e.tagName,e.id,e.getBoundingClientRect().right]).slice(0,10)')
            # Initial skeleton is missing operator decisions, not selected defaults.
            page.locator('#dc-preview').click();expect(page.locator('#dc-diagnostics')).to_contain_text('choices_required');assert page.locator('#dc-confirm-section').is_hidden()
            page.locator('#dc-choices').fill(choice.decode());page.locator('#dc-preview').click();page.locator('#dc-confirm-section').wait_for();assert page.locator('#dc-compose').is_disabled();expected=core.compose(inv,choice,files);assert page.locator('#dc-preview-json').text_content().encode()==expected;assert download('Descargar vista previa exacta sin confirmar')==expected;expect(page.locator('#dc-review-summary')).to_contain_text('Pendiente: plan de geometría y alcance real')
            page.locator('#dc-confirm').check();page.locator('#dc-choices').fill(choice.decode()+'\n');assert page.locator('#dc-confirm-section').is_hidden() and page.locator('#dc-compose').is_disabled()
            page.locator('#dc-choices').fill(choice.decode());page.locator('#dc-preview').click();page.locator('#dc-confirm-section').wait_for();page.locator('#dc-confirm').check();page.locator('#dc-compose').click();page.locator('#dc-result').wait_for();assert download('Descargar orden de dibujo JSON exacta')==drawing.canonical(order);assert page.locator('#drawing-plan-section').is_hidden()
            assert all(not u.endswith('/drawing-plan') and not u.endswith('/drawing-execute') for u in posts)
            page.locator('#dc-use-order').click();page.get_by_text('Originales de dibujo seleccionados:',exact=False).wait_for();expect(page.locator('#drawing-prepare')).to_be_enabled();assert page.locator('#drawing-plan-section').is_hidden();page.locator('#drawing-prepare').click();page.locator('#drawing-plan-section').wait_for();assert download('Descargar plan de dibujo JSON exacto')==drawing.plan(drawing.canonical(order),files);assert page.locator('#drawing-execute').is_disabled()
            # Same-name source replacement clears inventory/consent; a forged real inventory status/approval is rejected.
            page.locator('#drawing-compose-panel > summary').click();page.locator('#dc-template').set_input_files(f('office.dxf',files['office.dxf']+b'\n'));assert page.locator('#dc-observed').is_hidden() and page.locator('#dc-result').is_hidden()
            choose();ticket=inv_ctl.arm(lambda actual,headers:(drawing.canonical({**json.loads(actual),'professional_approval':True}),headers));page.locator('#dc-read').click();expect(page.locator('#dc-error')).not_to_be_empty();assert ticket.exact() and page.locator('#dc-observed').is_hidden()
            # Real flat mode: explicit source text -> native field, authorized
            # source font and XDATA substitutions remain exact declarations.
            import ezdxf,io
            from test_office_titleblock import flat_fixture
            flat_blob,flat_req=flat_fixture();doc=ezdxf.read(io.StringIO(flat_blob.decode()));layout=doc.layouts.get("SHEET")
            for tag,role,point in (("REV","revision",(230,25)),("SCALE","scale",(300,25))):
                field=layout.add_text("PRIVATE_OLD",height=2.5,dxfattribs={"insert":point,"layer":"TITLE"});flat_req["fields"].append({"source_handle":field.dxf.handle,"tag":tag,"role":role,"value":"OLD"})
            out=io.StringIO();doc.write(out);flat_blob=out.getvalue().encode(doc.output_encoding);flat_files={**files,"office.dxf":flat_blob}
            page.locator('#dc-template').set_input_files(f('office.dxf',flat_blob));page.locator('#dc-read').click();page.locator('#dc-observed').wait_for();page.locator('#dc-mode').select_option('flat');page.locator('#dc-layout').select_option('SHEET');page.locator('#dc-layers input[value="TITLE"]').check();page.locator('#dc-paper').click();page.locator('#dc-choices-section').wait_for();expect(page.locator('#dc-operation')).to_be_empty();page.locator('#dc-advanced').check()
            fi=download('Descargar inventario exacto JSON');assert fi==core.inventory(['arq.ifc','san.ifc'],'office.dxf',flat_files,flat_selection={'layout':'SHEET','layer':'TITLE'})
            fc=copy.deepcopy(choices_from_order(order,fi));flat_req.pop('source_sha256');flat_req['fields']=[{k:v for k,v in field.items() if k!='value'} for field in flat_req['fields']];fc['template_selection']['request']=flat_req;fc['template_selection']['placement']['reserved_rect_mm']=[195,2,415,50];fr=drawing.canonical(fc)
            page.locator('#dc-choices').fill(fr.decode());page.locator('#dc-preview').click();page.locator('#dc-confirm-section').wait_for();fp=core.compose(fi,fr,flat_files);assert page.locator('#dc-preview-json').text_content().encode()==fp;page.locator('#dc-confirm').check();page.locator('#dc-compose').click();page.locator('#dc-result').wait_for();assert download('Descargar orden de dibujo JSON exacta')==core.compose(fi,fr,flat_files,json.loads(fp)['required_template_confirmation_sha256'])
            # Actual combined paper catalog requires explicit observed layout and layers.
            from test_combined_native_stationery import combined_template
            blob,req,place=combined_template();combined_files={**files,"office.dxf":blob};page.locator('#dc-template').set_input_files(f('office.dxf',blob));page.locator('#dc-read').click();page.locator('#dc-observed').wait_for();page.locator('#dc-mode').select_option('combined');page.locator('#dc-layout').select_option('PAPER');assert page.locator('#dc-paper').is_disabled()
            page.locator('#dc-layers input[value="0"]').check();page.locator('#dc-layers input[value="GUIDE"]').check();page.locator('#dc-paper').click();page.locator('#dc-choices-section').wait_for();expect(page.locator('#dc-operation')).to_be_empty();page.locator('#dc-advanced').check()
            i2=download('Descargar inventario exacto JSON');assert i2==core.inventory(['arq.ifc','san.ifc'],'office.dxf',combined_files,combined_selection={'layout':'PAPER','layers':['0','GUIDE']});assert 'handle' in page.locator('#dc-paper-entities').text_content()
            c2=choices_from_order(order,i2);req.pop('source_sha256');req.pop('declared_paper');req['fields']=[{k:v for k,v in f.items() if k!='value'} for f in req['fields']];c2['template_selection']['request']=req;c2['template_selection']['placement']=place;raw2=drawing.canonical(c2);page.locator('#dc-choices').fill(raw2.decode())
            # A real preview altered to claim professional approval is blocked by the client.
            def corrupt_preview(actual,headers):
                value=json.loads(actual);value['professional_approval']=True;return drawing.canonical(value),headers
            ticket=preview_ctl.arm(corrupt_preview);page.locator('#dc-preview').click();expect(page.locator('#dc-error')).not_to_be_empty();assert ticket.exact() and page.locator('#dc-confirm-section').is_hidden()
            page.locator('#dc-preview').click();page.locator('#dc-confirm-section').wait_for();p2=core.compose(i2,raw2,combined_files);assert page.locator('#dc-preview-json').text_content().encode()==p2;page.locator('#dc-confirm').check();page.locator('#dc-compose').click();page.locator('#dc-result').wait_for();assert download('Descargar orden de dibujo JSON exacta')==core.compose(i2,raw2,combined_files,json.loads(p2)['required_template_confirmation_sha256'])
            from smoke_local_drawing_composer_adversarial import exercise
            from app.local_work_order_portal import ASSETS
            exercise(b,files,inv,choice,expected,drawing.canonical(order),ASSETS)
            assert all(u.startswith(base+'/') for u in urls) and token not in '\n'.join(urls) and page.evaluate('Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0');b.close()
        print('PASS: exact ordinary IFC/DXF inventory, missing choices explicit, exact composition consent and order, separate plan selection/confirmation, stale and false authority blocked, real combined selected/excluded paper composition, no external requests/storage.')
    finally:server.should_exit=True;t.join(timeout=5)
if __name__=='__main__':run()
