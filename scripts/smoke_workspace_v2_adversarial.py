"""Independent local v2 adversarial smoke; synthetic fixtures, loopback only."""
import copy
import functools
import hashlib
import http.server
import json
import os
from pathlib import Path
import threading
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
V1='arquitect-assistant:project-workspace:v1'
V2='arquitect-assistant:project-workspace:v2'
LOCK='arquitect-assistant:workspace-v2:exclusive'

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()
def envelope(body):
    return canonical({**body,'sha256':digest(body)})
def fixture():
    data=json.loads((ROOT/'backend/tests/fixtures/workspace_extensions_v2.json').read_text())
    value=json.loads(data['portableJson'])
    return {k:v for k,v in value.items() if k!='sha256'}

def get_raw(page,key=V2):
    return page.evaluate('(k)=>localStorage.getItem(k)',key)
def set_raw(page,key,raw):
    page.evaluate('([k,v])=>localStorage.setItem(k,v)',[key,raw])

class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?',1)[0] in ('/','/proyectos'):self.path='/index.html'
        super().do_GET()
    def log_message(self,*args):pass

def new_context(browser,base,body=None,*,v2=False,no_lock=False):
    context=browser.new_context(viewport={'width':1440,'height':1000},accept_downloads=True)
    origin=base.rsplit('/',1)[0]
    # No external service/network access; allow only test SPA loopback.
    context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
    if no_lock:context.add_init_script("Object.defineProperty(navigator,'locks',{value:undefined,configurable:true})")
    page=context.new_page();page.goto(base)
    if body is not None:
        v1=canonical(body['workspace']);set_raw(page,V1,v1)
        if v2:set_raw(page,V2,envelope(body))
        page.reload()
    return context,page

def prepared(page):
    page.get_by_role('button',name='Activar cartera v2 local').click()
    dialog=page.get_by_role('dialog')
    dialog.get_by_label('Nombre declarado para migración').fill('Auditor sintético')
    dialog.get_by_role('button',name='Preparar migración y respaldo').click()
    dialog.get_by_role('button',name='Descargar respaldo completo v1 y sesión').wait_for(timeout=20000)
    return dialog

def backup(page,dialog):
    with page.expect_download() as event:
        dialog.get_by_role('button',name='Descargar respaldo completo v1 y sesión').click()
    value=json.loads(Path(event.value.path()).read_text())
    assert value['sha256']==digest({k:v for k,v in value.items() if k!='sha256'})
    expect(dialog.get_by_role('button',name='Activar v2 sin modificar v1')).to_be_disabled()
    dialog.get_by_role('checkbox',name='Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.').check()
    return value

def create_dialog(page,name):
    page.get_by_role('button',name='Nuevo proyecto').click()
    dialog=page.get_by_role('dialog')
    dialog.get_by_label('Nombre del proyecto').fill(name)
    return dialog.get_by_role('button',name='Crear proyecto',exact=True)

def run():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(ROOT/'frontend/build')))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}/proyectos'
    try:
        with sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            seed=fixture();seed['workspace']['selectedId']=None
            # Stale v1 migration even with exact prior backup: another same-origin
            # tab mutates v1 bytes before final confirmation.
            context,page=new_context(browser,base,seed)
            initial=get_raw(page,V1);other=context.new_page();other.goto(base)
            dialog=prepared(page);recovery=backup(page,dialog)
            assert recovery['base']['workspace']==seed['workspace']
            assert recovery['base']['sha256']==digest({'schema':'project-workspace/v1','workspace':seed['workspace']})
            set_raw(other,V1,initial+' ')
            expect(page.get_by_text('Otra pestaña cambió la cartera local.',exact=False)).to_be_visible(timeout=10000)
            dialog.get_by_role('button',name='Activar v2 sin modificar v1').click()
            expect(dialog.get_by_text('La cartera cambió',exact=False)).to_be_visible(timeout=10000)
            assert get_raw(page,V2) is None and get_raw(page,V1)==initial+' '
            context.close()
            print('PASS stale v1 migration blocked after backup, exact v1 preserved')

            # Legacy milestone whose exact selected snapshot has two historical
            # witnesses (same-ms reopen/re-review/submission). Only explicit
            # backup-and-skip can migrate the base; never guess a witness.
            ambiguous=fixture();d=ambiguous['workspace']['projects'][0]
            reopen=copy.deepcopy(d['history'][7]);reopen['seq']=9
            reopen['details']['summary']='Reapertura'
            reopen['details']['data'].update(action='reopen',**{'from':'submitted','to':'received'})
            review=copy.deepcopy(d['history'][6]);review['seq']=10
            submitted=copy.deepcopy(d['history'][7]);submitted['seq']=11
            d['history'].extend([reopen,review,submitted])
            ambiguous['workspace']['selectedId']=d['project']['id']
            context,page=new_context(browser,base,ambiguous)
            page.get_by_role('button',name='Hitos contractuales').click()
            imported=json.loads((ROOT/'backend/tests/fixtures/workspace_extensions_v2.json').read_text())['derived'][0]['milestones']
            page.get_by_label('Importar registro de hitos').set_input_files({'name':'legacy-hito.json','mimeType':'application/json','buffer':canonical({'register':imported,'sha256':digest(imported)}).encode()})
            page.get_by_text('Registro de hitos importado.',exact=False).wait_for(timeout=20000)
            # This portable register carries no verified session anchors.
            assert page.get_by_text('Aceptación externa declarada vigente',exact=True).count()==0
            old_raw=get_raw(page,V1)
            oldtab=context.new_page();oldtab.goto(base)
            # Keep the other legacy tab on the same selected project; no
            # selection write or state change while migration is prepared.
            dialog=prepared(page)
            dialog.get_by_text('Hay instantáneas de hito sin testigo único.',exact=False).wait_for(timeout=20000)
            recovery=backup(page,dialog)
            assert len(recovery['milestones'])==1 and recovery['base']['workspace']==ambiguous['workspace']
            expect(dialog.get_by_role('button',name='Activar v2 sin modificar v1')).to_be_disabled()
            dialog.get_by_role('checkbox',name='Conservo los registros sin testigos únicos en el respaldo y acepto volver a declarar los hitos o dependencias no migrados.').check()
            dialog.get_by_role('button',name='Activar v2 sin modificar v1').click()
            page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for(timeout=20000)
            oldtab.get_by_role('button',name='Recargar para abrir v2').wait_for(timeout=10000)
            assert oldtab.get_by_text('Copia remota opcional',exact=True).count()==0
            migrated=json.loads(get_raw(page));assert migrated['extensions']==[]
            assert migrated['workspace']==ambiguous['workspace'] and get_raw(page,V1)==old_raw
            retail=next(x for x in migrated['workspace']['projects'] if x['project']['template']=='cl_retail_exempt_5121')
            original=next(x for x in ambiguous['workspace']['projects'] if x['project']['template']=='cl_retail_exempt_5121')
            assert retail['history'][0]==original['history'][0]
            context.close()
            print('PASS actual ambiguous legacy milestone blocks until separate backup-and-skip; retail route history exact')

            # With server feature flag opted in at build, a current-version
            # legacy portfolio tab initially shows the v1 remote panel. It
            # must unmount after another tab activates v2.
            context,page=new_context(browser,base,seed)
            oldtab=context.new_page();oldtab.goto(base)
            if os.environ.get('V2_EXPECT_V1_REMOTE')=='1':
                oldtab.get_by_text('Copia remota opcional',exact=True).wait_for(timeout=10000)
            else:
                assert oldtab.get_by_text('Copia remota opcional',exact=True).count()==0
            dialog=prepared(page);backup(page,dialog)
            dialog.get_by_role('button',name='Activar v2 sin modificar v1').click()
            page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for(timeout=20000)
            oldtab.get_by_role('button',name='Recargar para abrir v2').wait_for(timeout=10000)
            assert oldtab.get_by_text('Copia remota opcional',exact=True).count()==0
            context.close()
            print('PASS old v1 remote panel unmounted on actual v2 activation')

            # Competing real Chromium tabs queue writes on same Web Lock.
            context,one=new_context(browser,base,seed,v2=True)
            two=context.new_page();two.goto(base)
            for page in (one,two):page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for()
            initial_v1=get_raw(one,V1);initial_v2=get_raw(one)
            assert one.evaluate('!!navigator.locks')
            one.evaluate("""(name)=>{window.qaLockHeld=false;navigator.locks.request(name,{mode:'exclusive'},()=>new Promise(resolve=>{window.qaRelease=resolve;window.qaLockHeld=true;}))}""",LOCK)
            one.wait_for_function('window.qaLockHeld===true')
            a=create_dialog(one,'CAS contender A');b=create_dialog(two,'CAS contender B')
            a.click();b.click()
            # Both fully validated candidates remain queued until release.
            one.wait_for_function("(name)=>navigator.locks.query().then(x=>x.pending.filter(y=>y.name===name).length>=2)",arg=LOCK,timeout=20000)
            assert get_raw(one)==initial_v2
            one.evaluate('window.qaRelease()')
            one.wait_for_function("([k,raw])=>localStorage.getItem(k)!==raw",arg=[V2,initial_v2],timeout=20000)
            current=json.loads(get_raw(one));names=[d['project']['name'] for d in current['workspace']['projects']]
            assert ('CAS contender A' in names)^('CAS contender B' in names)
            assert len(current['workspace']['projects'])==len(seed['workspace']['projects'])+1
            loser=two if 'CAS contender A' in names else one
            winner=one if loser is two else two
            expect(loser.get_by_text('Conflicto: sólo lectura',exact=True)).to_be_visible(timeout=15000)
            assert current['extensions']==seed['extensions'] and get_raw(one,V1)==initial_v1
            print('PASS real simultaneous Web Locks queued CAS: one winner, one conflict, no extension loss')

            # Remote panel unavailable active v2 even opted-in frontend build.
            assert winner.get_by_text('Copia remota opcional',exact=True).count()==0
            # Export exact rollback base with extension omission explicit and no writes.
            before=get_raw(winner);v1_before=get_raw(winner,V1)
            winner.get_by_role('button',name='Exportar base v1 (rollback)').click()
            with winner.expect_download() as event:
                winner.get_by_role('button',name='Descargar base v1 sin extensiones').click()
            rollback=json.loads(Path(event.value.path()).read_text())
            assert rollback['workspace']==json.loads(before)['workspace']
            assert rollback['sha256']==digest({'schema':'project-workspace/v1','workspace':rollback['workspace']})
            assert get_raw(winner)==before and get_raw(winner,V1)==v1_before
            # v1 import is allowed only if it preserves all existing base histories.
            old_export=canonical({'schema':'project-workspace/v1','workspace':seed['workspace'],'sha256':digest({'schema':'project-workspace/v1','workspace':seed['workspace']})})
            winner.get_by_label('Importar cartera o proyecto JSON').set_input_files({'name':'old-v1.json','mimeType':'application/json','buffer':old_export.encode()})
            winner.get_by_role('button',name='Confirmar importación').click()
            winner.get_by_text('No se sobrescribe ni elimina una historia',exact=False).wait_for(timeout=20000)
            assert get_raw(winner)==before
            winner.get_by_label('Importar cartera o proyecto JSON').set_input_files({'name':'exact-v1.json','mimeType':'application/json','buffer':canonical(rollback).encode()})
            winner.get_by_role('button',name='Confirmar importación').click()
            expect(winner.get_by_role('dialog')).not_to_be_visible(timeout=20000)
            assert get_raw(winner)==before and get_raw(winner,V1)==v1_before
            # An old v1 client can still write raw v1 independently; v2 warns and does not merge.
            set_raw(loser,V1,v1_before+' ')
            expect(winner.get_by_text('Otra pestaña cambió la copia histórica v1.',exact=False)).to_be_visible(timeout=10000)
            assert get_raw(winner)==before
            print('PASS remote disabled, exact non-destructive rollback, legacy write warned')
            # Browser clear() produces StorageEvent key null, immediately mark stale.
            loser.evaluate('localStorage.clear()')
            expect(winner.get_by_text('Conflicto: sólo lectura',exact=True)).to_be_visible(timeout=10000)
            assert get_raw(winner) is None
            context.close()
            print('PASS full browser storage clear immediately stale')

            # Actual lifecycle: archive/restore does not prune extension history,
            # typed deletion affects only that exact project and extension.
            context,page=new_context(browser,base,seed,v2=True)
            page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for()
            old_project=seed['workspace']['projects'][0]['project'];old_name=old_project['name']
            target=page.get_by_role('region',name=old_name)
            target.get_by_role('button',name='Archivar',exact=True).click()
            dialog=page.get_by_role('dialog')
            dialog.get_by_label('Nombre declarado para esta decisión').fill('Auditor')
            dialog.get_by_label('Motivo de archivo').fill('Pausa sintética')
            dialog.get_by_role('button',name='Confirmar archivo').click()
            page.get_by_role('button',name='Mostrar proyectos archivados').wait_for(timeout=20000)
            archived_body=json.loads(get_raw(page));assert archived_body['extensions']==seed['extensions']
            assert next(x for x in archived_body['workspace']['projects'] if x['project']['id']==old_project['id'])['project']['archivedAt']
            page.get_by_role('button',name='Mostrar proyectos archivados').click()
            target=page.get_by_role('region',name=old_name)
            target.get_by_role('button',name='Abrir proyecto').click()
            page.get_by_role('heading',name=old_name).wait_for()
            page.get_by_role('button',name='Dependencias',exact=True).click()
            expect(page.get_by_role('button',name='Agregar dependencia')).to_be_disabled()
            page.get_by_role('button',name='Restaurar',exact=True).click()
            dialog=page.get_by_role('dialog');dialog.get_by_label('Nombre declarado para esta decisión').fill('Auditor')
            dialog.get_by_label('Motivo de restauración').fill('Restauración sintética')
            dialog.get_by_role('button',name='Confirmar restauración').click()
            page.get_by_role('button',name='Archivar',exact=True).wait_for(timeout=20000)
            restored=json.loads(get_raw(page));assert restored['extensions']==seed['extensions']
            page.get_by_role('button',name='Checklist y evidencias').click()
            marker=b'SYNTHETIC-PRIVATE-BYTES-DO-NOT-PERSIST-0123456789'
            item=page.get_by_role('region',name='Alcance y requisitos de encargo')
            item.get_by_label('Adjuntar evidencia Alcance y requisitos de encargo').set_input_files({'name':'metadata-only.txt','mimeType':'text/plain','buffer':marker})
            item.get_by_text('Recibido · sin revisar',exact=True).wait_for(timeout=20000)
            persisted=get_raw(page)
            assert marker.decode() not in persisted and hashlib.sha256(marker).hexdigest() in persisted
            assert marker.decode() not in page.evaluate('JSON.stringify({...sessionStorage})')
            assert get_raw(page,V1)==canonical(seed['workspace'])
            page.get_by_role('button',name='Eliminar',exact=True).click()
            dialog=page.get_by_role('dialog');delete=dialog.get_by_role('button',name='Eliminar de cartera v2')
            dialog.get_by_label('Escribe el nombre exacto para eliminar').fill('wrong')
            expect(delete).to_be_disabled()
            dialog.get_by_label('Escribe el nombre exacto para eliminar').fill(old_name)
            delete.click();page.get_by_role('heading',name='Cartera de proyectos').wait_for(timeout=20000)
            after=json.loads(get_raw(page));assert len(after['workspace']['projects'])==1
            assert after['extensions']==[e for e in seed['extensions'] if e['project']['id']!=old_project['id']]
            assert after['workspace']['projects']==[p for p in seed['workspace']['projects'] if p['project']['id']!=old_project['id']]
            assert get_raw(page,V1)==canonical(seed['workspace'])
            context.close()
            print('PASS archive/restore keeps exact extension history, typed deletion prunes only target')

            # Real browser localStorage quota exhaustion: fill origin as far as
            # Chrome admits, then a new v2 project is larger and must fail atomically.
            context,page=new_context(browser,base,seed,v2=True)
            page.get_by_text('Guardado local v2 · no servidor',exact=True).wait_for()
            original=get_raw(page);v1original=get_raw(page,V1)
            used=page.evaluate("""()=>{let lo=0,hi=8*1024*1024;while(lo+1<hi){let m=(lo+hi)>>1;try{localStorage.setItem('qa-fill','x'.repeat(m));lo=m}catch{hi=m}}return lo}""")
            assert used>1000000
            create=create_dialog(page,'Quota contender')
            create.click()
            page.get_by_role('dialog').get_by_text('quota',exact=False).wait_for(timeout=20000)
            assert get_raw(page)==original and get_raw(page,V1)==v1original
            assert page.get_by_role('heading',name='Quota contender').count()==0
            page.evaluate("localStorage.removeItem('qa-fill')")
            create.click()
            page.get_by_role('heading',name='Quota contender').wait_for(timeout=20000)
            assert 'Quota contender' in get_raw(page)
            context.close()
            print('PASS actual Chromium quota failure atomic, retry after freeing storage succeeds')

            # Broken v2 with valid v1 never falls back; exact raw export available.
            context,page=new_context(browser,base,seed)
            v1original=get_raw(page,V1);set_raw(page,V2,'{"schema":"project-workspace/v2","bad":true}')
            page.reload();page.get_by_text('Cartera v2 bloqueada',exact=True).wait_for()
            page.get_by_text('El respaldo bruto incluye ambas claves locales v1/v2',exact=False).wait_for()
            with page.expect_download() as event:
                page.get_by_role('button',name='Descargar respaldo de ambas copias v1/v2 sin validar').click()
            recovery=json.loads(Path(event.value.path()).read_text())
            assert recovery['schema']=='workspace-local-raw-recovery/v1'
            assert {entry['key']:entry['raw'] for entry in recovery['keys']}=={V1:v1original,V2:get_raw(page)}
            assert get_raw(page,V1)==v1original
            context.close()
            print('PASS corrupt v2 fail-close and unvalidated raw recovery export')

            # No Web Locks: inspect/export existing v2, but no write.
            context,page=new_context(browser,base,seed,v2=True,no_lock=True)
            expect(page.get_by_text('Web Locks no disponible:',exact=False)).to_be_visible(timeout=15000)
            expect(page.get_by_role('button',name='Nuevo proyecto')).to_be_disabled()
            before=get_raw(page)
            with page.expect_download() as event:page.get_by_role('button',name='Exportar cartera v2 JSON').click()
            assert Path(event.value.path()).read_text()==before and get_raw(page)==before
            context.close()
            print('PASS no Web Locks read-only, exact export')

            browser.close()
    finally:
        server.shutdown();thread.join(timeout=5)
if __name__=='__main__':run()
