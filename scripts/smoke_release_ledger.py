"""Local end-to-end ledger smoke, with actual synthetic closure and gate artifacts."""
import csv
import io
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
from smoke_exact_response import ExactResponseCapture
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from main import app
from tests.test_release_ledger import fixture, native_fixture
from app.core.release_ledger import checked_hash
from tests.test_issue_gate import BIND,CFG,pdf,dxf

BUILD=ROOT/"frontend"/"build"
app.mount("/static",StaticFiles(directory=BUILD/"static"),name="ledger-static")
@app.get("/control-entrega")
@app.get("/expediente-cambio")
def frontend():
    return FileResponse(BUILD/"index.html")


def run():
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,"/api/v1/issue-gate/verify")
    server=uvicorn.Server(uvicorn.Config(capture,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True)
    thread.start()
    for _ in range(120):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as temp,sync_playwright() as p:
            paths=[Path(temp)/n for n in ("closure.zip","gate.json","register.csv","mapping.csv")]
            for path,data in zip(paths,native_fixture() if os.environ.get("LEDGER_NATIVE") else fixture()):path.write_bytes(data)
            options={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):options["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**options)
            page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            if os.environ.get("LEDGER_GATE_BROWSER"):
                # Exercise exact browser receipt export from the actual gate,
                # rather than only writing a server-generated fixture JSON.
                bound=Path(temp)/"bindings.csv";bound.write_bytes(BIND)
                pa=Path(temp)/"a.pdf";pa.write_bytes(pdf())
                da=Path(temp)/"a.dxf";da.write_bytes(dxf())
                page.goto(f"http://127.0.0.1:{port}/control-entrega")
                page.get_by_label("Registro externo de láminas").set_input_files(str(paths[2]))
                page.get_by_label("Vínculos de páginas y layouts").set_input_files(str(bound))
                page.get_by_label("Planos externos PDF DXF").set_input_files([str(pa),str(da)])
                page.get_by_label("Caja de código PDF [x0,y0,x1,y1]").fill(json.dumps(CFG["pdf_code_box"]))
                page.get_by_label("Caja de revisión PDF [x0,y0,x1,y1]").fill(json.dumps(CFG["pdf_revision_box"]))
                page.get_by_label("Nombre exacto de bloque CAD").fill(CFG["dxf_block"])
                page.get_by_label("Tag de código CAD").fill(CFG["dxf_code_tag"])
                page.get_by_label("Tag de revisión CAD").fill(CFG["dxf_revision_tag"])
                with page.expect_response(lambda r:r.url.endswith("/api/v1/issue-gate/verify")) as response:
                    page.get_by_role("button",name="Verificar coherencia de código y revisión").click()
                raw=capture.take("/api/v1/issue-gate/verify",response.value)
                page.get_by_text("1 coincidencias",exact=True).wait_for(timeout=15000)
                with page.expect_download() as exported:
                    page.get_by_role("button",name="Descargar reporte con evidencia y hashes").click()
                browser_gate=Path(temp)/"gate-browser.json"
                exported.value.save_as(browser_gate)
                downloaded=browser_gate.read_bytes()
                assert downloaded==raw, (f"Downloaded gate differs from emitted bytes: "
                    f"downloaded length={len(downloaded)}, emitted length={len(raw)}")
                paths[1]=browser_gate
                gate=json.loads(raw);checked_hash(gate,"report_sha256")
                assert len(gate["artifact_inventory"])==2 and gate["status"]=="document_metadata_verified" and gate["pdf_identity_policy"]=="strict-native-literal/v2"
            page.goto(f"http://127.0.0.1:{port}/expediente-cambio")
            for label,path in zip(("ZIP de cierre de cambios","JSON de control de entrega","Registro actual de láminas","Vínculos cambio a lámina"),paths):
                page.get_by_label(label,exact=True).set_input_files(str(path))
            page.get_by_role("button",name="Preparar plantilla de vínculos").click()
            with page.expect_download() as event:
                page.get_by_role("button",name="Descargar CSV",exact=True).click()
            template=Path(temp)/"template.csv";event.value.save_as(template)
            assert next(csv.DictReader(io.StringIO(template.read_text(encoding="utf-8-sig"))))["canonical_id"]=="P-01"
            page.get_by_role("button",name="Preparar expediente de cambio").click()
            page.get_by_text("Evidencias conciliadas: falta revisar el contenido real de los planos",exact=True).wait_for(timeout=15000)
            page.get_by_text("Contenido del plano: no revisado",exact=True).wait_for()
            with page.expect_download() as event:
                page.get_by_role("button",name="Descargar expediente JSON").click()
            result=Path(temp)/"manifest.json";event.value.save_as(result)
            manifest=json.loads(result.read_text());checked_hash(manifest,"manifest_sha256")
            from app.core.release_closure import sha
            assert manifest["source_bindings"]["gate_json_sha256"]==sha(paths[1].read_bytes())
            if os.environ.get("LEDGER_GATE_BROWSER"):
                assert manifest["source_bindings"]["gate_report_sha256"]==gate["report_sha256"]
            assert manifest["professional_approval"] is False and manifest["counts"]["role_checks"]==3 and manifest["gate_pdf_identity_policy"]=="strict-native-literal/v2"
            with page.expect_download() as event:
                page.get_by_role("button",name="Descargar lista de revisión CSV").click()
            checklist=Path(temp)/"review.csv";event.value.save_as(checklist)
            row=next(csv.DictReader(io.StringIO(checklist.read_text(encoding="utf-8-sig"))))
            assert row["manifest_sha256"]==manifest["manifest_sha256"] and row["human_decision"]==""
            if os.environ.get("LEDGER_NATIVE"):
                assert "Equipos!B3" in row["role_cell_refs"] and "tabla 1, fila 2, columna 2" in row["role_cell_refs"]
            if os.environ.get("LEDGER_SCREENSHOT"):
                page.screenshot(path=os.environ["LEDGER_SCREENSHOT"],full_page=True)
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if os.environ.get("LEDGER_MOBILE_SCREENSHOT"):
                page.screenshot(path=os.environ["LEDGER_MOBILE_SCREENSHOT"],full_page=True)
            stale=Path(temp)/"stale.csv";stale.write_bytes(paths[3].read_bytes().replace(b"A101,B",b"A101,A"))
            page.get_by_label("Vínculos cambio a lámina",exact=True).set_input_files(str(stale))
            assert page.get_by_text("Evidencias conciliadas: falta revisar el contenido real de los planos",exact=True).count()==0
            page.get_by_role("button",name="Preparar expediente de cambio").click()
            page.get_by_text("Expediente bloqueado: faltan evidencias o hay discrepancias",exact=True).wait_for(timeout=15000)
            browser.close()
            print("PASS: actual receipts, downloaded template, source-bound manifest/checklist, mobile and stale revision blocker")
    finally:
        server.should_exit=True;thread.join(timeout=5)

if __name__=="__main__":run()
