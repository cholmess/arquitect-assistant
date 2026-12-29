"""Live browser: separate exact Tag candidates, declared pairs and raw hashes."""
import json,os,socket,sys,tempfile,threading,time,zipfile
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend"/"tests")]
from main import app
from app.api.ifc_cross_guid import router
from app.core.cad_revision import proposal_id
from test_ifc_cross_guid import pair
BUILD=ROOT/"frontend"/"build"
# Test-only mount of the standalone router; root controls production registration.
if not any(getattr(route,"path",None)=="/api/v1/ifc-cross-guid/candidates" for route in app.routes):
    app.include_router(router,prefix="/api/v1/ifc-cross-guid")
app.mount("/static",StaticFiles(directory=BUILD/"static"),name="cross-guid-smoke-static")
@app.get("/productos-ifc-revision")
def frontend():return FileResponse(BUILD/"index.html")

def checked_download(page,name,key):
    with page.expect_download(timeout=20000) as dl:page.get_by_role("button",name=name).click()
    data=json.loads(Path(dl.value.path()).read_text())
    assert data[key]==proposal_id({k:v for k,v in data.items() if k!=key}),"Native Python hash not reproduced"
    return data

def run():
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as temp,sync_playwright() as p:
            old,new=pair();a=Path(temp)/"A.ifc";b=Path(temp)/"B.ifc";a.write_bytes(old);b.write_bytes(new)
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            page.goto(f"http://127.0.0.1:{port}/productos-ifc-revision")
            page.get_by_label("IFC anterior de productos").set_input_files(str(a));page.get_by_label("IFC actual de productos").set_input_files(str(b))
            page.get_by_role("button",name="Comparar registros de productos").click();page.get_by_text("0 hechos con diferencias detectadas",exact=True).wait_for(timeout=20000)
            page.get_by_role("checkbox",name="He revisado el alcance y quiero exportar las diferencias y pendientes, sin asumir aprobación.").check()
            def original_ledger():
                with page.expect_download(timeout=20000) as dl:page.get_by_role("button",name="Exportar historial de productos (CSV + evidencia JSON)").click()
                with zipfile.ZipFile(dl.value.path()) as z:return json.loads(z.read("product-revision-review.json"))
            original=original_ledger();assert original["coverage"]["observed_only_before"]==original["coverage"]["observed_only_after"]==1
            page.get_by_role("button",name="Buscar candidatos Tag exactos").click()
            page.get_by_text("1 pares candidatos",exact=False).wait_for(timeout=20000)
            q=checked_download(page,"Descargar candidatos sin declarar","candidate_report_sha256")
            assert q["coverage"]["candidate_pairs"]==1 and q["sources"]["comparison_sha256"]==original["confirmation_sha256"]
            page.get_by_role("checkbox",name="Declaro vínculo documental entre estas dos ocurrencias (no identidad certificada).").check()
            page.get_by_label("Evidencia o motivo del vínculo D001").fill("Prueba sintética; referencia revisada")
            page.get_by_label("Responsable que declara los vínculos").fill("Profesional DEMO")
            page.get_by_role("button",name="Reverificar y comparar pares declarados (1/100)").click()
            page.get_by_text("Comparación separada de 1 pares declarados",exact=False).wait_for(timeout=20000)
            d=checked_download(page,"Descargar comparación de pares declarados","declared_report_sha256")
            assert d["coverage"]["changes"]==2 and not d["identity_authenticated"] and not d["original_guid_ledger_modified"] and not d["closure_contract_generated"]
            row=d["declared_pairs"][0];assert row["row_sha256"]==proposal_id({k:v for k,v in row.items() if k!="row_sha256"})
            page.get_by_role("button",name="Reverificar y comparar pares declarados (1/100)").click()
            page.get_by_text("Comparación separada de 1 pares declarados",exact=False).wait_for(timeout=20000)
            assert checked_download(page,"Descargar comparación de pares declarados","declared_report_sha256")==d
            assert original_ledger()==original
            browser.close()
            print("PASS: exact Tag candidate, global uniqueness, explicit human mapping, native raw JSON hashes, repeated declaration and original GUID ledger unchanged")
    finally:server.should_exit=True;thread.join(timeout=8)
if __name__=="__main__":run()
