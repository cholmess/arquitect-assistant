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
from smoke_exact_response import ControlledResponse
from app.core import release_closure as closure

def run(real=None):
    with tempfile.TemporaryDirectory() as tmp:
        from main import app
        p=Path(tmp);frontend=ROOT/"frontend/build"
        app.mount("/static",StaticFiles(directory=frontend/"static"),name="triage-smoke-static")
        app.mount("/examples",StaticFiles(directory=frontend/"examples"),name="triage-smoke-examples")
        @app.get("/proyectos")
        @app.get("/cierre-cambios")
        def spa():return FileResponse(frontend/"index.html")
        sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        controlled=ControlledResponse(app,"/api/v1/office-format-triage/inspect")
        server=uvicorn.Server(uvicorn.Config(controlled,log_level="warning"));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        try:
            with sync_playwright() as pw:
                opts={"headless":True}
                if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
                browser=pw.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                base=f"http://127.0.0.1:{port}";page.goto(base+"/cierre-cambios")
                posts=[];page.on("request",lambda r:posts.append(r.url) if r.url.endswith("/office-format-triage/inspect") else None)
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
                valid=controlled.arm()
                page.get_by_role("button",name="Comprobar únicamente este mapeo").click()
                page.get_by_text("Estructura del mapeo declarado verificada.",exact=False).wait_for(timeout=30000)
                raw,r=get_download(page,"Descargar inventario de sólo lectura")
                assert raw==valid.exact() and r["selected_mapping_sha256"]==closure.digest(maps[name])
                assert r["selected_mapping_check"]["status"]=="mapped_structure_verified" and r["read_only"] and not r["approval_inferred"]
                assert b"PRIVATE-ID" not in raw and b"SECRET-OLD" not in raw
                assert page.get_by_role("button",name="Descargar inventario de sólo lectura").count()==1
                # Genuine successful server replies with a substituted source
                # or declared scope are never displayed/exported as current.
                mapping_button=page.get_by_role("button",name="Comprobar únicamente este mapeo")
                download=page.get_by_role("button",name="Descargar inventario de sólo lectura")
                for variant in ("hash","size","locator","mapping","approval","shape","duplicate","oversize"):
                    def altered(actual,headers,variant=variant):
                        data=json.loads(actual)
                        assert data["source_sha256"]==closure.sha(b) and data["selected_mapping_sha256"]==closure.digest(maps[name])
                        if variant=="hash":data["source_sha256"]="f"*64
                        elif variant=="size":data["source_bytes"]+=1
                        elif variant=="locator":data["selected_locator"]["header_row"]+=1
                        elif variant=="mapping":data["selected_mapping_sha256"]="f"*64
                        elif variant=="approval":data["approval_inferred"]=True
                        elif variant=="shape":data["inventory"]["layouts"]={"not":"a list"}
                        changed=json.dumps(data,ensure_ascii=False).encode()
                        if variant=="duplicate":changed=changed[:-1]+b',"source_sha256":"'+b'f'*64+b'"}'
                        elif variant=="oversize":changed=changed+b' '*(512*1024+1)
                        return changed,headers
                    t=controlled.arm(altered);mapping_button.click()
                    label="Clave JSON duplicada" if variant=="duplicate" else "Inventario supera 512 KiB" if variant=="oversize" else "La inspección no coincide con los bytes y el alcance seleccionado."
                    page.get_by_text(label,exact=False).wait_for(timeout=20000)
                    assert t.exact() and download.count()==0
                    assert page.get_by_text("Estructura del mapeo declarado verificada.",exact=False).count()==0
                # No hidden last-key win in the user-declared mapping.
                before=len(posts);page.get_by_label("Mapeo explícito de triage JSON").fill('{"role":"schedule","role":"boq","fields":{},"aliases":{}}')
                mapping_button.click();page.get_by_text("Clave JSON duplicada",exact=False).wait_for();assert len(posts)==before
                # Hold a genuine old response after HTTP 200, replace same-name
                # file while pending, and release. It cannot revive shape/export.
                old=controlled.arm(hold=True)
                with page.expect_response(lambda r:r.url.endswith("/office-format-triage/inspect")) as held:
                    page.get_by_role("button",name="Inventariar fuente sin modificarla").click()
                assert held.value.status==200 and json.loads(old.exact())["source_sha256"]==closure.sha(b)
                other_files,*_=release("FRESH-ID","FRESH-OLD","FRESH-NEW")
                fresh=next(blob for n,blob in other_files if n.endswith(".xlsx"))
                try:
                    page.get_by_label("Fuente para triage de formato").set_input_files({"name":name,"mimeType":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","buffer":fresh})
                finally:old.release.set()
                assert download.count()==0 and page.get_by_text("Estructura observada",exact=True).count()==0
                page.get_by_role("button",name="Inventariar fuente sin modificarla").click()
                page.get_by_text("SHA fuente: "+closure.sha(fresh),exact=False).wait_for(timeout=20000)
                # Unsupported or too large: no POST and useful owner-authorized export guidance.
                for badname,badbytes,label in (("large.csv",b"x"*(1024*1024+1),"La fuente supera 1 MiB"),("unsupported.pdf",b"%PDF-1.4","Formato no admitido")):
                    before=len(posts);page.get_by_label("Fuente para triage de formato").set_input_files({"name":badname,"mimeType":"application/octet-stream","buffer":badbytes})
                    page.get_by_text(label,exact=False).wait_for()
                    assert page.get_by_text("responsable autorizado un CSV/exportación independiente",exact=False).count()==1
                    assert page.get_by_role("button",name="Inventariar fuente sin modificarla").is_disabled() and len(posts)==before and download.count()==0
                if real:
                    page.get_by_label("Fuente para triage de formato").set_input_files(str(real/"sports-xlsx.xlsx"))
                    assert page.get_by_role("button",name="Descargar inventario de sólo lectura").count()==0
                    page.get_by_role("button",name="Inventariar fuente sin modificarla").click()
                    page.get_by_text("El escritor nativo actual no admite partes binarias/activas.",exact=False).wait_for(timeout=30000)
                    assert page.get_by_text("El escritor actual considera los nombres definidos una dependencia",exact=False).count()==1
                    _,holdout=get_download(page,"Descargar inventario de sólo lectura")
                    assert holdout["package"]["printer_settings_parts"]==1 and holdout["selected_mapping_check"]["status"]=="not_declared"
                # Actual project scope invalidation from another V2 tab,
                # while a valid inspection is held at the final ASGI body.
                project_context=browser.new_context(viewport={"width":1440,"height":1000});project=project_context.new_page()
                project.goto(base+"/proyectos")
                key="arquitect-assistant:project-workspace:v2"
                fixture=json.loads((ROOT/"backend/tests/fixtures/workspace_extensions_v2.json").read_text())["portableJson"]
                project.evaluate("([k,v])=>localStorage.setItem(k,v)",[key,fixture]);project.reload()
                project.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
                project.get_by_role("button",name="Iniciar sesión de entrega de este proyecto").click()
                project.get_by_role("button",name="Herramientas").click();project.get_by_role("link",name="Cierre de cambios",exact=True).click()
                project.get_by_text("Sesión de entrega:",exact=False).wait_for()
                project.get_by_role("button",name="Abrir perfil reutilizable de oficina").click()
                project.get_by_role("button",name="Opcional: triage de una fuente antes de mapear").click()
                project.get_by_label("Fuente para triage de formato").set_input_files(str(src))
                t=controlled.arm(hold=True)
                try:
                    with project.expect_response(lambda r:r.url.endswith("/office-format-triage/inspect")) as held:
                        project.get_by_role("button",name="Inventariar fuente sin modificarla").click()
                    assert held.value.status==200 and json.loads(t.exact())["source_sha256"]==closure.sha(b)
                    other=project.context.new_page();other.goto(base+"/proyectos")
                    other.evaluate("([k,v])=>localStorage.setItem(k,v+' ')",[key,fixture])
                    # ReleaseSessionTool intentionally remounts the entire
                    # routed closure tool on changed session identity.
                    project.get_by_text("Sin sesión de entrega.",exact=False).wait_for(timeout=20000)
                    project.get_by_role("dialog").wait_for(state="detached",timeout=20000)
                finally:t.release.set()
                project.get_by_role("button",name="Abrir perfil reutilizable de oficina").click()
                project.get_by_role("button",name="Opcional: triage de una fuente antes de mapear").click()
                assert project.get_by_role("button",name="Descargar inventario de sólo lectura").count()==0
                assert project.get_by_text("Estructura observada",exact=True).count()==0
                assert project.get_by_role("button",name="Inventariar fuente sin modificarla").is_disabled()
                browser.close()
                print("PASS: Chromium explicit locator and native mapping, no row values or approvals, stale cleared; "+("licensed XLSX holdout abstention verified" if real else "no real source supplied"))
        finally:server.should_exit=True;thread.join(timeout=8)
if __name__=="__main__":run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
