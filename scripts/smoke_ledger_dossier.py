"""Actual project-bound release ledger → dossier metadata, local Chromium only."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from smoke_exact_response import ExactResponseCapture
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from main import app
from app.core.release_ledger import checked_hash
BUILD=ROOT/"frontend"/"build"
DEMO=BUILD/"examples"/"retail-mep-pilot"
KEY="arquitect-assistant:project-workspace:v1"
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
    capture=ExactResponseCapture(app,"/api/v1/issue-gate/verify","/api/v1/release-closure/export")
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
            browser=p.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            downloads=[];pickers=[];posts=[];tail=[]
            page.on("download",lambda d:downloads.append(d));page.on("filechooser",lambda f:pickers.append(f))
            page.on("response",lambda r:posts.append((r.url,r.status)) if "/api/v1/" in r.url and r.request.method=="POST" else None)
            page.goto(f"http://127.0.0.1:{port}/proyectos")
            page.get_by_role("button",name="Crear primer proyecto").click()
            dlg=page.get_by_role("dialog")
            dlg.get_by_label("Nombre del proyecto").fill("Proyecto sintético de prueba")
            dlg.get_by_label("Responsable del proyecto").fill("Ana DEMO")
            dlg.get_by_role("button",name="Crear proyecto",exact=True).click()
            page.get_by_role("heading",name="Proyecto sintético de prueba").wait_for()
            page.get_by_label("Tu nombre declarado").fill("Ana DEMO")
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            item.get_by_role("button",name="Editar requisito").click()
            dlg=page.get_by_role("dialog");dlg.get_by_label("Responsable del requisito").fill("Ana DEMO")
            dlg.get_by_label("Revisión esperada").fill("B");dlg.get_by_label("Motivo de edición").fill("Revisión explícita de prueba")
            dlg.get_by_role("button",name="Guardar requisito").click()
            page.get_by_role("button",name="Iniciar sesión de entrega de este proyecto").click()
            page.get_by_role("link",name="Flujo de entrega",exact=True).first.click()
            page.get_by_role("link",name="Abrir cierre de cambios",exact=True).click()
            page.get_by_text("Importar contrato y mapeos JSON",exact=True).click()
            page.get_by_label("JSON de contrato y mapeos").fill((DEMO/"closure-config.json").read_text())
            page.get_by_role("button",name="Importar configuración").click()
            page.get_by_label("Archivo Cuadro de equipos / artefactos").set_input_files(str(DEMO/"local017-equipos.xlsx"))
            page.get_by_label("Archivo Presupuesto / cubicación").set_input_files(str(DEMO/"local017-boq.csv"))
            page.get_by_label("Archivo Registro de especificaciones").set_input_files(str(DEMO/"local017-eett.docx"))
            page.get_by_role("checkbox",name="Declaro que estos cambios y roles fueron aprobados por el profesional responsable (no es una firma autenticada).").click()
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
            assert event.value.status==200;response=event.value.json()
            manifest=response["manifest"];checked_hash(manifest,"manifest_sha256")
            original=response["manifest_json"].encode("utf-8");receipt_sha=sha(original)
            bindings=manifest["source_bindings"]
            assert bindings["closure_archive_sha256"]==sha(closure_raw)
            assert bindings["gate_json_sha256"]==sha(gate_raw)
            assert bindings["current_register_sha256"]==sha((DEMO/"sheet-register.csv").read_bytes())
            assert bindings["mapping_csv_sha256"]==sha((DEMO/"change-sheet-mapping.csv").read_bytes())
            assert manifest["professional_approval"] is False
            assert manifest["gate_pdf_identity_policy"]=="strict-native-literal/v2"
            before=json.loads(page.evaluate("(k)=>localStorage.getItem(k)",KEY))["projects"][0]
            # Start measured post-ledger handoff. No receipt download or upload.
            downloads_before=len(downloads);pickers_before=len(pickers)
            def click(locator):
                tail.append("click");locator.click()
            click(page.get_by_role("link",name="Ir al proyecto y elegir requisito para adjuntar"))
            page.get_by_role("heading",name="Proyecto sintético de prueba").wait_for()
            page.get_by_label("Tu nombre declarado").fill("Ana DEMO");tail.append("declared actor")
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            click(item.get_by_role("button",name="Inspeccionar recibo JSON"))
            assert not any(url.endswith("/receipt-inspect/inspect") for url,_ in posts)
            with page.expect_response(lambda r:r.url.endswith("/api/v1/receipt-inspect/inspect")) as event:
                click(page.get_by_role("button",name="Inspeccionar expediente de esta sesión"))
            assert event.value.status==200;inspection=event.value.json()
            assert inspection["file_sha256"]==receipt_sha and inspection["bytes"]==len(original)
            assert inspection["professional_approval"] is False and inspection["embedded_digest"]["sha256"]==manifest["manifest_sha256"]
            unchanged=json.loads(page.evaluate("(k)=>localStorage.getItem(k)",KEY))["projects"][0]
            assert unchanged==before
            click(page.get_by_role("button",name="Adjuntar como recibido"))
            page.get_by_text("Recibo adjuntado como recibido.",exact=False).wait_for(timeout=15000)
            saved=json.loads(page.evaluate("(k)=>localStorage.getItem(k)",KEY))["projects"][0]
            target=next(i for i in saved["items"] if i["id"]=="register")
            assert target["status"]=="received" and target["review"] is None and target["submission"] is None
            assert len(target["evidence"])==1 and target["evidence"][0]["sha256"]==receipt_sha and target["evidence"][0]["revision"]=="B"
            assert len(saved["history"])==len(before["history"])+1 and saved["history"][-1]["type"]=="evidence_attached"
            assert set(target["evidence"][0])=={"name","sha256","bytes","mime","revision","at"}
            assert "source_bindings" not in json.dumps(saved) and len(tail)==5 and len(downloads)==downloads_before==0 and len(pickers)==pickers_before
            # Optional final download is not an intermediate dependency; verify
            # it returns the same original only if the user explicitly asks.
            with page.expect_download() as event:page.get_by_role("button",name="Descargar original exacto (opcional)").click()
            assert Path(event.value.path()).read_bytes()==original
            page.get_by_role("dialog").get_by_role("button",name="Cerrar",exact=True).click()
            page.get_by_role("link",name="Flujo de entrega",exact=True).first.click()
            page.get_by_text("3 de 3 recibos exactos conservados en esta sesión",exact=True).wait_for()
            page.get_by_text("Metadatos de evidencia recibida registrados en 1 requisito",exact=False).wait_for()
            page.get_by_role("link",name="Revisar requisitos del proyecto").click()
            page.reload()
            page.get_by_role("region",name="Registro de documentos y láminas").get_by_text("Recibido · sin revisar",exact=True).wait_for()
            assert page.get_by_text("Expediente exacto disponible en la sesión",exact=False).count()==0
            browser.close()
            print(json.dumps({"post_ledger_controls":len(tail),"post_ledger_file_pickers":0,"intermediate_downloads":0,
               "optional_original_download_verified":True,"actual_http_posts":len(posts),"receipt_file_sha256":receipt_sha,
               "manifest_sha256":manifest["manifest_sha256"],"evidence_status":target["status"],"history_append_count":1,
               "raw_receipt_persisted":False,"session_progress_revisit":True,"reload_metadata_only":True},indent=2))
    finally:
        server.should_exit=True;thread.join(timeout=5)

if __name__=="__main__":run()
