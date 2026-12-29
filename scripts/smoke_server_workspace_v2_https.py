"""Opt-in actual V2 browser/server CAS on loopback HTTPS, using generated test tokens.
Build REACT_APP_ENABLE_SERVER_WORKSPACE_V2=true first. Default backend is local
checkout; REMOTE_V2_BACKEND can point to an exact independent integration checkout.
"""
import contextlib,hashlib,json,os,secrets,socket,ssl,subprocess,sys,tempfile,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from smoke_server_workspace_https import get
ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'frontend/build'
BACKEND=Path(os.environ.get('REMOTE_V2_BACKEND',ROOT/'backend')).resolve()
V1='arquitect-assistant:project-workspace:v1'
V2='arquitect-assistant:project-workspace:v2'
API='/api/v2/server-workspaces/smoke-local-v2'

def serve():
    sys.path.insert(0,str(BACKEND))
    from main import app
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
    import uvicorn
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='v2-ui-smoke-static')
    @app.get('/proyectos',include_in_schema=False)
    def spa():return FileResponse(BUILD/'index.html')
    uvicorn.run(app,host='127.0.0.1',port=int(os.environ['SMOKE_PORT']),ssl_certfile=os.environ['SMOKE_CERT'],ssl_keyfile=os.environ['SMOKE_KEY'],proxy_headers=False,access_log=False)

@contextlib.contextmanager
def server(directory,ssl_context,*,principal_mode=False):
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    env={k:v for k,v in os.environ.items() if not k.startswith('ARCHITECT_WORKSPACE_')}
    env.update(SMOKE_PORT=str(port),SMOKE_KEY=str(directory/'key.pem'),SMOKE_CERT=str(directory/'cert.pem'),
               ARCHITECT_WORKSPACE_V2_SERVER_ENABLED='true',ARCHITECT_WORKSPACE_V2_CREDENTIALS_FILE=str(directory/'credentials.json'),
               ARCHITECT_WORKSPACE_V2_DB_PATH=str(directory/'workspace.sqlite'))
    if principal_mode:env['ARCHITECT_WORKSPACE_V2_PRINCIPAL_MODE']='true'
    with (directory/'server.log').open('wb') as log:
        proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--serve'],cwd=BACKEND,env=env,stdout=log,stderr=log)
        base=f'https://127.0.0.1:{port}'
        try:
            for _ in range(100):
                if proc.poll() is not None:raise RuntimeError('Local HTTPS server exited')
                try:
                    if get(base,'/health',ssl_context=ssl_context)[0]==200:break
                except OSError:time.sleep(.15)
            else:raise RuntimeError('Local HTTPS server did not start')
            yield base
        finally:
            proc.terminate()
            try:proc.wait(timeout=8)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()

def raw(page,key=V2):return page.evaluate('(k)=>localStorage.getItem(k)',key)
def new_page(browser,base):
    ctx=browser.new_context(ignore_https_errors=True,viewport={'width':1440,'height':900},accept_downloads=True)
    page=ctx.new_page();page.goto(base+'/proyectos')
    page.get_by_role('button',name='Activar cartera v2 local').click()
    d=page.get_by_role('dialog');d.get_by_label('Nombre declarado para migración').fill('Auditor sintético')
    d.get_by_role('button',name='Preparar migración y respaldo').click()
    with page.expect_download() as event:d.get_by_role('button',name='Descargar respaldo completo v1 y sesión').click()
    assert Path(event.value.path()).stat().st_size
    d.get_by_role('checkbox',name='Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.').check()
    d.get_by_role('button',name='Activar v2 sin modificar v1').click()
    page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for(timeout=20000)
    return ctx,page
def create(page,name,first=False):
    page.get_by_role('button',name='Crear primer proyecto' if first else 'Nuevo proyecto',exact=True).click()
    d=page.get_by_role('dialog');d.get_by_label('Nombre del proyecto').fill(name);d.get_by_role('button',name='Crear proyecto',exact=True).click()
    page.get_by_role('heading',name=name,exact=True).wait_for()
    page.get_by_role('button',name='Volver a cartera').click()
    page.get_by_role('region',name=name,exact=True).wait_for()
def connect(page,token,status):
    panel=page.get_by_role('region',name='Copia remota v2 opcional')
    panel.get_by_label('Identificador de espacio remoto v2').fill('smoke-local-v2')
    panel.get_by_label('Credencial de espacio v2').fill(token)
    button=panel.get_by_role('button',name='Conectar y consultar copia v2')
    expect(button).to_be_disabled();panel.get_by_role('checkbox').check()
    with page.expect_response(lambda r:r.url.endswith(API) and r.request.method=='GET') as event:button.click()
    assert event.value.status==status
    panel.get_by_text('Copia remota consultada;',exact=False).wait_for() if status==200 else panel.get_by_text('No hay una copia accesible o la credencial',exact=False).wait_for()
    return panel
def prepare(page,panel,button,version):
    panel.get_by_role('button',name=button,exact=True).click()
    d=page.get_by_role('dialog');d.get_by_text(f'Espacio: smoke-local-v2 · versión esperada: {version}',exact=True).wait_for()
    confirm=d.get_by_role('button',name='Confirmar escritura v2' if button!='Aplicar copia remota v2 a local' else 'Confirmar aplicación local v2')
    expect(confirm).to_be_disabled()
    with page.expect_download() as backup:d.get_by_role('button',name='Descargar respaldo local exacto').click()
    assert Path(backup.value.path()).read_text()==raw(page)
    if version:
        with page.expect_download() as backup:d.get_by_role('button',name='Descargar respaldo remoto exacto').click()
        assert json.loads(Path(backup.value.path()).read_text())['schema']=='project-workspace/v2'
    d.get_by_role('checkbox').check();expect(confirm).to_be_enabled();return confirm
def save(page,panel,version,status):
    confirm=prepare(page,panel,'Solicitar creación remota v2' if version==0 else 'Guardar copia local v2 en servidor',version)
    before=raw(page)
    with page.expect_response(lambda r:r.url.endswith(API) and r.request.method=='PUT') as event:confirm.click()
    assert event.value.status==status
    panel.get_by_text(f'Copia remota v2 guardada en versión {version+1}.',exact=False).wait_for() if status==200 else panel.get_by_text('La versión remota cambió.',exact=False).wait_for()
    assert raw(page)==before and raw(page,V1) is None
def load(page,panel,version,success=True):
    confirm=prepare(page,panel,'Aplicar copia remota v2 a local',version)
    before=raw(page)
    with page.expect_response(lambda r:r.url.endswith(API) and r.request.method=='GET') as event:confirm.click()
    assert event.value.status==200
    if success:panel.get_by_text('Copia remota v2 aplicada mediante CAS local.',exact=False).wait_for(timeout=20000)
    else:
        panel.get_by_text('La versión remota cambió. Consulta nuevamente;',exact=False).wait_for(timeout=20000);assert raw(page)==before
    assert raw(page,V1) is None
def read(page,panel):
    with page.expect_response(lambda r:r.url.endswith(API) and r.request.method=='GET') as event:panel.get_by_role('button',name='Volver a consultar').click()
    assert event.value.status==200
    panel.get_by_text('Copia remota consultada;',exact=False).wait_for()
def run():
    with tempfile.TemporaryDirectory(prefix='server-v2-ui-') as td:
        d=Path(td);token=secrets.token_urlsafe(32);read_token=secrets.token_urlsafe(32)
        cfg={'version':1,'workspaces':{'smoke-local-v2':{'write_sha256':hashlib.sha256(token.encode()).hexdigest(),'read_sha256':hashlib.sha256(read_token.encode()).hexdigest()}}}
        f=d/'credentials.json';f.write_text(json.dumps(cfg));f.chmod(0o600)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=127.0.0.1','-addext','subjectAltName=IP:127.0.0.1','-keyout',str(d/'key.pem'),'-out',str(d/'cert.pem')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        tls=ssl.create_default_context(cafile=str(d/'cert.pem'))
        with server(d,tls) as base,sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            a_ctx,a=new_page(browser,base);create(a,'Proyecto Uno',True);a_panel=connect(a,token,404);save(a,a_panel,0,200)
            a_raw=raw(a);assert get(base,API+'/export',token,tls)[1].decode()==a_raw
            b_ctx,b=new_page(browser,base);b_panel=connect(b,token,200);load(b,b_panel,1);assert raw(b)==a_raw
            c_ctx,c=new_page(browser,base);c_panel=connect(c,read_token,200);load(c,c_panel,1);assert raw(c)==a_raw
            # Another empty installation observes v1 but delays confirmed load.
            d_ctx,later=new_page(browser,base);later_panel=connect(later,read_token,200)
            later_before=raw(later);delayed=prepare(later,later_panel,'Aplicar copia remota v2 a local',1)
            # A extends remote after B/C and the delayed copy observed v1.
            create(a,'Proyecto Dos');save(a,a_panel,1,200);a_new=raw(a)
            with later.expect_response(lambda r:r.url.endswith(API) and r.request.method=='GET') as event:delayed.click()
            assert event.value.status==200
            later_panel.get_by_text('La versión remota cambió. Consulta nuevamente;',exact=False).wait_for(timeout=20000)
            assert raw(later)==later_before
            read(later,later_panel);load(later,later_panel,2);assert raw(later)==a_new
            # C cannot apply an identical old copy, and fresh read allows the forward copy.
            expect(c_panel.get_by_role('button',name='Aplicar copia remota v2 a local')).to_be_disabled()
            read(c,c_panel);load(c,c_panel,2);assert raw(c)==a_new
            # B independently extends old base; remote CAS rejects stale version.
            create(b,'Proyecto divergente');save(b,b_panel,1,409);b_raw=raw(b)
            read(b,b_panel)
            b_panel.get_by_text('Historias divergentes o eliminaciones:',exact=False).wait_for()
            expect(b_panel.get_by_role('button',name='Aplicar copia remota v2 a local')).to_be_disabled()
            expect(b_panel.get_by_role('button',name='Guardar copia local v2 en servidor')).to_be_disabled()
            assert raw(b)==b_raw and get(base,API+'/export',token,tls)[1].decode()==a_new
            # A local writer is queued before a confirmed server PUT while the
            # real browser Web Lock is held. No stale local body may be sent.
            create(a,'Pendiente de enviar')
            queued=prepare(a,a_panel,'Guardar copia local v2 en servidor',2)
            other=a_ctx.new_page();other.goto(base+'/proyectos')
            other.get_by_role('button',name='Nuevo proyecto',exact=True).click()
            form=other.get_by_role('dialog');form.get_by_label('Nombre del proyecto').fill('Cambio local competidor')
            a.evaluate('''async()=>{await new Promise(resolve=>navigator.locks.request("arquitect-assistant:workspace-v2:exclusive",()=>{resolve();return new Promise(done=>window.__releaseV2=done); }));}''')
            form.get_by_role('button',name='Crear proyecto',exact=True).click()
            a.wait_for_function('''async()=> (await navigator.locks.query()).pending.some(x=>x.name==="arquitect-assistant:workspace-v2:exclusive")''')
            puts=[];a.on('request',lambda r:puts.append(1) if r.url.endswith(API) and r.method=='PUT' else None)
            queued.click()
            a.wait_for_function('''async()=> (await navigator.locks.query()).pending.filter(x=>x.name==="arquitect-assistant:workspace-v2:exclusive").length>=2''')
            assert not puts;a.evaluate('window.__releaseV2()')
            other.get_by_role('heading',name='Cambio local competidor',exact=True).wait_for(timeout=20000)
            a.get_by_text('Conflicto: sólo lectura',exact=True).wait_for(timeout=20000)
            a_panel.get_by_text('La copia local v2 cambió o dejó de estar disponible.',exact=False).wait_for(timeout=20000)
            assert not puts and get(base,API+'/export',token,tls)[1].decode()==a_new
            assert token not in a.evaluate('JSON.stringify(localStorage)') and read_token not in c.evaluate('JSON.stringify(localStorage)')
            a.set_viewport_size({'width':390,'height':844});assert a.evaluate('document.documentElement.scrollWidth<=innerWidth')
            a_panel.get_by_role('button',name='Desconectar').click()
            assert a_panel.get_by_label('Credencial de espacio v2').input_value()==''
            browser.close()
    print('PASS: real HTTPS V2 create/export exact, forward load, stale remote save/load, divergent histories blocked, real queued local Web Lock prevents stale PUT, V1 untouched, credentials memory only, mobile')
if __name__=='__main__':serve() if '--serve' in sys.argv else run()
