"""Actual compact specialty draft receipt, received-only dossier."""
import json,os,socket,threading,time
import uvicorn
from playwright.sync_api import sync_playwright
from smoke_receipt_inspector import app
from smoke_exact_response import ControlledResponse
from app.core import release_review_archive as archive,release_review_package as package,release_ledger as ledger,release_closure as closure
from tests.test_release_review_package import inputs
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend/tests"))
from test_large_specialty import fixture
from test_large_specialty_compare import emit
from app.core import large_specialty_receipt as portable,large_specialty_compare as compare

def run():
    source,cfg,_=fixture();raw_archive=emit(source,cfg);proof=portable.portable_receipt(raw_archive)
    raw=json.dumps(proof,ensure_ascii=False,separators=(",",":")).encode()
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    controlled=ControlledResponse(app,"/api/v1/receipt-inspect/inspect")
    server=uvicorn.Server(uvicorn.Config(controlled,log_level="warning"));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts);page=browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/proyectos")
            page.get_by_role("button",name="Crear primer proyecto").click()
            dlg=page.get_by_role("dialog");dlg.get_by_label("Nombre del proyecto").fill("Demo specialty draft");dlg.get_by_role("button",name="Crear proyecto",exact=True).click()
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            item.get_by_role("button",name="Editar requisito").click()
            dlg=page.get_by_role("dialog");dlg.get_by_label("Revisión esperada").fill("A");dlg.get_by_label("Motivo de edición").fill("Demo");dlg.get_by_role("button",name="Guardar requisito").click()
            def inspect(data):
                item.get_by_role("button",name="Inspeccionar recibo JSON").click()
                d=page.get_by_role("dialog");d.get_by_label("Recibo JSON para inspección").set_input_files({"name":"specialty-received.json","mimeType":"application/json","buffer":data});d.get_by_role("button",name="Inspeccionar JSON").click();return d
            d=inspect(raw);d.get_by_text("Borrador de especialidad declarado; revisión humana pendiente · no autenticado, no aprobado",exact=True).wait_for(timeout=20000)
            d.get_by_role("button",name="Adjuntar como recibido").click()
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
            record=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1')).projects[0].items.find(i=>i.id==='register')")
            assert record["status"]=="received" and record["review"] is None and record["submission"] is None and record["evidence"][0]["sha256"]==closure.sha(raw)
            forged=json.loads(json.dumps(proof));forged["boundaries"]["professional_approval"]=True;forged.pop("receipt_sha256");forged["receipt_sha256"]=ledger.digest(forged)
            d=inspect(json.dumps(forged).encode());d.get_by_text("Alcance declarado de especialidad contradictorio.",exact=True).wait_for(timeout=20000)
            assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled()
            d.get_by_role("button",name="Cancelar").click()
            # A fully resealed but impossible declared outer size is rejected.
            impossible=json.loads(json.dumps(proof));impossible["archive"]["bytes"]=23
            impossible.pop("receipt_sha256");impossible["receipt_sha256"]=ledger.digest(impossible)
            d=inspect(json.dumps(impossible).encode());d.get_by_text("Tamaños declarados de especialidad incoherentes.",exact=True).wait_for(timeout=20000)
            assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled();d.get_by_role("button",name="Cancelar").click()
            # Backend result still carries the exact file SHA; a substitute
            # display must not claim pending declarations were reviewed.
            for variant in ("metrics","references","scope"):
                def altered(actual,headers,variant=variant):
                    body=json.loads(actual)
                    assert body["file_sha256"]==closure.sha(raw)
                    if variant=="metrics":body["metrics"][1]["value"]+=1
                    elif variant=="references":body["references"][0]["sha256"]="f"*64
                    else:body["scope"]="The reviewer was authenticated and content verified."
                    return json.dumps(body,ensure_ascii=False).encode(),headers
                ticket=controlled.arm(altered)
                d=inspect(raw);d.get_by_text("La respuesta no coincide con el recibo exacto de especialidad seleccionado.",exact=True).wait_for(timeout=20000)
                assert json.loads(ticket.exact())["file_sha256"]==closure.sha(raw)
                assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled();d.get_by_role("button",name="Cancelar").click()
            # Receipt-only inspection cannot falsify coherent invented
            # source metadata; the declaration remains received only.
            coherent=json.loads(json.dumps(proof));coherent["source_reference"]["sha256"]="f"*64
            coherent.pop("receipt_sha256");coherent["receipt_sha256"]=ledger.digest(coherent)
            fake_raw=json.dumps(coherent).encode()
            d=inspect(fake_raw);d.get_by_text("Borrador de especialidad declarado; revisión humana pendiente · no autenticado, no aprobado",exact=True).wait_for(timeout=20000)
            d.get_by_text("no se recibió ni reabrió ZIP",exact=False).wait_for()
            d.get_by_role("button",name="Adjuntar como recibido").click()
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
            record=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1')).projects[0].items.find(i=>i.id==='register')")
            assert record["status"]=="received" and record["review"] is None and record["submission"] is None and record["evidence"][-1]["sha256"]==closure.sha(fake_raw)
            browser.close()
        print("PASS: specialty draft receipt explicitly attached as received, no review/submission, rehashed false approval blocked")
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
