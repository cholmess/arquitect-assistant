"""Live Chromium smoke of actual routed IFC-to-mixed release verification."""
import json,os,socket,sys,tempfile,threading,time
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend"/"tests")]
from main import app
from smoke_exact_response import ExactResponseCapture
from app.core.cad_revision import proposal_id
from test_ifc_closure_verification import prepare


def run():
    a,b,envelope,closure,contract=prepare(mixed=True)
    build=ROOT/"frontend"/"build"
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        app.mount("/static",StaticFiles(directory=build/"static"),name="ifc-closure-static")
        @app.get("/verificar-cierre-ifc")
        def page():return FileResponse(build/"index.html")
        sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        capture=ExactResponseCapture(app,'/api/v1/ifc-closure-verification/verify')
        server=uvicorn.Server(uvicorn.Config(capture,log_level="warning"));worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);worker.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        try:
            files={"IFC anterior original":("A.ifc",a),"IFC actual original":("B.ifc",b),
                   "Borrador IFC JSON guardado":("draft.json",json.dumps(envelope).encode()),"ZIP de cierre documental emitido":("closure.zip",closure)}
            with sync_playwright() as p:
                options={"headless":True}
                if os.environ.get("CHROMIUM_PATH"):options["executable_path"]=os.environ["CHROMIUM_PATH"]
                browser=p.chromium.launch(**options)
                page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                page.goto(f"http://127.0.0.1:{port}/verificar-cierre-ifc")
                for label,(name,content) in files.items():
                    file=root/name;file.write_bytes(content);page.get_by_label(label,exact=True).set_input_files(str(file))
                page.get_by_label("SHA del borrador IFC esperado").fill(envelope["evidence_sha256"])
                page.get_by_label("SHA del contrato de cierre esperado").fill(proposal_id(contract))
                with page.expect_response(lambda r:r.url.endswith("/ifc-closure-verification/verify") and r.request.method=="POST") as response:
                    page.get_by_role("button",name="Releer IFC y comprobar copias emitidas").click()
                page.get_by_text("Todos los mapeos seleccionados reproducidos y vinculados. No equivale a aprobación profesional.",exact=True).wait_for(timeout=40000)
                with page.expect_download(timeout=10000) as download:
                    page.get_by_role("button",name="Descargar paquete JSON de procedencia").click()
                raw=Path(download.value.path()).read_bytes(); assert raw==capture.take('/api/v1/ifc-closure-verification/verify',response.value)
                packet=json.loads(raw)
                assert packet["evidence_packet_sha256"]==proposal_id({k:v for k,v in packet.items() if k!="evidence_packet_sha256"})
                assert packet["all_approved_changes_linked"] and packet["ifc_sources_reread"] and packet["closure_output_files_reread"]
                assert {r["format"] for r in packet["mapped_changes"][0]["closure_output_proof"]}=={"csv","xlsx","docx","dxf"}
                assert packet["native_dxf_original_reread"]
                assert packet["draft_pin_supplied"] and packet["contract_pin_supplied"] and not packet["professional_approval_verified"]
                stale=root/"B-stale.ifc";stale.write_bytes(b+b"\n")
                page.get_by_label("IFC actual original",exact=True).set_input_files(str(stale))
                assert page.get_by_role("button",name="Descargar paquete JSON de procedencia").count()==0
                page.get_by_role("button",name="Releer IFC y comprobar copias emitidas").click()
                page.get_by_text("Los bytes del IFC actual no corresponden al borrador.",exact=True).wait_for(timeout=10000)
                browser.close()
                print("PASS: actual two-IFC source re-verification, four native output roles, pinned hashes, evidence JSON download, stale source blocked")
        finally:
            server.should_exit=True;worker.join(timeout=8)

if __name__=="__main__":run()
