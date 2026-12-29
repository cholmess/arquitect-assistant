"""Original-derived CSV and original PDF/DXF replay receipt-only browser smoke."""
import hashlib,json,os,socket,sys,threading,time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from smoke_receipt_inspector import app
from tests.test_literal_receipt_inspector import SOURCE,SELECTION,encode,sealed,inputs
from app.core import office_literal_register as literal,office_literal_reverify as replay,gate_source_reverification as gate

def run():
    derivative,proof=literal.derive("original.csv",SOURCE,SELECTION)
    good=replay.verify("original.csv","derived.csv",SOURCE,derivative,encode(proof))
    blocked=replay.verify("original.csv","derived.csv",SOURCE,derivative+b"\n",encode(proof))
    pending=gate.reverify(*inputs(attack=True))
    forged=sealed(pending,"proof_sha256",lambda r:r.update(gate_status="document_metadata_verified"))
    receipts=[
        ("literal.json",encode(proof),"Procedencia literal declarada; CSV no adoptado ni aprobado"),
        ("exact.json",encode(good),"Reproducción de CSV y procedencia declarada en el recibo"),
        ("blocked.json",encode(blocked),"Reverificación literal bloqueada en el recibo"),
        ("gate-pending.json",encode(pending),"Replay de control con pendientes declarados (no conforme)"),
    ]
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as pw:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000})
            page.goto(f"http://127.0.0.1:{port}/proyectos")
            page.get_by_role("button",name="Crear primer proyecto").click()
            d=page.get_by_role("dialog");d.get_by_label("Nombre del proyecto").fill("Control documental");d.get_by_role("button",name="Crear proyecto",exact=True).click()
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            item.get_by_role("button",name="Editar requisito").click()
            d=page.get_by_role("dialog");d.get_by_label("Revisión esperada").fill("C");d.get_by_label("Motivo de edición").fill("Revisión demo");d.get_by_role("button",name="Guardar requisito").click()
            def record():
                workspace=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1'))")
                return next(i for i in workspace["projects"][0]["items"] if i["id"]=="register")
            def inspect(name,raw):
                item.get_by_role("button",name="Inspeccionar recibo JSON").click()
                dialog=page.get_by_role("dialog")
                dialog.get_by_label("Recibo JSON para inspección").set_input_files({"name":name,"mimeType":"application/json","buffer":raw})
                dialog.get_by_role("button",name="Inspeccionar JSON").click()
                return dialog
            for index,(name,raw,label) in enumerate(receipts):
                d=inspect(name,raw);d.get_by_text(label+" · no autenticado, no aprobado",exact=True).wait_for(timeout=20000)
                assert len(record()["evidence"])==index
                d.get_by_role("button",name="Adjuntar como recibido").click()
                page.wait_for_function("n=>JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1')).projects[0].items.find(i=>i.id==='register').evidence.length===n",arg=index+1)
                r=record()
                assert r["status"]=="received" and r["review"] is None and r["submission"] is None
                assert any(e["sha256"]==hashlib.sha256(raw).hexdigest() for e in r["evidence"])
                assert "proof_sha256" not in json.dumps(r)
            d=inspect("forged.json",forged)
            d.get_by_text("Estado de control reproducido contradictorio.",exact=True).wait_for(timeout=20000)
            assert not d.get_by_role("button",name="Adjuntar como recibido").is_enabled() and len(record()["evidence"])==4
            browser.close()
        print("PASS: actual literal, replay exact/blocked, pending PDF/DXF replay, four explicit received-only attachments, resealed contradictory status rejected")
    finally:
        server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
