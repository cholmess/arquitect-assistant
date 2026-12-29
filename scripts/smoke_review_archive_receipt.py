"""Actual compact archived-package replay receipt, received-only checklist."""
import json,os,socket,threading,time
import uvicorn
from playwright.sync_api import sync_playwright
from smoke_receipt_inspector import app
from smoke_exact_response import ControlledResponse
from app.core import release_review_archive as archive,release_review_package as package,release_ledger as ledger,release_closure as closure
from tests.test_release_review_package import inputs

def run():
    blobs,_=inputs();proof=archive.replay(package.build(*blobs))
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
            dlg=page.get_by_role("dialog");dlg.get_by_label("Nombre del proyecto").fill("Demo replay");dlg.get_by_role("button",name="Crear proyecto",exact=True).click()
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            item.get_by_role("button",name="Editar requisito").click()
            dlg=page.get_by_role("dialog");dlg.get_by_label("Revisión esperada").fill("A");dlg.get_by_label("Motivo de edición").fill("Demo");dlg.get_by_role("button",name="Guardar requisito").click()
            def inspect(data):
                item.get_by_role("button",name="Inspeccionar recibo JSON").click()
                d=page.get_by_role("dialog");d.get_by_label("Recibo JSON para inspección").set_input_files({"name":"replay.json","mimeType":"application/json","buffer":data});d.get_by_role("button",name="Inspeccionar JSON").click();return d
            d=inspect(raw);d.get_by_text("Replay de paquete declarado; revisión humana pendiente · no autenticado, no aprobado",exact=True).wait_for(timeout=20000)
            d.get_by_role("button",name="Adjuntar como recibido").click()
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
            record=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1')).projects[0].items.find(i=>i.id==='register')")
            assert record["status"]=="received" and record["review"] is None and record["submission"] is None and record["evidence"][0]["sha256"]==closure.sha(raw)
            forged={**proof,"professional_approval":True};forged.pop("replay_sha256");forged["replay_sha256"]=ledger.digest(forged)
            d=inspect(json.dumps(forged).encode());d.get_by_text("Alcance o huellas declaradas del replay incoherentes.",exact=True).wait_for(timeout=20000)
            assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled()
            d.get_by_role("button",name="Cancelar").click()
            impossible={**proof,"status":"review_archive_reproduced_blocked","counts":{**proof["counts"],"sheet_links":20,"metadata_matched_links":0,"blockers":1}}
            impossible.pop("replay_sha256");impossible["replay_sha256"]=ledger.digest(impossible)
            d=inspect(json.dumps(impossible).encode());d.get_by_text("Bloqueos declarados de replay contradictorios.",exact=True).wait_for(timeout=20000)
            assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled()
            d.get_by_role("button",name="Cancelar").click()
            # A completely fabricated but coherent self-hashed declaration is
            # distinguishable from rereading original sources only by scope.
            fake={**proof,"archive_sha256":"1"*64,"members":[{**m,"sha256":"2"*64} for m in proof["members"]]}
            fake.pop("replay_sha256");fake["replay_sha256"]=ledger.digest(fake)
            fake_raw=json.dumps(fake).encode()
            d=inspect(fake_raw);d.get_by_text("Replay de paquete declarado; revisión humana pendiente · no autenticado, no aprobado",exact=True).wait_for(timeout=20000)
            d.get_by_text("Aquí sólo se inspeccionó el JSON",exact=False).wait_for()
            d.get_by_role("button",name="Adjuntar como recibido").click()
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
            record=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1')).projects[0].items.find(i=>i.id==='register')")
            assert record["status"]=="received" and record["review"] is None and record["submission"] is None and record["evidence"][-1]["sha256"]==closure.sha(fake_raw)
            # A stale/substituted inspection response with the correct raw
            # file hash must not relabel an exact blocked declaration.
            base=(*blobs[:3],blobs[3].replace(b"A101,B",b"A101,A"))
            blocked=archive.replay(package.build(*base,ledger.build(*base)["manifest_json"].encode()))
            blocked_raw=json.dumps(blocked,ensure_ascii=False).encode()
            def altered_response(actual,headers):
                body=json.loads(actual)
                assert body["file_sha256"]==closure.sha(blocked_raw) and body["declared_status"]=="review_archive_reproduced_blocked"
                body["declared_status"]="review_archive_reproduced_pending"
                return json.dumps(body,ensure_ascii=False).encode(),headers
            ticket=controlled.arm(altered_response)
            d=inspect(blocked_raw);d.get_by_text("La respuesta no coincide con la constancia exacta de replay seleccionada.",exact=True).wait_for(timeout=20000)
            assert json.loads(ticket.exact())["declared_status"]=="review_archive_reproduced_blocked"
            assert d.get_by_role("button",name="Adjuntar como recibido").is_disabled()
            d.get_by_role("button",name="Cancelar").click()
            d=inspect(blocked_raw);d.get_by_text("Replay de paquete declarado; sigue bloqueado · no autenticado, no aprobado",exact=True).wait_for(timeout=20000)
            assert not d.get_by_role("button",name="Adjuntar como recibido").is_disabled()
            browser.close()
        print("PASS: archived package proof explicitly attached as received, no review/submission, rehashed false approval blocked")
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
