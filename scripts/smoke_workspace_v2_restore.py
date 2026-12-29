"""Real Chromium recovery: exact backup, two observed keys, typed corrupt restore."""
import functools, http.server, json, os, tempfile, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
V1="arquitect-assistant:project-workspace:v1";V2="arquitect-assistant:project-workspace:v2"
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/","/proyectos"): self.path="/index.html"
        super().do_GET()
    def log_message(self,*args):pass

def run():
    source=json.loads((ROOT/"backend/tests/fixtures/workspace_extensions_v2.json").read_text())
    raw=source["portableJson"];envelope=json.loads(raw)
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(ROOT/"frontend"/"build")))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    base=f"http://127.0.0.1:{server.server_port}/proyectos"
    try:
        with sync_playwright() as p,tempfile.TemporaryDirectory() as temp:
            file=Path(temp)/"respaldo-v2.json";file.write_text(raw,encoding="utf8")
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts)
            def choose(page,button):
                page.get_by_role("button",name=button,exact=True).click()
                dialog=page.get_by_role("dialog")
                dialog.get_by_label("Seleccionar respaldo v2 JSON").set_input_files(str(file))
                dialog.get_by_text("SHA-256 del respaldo v2: "+envelope["sha256"],exact=True).wait_for(timeout=15000)
                return dialog
            def confirm(dialog):
                dialog.get_by_role("checkbox",name="Confirmo restaurar exactamente la versión v2 seleccionada, sin combinar otros historiales.").check()
            def backup(dialog):
                with dialog.page.expect_download() as event:dialog.get_by_role("button",name="Descargar claves locales originales").click()
                doc=json.loads(Path(event.value.path()).read_text())
                dialog.get_by_role("checkbox",name="Conservo el respaldo de las claves locales originales, incluidas copias dañadas o históricas.").check()
                return {entry["key"]:entry["raw"] for entry in doc["keys"]}
            # Direct restore on truly fresh profile, no temporary empty v2 activation.
            context=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True)
            page=context.new_page();page.goto(base)
            dialog=choose(page,"Restaurar respaldo v2")
            assert dialog.get_by_role("button",name="Restaurar versión seleccionada").is_disabled()
            confirm(dialog);dialog.get_by_role("button",name="Restaurar versión seleccionada").click()
            page.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
            assert page.evaluate("(k)=>localStorage.getItem(k)",V2)==raw and page.evaluate("(k)=>localStorage.getItem(k)",V1) is None
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.reload();page.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
            assert page.evaluate("(k)=>localStorage.getItem(k)",V2)==raw
            # Valid existing v1 exact history prefix remains untouched.
            context=browser.new_context(accept_downloads=True);page=context.new_page();page.goto(base)
            v1={**envelope["workspace"],"projects":[envelope["workspace"]["projects"][0]],"selectedId":None}
            v1raw=json.dumps(v1,ensure_ascii=False,separators=(",",":"))
            page.evaluate("([k,v])=>localStorage.setItem(k,v)",[V1,v1raw]);page.reload()
            dialog=choose(page,"Restaurar respaldo v2");confirm(dialog)
            assert dialog.get_by_role("button",name="Restaurar versión seleccionada").is_disabled()
            assert backup(dialog)[V1]==v1raw
            dialog.get_by_role("button",name="Restaurar versión seleccionada").click();page.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
            assert page.evaluate("(k)=>localStorage.getItem(k)",V1)==v1raw and page.evaluate("(k)=>localStorage.getItem(k)",V2)==raw
            # Corrupt v2 raw including an unmatched UTF-16 unit must be backed up losslessly.
            context=browser.new_context(accept_downloads=True);page=context.new_page();page.goto(base)
            page.evaluate("([v1,v2,legacy])=>{localStorage.setItem(v1,legacy);localStorage.setItem(v2,'malformed'+String.fromCharCode(0xd800));}",[V1,V2,v1raw]);page.reload()
            page.get_by_text("Cartera v2 bloqueada",exact=True).wait_for()
            dialog=choose(page,"Restaurar respaldo v2 validado");confirm(dialog)
            original=backup(dialog);assert original[V1]==v1raw and original[V2]=="malformed\ud800"
            dialog.get_by_label("Escribe REEMPLAZAR V2 DAÑADA").fill("REEMPLAZAR")
            assert dialog.get_by_role("button",name="Restaurar versión seleccionada").is_disabled()
            dialog.get_by_label("Escribe REEMPLAZAR V2 DAÑADA").fill("REEMPLAZAR V2 DAÑADA")
            dialog.get_by_role("button",name="Restaurar versión seleccionada").click();page.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
            assert page.evaluate("(k)=>localStorage.getItem(k)",V1)==v1raw and page.evaluate("(k)=>localStorage.getItem(k)",V2)==raw
            # A second tab mutates v2 after corrupt raw backup; CAS rejects stale restore.
            context=browser.new_context(accept_downloads=True);page=context.new_page();page.goto(base)
            page.evaluate("(k)=>localStorage.setItem(k,'invalid old')",V2);page.reload()
            dialog=choose(page,"Restaurar respaldo v2 validado");confirm(dialog);assert backup(dialog)[V2]=="invalid old"
            dialog.get_by_label("Escribe REEMPLAZAR V2 DAÑADA").fill("REEMPLAZAR V2 DAÑADA")
            other=context.new_page();other.goto(base);other.evaluate("(k)=>localStorage.setItem(k,'changed after backup')",V2)
            dialog.get_by_role("button",name="Restaurar versión seleccionada").click()
            dialog.get_by_text("Una clave local cambió durante la restauración; no se sobrescribió.",exact=True).wait_for()
            assert page.evaluate("(k)=>localStorage.getItem(k)",V2)=="changed after backup"
            # Divergent existing v1 cannot be hidden by a selected older/other v2 backup.
            context=browser.new_context(accept_downloads=True);page=context.new_page();page.goto(base)
            page.get_by_role("button",name="Crear primer proyecto").click();form=page.get_by_role("dialog");form.get_by_label("Nombre del proyecto").fill("Otro proyecto");form.get_by_role("button",name="Crear proyecto",exact=True).click()
            dialog=choose(page,"Restaurar respaldo v2");confirm(dialog);backup(dialog)
            prev=page.evaluate("(k)=>localStorage.getItem(k)",V1)
            dialog.get_by_role("button",name="Restaurar versión seleccionada").click()
            dialog.get_by_text("No se sobrescribe ni elimina una historia de proyecto divergente.",exact=True).wait_for()
            assert page.evaluate("(k)=>localStorage.getItem(k)",V2) is None and page.evaluate("(k)=>localStorage.getItem(k)",V1)==prev
            browser.close()
            print("PASS: fresh restore exact v2, existing forward v1 raw preserved, typed corrupt recovery with lossless raw backup, stale cross-tab CAS, divergent v1 rejected, 390px/reload")
    finally:server.shutdown();worker.join(timeout=5)

if __name__=="__main__":run()
