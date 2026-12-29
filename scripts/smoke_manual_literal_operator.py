"""Actual Office operator: selected manual edit, exact plan and observation, negatives."""
import json,os,socket,threading,time,sys
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from main import app
from app.core import office_literal_register as literal,office_literal_reverify as replay,manual_literal_operator as operator,manual_literal_change as core,release_closure as closure
from tests.test_manual_literal_change import workbook,SCOPE,CHANGE
BUILD=ROOT/'frontend/build';app.mount('/static',StaticFiles(directory=BUILD/'static'),name='manual-literal-static')
@app.get('/cierre-cambios')
def spa():return FileResponse(BUILD/'index.html')

def run():
    old=workbook();_,proof=literal.derive('original.xlsx',old,SCOPE);proof_bytes=replay.canonical(proof);new=workbook('NEW-A','outside')
    assert proof['inventory']['formula_cells_outside_selection']==2
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];server=uvicorn.Server(uvicorn.Config(app,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True);page.set_default_timeout(30000);page.goto(f'http://127.0.0.1:{port}/cierre-cambios')
            page.get_by_role('button',name='Abrir perfil reutilizable de oficina').click();page.get_by_role('button',name='Opcional: triage de una fuente antes de mapear').click();page.get_by_text('Opcional: cambio literal manual en aplicación nativa',exact=True).click()
            def choose(label,name,data):page.get_by_label(label,exact=True).set_input_files({'name':name,'mimeType':'application/json' if name.endswith('.json') else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':data})
            choose('Original exacto para instrucción manual','original.xlsx',old);choose('Procedencia literal JSON para instrucción','proof.json',proof_bytes)
            for label,k in [('Responsable declarado del cambio','approved_by_declared'),('Referencia declarada de aprobación','approval_reference_declared'),('ID canónico del cambio manual','canonical_id'),('ID local literal del cambio manual','local_id'),('Campo canónico manual','field'),('Valor anterior manual','old'),('Valor nuevo manual','new'),('Unidad declarada manual','unit')]:page.get_by_label(label,exact=True).fill(CHANGE[k])
            page.get_by_role('combobox',name='Columna literal objetivo manual').click();page.get_by_role('option',name='Model · B',exact=True).click()
            page.get_by_role('combobox',name='Columna unidad literal manual').click();page.get_by_role('option',name='Unit · C',exact=True).click()
            page.get_by_role('checkbox',name='Declaro cambio autorizado por el responsable (no autenticado)').check();page.get_by_role('button',name='Preparar instrucción literal manual').click()
            b=page.get_by_role('button',name='Descargar instrucción manual JSON');b.wait_for()
            with page.expect_download() as d:b.click()
            plan=d.value.path().read_bytes();assert plan==replay.canonical(core.propose('original.xlsx',old,SCOPE,CHANGE))
            choose('Original exacto para instrucción manual','original.xlsx',workbook('OTHER'));assert b.count()==0
            page.get_by_role('button',name='Preparar instrucción literal manual').click();page.get_by_text('La procedencia no reproduce exactamente la fuente original.',exact=True).wait_for();assert b.count()==0
            choose('Original exacto para observación manual','original.xlsx',old);choose('Instrucción JSON para observación manual','instruccion.json',plan);choose('Fuente revisada manualmente','revision.xlsx',new)
            run=page.get_by_role('button',name='Verificar cambio manual seleccionado');run.click();dl=page.get_by_role('button',name='Descargar observación manual JSON');dl.wait_for()
            with page.expect_download() as d:dl.click()
            receipt_raw=d.value.path().read_bytes();r=json.loads(receipt_raw);expected=operator.observation('original.xlsx',old,'revision.xlsx',new,plan);assert r==expected and receipt_raw==json.dumps(expected,ensure_ascii=False,separators=(',',':')).encode()
            assert r['instruction_file_sha256']==closure.sha(plan) and r['observation']['target']['source_coordinate']=='B3' and r['observation']['selected_controls_exactly_unchanged']==7 and r['observation']['whole_source_fidelity_verified'] is False
            for bad,error in [(old,'Manual target value not observed'),(workbook('NEW-A','control'),'Unrelated selected control changed'),(workbook('NEW-A','shift'),None)]:
                choose('Fuente revisada manualmente','revision.xlsx',bad);assert dl.count()==0
                with page.expect_response(lambda res:res.url.endswith('/manual-observation')) as event:run.click()
                assert event.value.status==422
                if error:page.get_by_text(error,exact=False).wait_for()
                assert dl.count()==0
            path="**/api/v1/office-format-triage/manual-observation"
            observed=operator.observation("original.xlsx",old,"revision.xlsx",new,plan)
            # A genuine plan with byte-identical original and revised cannot
            # yield any observed literal change, even with a completely
            # rehashed counterfeit transport echoing the exact file hashes.
            choose("Fuente revisada manualmente","revision.xlsx",old)
            fake=json.loads(json.dumps(observed));fake["current_source_bytes"]=len(old);fake["observation"]["current_source_sha256"]=closure.sha(old)
            def seal(t):
                t["observation"].pop("observation_sha256");t["observation"]["observation_sha256"]=closure.digest(t["observation"])
                t.pop("transport_sha256");t["transport_sha256"]=closure.digest(t);return t
            fake=seal(fake)
            page.route(path,lambda route:route.fulfill(status=200,json=fake))
            run.click();page.get_by_text("La respuesta no coincide con los archivos y alcance seleccionados.",exact=True).wait_for();assert dl.count()==0
            page.unroute(path)
            # Resealed plan targeting a row outside the exact selection and
            # matching resealed reply cannot produce a visible observation.
            choose("Fuente revisada manualmente","revision.xlsx",new)
            forged=json.loads(plan);forged["target"].update(source_row=99,source_coordinate="B99")
            forged.pop("instruction_sha256");forged["instruction_sha256"]=closure.digest(forged);forged_raw=replay.canonical(forged)
            choose("Instrucción JSON para observación manual","instruccion.json",forged_raw)
            fake=json.loads(json.dumps(observed));fake["instruction_file_sha256"]=closure.sha(forged_raw);fake["observation"]["instruction_sha256"]=forged["instruction_sha256"];fake["observation"]["target"]=forged["target"]
            fake=seal(fake)
            page.route(path,lambda route:route.fulfill(status=200,json=fake))
            run.click();page.get_by_text("La respuesta no coincide con los archivos y alcance seleccionados.",exact=True).wait_for();assert dl.count()==0
            page.unroute(path)
            choose("Instrucción JSON para observación manual","instruccion.json",plan)
            # Explicit same-name plan replacement invalidates an in-flight
            # successful response and its optional exact download.
            routes=[];page.route(path,lambda route:routes.append(route));run.click()
            for _ in range(100):
                if routes:break
                page.wait_for_timeout(30)
            assert routes
            choose("Instrucción JSON para observación manual","instruccion.json",forged_raw)
            try:routes[0].fulfill(status=200,json=observed)
            except Exception:pass
            page.wait_for_timeout(500);assert dl.count()==0;page.unroute(path)
            # Instruction proof is independently shape-checked before exposing
            # or replaying impossible declared coordinates.
            impossible=json.loads(proof_bytes);impossible["cell_provenance"][0]["cells"][1]["source_coordinate"]="B99"
            impossible.pop("report_sha256");impossible["report_sha256"]=closure.digest(impossible)
            choose("Procedencia literal JSON para instrucción","proof.json",replay.canonical(impossible))
            page.get_by_text("La respuesta no coincide con los archivos y alcance seleccionados.",exact=True).wait_for()
            assert b.count()==0 and page.get_by_role("button",name="Preparar instrucción literal manual").is_disabled()
            assert page.evaluate("Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0")
            browser.close()
        print('PASS: exact formula-outside-scope plan, observation receipt rederived, unchanged/control/shift and same-name stale proof rejected')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
