"""Actual local Chromium transient release handoff on pinned synthetic retail assets.

No production, external traffic, private source bytes or intermediate downloads.
"""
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
from check_office_from_scratch import browser_download
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from main import app
from app.core.release_ledger import checked_hash

BUILD=ROOT/"frontend"/"build"
DEMO=BUILD/"examples"/"retail-mep-pilot"
app.mount("/static",StaticFiles(directory=BUILD/"static"),name="release-session-static")
app.mount("/examples",StaticFiles(directory=BUILD/"examples"),name="release-session-examples")

@app.get("/caso-entrega")
@app.get("/cierre-cambios")
@app.get("/control-entrega")
@app.get("/expediente-cambio")
def frontend():
    return FileResponse(BUILD/"index.html")

def sha(data):return hashlib.sha256(data).hexdigest()

def input_guidance(browser,base,capture):
    # Separate synthetic context, not part of the measured 15-control flow.
    context=browser.new_context(viewport={"width":390,"height":844})
    try:
        page=context.new_page();requests=[]
        page.on("request",lambda r:requests.append(r.url) if r.method=="POST" and "/api/v1/" in r.url else None)
        page.goto(base+"/caso-entrega")
        page.get_by_role("button",name="Iniciar ejemplo con archivos en memoria").click()
        page.get_by_text("10 archivos sintéticos verificados por SHA-256.",exact=False).wait_for()
        page.get_by_role("link",name="Abrir cierre de cambios").click()
        page.get_by_role("button",name="Cargar fuentes del ejemplo de esta sesión").click()
        field=page.get_by_label("Campo 1",exact=True)
        field.fill("Referencia catálogo")
        assert field.input_value()=="Referencia catálogo" and field.get_attribute("aria-invalid")=="true"
        page.get_by_text("Campo canónico inválido.",exact=False).wait_for()
        assert page.get_by_label("Archivo Cuadro de equipos / artefactos").count()==0
        approval=page.get_by_role("checkbox",name="Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).")
        approval.check()
        preview=page.get_by_role("button",name="Verificar dependencias")
        assert preview.is_disabled() and not requests
        field.fill("modelo")
        assert approval.is_checked() is False and field.get_attribute("aria-invalid")=="false"
        assert page.get_by_text("un cambio sólo documental requiere autorización",exact=False).is_visible()
        approval.check()
        with page.expect_response(lambda r:r.url.endswith("/release-closure/preview")) as event:preview.click()
        assert event.value.status==200
        page.get_by_text("3 cambios propuestos",exact=True).wait_for()
        page.get_by_role("link",name="Flujo de entrega",exact=True).click()
        page.get_by_role("link",name="Abrir control de entrega").click()
        page.get_by_role("button",name="Cargar planos, registro y viñeta del ejemplo de esta sesión").click()
        page.get_by_role("button",name="Leer códigos esperados").click()
        page.get_by_text("2 láminas esperadas.",exact=False).wait_for()
        code=page.get_by_label("Caja de código PDF [x0,y0,x1,y1]")
        revision=page.get_by_label("Caja de revisión PDF [x0,y0,x1,y1]")
        scan=page.get_by_role("button",name="Buscar vínculos literales únicos")
        verify=page.get_by_role("button",name="Verificar coherencia de código y revisión")
        assert scan.is_enabled() and verify.is_enabled()
        before=len(requests);old=code.input_value()
        code.fill(old[1:-1])
        assert code.input_value()==old[1:-1] and code.get_attribute("aria-invalid")=="true"
        page.get_by_text("Caja inválida.",exact=False).wait_for()
        assert scan.is_disabled() and verify.is_disabled() and len(requests)==before
        code.fill(revision.input_value())
        assert scan.is_disabled() and verify.is_disabled()
        assert page.get_by_text("Las cajas de código y revisión no deben solaparse.",exact=True).count()==2
        page.get_by_role("button",name="Vista de página").click()
        picture=page.get_by_alt_text("Vista de viñeta PDF");picture.wait_for()
        page.get_by_role("button",name="Marcar código").click()
        dims=picture.bounding_box()
        # Deliberate operator-picked corners; leave a gap before revision.
        picture.click(position={"x":dims["width"]*.68,"y":dims["height"]*.79})
        page.get_by_text("Selecciona la segunda esquina. El control está pendiente.",exact=True).wait_for()
        assert scan.is_disabled() and verify.is_disabled()
        picture.click(position={"x":dims["width"]*.99,"y":dims["height"]*.895})
        assert code.get_attribute("aria-invalid")=="false" and scan.is_enabled() and verify.is_enabled()
        with page.expect_response(lambda r:r.url.endswith("/issue-gate/verify")) as event:verify.click()
        actual=json.loads(capture.take("/api/v1/issue-gate/verify",event.value))
        assert actual["counts"]["metadata_verified"]==2 and actual["status"]=="document_metadata_verified"
        page.get_by_text("Paquete: campos documentales coinciden",exact=True).wait_for()
        assert page.evaluate("localStorage.length===0&&sessionStorage.length===0")
        print("PASS: explicit canonical identifier correction, no automatic slug/approval, brackets and overlap messages, visual selection restores strict metadata verification",flush=True)
    finally:context.close()

def run():
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,"/api/v1/issue-gate/verify","/api/v1/release-closure/export","/api/v1/release-ledger/build")
    server=uvicorn.Server(uvicorn.Config(capture,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(120):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with sync_playwright() as p:
            options={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):options["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**options)
            browser_download(browser,f"http://127.0.0.1:{port}")
            input_guidance(browser,f"http://127.0.0.1:{port}",capture)
            page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            pickers=[];downloads=[];posts=[];steps=[]
            page.on("filechooser",lambda event:pickers.append(event))
            page.on("download",lambda event:downloads.append(event))
            page.on("response",lambda r:posts.append((r.url,r.status)) if "/api/v1/" in r.url and r.request.method=="POST" else None)
            page.goto(f"http://127.0.0.1:{port}/caso-entrega")
            def click(label,role="button"):
                steps.append(label);page.get_by_role(role,name=label,exact=True).click()
            click("Iniciar ejemplo con archivos en memoria")
            page.get_by_text("10 archivos sintéticos verificados por SHA-256.",exact=False).wait_for(timeout=15000)
            click("Abrir cierre de cambios","link")
            click("Cargar fuentes del ejemplo de esta sesión")
            assert page.get_by_role("button",name="Verificar dependencias").is_disabled()
            click("Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).","checkbox")
            assert not posts
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-closure/preview")) as event:
                click("Verificar dependencias")
            assert event.value.status==200
            page.get_by_text("3 cambios propuestos",exact=True).wait_for(timeout=20000)
            click("Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.","checkbox")
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-closure/export")) as event:
                click("Usar ZIP verificado en expediente (sin descargar)")
            assert event.value.status==200;closure=capture.take("/api/v1/release-closure/export",event.value)
            page.get_by_text("ZIP exacto conservado en esta sesión.",exact=False).wait_for(timeout=15000)
            click("Siguiente: control de entrega","link")
            click("Cargar planos, registro y viñeta del ejemplo de esta sesión")
            assert len(posts)==2
            with page.expect_response(lambda r:r.url.endswith("/api/v1/issue-gate/verify")) as event:
                click("Verificar coherencia de código y revisión")
            assert event.value.status==200;gate=capture.take("/api/v1/issue-gate/verify",event.value)
            page.get_by_text("Paquete: campos documentales coinciden",exact=True).wait_for(timeout=15000)
            click("Usar control y registro exactos en expediente")
            page.get_by_text("Control y registro exactos conservados en sesión.",exact=False).wait_for(timeout=15000)
            click("Siguiente: expediente de cambio","link")
            assert page.get_by_role("button",name="Preparar expediente de cambio").is_disabled()
            click("Usar archivos de esta sesión (reemplaza selección)")
            assert page.get_by_role("button",name="Preparar expediente de cambio").is_disabled()
            click("Usar y conservar mapeo sintético de esta sesión")
            page.get_by_text("Mapeo exacto conservado en esta sesión;",exact=False).wait_for(timeout=10000)
            assert len(posts)==3
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-ledger/build")) as event:
                click("Preparar y conservar expediente exacto en sesión")
            assert event.value.status==200
            manifest=json.loads(capture.take("/api/v1/release-ledger/build",event.value))["manifest"];checked_hash(manifest,"manifest_sha256")
            page.get_by_text("Evidencias conciliadas: falta revisar el contenido real de los planos",exact=True).wait_for(timeout=20000)
            assert manifest["professional_approval"] is False
            assert manifest["counts"]["drawing_content_reviewed"]==0
            bindings=manifest["source_bindings"]
            assert bindings["gate_json_sha256"]==sha(gate)
            assert bindings["current_register_sha256"]==sha((DEMO/"sheet-register.csv").read_bytes())
            assert bindings["mapping_csv_sha256"]==sha((DEMO/"change-sheet-mapping.csv").read_bytes())
            # Closure source binding key exact schema.
            assert bindings["closure_archive_sha256"]==sha(closure)
            page.get_by_text("Recibo original conservado solo en la memoria de esta sesión.",exact=False).wait_for(timeout=10000)
            assert page.get_by_role("link",name="Ir al proyecto y elegir requisito para adjuntar").count()==0
            assert len(steps)==15 and not pickers and not downloads
            assert len(posts)==4 and all(status==200 for _,status in posts)
            assert page.evaluate("Object.keys(localStorage).length===0 && Object.keys(sessionStorage).length===0")
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            # Route revisit shows actual exact receipt availability, not reset
            # manual marks or an implicit project attachment in demo scope.
            page.get_by_role("link",name="Flujo de entrega",exact=True).click()
            page.get_by_text("3 de 3 recibos exactos conservados en esta sesión",exact=True).wait_for()
            page.get_by_text("Expediente sintético conservado. No se asocia a un proyecto real",exact=False).wait_for()
            # Scope selection must not lead to an unrelated producer or erase
            # exact retained receipts. Revisit the full session afterwards.
            hero=page.locator("#inicio-flujo")
            for mode,label,path in (
                ("Solo cambios literales","Abrir cierre de cambios","/cierre-cambios"),
                ("Solo control de entrega","Abrir control de entrega","/control-entrega"),
                ("Ya tengo ambos recibos","Abrir expediente y revisión","/expediente-cambio"),
            ):
                page.get_by_role("radio",name=mode,exact=False).check()
                page.get_by_text("1 de 1 recibos exactos conservados del alcance elegido",exact=True).wait_for()
                assert hero.get_by_role("link",name=label,exact=True).get_attribute("href")==path
            for mode,label,path in (
                ("Solo evidencia IFC","Inventario IFC","/productos-ifc"),
                ("QA de emisión interna","Abrir QA de proyecto","/revision-proyecto"),
                ("Borrador IFC parcial editable","Ver operador IFC parcial","#operador-ifc-parcial"),
            ):
                page.get_by_role("radio",name=mode,exact=False).check()
                assert page.get_by_role("progressbar",name="Recibos exactos del alcance elegido").count()==0
                assert hero.get_by_role("link",name=label,exact=True).get_attribute("href")==path
            page.get_by_role("radio",name="Cambio y expediente de revisión",exact=False).check()
            page.get_by_text("3 de 3 recibos exactos conservados en esta sesión",exact=True).wait_for()
            assert len(posts)==4 and not pickers and not downloads
            # Separately exercise the advanced standalone gate while five exact
            # session entries are retained. The original 15-control flow above
            # is already complete; do not count this as part of its metrics.
            held_labels=["ZIP de cierre","JSON de control","Registro de láminas","Mapeo cambio–lámina","Expediente JSON"]
            held={label:page.get_by_text(label+": ",exact=False).first.text_content() for label in held_labels}
            assert all("SHA-256" in caption for caption in held.values())
            def assert_held():
                for label,caption in held.items():
                    assert page.get_by_text(label+" · en sesión",exact=True).is_visible()
                    assert page.get_by_text(label+": ",exact=False).first.text_content()==caption
            page.get_by_role("button",name="Herramientas").click()
            page.get_by_role("link",name="Control de entrega",exact=True).click()
            assert_held()
            def advanced_select(label,option):
                page.get_by_label(label,exact=True).click();page.get_by_role("option",name=option).click();assert_held()
            advanced_select("Política PDF","v3 · Contorno inicial acotado (experimental, explícito)")
            advanced_select("Selector CAD","Bloque literal por lámina (CSV de seis columnas)")
            page.get_by_label("Registro externo de láminas").set_input_files(str(DEMO/"sheet-register.csv"))
            page.get_by_role("button",name="Leer códigos esperados").click()
            page.get_by_text("2 láminas esperadas.",exact=False).wait_for();assert_held()
            source_files=[str(DEMO/"local-017-planos.pdf"),str(DEMO/"local-017-planos.dxf")]
            page.get_by_label("Planos externos PDF DXF").set_input_files(source_files);assert_held()
            rows=(DEMO/"sheet-bindings.csv").read_text().splitlines()
            exact_csv=(rows[0]+",dxf_block\n"+"\n".join(row+",TITLE" for row in rows[1:])+"\n").encode()
            page.get_by_label("Vínculos de páginas y layouts").set_input_files({"name":"binding-by-sheet.csv","mimeType":"text/csv","buffer":exact_csv})
            page.get_by_text("bloque declarado TITLE",exact=False).first.wait_for();assert_held()
            cfg=json.loads((DEMO/"gate-config.json").read_text())
            for label,key in (("Caja de código PDF [x0,y0,x1,y1]","pdf_code_box"),("Caja de revisión PDF [x0,y0,x1,y1]","pdf_revision_box"),("Prefijo exacto de código PDF","pdf_code_prefix"),("Prefijo exacto de revisión PDF","pdf_revision_prefix"),("Tag de código CAD","dxf_code_tag"),("Tag de revisión CAD","dxf_revision_tag")):
                v=cfg[key];page.get_by_label(label).fill(json.dumps(v) if isinstance(v,list) else v)
            advanced_verify=page.get_by_role("button",name="Verificar coherencia de código y revisión")
            assert advanced_verify.is_disabled();assert_held()
            page.get_by_role("checkbox",name="Confirmo la tabla explícita y las fuentes exactas actuales. No es revisión del contenido.").check()
            with page.expect_response(lambda r:r.url.endswith("/issue-gate/verify")) as event:advanced_verify.click()
            advanced_raw=capture.take("/api/v1/issue-gate/verify",event.value)
            advanced_report=json.loads(advanced_raw)
            assert advanced_report["pdf_identity_policy"]=="strict-native-literal-first-outline/v3" and advanced_report["counts"]["metadata_verified"]==2
            page.get_by_text("2 coincidencias",exact=True).wait_for();assert_held()
            assert page.get_by_role("button",name="Usar control y registro exactos en expediente").count()==0
            with page.expect_download() as event:page.get_by_role("button",name="Descargar reporte con evidencia y hashes").click()
            assert Path(event.value.path()).read_bytes()==advanced_raw;assert_held()
            page.get_by_label("Planos externos PDF DXF").set_input_files(source_files)
            assert advanced_verify.is_disabled();assert_held()
            advanced_select("Política PDF","v2 · Identidad nativa literal estricta (predeterminada)")
            advanced_select("Selector CAD","Bloque global exacto (predeterminado)")
            page.get_by_text("0 archivos seleccionados (hasta 12 por paquete).",exact=True).wait_for();assert_held()
            assert [url.split("/api/v1/")[-1] for url,status in posts[4:] if status==200]==["issue-gate/register","issue-gate/verify"]
            assert len(posts)==6 and not pickers and len(downloads)==1
            page.get_by_role("link",name="Flujo de entrega",exact=True).click()
            page.get_by_text("3 de 3 recibos exactos conservados en esta sesión",exact=True).wait_for()
            page.get_by_role("link",name="Abrir expediente",exact=True).click()
            # Reopen producer in same SPA; session remains, but new source selection
            # invalidates only its previous ZIP and downstream mapping.
            page.get_by_role("link",name="1. Cierre tabular").click()
            page.get_by_text("ZIP de cierre · en sesión",exact=True).wait_for()
            page.get_by_role("button",name="Cargar fuentes del ejemplo de esta sesión").click()
            page.get_by_text("ZIP de cierre · pendiente",exact=True).wait_for()
            page.get_by_text("Mapeo cambio–lámina · pendiente",exact=True).wait_for()
            page.get_by_text("Expediente JSON · pendiente",exact=True).wait_for()
            page.get_by_text("JSON de control · en sesión",exact=True).wait_for()
            page.go_back()
            page.get_by_role("button",name="Usar archivos de esta sesión (reemplaza selección)").click()
            assert page.get_by_role("button",name="Preparar expediente de cambio").is_disabled()
            page.reload()
            page.get_by_text("Sin sesión de entrega.",exact=False).wait_for()
            assert page.get_by_role("button",name="Preparar expediente de cambio").is_disabled()
            assert page.evaluate("Object.keys(localStorage).length===0 && Object.keys(sessionStorage).length===0")
            browser.close()
            print(json.dumps({"logical_controls":len(steps),"file_pickers":0,"intermediate_downloads":0,
                              "successful_api_posts":4,"advanced_standalone_posts":2,"advanced_exact_download":True,"retained_entries_unchanged":5,"manifest_sha256":manifest["manifest_sha256"],
                              "exact_source_bindings_verified":4,"human_approval":manifest["professional_approval"],
                              "revisit_and_reload_invalidation":True,"storage_keys":0},indent=2))
    finally:
        server.should_exit=True;thread.join(timeout=5)

if __name__=="__main__":run()
