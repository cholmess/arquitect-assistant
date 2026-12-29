"""Actual Chromium: original → explicit literal CSV → three-file reverify."""
import json,os,socket,sys,tempfile,threading,time
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
from app.core import release_closure as closure
from smoke_office_mapping_profile import get_download
from smoke_office_literal_register import inspect,choose,derived
from test_office_literal_register import workbook

SOURCE="Fuente original para reverificación"
DERIVATIVE="CSV derivado para reverificación"
PROOF="Procedencia por celda JSON para reverificación"
VERIFY="Reverificar original, CSV y procedencia"

def verify_report(page,success=True):
    page.get_by_role("button",name=VERIFY).click()
    page.get_by_text("CSV literal exacto y procedencia reproducidos." if success else "Reverificación bloqueada:",exact=False).wait_for(timeout=30000)
    _,r=get_download(page,"Descargar informe de reverificación"+("" if success else " bloqueada"))
    assert r["reverification_sha256"]==closure.digest({k:v for k,v in r.items() if k!="reverification_sha256"})
    assert r["reverified"] is success and not r["professional_approval_inferred"] and not r["source_authority_authenticated"] and not r["native_writeback_performed"] and not r["derived_register_adopted"]
    return r

def run():
    with tempfile.TemporaryDirectory() as tmp:
        from main import app
        p=Path(tmp);frontend=ROOT/"frontend/build"
        app.mount("/static",StaticFiles(directory=frontend/"static"),name="literal-replay-static")
        app.mount("/examples",StaticFiles(directory=frontend/"examples"),name="literal-replay-examples")
        @app.get("/cierre-cambios")
        def spa():return FileResponse(frontend/"index.html")
        sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,log_level="warning"));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        try:
            with sync_playwright() as pw:
                opts={"headless":True}
                if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
                browser=pw.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                page.goto(f"http://127.0.0.1:{port}/cierre-cambios")
                page.get_by_role("button",name="Abrir perfil reutilizable de oficina").click()
                page.get_by_role("button",name="Opcional: triage de una fuente antes de mapear").click()
                orig=p/"source.xlsx";orig.write_bytes(workbook())
                inspect(page,orig);choose(page,"xlsx","Tabla","3-4",[("A","Equipo"),("B","Valor literal"),("C","Unidad")])
                csv_bytes,e=derived(page,2,orig)
                csv_file=p/"derived.csv";csv_file.write_bytes(csv_bytes)
                proof=p/"proof.json";proof.write_text(json.dumps(e,ensure_ascii=False,indent=2))
                page.get_by_text("Opcional: reverificar procedencia de un CSV literal",exact=True).click()
                page.get_by_label(SOURCE).set_input_files(str(orig));page.get_by_label(DERIVATIVE).set_input_files(str(csv_file))
                assert page.get_by_role("button",name=VERIFY).is_disabled()
                page.get_by_label(PROOF).set_input_files(str(proof));r=verify_report(page)
                assert r["verified_counts"]=={"selected_rows":2,"selected_columns":3,"selected_cells":6}
                assert r["uploaded_source_sha256"]==closure.sha(orig.read_bytes()) and r["uploaded_derivative_sha256"]==closure.sha(csv_bytes)
                # Same filename, semantically equivalent CSV with BOM must not
                # inherit proof; raw exact bytes differ.
                page.get_by_label(DERIVATIVE).set_input_files({"name":csv_file.name,"mimeType":"text/csv","buffer":b"\xef\xbb\xbf"+csv_bytes})
                assert page.get_by_role("button",name="Descargar informe de reverificación",exact=True).count()==0
                blocked=verify_report(page,False);assert blocked["failure"]=="derivative_sha_mismatch"
                page.get_by_label(DERIVATIVE).set_input_files(str(csv_file));verify_report(page)
                # Re-sealed provenance alters a cell hash yet keeps exact CSV.
                forged=json.loads(proof.read_bytes());forged["cell_provenance"][0]["cells"][1]["value_sha256"]="0"*64
                forged["report_sha256"]=closure.digest({k:v for k,v in forged.items() if k!="report_sha256"})
                page.get_by_label(PROOF).set_input_files({"name":proof.name,"mimeType":"application/json","buffer":json.dumps(forged).encode()})
                r=verify_report(page,False);assert r["failure"]=="semantic_provenance_mismatch" and r["checks"]["derivative_bytes_reproduced"]
                # Even a re-sealed source hash cannot make a hidden selected cell literal.
                altered=workbook("hidden_row");forged=json.loads(proof.read_bytes())
                forged["source_sha256"]=closure.sha(altered);forged["source_bytes"]=len(altered)
                forged["report_sha256"]=closure.digest({k:v for k,v in forged.items() if k!="report_sha256"})
                page.get_by_label(SOURCE).set_input_files({"name":orig.name,"mimeType":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","buffer":altered})
                page.get_by_label(PROOF).set_input_files({"name":proof.name,"mimeType":"application/json","buffer":json.dumps(forged).encode()})
                r=verify_report(page,False);assert r["failure"]=="source_scope_no_longer_admitted" and r["checks"]["source_bytes_match"]
                page.get_by_label(SOURCE).set_input_files(str(orig));page.get_by_label(PROOF).set_input_files(str(proof));verify_report(page)
                browser.close()
                print("PASS: actual Chromium derivative and raw source+CSV+proof reverify; BOM, resealed semantic proof tamper, hidden selected cell, same-name stale replacement blocked; restored exact source succeeds. No approval or adoption.")
        finally:server.should_exit=True;thread.join(timeout=8)
if __name__=="__main__":run()
