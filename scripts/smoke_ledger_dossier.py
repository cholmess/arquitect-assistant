"""Actual project-bound release ledger → dossier metadata, local Chromium only."""
import hashlib
import json
import os
import re
from pathlib import Path
import socket
import sys
import threading
import time

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from smoke_exact_response import ExactResponseCapture
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from main import app
from app.core.release_ledger import checked_hash
BUILD=ROOT/"frontend"/"build"
DEMO=BUILD/"examples"/"retail-mep-pilot"
KEY="arquitect-assistant:project-workspace:v1"
V2="arquitect-assistant:project-workspace:v2"
LOCK="arquitect-assistant:workspace-v2:exclusive"
app.mount("/static",StaticFiles(directory=BUILD/"static"),name="ledger-dossier-static")
app.mount("/examples",StaticFiles(directory=BUILD/"examples"),name="ledger-dossier-examples")

@app.get("/proyectos")
@app.get("/caso-entrega")
@app.get("/cierre-cambios")
@app.get("/control-entrega")
@app.get("/expediente-cambio")
def frontend():return FileResponse(BUILD/"index.html")

def sha(data):return hashlib.sha256(data).hexdigest()

def run():
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,"/api/v1/issue-gate/verify","/api/v1/release-closure/export","/api/v1/release-ledger/build","/api/v1/receipt-inspect/inspect")
    server=uvicorn.Server(uvicorn.Config(capture,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(120):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with sync_playwright() as p:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts);context=browser.new_context(viewport={"width":1440,"height":1000},accept_downloads=True);page=context.new_page()
            bounded=os.environ.get("LEDGER_DOSSIER_BOUNDED_CHANGE")=="1"
            target_title="Expediente exacto del cambio" if bounded else "Registro de documentos y láminas"
            target_id="change_dossier" if bounded else "register"
            second="Alcance y autorización del cambio" if bounded else "Alcance y requisitos de encargo"
            second_id="change_scope" if bounded else "scope"
            downloads=[];pickers=[];posts=[];tail=[]
            page.on("download",lambda d:downloads.append(d));page.on("filechooser",lambda f:pickers.append(f))
            page.on("response",lambda r:posts.append((r.url,r.status)) if "/api/v1/" in r.url and r.request.method=="POST" else None)
            page.goto(f"http://127.0.0.1:{port}/proyectos")
            page.get_by_role("button",name="Crear primer proyecto").click()
            dlg=page.get_by_role("dialog")
            dlg.get_by_label("Nombre del proyecto").fill("Proyecto sintético de prueba")
            dlg.get_by_label("Responsable del proyecto").fill("Ana DEMO")
            if bounded:dlg.get_by_label("Plantilla documental inicial").select_option("bounded_change")
            dlg.get_by_role("button",name="Crear proyecto",exact=True).click()
            page.get_by_role("heading",name="Proyecto sintético de prueba").wait_for()
            page.get_by_label("Tu nombre declarado").fill("Ana DEMO")
            item=page.get_by_role("region",name=target_title)
            item.get_by_role("button",name="Editar requisito").click()
            dlg=page.get_by_role("dialog");dlg.get_by_label("Responsable del requisito").fill("Ana DEMO")
            dlg.get_by_label("Revisión esperada").fill("B");dlg.get_by_label("Motivo de edición").fill("Revisión explícita de prueba")
            dlg.get_by_role("button",name="Guardar requisito").click()
            v2=os.environ.get("LEDGER_DOSSIER_V2")=="1"
            if v2:
                # A second eligible requirement tests stale CAS after first successful receipt.
                second_item=page.get_by_role("region",name=second)
                second_item.get_by_role("button",name="Editar requisito").click()
                dlg=page.get_by_role("dialog");dlg.get_by_label("Responsable del requisito").fill("Ana DEMO")
                dlg.get_by_label("Revisión esperada").fill("B");dlg.get_by_label("Motivo de edición").fill("Prueba de CAS")
                dlg.get_by_role("button",name="Guardar requisito").click()
                legacy_raw=page.evaluate("(k)=>localStorage.getItem(k)",KEY)
                assert page.evaluate("!!navigator.locks")
                page.get_by_role("button",name="Activar cartera v2 local").click()
                dlg=page.get_by_role("dialog");dlg.get_by_label("Nombre declarado para migración").fill("Ana DEMO")
                dlg.get_by_role("button",name="Preparar migración y respaldo").click()
                dlg.get_by_text("1 proyectos y 0 registros de extensión preparados.",exact=True).wait_for(timeout=20000)
                with page.expect_download() as backup:
                    dlg.get_by_role("button",name="Descargar respaldo completo v1 y sesión").click()
                assert json.loads(Path(backup.value.path()).read_text())["base"]["workspace"]==json.loads(legacy_raw)
                dlg.get_by_role("checkbox",name="Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.").check()
                dlg.get_by_role("button",name="Activar v2 sin modificar v1").click()
                page.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for(timeout=20000)
                assert page.evaluate("(k)=>localStorage.getItem(k)",KEY)==legacy_raw
            store_key=V2 if v2 else KEY
            def stored(target=page):
                raw=json.loads(target.evaluate("(k)=>localStorage.getItem(k)",store_key))
                return (raw["workspace"] if v2 else raw)["projects"][0]
            def hold_lock():
                page.evaluate("""(name)=>{window.qaLedgerLockHeld=false;navigator.locks.request(name,{mode:'exclusive'},()=>new Promise(resolve=>{window.qaLedgerRelease=resolve;window.qaLedgerLockHeld=true;}))}""",LOCK)
                page.wait_for_function("window.qaLedgerLockHeld===true")
            def pending_locks(count):
                page.wait_for_function("([name,n])=>navigator.locks.query().then(x=>x.pending.filter(y=>y.name===name).length>=n)",arg=[LOCK,count],timeout=20000)
            page.get_by_role("button",name="Iniciar sesión de entrega de este proyecto").click()
            page.get_by_role("link",name="Flujo de entrega",exact=True).first.click()
            page.get_by_role("link",name="Abrir cierre de cambios",exact=True).click()
            page.get_by_text("Importar contrato y mapeos JSON",exact=True).click()
            page.get_by_label("JSON de contrato y mapeos").fill((DEMO/"closure-config.json").read_text())
            page.get_by_role("button",name="Importar configuración").click()
            page.get_by_label("Archivo Cuadro de equipos / artefactos").set_input_files(str(DEMO/"local017-equipos.xlsx"))
            page.get_by_label("Archivo Presupuesto / cubicación").set_input_files(str(DEMO/"local017-boq.csv"))
            page.get_by_label("Archivo Registro de especificaciones").set_input_files(str(DEMO/"local017-eett.docx"))
            page.get_by_role("checkbox",name="Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).").click()
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-closure/preview")) as event:
                page.get_by_role("button",name="Verificar dependencias").click()
            assert event.value.status==200
            page.get_by_text("3 cambios propuestos",exact=True).wait_for(timeout=20000)
            page.get_by_role("checkbox",name="Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.").click()
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-closure/export")) as event:
                page.get_by_role("button",name="Usar ZIP verificado en expediente (sin descargar)").click()
            assert event.value.status==200;closure_raw=capture.take("/api/v1/release-closure/export",event.value)
            page.get_by_role("link",name="Siguiente: control de entrega").click()
            page.get_by_label("Registro externo de láminas").set_input_files(str(DEMO/"sheet-register.csv"))
            page.get_by_label("Vínculos de páginas y layouts").set_input_files(str(DEMO/"sheet-bindings.csv"))
            page.get_by_label("Planos externos PDF DXF").set_input_files([str(DEMO/"local-017-planos.pdf"),str(DEMO/"local-017-planos.dxf")])
            config=json.loads((DEMO/"gate-config.json").read_text())
            for label,key in (("Caja de código PDF [x0,y0,x1,y1]","pdf_code_box"),("Caja de revisión PDF [x0,y0,x1,y1]","pdf_revision_box"),("Nombre exacto de bloque CAD","dxf_block"),("Tag de código CAD","dxf_code_tag"),("Tag de revisión CAD","dxf_revision_tag")):
                v=config[key];page.get_by_label(label).fill(json.dumps(v) if isinstance(v,list) else v)
            with page.expect_response(lambda r:r.url.endswith("/api/v1/issue-gate/verify")) as event:
                page.get_by_role("button",name="Verificar coherencia de código y revisión").click()
            assert event.value.status==200;gate_raw=capture.take("/api/v1/issue-gate/verify",event.value)
            assert json.loads(gate_raw)["pdf_identity_policy"]=="strict-native-literal/v2"
            page.get_by_role("button",name="Usar control y registro exactos en expediente").click()
            page.get_by_role("link",name="Siguiente: expediente de cambio").click()
            page.get_by_role("button",name="Usar archivos de esta sesión (reemplaza selección)").click()
            page.get_by_label("Vínculos cambio a lámina").set_input_files(str(DEMO/"change-sheet-mapping.csv"))
            page.get_by_role("button",name="Conservar mapeo exacto en sesión").click()
            page.get_by_text("Mapeo exacto conservado en esta sesión;",exact=False).wait_for()
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-ledger/build")) as event:
                page.get_by_role("button",name="Preparar y conservar expediente exacto en sesión").click()
            assert event.value.status==200;response=json.loads(capture.take("/api/v1/release-ledger/build",event.value))
            manifest=response["manifest"];checked_hash(manifest,"manifest_sha256")
            original=response["manifest_json"].encode("utf-8");receipt_sha=sha(original)
            bindings=manifest["source_bindings"]
            assert bindings["closure_archive_sha256"]==sha(closure_raw)
            assert bindings["gate_json_sha256"]==sha(gate_raw)
            assert bindings["current_register_sha256"]==sha((DEMO/"sheet-register.csv").read_bytes())
            assert bindings["mapping_csv_sha256"]==sha((DEMO/"change-sheet-mapping.csv").read_bytes())
            assert manifest["professional_approval"] is False
            assert manifest["gate_pdf_identity_policy"]=="strict-native-literal/v2"
            before=stored()
            # Start measured post-ledger handoff. No receipt download or upload.
            downloads_before=len(downloads);pickers_before=len(pickers)
            def click(locator):
                tail.append("click");locator.click()
            click(page.get_by_role("link",name="Ir al proyecto y elegir requisito para adjuntar"))
            page.get_by_role("heading",name="Proyecto sintético de prueba").wait_for()
            if bounded:
                plan=page.get_by_role("region",name="Plan de trabajo del cambio")
                plan.get_by_text("5 archivos en memoria de esta sesión",exact=True).wait_for()
                assert "no está vinculado a esta revisión" in plan.locator("[data-workplan-step=change_dossier]").text_content()
                assert "Aplicabilidad pendiente" in plan.locator("[data-workplan-step=change_dossier]").text_content()
            page.get_by_label("Tu nombre declarado").fill("Ana DEMO");tail.append("declared actor")
            item=page.get_by_role("region",name=target_title)
            click(item.get_by_role("button",name="Inspeccionar recibo JSON"))
            assert not any(url.endswith("/receipt-inspect/inspect") for url,_ in posts)
            with page.expect_response(lambda r:r.url.endswith("/api/v1/receipt-inspect/inspect")) as event:
                click(page.get_by_role("button",name="Inspeccionar expediente de esta sesión"))
            assert event.value.status==200;inspection=json.loads(capture.take("/api/v1/receipt-inspect/inspect",event.value))
            assert inspection["file_sha256"]==receipt_sha and inspection["bytes"]==len(original)
            assert inspection["professional_approval"] is False and inspection["embedded_digest"]["sha256"]==manifest["manifest_sha256"]
            unchanged=stored()
            assert unchanged==before
            if v2:
                # The actual write is blocked behind a real Web Lock. No
                # received event or success may appear while CAS is pending.
                initial_raw=page.evaluate("(k)=>localStorage.getItem(k)",V2);hold_lock()
            click(page.get_by_role("button",name="Adjuntar como recibido"))
            if v2:
                pending_locks(1)
                assert page.evaluate("(k)=>localStorage.getItem(k)",V2)==initial_raw
                assert page.get_by_role("button",name="Adjuntar como recibido").is_disabled()
                assert page.get_by_text("Recibo adjuntado como recibido.",exact=False).count()==0
                page.evaluate("window.qaLedgerRelease()")
            page.get_by_text("Recibo adjuntado como recibido.",exact=False).wait_for(timeout=15000)
            saved=stored()
            target=next(i for i in saved["items"] if i["id"]==target_id)
            assert target["status"]=="received" and target["review"] is None and target["submission"] is None
            if bounded:
                assert saved["project"]["template"]=="bounded_change" and len(saved["items"])==6
                assert target["applicabilityDecision"] is None
                human=next(i for i in saved["items"] if i["id"]=="content_review")
                assert human["status"]=="missing" and not human["evidence"] and human["review"] is None
            assert len(target["evidence"])==1 and target["evidence"][0]["sha256"]==receipt_sha and target["evidence"][0]["revision"]=="B"
            assert len(saved["history"])==len(before["history"])+1 and saved["history"][-1]["type"]=="evidence_attached"
            assert set(target["evidence"][0])=={"name","sha256","bytes","mime","revision","at"}
            assert "source_bindings" not in json.dumps(saved) and len(tail)==5 and len(downloads)==downloads_before and len(pickers)==pickers_before
            assert downloads_before==(1 if v2 else 0)
            # Optional final download is not an intermediate dependency; verify
            # it returns the same original only if the user explicitly asks.
            with page.expect_download() as event:page.get_by_role("button",name="Descargar original exacto (opcional)").click()
            assert Path(event.value.path()).read_bytes()==original
            page.get_by_role("dialog").get_by_role("button",name="Cerrar",exact=True).click()
            if bounded:
                # Only after explicit dialog dismissal is the underlying plan accessible.
                assert "Coincide con evidencia de la revisión actual" in plan.locator("[data-workplan-step=change_dossier]").text_content()
                assert "Aplicabilidad pendiente" in plan.locator("[data-workplan-step=change_dossier]").text_content()
            page.get_by_role("link",name="Flujo de entrega",exact=True).first.click()
            page.get_by_text("3 de 3 recibos exactos conservados en esta sesión",exact=True).wait_for()
            page.get_by_text("Metadatos de evidencia recibida registrados en 1 requisito",exact=False).wait_for()
            page.get_by_role("link",name="Revisar requisitos del proyecto").click()
            if v2:
                # Another real tab queues a valid revision change before the
                # inspected receipt append; the latter must lose the CAS.
                page.get_by_label("Tu nombre declarado").fill("Ana DEMO")
                page.get_by_role("region",name=second).get_by_role("button",name="Inspeccionar recibo JSON").click()
                with page.expect_response(lambda r:r.url.endswith("/api/v1/receipt-inspect/inspect")) as event:
                    page.get_by_role("button",name="Inspeccionar expediente de esta sesión").click()
                assert event.value.status==200 and json.loads(capture.take("/api/v1/receipt-inspect/inspect",event.value))["file_sha256"]==receipt_sha
                page.get_by_text("Hash y estructura coherentes",exact=True).wait_for(timeout=15000)
                competing=page.context.new_page();competing.goto(f"http://127.0.0.1:{port}/proyectos")
                competing.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for(timeout=20000)
                competing.get_by_label("Tu nombre declarado").fill("Ana competidora")
                competing.get_by_role("region",name=second).get_by_role("button",name="Editar requisito").click()
                dlg=competing.get_by_role("dialog");dlg.get_by_label("Revisión esperada").fill("C")
                dlg.get_by_label("Motivo de edición").fill("Cambio concurrente explícito")
                prior=stored();initial_raw=page.evaluate("(k)=>localStorage.getItem(k)",V2)
                hold_lock()
                dlg.get_by_role("button",name="Guardar requisito").click();pending_locks(1)
                page.get_by_role("button",name="Adjuntar como recibido").click();pending_locks(2)
                assert page.evaluate("(k)=>localStorage.getItem(k)",V2)==initial_raw
                assert page.get_by_text("Recibo adjuntado como recibido.",exact=False).count()==0
                page.evaluate("window.qaLedgerRelease()")
                competing.wait_for_function("([k,r])=>localStorage.getItem(k)!==r",arg=[V2,initial_raw],timeout=20000)
                page.get_by_text("Conflicto: sólo lectura",exact=True).wait_for(timeout=20000)
                if bounded:
                    plan.get_by_text("Proyecto archivado o edición no disponible ahora.",exact=False).wait_for()
                    assert "Sin recibo en esta sesión" in plan.locator("[data-workplan-step=change_dossier]").text_content()
                    assert plan.get_by_text("5 archivos en memoria de esta sesión",exact=True).count()==0
                final=stored(competing);target2=next(i for i in final["items"] if i["id"]==second_id)
                assert target2["revision"]=="C" and target2["evidence"]==[]
                assert len(final["history"])==len(prior["history"])+1
                assert next(i for i in final["items"] if i["id"]==target_id)["evidence"]==target["evidence"]
                assert page.get_by_text("Recibo adjuntado como recibido.",exact=False).count()==0
                assert page.evaluate("(k)=>localStorage.getItem(k)",KEY)==legacy_raw
                competing.close()
            page.reload()
            page.get_by_role("region",name=target_title).get_by_text("Recibido · sin revisar",exact=True).wait_for()
            assert page.get_by_text("Expediente exacto disponible en la sesión",exact=False).count()==0
            if bounded:
                def metrics(p,pending):
                    p.get_by_role("button",name="Tablero, calendario e informes").click()
                    for label,value in (("Documentos requeridos","6"),("Con evidencia vigente","1"),("Revisión documental vigente","0"),("Aplicabilidad pendiente",str(pending))):
                        metric=p.locator("span.MuiTypography-caption").filter(has_text=re.compile("^"+re.escape(label)+"$"))
                        metric.wait_for()
                        assert metric.locator("..").inner_text().splitlines()[0]==value
                    p.get_by_role("button",name="Checklist y evidencias").click()
                metrics(page,3)
                # Applicability is a separate named decision, never evidence review.
                page.get_by_label("Tu nombre declarado").fill("Ana DEMO")
                item=page.get_by_role("region",name=target_title)
                item.get_by_role("button",name="Decidir aplicabilidad").click()
                dlg=page.get_by_role("dialog")
                decision=dlg.get_by_label("Decisión de aplicabilidad")
                assert decision.input_value()=="" and dlg.get_by_role("button",name="Confirmar registro").is_disabled()
                decision.select_option("applicable")
                dlg.get_by_label("Nombre declarado para esta decisión").fill("Ana DEMO")
                dlg.get_by_label("Justificación de aplicabilidad").fill("El cambio sintético vincula registros y láminas.")
                dlg.get_by_role("button",name="Confirmar registro").click()
                item.get_by_text("Aplicabilidad declarada",exact=True).wait_for()
                item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
                metrics(page,2)
                page.get_by_role("button",name="Archivar",exact=True).click()
                dlg=page.get_by_role("dialog");dlg.get_by_label("Motivo de archivo").fill("Archivo sintético al cerrar el ejercicio.")
                dlg.get_by_role("button",name="Confirmar archivo").click()
                page.get_by_text("Proyecto archivado. Restaura desde la cartera para editar.",exact=True).wait_for()
                archived=stored();assert archived["project"]["archivedAt"]
                fresh=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True)
                restored=fresh.new_page();restored.goto(f"http://127.0.0.1:{port}/proyectos")
                if v2:
                    with page.expect_download() as event:page.get_by_role("button",name="Exportar cartera v2 JSON",exact=True).click()
                    path=Path(event.value.path());raw=path.read_text()
                    restored.get_by_role("button",name="Restaurar respaldo v2",exact=True).click()
                    dialog=restored.get_by_role("dialog");dialog.get_by_label("Seleccionar respaldo v2 JSON").set_input_files(str(path))
                    dialog.get_by_text("SHA-256 del respaldo v2: "+json.loads(raw)["sha256"],exact=True).wait_for()
                    dialog.get_by_role("checkbox",name="Confirmo restaurar exactamente la versión v2 seleccionada, sin combinar otros historiales.").check()
                    dialog.get_by_role("button",name="Restaurar versión seleccionada").click()
                    restored.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
                    assert restored.evaluate("(k)=>localStorage.getItem(k)",V2)==raw and restored.evaluate("(k)=>localStorage.getItem(k)",KEY) is None
                else:
                    with page.expect_download() as event:page.get_by_role("button",name="Exportar proyecto JSON",exact=True).click()
                    path=Path(event.value.path());envelope=json.loads(path.read_bytes());assert envelope["dossier"]==archived
                    restored.get_by_label("Importar proyecto o cartera").set_input_files(str(path))
                    restored.get_by_role("dialog").get_by_role("button",name="Confirmar",exact=True).click()
                restored.get_by_role("region",name=target_title).get_by_text("Recibido · sin revisar",exact=True).wait_for()
                assert stored(restored)==archived
                assert restored.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                metrics(restored,2)
                fresh.close()
            browser.close()
            print(json.dumps({"post_ledger_controls":len(tail),"post_ledger_file_pickers":0,"intermediate_downloads":0,
               "optional_original_download_verified":True,"actual_http_posts":len(posts),"receipt_file_sha256":receipt_sha,
               "manifest_sha256":manifest["manifest_sha256"],"evidence_status":target["status"],"history_append_count":1,
               "raw_receipt_persisted":False,"session_progress_revisit":True,"reload_metadata_only":True,
               "workspace_version":2 if v2 else 1,"web_locks_held_success":v2,"stale_cross_tab_cas_rejected":v2,"historical_v1_unchanged":v2},indent=2))
    finally:
        server.should_exit=True;thread.join(timeout=5)

if __name__=="__main__":run()
