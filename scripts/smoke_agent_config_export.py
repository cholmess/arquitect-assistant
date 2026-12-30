"""Actual guided config downloads match independent ASGI multipart bytes; no local portal connection."""
import io,json,socket,sys,threading,time
from email.parser import BytesParser
from email.policy import default
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from main import app
from app.core import documentary_work_order as op,documentary_work_order_composer as composer
from test_documentary_work_order import lumen
from test_local_portal_composer import declaration
from test_office_mapping_profile import release as mixed_fixture
from smoke_exact_response import ControlledResponse,advisory_review_bytes
from smoke_browser_options import chromium_options
from app.core.release_closure import digest
BUILD=ROOT/'frontend/build'
app.mount('/static',StaticFiles(directory=BUILD/'static'),name='config-static')
@app.get('/cierre-cambios')
@app.get('/control-entrega')
def page():return FileResponse(BUILD/'index.html')

class Capture:
    def __init__(self,app):self.app=app;self.frames={}
    async def __call__(self,scope,receive,send):
        path=scope.get('path');capture=scope['type']=='http' and scope['method']=='POST' and path in ('/api/v1/release-closure/preview','/api/v1/issue-gate/verify')
        if not capture:return await self.app(scope,receive,send)
        body=bytearray()
        async def recv():
            m=await receive();body.extend(m.get('body',b''));assert len(body)<=16*1024*1024
            if not m.get('more_body',False):
                ct=dict(scope['headers'])[b'content-type'];msg=BytesParser(policy=default).parsebytes(b'Content-Type: '+ct+b'\r\nMIME-Version: 1.0\r\n\r\n'+body)
                self.frames[path]=[(p.get_param('name',header='content-disposition'),p.get_filename(),p.get_payload(decode=True)) for p in msg.iter_parts()]
            return m
        await self.app(scope,recv,send)

def run():
    raw,files=lumen();order=json.loads(raw);closure_control=ControlledResponse(app,'/api/v1/release-closure/preview');gate_control=ControlledResponse(closure_control,'/api/v1/issue-gate/verify');capture=Capture(gate_control);sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];base=f'http://127.0.0.1:{port}'
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning',access_log=False));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            b=p.chromium.launch(**chromium_options(['--no-sandbox']));pg=b.new_page(accept_downloads=True);pg.set_default_timeout(20000)
            file=lambda n,data=None:{'name':n,'mimeType':'application/octet-stream','buffer':files[n] if data is None else data}
            def btn(label):return pg.get_by_role('button',name=label,exact=True)
            def download(label,name):
                with pg.expect_download() as d:btn(label).click()
                result=d.value;assert result.suggested_filename==name;return Path(result.path()).read_bytes()
            downloads=[];pg.on('download',lambda d:downloads.append(d.suggested_filename))
            def forge(key,mutate,rehashed=True):
                def transform(actual,headers):
                    outer=json.loads(actual);data=json.loads(advisory_review_bytes(actual)) if key=='preview_sha256' else outer
                    mutate(data)
                    if rehashed:data.pop(key);data[key]=digest(data)
                    if key=='preview_sha256':
                        outer['review_json']=json.dumps(data,ensure_ascii=False,separators=(',',':'));data=outer
                    return json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),headers
                return transform
            def blocked_download(label):
                before=len(downloads);btn(label).click()
                pg.get_by_text('La configuración, la revisión o los archivos exactos ya no coinciden.',exact=False).wait_for()
                assert len(downloads)==before
            cb='Descargar configuración de cierre para agente local';gb='Descargar configuración de viñeta para agente local'
            pg.goto(base+'/cierre-cambios');pg.get_by_text('Importar contrato y mapeos JSON',exact=True).click();pg.get_by_label('JSON de contrato y mapeos').fill(json.dumps({'contract':order['contract'],'mappings':order['mappings']},ensure_ascii=False));btn('Importar configuración').click()
            roles={'schedule':'Cuadro de equipos / artefactos','boq':'Presupuesto / cubicación','spec_register':'Registro de especificaciones'}
            for n,m in order['mappings'].items():pg.get_by_label('Archivo '+roles[m['role']],exact=True).set_input_files(file(n))
            pg.get_by_label('Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check();btn('Verificar dependencias').click();pg.get_by_text('0 bloqueos',exact=True).wait_for()
            c=download(cb,'closure-config.json');fields={k:v for k,n,v in capture.frames['/api/v1/release-closure/preview'] if n is None};assert c==b'{"contract":'+fields['contract']+b',"mappings":'+fields['mappings']+b'}'
            assert json.loads(c)['contract']==order['contract'] and json.loads(c)['mappings']==order['mappings']
            for mutation,rehash in [(lambda x:x.update(preview_sha256='f'*64),False),(lambda x:x.update(professional_approval=True),True),(lambda x:x['coverage'][0].update(local_id='WRONG'),True)]:
                t=closure_control.arm(forge('preview_sha256',mutation,rehash));btn('Verificar dependencias').click();pg.get_by_text('0 bloqueos',exact=True).wait_for();assert json.loads(advisory_review_bytes(t.exact()))['status']=='review_required';blocked_download(cb)
            btn('Verificar dependencias').click();pg.get_by_text('0 bloqueos',exact=True).wait_for()
            pg.get_by_label('Responsable que autorizó el cambio',exact=True).fill('Changed synthetic actor');assert pg.get_by_role('button',name=cb,exact=True).count()==0
            pg.get_by_label('Responsable que autorizó el cambio',exact=True).fill(order['contract']['approved_by']);pg.get_by_label('Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check();btn('Verificar dependencias').click();pg.get_by_text('0 bloqueos',exact=True).wait_for()
            pg.get_by_label('Archivo '+roles['boq'],exact=True).set_input_files(file('cotizacion-lumen.csv',files['cotizacion-lumen.csv']+b'\n'));assert pg.get_by_role('button',name=cb,exact=True).count()==0
            # A formula in the selected native target must not produce a config export.
            from openpyxl import load_workbook
            wb=load_workbook(io.BytesIO(files['cuadro-lumen.xlsx']),data_only=False);wb['Cuadro iluminacion']['B3']='=B4';buf=io.BytesIO();wb.save(buf)
            pg.get_by_label('Archivo '+roles['boq'],exact=True).set_input_files(file('cotizacion-lumen.csv'))
            pg.get_by_label('Archivo '+roles['schedule'],exact=True).set_input_files(file('cuadro-lumen.xlsx',buf.getvalue()))
            btn('Verificar dependencias').click();pg.get_by_text('Emisión bloqueada.',exact=False).wait_for();assert btn(cb).is_disabled()
            pg.goto(base+'/control-entrega');pg.get_by_label('Registro externo de láminas').set_input_files(file('registro-emision.csv'));pg.get_by_label('Vínculos de páginas y layouts').set_input_files(file('bindings.csv'));pg.get_by_label('Planos externos PDF DXF').set_input_files([file('laminas-lumen.pdf'),file('laminas-lumen.dxf')])
            for label,k in [('Caja de código PDF [x0,y0,x1,y1]','pdf_code_box'),('Caja de revisión PDF [x0,y0,x1,y1]','pdf_revision_box'),('Prefijo exacto de código PDF','pdf_code_prefix'),('Prefijo exacto de revisión PDF','pdf_revision_prefix'),('Nombre exacto de bloque CAD','dxf_block'),('Tag de código CAD','dxf_code_tag'),('Tag de revisión CAD','dxf_revision_tag')]:
                v=order['gate_config'][k];pg.get_by_label(label,exact=True).fill(json.dumps(v) if isinstance(v,list) else v)
            btn('Verificar coherencia de código y revisión').click();pg.get_by_text('Paquete: campos documentales coinciden').wait_for();g=download(gb,'gate-config.json');fields={k:v for k,n,v in capture.frames['/api/v1/issue-gate/verify'] if n is None};assert g==fields['config'] and json.loads(g)==order['gate_config']
            for mutation,rehash in [(lambda x:x.update(report_sha256='f'*64),False),(lambda x:x.update(professional_approval=True),True),(lambda x:x['sheets'][0]['evidence']['pdf'].update(page=2),True),(lambda x:x['sheets'][0]['evidence']['dxf'].update(layout='WRONG'),True)]:
                t=gate_control.arm(forge('report_sha256',mutation,rehash));btn('Verificar coherencia de código y revisión').click();pg.get_by_text('Paquete: campos documentales coinciden').wait_for();assert json.loads(t.exact())['status']=='document_metadata_verified';blocked_download(gb)
            # Hold genuine successful verification across a navigation; the
            # departing component must not publish a downloadable config.
            t=gate_control.arm(hold=True);btn('Verificar coherencia de código y revisión').click();assert json.loads(t.exact())['status']=='document_metadata_verified'
            before=len(downloads);pg.goto(base+'/cierre-cambios');t.release.set();assert pg.get_by_role('button',name=gb,exact=True).count()==0 and len(downloads)==before
            # Fresh gate page, no retained config/report after leaving.
            pg.goto(base+'/control-entrega');assert pg.get_by_role('button',name=gb,exact=True).count()==0
            pg.get_by_label('Registro externo de láminas').set_input_files(file('registro-emision.csv'));pg.get_by_label('Vínculos de páginas y layouts').set_input_files(file('bindings.csv'));pg.get_by_label('Planos externos PDF DXF').set_input_files([file('laminas-lumen.pdf'),file('laminas-lumen.dxf')])
            for label,k in [('Caja de código PDF [x0,y0,x1,y1]','pdf_code_box'),('Caja de revisión PDF [x0,y0,x1,y1]','pdf_revision_box'),('Prefijo exacto de código PDF','pdf_code_prefix'),('Prefijo exacto de revisión PDF','pdf_revision_prefix'),('Nombre exacto de bloque CAD','dxf_block'),('Tag de código CAD','dxf_code_tag'),('Tag de revisión CAD','dxf_revision_tag')]:
                v=order['gate_config'][k];pg.get_by_label(label,exact=True).fill(json.dumps(v) if isinstance(v,list) else v)
            btn('Verificar coherencia de código y revisión').click();pg.get_by_text('Paquete: campos documentales coinciden').wait_for()
            pg.get_by_label('Planos externos PDF DXF').set_input_files([file('laminas-lumen.pdf'),file('laminas-lumen.dxf',files['laminas-lumen.dxf']+b'\n')]);assert pg.get_by_role('button',name=gb,exact=True).count()==0
            pg.get_by_label('Planos externos PDF DXF').set_input_files([file('laminas-lumen.pdf'),file('laminas-lumen.dxf')]);pg.get_by_label('Prefijo exacto de revisión PDF',exact=True).fill('WRONG');btn('Verificar coherencia de código y revisión').click();pg.get_by_text('Paquete: revisión requerida').wait_for();assert btn(gb).is_disabled()
            _,_,sel=declaration(raw);candidate,_=composer.compose_candidate_bytes(c,g,sel,files);assert json.loads(candidate)['contract']==order['contract'] and json.loads(op.plan(candidate,files))['status']=='ready_for_exact_derivative_confirmation'
            stale=json.loads(sel);stale['current_authorization']['approved_by']='Changed synthetic actor'
            try:composer.compose_candidate_bytes(c,g,op.canonical(stale),files)
            except ValueError:pass
            else:raise AssertionError('Changed current actor accepted.')
            # Native DXF preview uses Python float lexemes (10.0 etc.).
            # Ensure the exact mixed report still authorizes a config-only copy.
            mixed,contract,maps,_=mixed_fixture("INITIAL","MODEL-A","MODEL-B")
            pg.goto(base+'/cierre-cambios');pg.get_by_text('Importar contrato y mapeos JSON',exact=True).click();pg.get_by_label('JSON de contrato y mapeos').fill(json.dumps({'contract':contract,'mappings':maps}));btn('Importar configuración').click()
            roles['native_dxf']='Atributos de equipo DXF'
            for n,data in mixed:pg.get_by_label('Archivo '+roles[maps[n]['role']],exact=True).set_input_files(file(n,data))
            pg.get_by_label('Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check()
            t=closure_control.arm();btn('Verificar dependencias').click();pg.get_by_text('4 cambios propuestos',exact=True).wait_for();actual=advisory_review_bytes(t.exact());assert b'10.0' in actual and json.loads(actual)['status']=='review_required'
            config=download(cb,'closure-config.json');fields={k:v for k,n,v in capture.frames['/api/v1/release-closure/preview'] if n is None};assert config==b'{"contract":'+fields['contract']+b',"mappings":'+fields['mappings']+b'}'
            # A residual note is advisory only: real browser displays the
            # possible mentions, not unrelated cell content; exact config/ZIP
            # remains usable and only the approved mapped cell changes.
            from test_release_residual_advisory import fixture as residual_fixture
            import zipfile
            residual_files,residual_contract,residual_maps=residual_fixture()
            pg.goto(base+'/cierre-cambios');pg.get_by_text('Importar contrato y mapeos JSON',exact=True).click()
            pg.get_by_label('JSON de contrato y mapeos').fill(json.dumps({'contract':residual_contract,'mappings':residual_maps}));btn('Importar configuración').click()
            for name,blob in residual_files:pg.get_by_label('Archivo Cuadro de equipos / artefactos',exact=True).set_input_files(file(name,blob))
            pg.get_by_label('Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).').check()
            btn('Verificar dependencias').click();pg.get_by_text('Menciones residuales posibles · inspección CSV',exact=True).wait_for()
            pg.get_by_text('3 coincidencia(s) de celda y cambio observadas.',exact=False).wait_for()
            pg.get_by_text('x.csv · Registro 2 · Columna Notas (3)',exact=False).wait_for()
            assert pg.get_by_text('comentario confidencial',exact=False).count()==0
            pg.get_by_label('Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.').check()
            raw_zip=download('Descargar copias verificadas y evidencia','cierre-documental.zip')
            with zipfile.ZipFile(io.BytesIO(raw_zip)) as z:
                assert z.read('copies/x.csv')==residual_files[0][1].replace(b'E-01;"10";',b'E-01;"12";',1)
                receipt=json.loads(z.read('closure-evidence.json'))
                assert 'residual_literal_scan' not in receipt['preview'] and not receipt['preview']['blockers']
            b.close()
        print('PASS: exact current closure and gate configs match independent multipart request, composer re-declaration and fresh plan; same-name source/actor edits invalidate downloads; formula and wrong gate prefix block export; genuine rehashed contradictory/unsigned and stale held responses refuse export; CSV residual advisory visible and outside exact ZIP.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
