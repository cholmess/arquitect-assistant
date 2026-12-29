"""Actual compact human declaration receipt, received-only checklist."""
import json,os,socket,threading,time
import uvicorn
from playwright.sync_api import sync_playwright
from smoke_receipt_inspector import app
from smoke_exact_response import ControlledResponse
from app.core import release_review_archive as archive,release_review_package as package,release_ledger as ledger,release_closure as closure
from tests.test_release_review_package import inputs
from tests.test_document_review_archive import completed
from app.core import document_review_declarations as declarations

def run():
    blobs,_=inputs();raw_archive=package.build(*blobs);proof=declarations.archive_build(raw_archive,completed(raw_archive))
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
            dlg=page.get_by_role("dialog");dlg.get_by_label("Nombre del proyecto").fill("Demo human declarations");dlg.get_by_role("button",name="Crear proyecto",exact=True).click()
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            item.get_by_role("button",name="Editar requisito").click()
            dlg=page.get_by_role("dialog");dlg.get_by_label("Revisión esperada").fill("A");dlg.get_by_label("Motivo de edición").fill("Demo");dlg.get_by_role("button",name="Guardar requisito").click()
            def inspect(data):
                item.get_by_role("button",name="Inspeccionar recibo JSON").click()
                d=page.get_by_role("dialog");d.get_by_label("Recibo JSON para inspección").set_input_files({"name":"human-declarations.json","mimeType":"application/json","buffer":data});d.get_by_role("button",name="Inspeccionar JSON").click();return d
            d=inspect(raw);d.get_by_text("Declaraciones humanas recibidas; no revisión verificada · no autenticado, no aprobado",exact=True).wait_for(timeout=20000)
            d.get_by_role("button",name="Adjuntar como recibido").click()
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
            record=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1')).projects[0].items.find(i=>i.id==='register')")
            assert record["status"]=="received" and record["review"] is None and record["submission"] is None and record["evidence"][0]["sha256"]==closure.sha(raw)
            forged={**proof,"professional_approval":True};forged.pop("receipt_sha256");forged["receipt_sha256"]=ledger.digest(forged)
            d=inspect(json.dumps(forged).encode());d.get_by_text("Alcance de declaraciones humanas contradictorio.",exact=True).wait_for(timeout=20000)
            assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled()
            d.get_by_role("button",name="Cancelar").click()
            # A fully resealed but impossible declared outer size is rejected.
            impossible=json.loads(json.dumps(proof));impossible["baseline"]["review_archive"]["archive_bytes"]=23
            for row in impossible["rows"]:
                row["row_id"]=ledger.digest({"baseline":impossible["baseline"],"sheet":{k:row[k] for k in ("sheet_id","revision","discipline","source_locators","affected_changes")}})
            impossible["rows"].sort(key=lambda r:r["row_id"]);impossible.pop("receipt_sha256");impossible["receipt_sha256"]=ledger.digest(impossible)
            d=inspect(json.dumps(impossible).encode());d.get_by_text("ZIP declarado inválido.",exact=True).wait_for(timeout=20000)
            assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled();d.get_by_role("button",name="Cancelar").click()
            # Backend result still carries the exact file SHA; a substitute
            # display must not claim pending declarations were reviewed.
            for variant in ("metrics","references","scope"):
                def altered(actual,headers,variant=variant):
                    body=json.loads(actual)
                    assert body["file_sha256"]==closure.sha(raw)
                    if variant=="metrics":body["metrics"][1]["value"]=1;body["metrics"][3]["value"]=0
                    elif variant=="references":body["references"][0]["sha256"]="f"*64
                    else:body["scope"]="The reviewer was authenticated and content verified."
                    return json.dumps(body,ensure_ascii=False).encode(),headers
                ticket=controlled.arm(altered)
                d=inspect(raw);d.get_by_text("La respuesta no coincide con las declaraciones humanas exactas del recibo seleccionado.",exact=True).wait_for(timeout=20000)
                assert json.loads(ticket.exact())["file_sha256"]==closure.sha(raw)
                assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled();d.get_by_role("button",name="Cancelar").click()
            # Receipt-only inspection cannot falsify coherent invented
            # human metadata; the declaration remains received only.
            coherent=json.loads(json.dumps(proof));coherent["rows"][0]["reviewer_declared"]="Invented reviewer"
            coherent["rows"][0]["note"]="This is an invented declaration, no actual verification."
            coherent.pop("receipt_sha256");coherent["receipt_sha256"]=ledger.digest(coherent)
            fake_raw=json.dumps(coherent).encode()
            d=inspect(fake_raw);d.get_by_text("Declaraciones humanas recibidas; no revisión verificada · no autenticado, no aprobado",exact=True).wait_for(timeout=20000)
            d.get_by_text("no se comprueba que la persona revisó el contenido",exact=False).wait_for()
            d.get_by_role("button",name="Adjuntar como recibido").click()
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
            record=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1')).projects[0].items.find(i=>i.id==='register')")
            assert record["status"]=="received" and record["review"] is None and record["submission"] is None and record["evidence"][-1]["sha256"]==closure.sha(fake_raw)
            browser.close()
        print("PASS: human declaration receipt explicitly attached as received, no review/submission, rehashed false approval blocked")
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
