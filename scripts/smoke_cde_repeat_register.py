"""Real Chromium CDE import/renewal of the bundled synthetic retail register.

Run after frontend npm run build, with CHROMIUM_PATH if needed. No backend, no network.
"""
import functools,hashlib,http.server,json,os,tempfile,threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
V1_KEY='arquitect-assistant:project-workspace:v1'
V2_MODE=os.environ.get('CDE_WORKSPACE_V2')=='1'
KEY='arquitect-assistant:project-workspace:v2' if V2_MODE else V1_KEY
ASSETS=ROOT/'frontend/public/examples/retail-mep-pilot'
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ('/','/proyectos'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass

def run():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(ROOT/'frontend/build')))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    try:
        with sync_playwright() as p,tempfile.TemporaryDirectory() as temp:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
            original=ASSETS/'sheet-register.csv'
            second=Path(temp)/'sheet-register-emission-two.csv'
            second.write_bytes(original.read_bytes().replace(b'SAN-101,agua_potable,C,',b'SAN-101,agua_potable,D,'))
            digest=hashlib.sha256(second.read_bytes()).hexdigest()
            page.goto(f'http://127.0.0.1:{server.server_port}/proyectos')
            page.get_by_role('button',name='Crear primer proyecto').click()
            d=page.get_by_role('dialog');d.get_by_label('Nombre del proyecto').fill('Retail CDE sintético')
            d.get_by_role('button',name='Crear proyecto',exact=True).click()
            page.get_by_label('Tu nombre declarado').fill('Ana')
            legacy_raw=page.evaluate('(k)=>localStorage.getItem(k)',V1_KEY)
            if V2_MODE:
                page.get_by_role('button',name='Activar cartera v2 local').click()
                d=page.get_by_role('dialog');d.get_by_label('Nombre declarado para migración').fill('Ana')
                d.get_by_role('button',name='Preparar migración y respaldo').click()
                d.get_by_text('1 proyectos y 0 registros de extensión preparados.',exact=True).wait_for()
                with page.expect_download():d.get_by_role('button',name='Descargar respaldo completo v1 y sesión').click()
                d.get_by_role('checkbox',name='Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.').check()
                d.get_by_role('button',name='Activar v2 sin modificar v1').click()
                page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for()
                page.get_by_label('Tu nombre declarado').fill('Ana')
            def intake(file,repeat=False):
                page.get_by_role('button',name='Importar requisitos desde registro CSV').click()
                d=page.get_by_role('dialog')
                if repeat:d.get_by_label('Actualizar registro existente por código exacto (no elimina filas ausentes)').check()
                d.get_by_label('Registro CSV UTF-8').set_input_files(str(file))
                d.get_by_label('Código documental',exact=True).select_option('0')
                d.get_by_label('Especialidad',exact=True).select_option('1')
                d.get_by_label('Revisión esperada',exact=True).select_option('2')
                d.get_by_role('button',name='Revisar propuesta').click()
                d.get_by_text('Mapea código y título explícitamente, o declara usar código como título.',exact=True).wait_for()
                d.get_by_label('Usar código como título (declarado; conserva título existente en actualización)').check()
                d.get_by_role('button',name='Revisar propuesta').click()
                d.get_by_text('Especialidad sin correspondencia explícita; usa clave, etiqueta o alias confirmado.',exact=False).first.wait_for()
                d.get_by_label('Alias especialidad agua_potable').select_option('water')
                d.get_by_role('button',name='Revisar propuesta').click()
                return d
            def dossier():
                doc=json.loads(page.evaluate('(k)=>localStorage.getItem(k)',KEY))
                return (doc['workspace'] if V2_MODE else doc)['projects'][0]
            d=intake(original);d.get_by_text('2 nuevos · 0 actualizaciones · 0 sin cambios · 0 conflictos.',exact=False).wait_for()
            d.get_by_role('button',name='Seleccionar válidos').click()
            d.get_by_label('Confirmo el alcance, mapeo, valores y selección. No se aporta evidencia documental.').check()
            d.get_by_role('button',name='Agregar 2 requisitos pendientes').click()
            d.get_by_text('Requisitos importados.',exact=False).wait_for()
            d.get_by_role('button',name='Cerrar importación').click()
            first=next(i for i in dossier()['items'] if i['title']=='SAN-101')
            assert first['revision']=='C' and first['discipline']=='water' and first['status']=='missing'
            assert hashlib.sha256(original.read_bytes()).hexdigest() in first['description']
            item=page.get_by_role('region',name='SAN-101',exact=True)
            item.get_by_role('button',name='Editar requisito').click();d=page.get_by_role('dialog');d.get_by_label('Responsable del requisito').fill('PM');d.get_by_label('Motivo de edición').fill('Asignación');d.get_by_role('button',name='Guardar requisito').click()
            item.get_by_label('Adjuntar evidencia SAN-101').set_input_files(str(ASSETS/'local-017-planos.pdf'))
            item.get_by_text('Recibido · sin revisar',exact=True).wait_for()
            item.get_by_role('button',name='Registrar estado').click();d=page.get_by_role('dialog');d.get_by_label('Nota o justificación').fill('Revisión documental humana');d.get_by_role('button',name='Confirmar registro').click()
            item.get_by_text('Revisado documentalmente',exact=True).wait_for()
            previous=dossier();assert next(i for i in previous['items'] if i['id']==first['id'])['status']=='reviewed'
            d=intake(second,True);d.get_by_text('0 nuevos · 1 actualizaciones · 1 sin cambios · 0 conflictos.',exact=False).wait_for()
            assert not d.get_by_label('Seleccionar fila 3').is_enabled()
            d.get_by_label('Seleccionar fila 2').check();assert not d.get_by_role('button',name='Aplicar 1 requisitos seleccionados').is_enabled()
            d.get_by_label('Confirmo el alcance, mapeo, valores y selección. No se aporta evidencia documental.').check()
            d.get_by_role('button',name='Aplicar 1 requisitos seleccionados').click();d.get_by_text('Propuesta aplicada.',exact=False).wait_for()
            d.get_by_role('button',name='Cerrar importación').click()
            item.get_by_text('Pendiente de recibir',exact=True).wait_for()
            actual=dossier();updated=next(i for i in actual['items'] if i['id']==first['id'])
            old=next(i for i in previous['items'] if i['id']==first['id'])
            assert len(actual['items'])==len(previous['items']) and updated['revision']=='D' and updated['owner']=='PM'
            assert updated['review'] is None and updated['submission'] is None and updated['evidence']==old['evidence']
            assert actual['history'][:-1]==previous['history'] and actual['history'][-1]['type']=='item_edited'
            assert digest in actual['history'][-1]['details']['summary']
            assert next(i for i in actual['items'] if i['title']=='SAN-601')==next(i for i in previous['items'] if i['title']=='SAN-601')
            page.reload();page.get_by_role('region',name='SAN-101',exact=True).get_by_text('Pendiente de recibir',exact=True).wait_for()
            assert dossier()==actual
            # Legal UI edit changes both title and editable provenance marker.
            # The old code cannot be added again, and the forged new claim cannot retarget.
            page.get_by_label('Tu nombre declarado').fill('Ana')
            item=page.get_by_role('region',name='SAN-101',exact=True)
            item.get_by_role('button',name='Editar requisito').click();d=page.get_by_role('dialog')
            d.get_by_label('Nombre del requisito').fill('SAN-999')
            d.get_by_label('Descripción / evidencia esperada').fill(updated['description'].replace('Código: SAN-101','Código: SAN-999'))
            d.get_by_label('Motivo de edición').fill('Cambio de marcador de prueba')
            d.get_by_role('button',name='Guardar requisito').click()
            page.get_by_role('region',name='SAN-999',exact=True).wait_for()
            mutated=dossier()
            alternate=Path(temp)/'alternate-register.csv'
            alternate.write_bytes(second.read_bytes().replace(b'SAN-101,agua_potable,D,',b'SAN-999,agua_potable,E,'))
            for file,repeat in ((alternate,True),(second,True),(second,False)):
                d=intake(file,repeat)
                assert not d.get_by_label('Seleccionar fila 2').is_enabled()
                d.get_by_text('Código existente ambiguo',exact=False).first.wait_for() if repeat else d.get_by_text('Código ya presente en expediente',exact=False).first.wait_for()
                d.get_by_role('button',name='Cerrar importación').click()
                assert dossier()==mutated
            if V2_MODE:assert page.evaluate('(k)=>localStorage.getItem(k)',V1_KEY)==legacy_raw
            browser.close()
            print('PASS: '+('durable v2' if V2_MODE else 'legacy v1')+' bundled CDE register, explicit title/alias decisions, second emission update exact stable code, no-change row preserved, owner+history+old evidence retained, new SHA bound, review reset, reload replay, edited marker/title cannot retarget or duplicate original code')
    finally:server.shutdown();worker.join(timeout=5)

if __name__=='__main__':run()
