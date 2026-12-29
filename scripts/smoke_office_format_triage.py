"""Chromium through actual read-only API; optional local licensed holdout."""
import json,os,socket,sys,tempfile,threading,time
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
from smoke_office_mapping_profile import get_download
from test_office_mapping_profile import release

def run(real=None):
    with tempfile.TemporaryDirectory() as tmp:
        from main import app
        p=Path(tmp);frontend=ROOT/"frontend/build"
        app.mount("/static",StaticFiles(directory=frontend/"static"),name="triage-smoke-static")
        app.mount("/examples",StaticFiles(directory=frontend/"examples"),name="triage-smoke-examples")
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
                files,_,maps,_=release("PRIVATE-ID","SECRET-OLD","SECRET-NEW")
                name,b=next((n,b) for n,b in files if n.endswith(".xlsx"));src=p/name;src.write_bytes(b)
                page.get_by_label("Fuente para triage de formato").set_input_files(str(src))
                page.get_by_role("button",name="Inventariar fuente sin modificarla").click()
                page.get_by_text("Equipos · visible").wait_for(timeout=30000)
                assert page.get_by_text("Selecciona explicitamente un mapeo completo",exact=False).count()==1
                page.get_by_label("Hoja de triage",exact=True).click();page.get_by_role("option",name="Equipos · visible").click()
                page.get_by_label("Fila literal de encabezados de triage").fill("1")
                page.get_by_role("button",name="Leer encabezados o tags declarados").click()
                page.get_by_text("A1 · ID (inlineStr)").wait_for(timeout=30000)
                page.get_by_label("Mapeo explícito de triage JSON").fill(json.dumps(maps[name]))
                page.get_by_role("button",name="Comprobar únicamente este mapeo").click()
                page.get_by_text("Estructura del mapeo declarado verificada.",exact=False).wait_for(timeout=30000)
                raw,r=get_download(page,"Descargar inventario de sólo lectura")
                assert r["selected_mapping_check"]["status"]=="mapped_structure_verified" and r["read_only"] and not r["approval_inferred"]
                assert b"PRIVATE-ID" not in raw and b"SECRET-OLD" not in raw
                assert page.get_by_role("button",name="Descargar inventario de sólo lectura").count()==1
                if real:
                    page.get_by_label("Fuente para triage de formato").set_input_files(str(real/"sports-xlsx.xlsx"))
                    assert page.get_by_role("button",name="Descargar inventario de sólo lectura").count()==0
                    page.get_by_role("button",name="Inventariar fuente sin modificarla").click()
                    page.get_by_text("El escritor nativo actual no admite partes binarias/activas.",exact=False).wait_for(timeout=30000)
                    assert page.get_by_text("El escritor actual considera los nombres definidos una dependencia",exact=False).count()==1
                    _,holdout=get_download(page,"Descargar inventario de sólo lectura")
                    assert holdout["package"]["printer_settings_parts"]==1 and holdout["selected_mapping_check"]["status"]=="not_declared"
                browser.close()
                print("PASS: Chromium explicit locator and native mapping, no row values or approvals, stale cleared; "+("licensed XLSX holdout abstention verified" if real else "no real source supplied"))
        finally:server.should_exit=True;thread.join(timeout=8)
if __name__=="__main__":run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
