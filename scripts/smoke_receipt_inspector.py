"""Actual synthetic retail-pilot receipt inspection through the browser and worker."""
import hashlib
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from main import app
from app.core.release_closure import digest
from demo_retail_mep_release import run as pilot
BUILD=ROOT/"frontend"/"build"
app.mount("/static",StaticFiles(directory=BUILD/"static"),name="receipt-smoke-static")
@app.get("/proyectos")
def frontend():
    return FileResponse(BUILD/"index.html")

def run():
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(120):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as td,sync_playwright() as pw:
            tmp=Path(td);out=tmp/"pilot"
            pilot(ROOT/"frontend"/"public"/"examples"/"retail-mep-pilot",out)
            receipt=out/"release-ledger.json"
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**opts)
            page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            page.goto(f"http://127.0.0.1:{port}/proyectos")
            page.get_by_role("button",name="Crear primer proyecto").click()
            d=page.get_by_role("dialog");d.get_by_label("Nombre del proyecto").fill("Local 017 demo");d.get_by_role("button",name="Crear proyecto",exact=True).click()
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            item.get_by_role("button",name="Editar requisito").click()
            d=page.get_by_role("dialog");d.get_by_label("Revisión esperada").fill("C");d.get_by_label("Motivo de edición").fill("Revisión demo")
            d.get_by_role("button",name="Guardar requisito").click()
            item.get_by_role("button",name="Inspeccionar recibo JSON").click()
            d=page.get_by_role("dialog");d.get_by_label("Recibo JSON para inspección").set_input_files(str(receipt))
            d.get_by_role("button",name="Inspeccionar JSON").click()
            d.get_by_text("Hash y estructura coherentes",exact=True).wait_for(timeout=20000)
            d.get_by_text("Revisión humana de planos pendiente · no autenticado, no aprobado",exact=True).wait_for()
            # The modal makes background content aria-hidden; verify persisted
            # requirement has not been promoted or attached yet.
            before=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1'))")
            unmodified=next(i for i in before["projects"][0]["items"] if i["id"]=="register")
            assert unmodified["status"]=="missing" and not unmodified["evidence"]
            if os.environ.get("RECEIPT_SCREENSHOT"):page.screenshot(path=os.environ["RECEIPT_SCREENSHOT"],full_page=False)
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            d.get_by_role("button",name="Adjuntar como recibido").click()
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
            page.get_by_role("button",name="Exportar proyecto JSON").scroll_into_view_if_needed()
            with page.expect_download() as download:page.get_by_role("button",name="Exportar proyecto JSON").click()
            dest=tmp/"dossier.json";download.value.save_as(dest)
            record=next(i for i in json.loads(dest.read_text())["dossier"]["items"] if i["id"]=="register")
            assert record["evidence"][0]["sha256"]==hashlib.sha256(receipt.read_bytes()).hexdigest()
            assert record["status"]=="received" and record["review"] is None and record["submission"] is None
            assert "drawing_content_reviewed" not in dest.read_text() # no raw receipt stored
            # Historical artifact remains attachable only as received, not
            # as current strict verification. Construct exact legacy schema
            # on the synthetic manifest, preserving self-digest semantics.
            historical=json.loads(receipt.read_text());historical.pop("gate_pdf_identity_policy")
            for case in historical["cases"]:
                for link in case["sheet_links"]:
                    for field in ("code","revision"):
                        link["evidence"]["pdf"][field]["visibility"]="native_text_trace_no_detected_obstruction_not_render_proof"
            historical.pop("manifest_sha256");historical["manifest_sha256"]=digest(historical)
            legacy=tmp/"historical.json";legacy.write_text(json.dumps(historical))
            item.get_by_role("button",name="Inspeccionar recibo JSON").click()
            d=page.get_by_role("dialog");d.get_by_label("Recibo JSON para inspección").set_input_files(str(legacy));d.get_by_role("button",name="Inspeccionar JSON").click()
            d.get_by_text("Recibo histórico: repetir control PDF con política estricta · no autenticado, no aprobado",exact=True).wait_for(timeout=15000)
            d.get_by_role("button",name="Cancelar").click()
            forged=json.loads(receipt.read_text());forged["counts"]["drawing_content_reviewed"]=2;forged.pop("manifest_sha256")
            forged["manifest_sha256"]=digest(forged)
            bad=tmp/"forged.json";bad.write_text(json.dumps(forged))
            item.get_by_role("button",name="Inspeccionar recibo JSON").click()
            d=page.get_by_role("dialog");d.get_by_label("Recibo JSON para inspección").set_input_files(str(bad));d.get_by_role("button",name="Inspeccionar JSON").click()
            d.get_by_text("Estado o conteos del expediente incoherentes.",exact=True).wait_for(timeout=15000)
            assert not d.get_by_role("button",name="Adjuntar como recibido").is_enabled()
            browser.close()
            print("PASS: real retail receipt, worker SHA match, explicit attachment received-only, no source retention, rehashed contradiction blocked, mobile")
    finally:
        server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
