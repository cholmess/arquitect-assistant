"""Two distinct synthetic emissions using one title template, explicit current bindings and strict gate."""
import hashlib,json,os,socket,sys,tempfile,threading,time
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright,expect
import uvicorn
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from main import app
from smoke_exact_response import ExactResponseCapture
from test_issue_gate import pdf,dxf,reg,CFG
BUILD=ROOT/'frontend/build'

def site(directory,code,revision,stem):
    directory.mkdir()
    p=directory/(stem+'.pdf');a=directory/(stem+'.dxf');r=directory/'registro.csv';m=directory/'vinculos.csv'
    p.write_bytes(pdf(code,revision));a.write_bytes(dxf(code,revision));r.write_bytes(reg(code,revision))
    m.write_text(f'sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout\n{code},{p.name},1,{a.name},SHEET\n')
    return r,p,a,m

def select(page,label,value):
    page.get_by_label(label,exact=True).click();page.get_by_role('option',name=value,exact=True).click()
def upload(page,site,manual=False):
    r,p,a,m=site
    page.get_by_label('Registro externo de láminas').set_input_files(r)
    page.get_by_label('Planos externos PDF DXF').set_input_files([p,a])
    if manual:page.get_by_label('Vínculos de páginas y layouts').set_input_files(m)
def guide(page,site,code):
    r,p,a,m=site
    page.get_by_role('button',name='Leer códigos esperados').click()
    page.get_by_text('1 láminas esperadas.',exact=False).wait_for()
    guide=page.get_by_role('region',name='Tabla guiada de vínculos')
    guide.get_by_role('button',name='Abrir tabla guiada de vínculos').click()
    select(page,'PDF '+code,p.name);guide.get_by_label('Página PDF '+code).fill('1')
    select(page,'DXF '+code,a.name)
    guide.get_by_role('button',name='Leer layouts de '+a.name).click()
    guide.get_by_role('combobox',name='Layout DXF '+code).wait_for(timeout=15000)
    select(page,'Layout DXF '+code,'SHEET')
    guide.get_by_role('checkbox',name='Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.').check()
    guide.get_by_role('button',name='Usar tabla guiada en el control').click()
    guide.get_by_text('CSV generado activo.',exact=False).wait_for()
def visual_fields(page,code,rev):
    # Eleven actual logical field-configuration actions, excluding independent
    # source/binding entry and the always-required strict verify button.
    page.get_by_role('button',name='Vista de página').click()
    image=page.get_by_alt_text('Vista de viñeta PDF');image.wait_for(timeout=15000)
    for label,key in [('Marcar código','pdf_code_box'),('Marcar revisión','pdf_revision_box')]:
        page.get_by_role('button',name=label).click()
        box=image.bounding_box()
        coords=CFG[key]
        image.click(position={'x':box['width']*coords[0],'y':box['height']*coords[1]})
        image.click(position={'x':box['width']*coords[2],'y':box['height']*coords[3]})
    page.get_by_role('button',name='Inspeccionar atributos').click()
    page.get_by_role('button',name='Elegir bloque').click(timeout=15000)
    page.get_by_text('SHEET: '+code,exact=True).locator('..').get_by_role('button',name='Código',exact=True).click()
    page.get_by_text('REV: '+rev,exact=True).locator('..').get_by_role('button',name='Revisión',exact=True).click()
def use_profile(page,path,tampered=None):
    # Four logical actions: open, choose file, explicit confirm, apply.
    panel=page.get_by_role('region',name='Perfil reutilizable de viñeta')
    panel.get_by_role('button',name='Abrir perfil reutilizable de viñeta').click()
    inp=panel.get_by_label('Perfil de viñeta JSON')
    if tampered:
        inp.set_input_files(tampered)
        panel.get_by_text('La copia del perfil no conserva',exact=False).wait_for()
        expect(panel.get_by_role('button',name='Copiar sólo campos de viñeta al control actual')).to_have_count(0)
    inp.set_input_files(path)
    btn=panel.get_by_role('button',name='Copiar sólo campos de viñeta al control actual')
    expect(btn).to_be_disabled()
    panel.get_by_role('checkbox').check();btn.click()
    panel.get_by_text('Se copiaron únicamente los siete campos de viñeta.',exact=False).wait_for()
def verify(page,capture,positive=True):
    with page.expect_response(lambda r:r.url.endswith('/api/v1/issue-gate/verify')) as event:
        page.get_by_role('button',name='Verificar coherencia de código y revisión').click()
    assert event.value.status==200
    result=json.loads(capture.take('/api/v1/issue-gate/verify',event.value))
    page.get_by_text('Paquete: campos documentales coinciden' if positive else 'Paquete: revisión requerida',exact=True).wait_for(timeout=15000)
    assert result['status']==('document_metadata_verified' if positive else 'document_metadata_review_required')
    return result
def run():
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='gate-profile-static')
    @app.get('/control-entrega')
    def spa():return FileResponse(BUILD/'index.html')
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/issue-gate/verify')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with tempfile.TemporaryDirectory() as td,sync_playwright() as p:
            d=Path(td);first=site(d/'first','A101','B','primera');second=site(d/'second','C202','R3','segunda')
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            b=p.chromium.launch(**opts);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
            url=f'http://127.0.0.1:{port}/control-entrega';page.goto(url)
            upload(page,first,True);visual_fields(page,'A101','B')
            old=verify(page,capture)
            with page.expect_download() as dl:page.get_by_role('button',name='Descargar sólo perfil de viñeta para otra emisión').click()
            path=d/'perfil-vineta.json';dl.value.save_as(path);raw=path.read_text();profile=json.loads(raw)
            assert set(profile)=={'schema','config','pdf_identity_policy','sha256'} and set(profile['config'])==set(CFG)
            assert 'A101' not in raw and 'primera' not in raw and 'metadata_verified' not in raw and old['register_sha256'] not in raw
            assert profile['config']==old['config']
            tampered=d/'alterado.json';tampered.write_text(raw.replace(profile['sha256'],'0'*64))
            page.reload();upload(page,second)
            use_profile(page,path,tampered)
            # The profile never supplies a prior binding, report or approval.
            expect(page.get_by_role('button',name='Verificar coherencia de código y revisión')).to_be_disabled()
            expect(page.get_by_text('Paquete: campos documentales coinciden',exact=True)).to_have_count(0)
            guide(page,second,'C202')
            new=verify(page,capture)
            assert new['config']==old['config'] and new['sheets'][0]['expected']['sheet_id']=='C202' and new['sheets'][0]['expected']['revision']=='R3'
            assert new['sheets'][0]['evidence']['pdf']['file_sha256']==hashlib.sha256(second[1].read_bytes()).hexdigest()
            # Re-select same-named, changed source bytes; imported config is cleared,
            # old binding and status lost. Reapply and verify new stale revision.
            second[1].write_bytes(pdf('C202','R2'))
            page.get_by_label('Planos externos PDF DXF').set_input_files([second[1],second[2]])
            expect(page.get_by_label('Caja de código PDF [x0,y0,x1,y1]')).to_have_value('')
            expect(page.get_by_role('button',name='Verificar coherencia de código y revisión')).to_be_disabled()
            expect(page.get_by_text('Paquete: campos documentales coinciden',exact=True)).to_have_count(0)
            use_profile(page,path);guide(page,second,'C202')
            failed=verify(page,capture,False)
            assert any(i['reason']=='revision_mismatch' for i in failed['sheets'][0]['issues'])
            expect(page.get_by_role('button',name='Descargar sólo perfil de viñeta para otra emisión')).to_have_count(0)
            page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            print(json.dumps({'manual_visual_title_controls':11,'fresh_profile_title_controls':4,'profile_creation_export_controls':1,'fresh_bindings_independent':True,'fresh_verify_required':True,'known_synthetic_template_only':True}))
            b.close()
    finally:server.should_exit=True;thread.join(timeout=8)
if __name__=='__main__':run()
