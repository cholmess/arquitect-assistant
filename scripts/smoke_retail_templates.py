"""Local Chromium production-build smoke: retail legal-route declaration and legacy workspace replay.
All identities, projects and references are synthetic. No authority or production requests.
"""
import functools
import hashlib
import http.server
import json
import os
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

BUILD=Path(__file__).resolve().parents[1]/"frontend"/"build"
ROUTE="cl_retail_exempt_5121"
CHECK="Confirmo que el profesional indicado determinó este alcance o trámite para este proyecto."

class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?",1)[0] in ("/proyectos","/"):
            self.path="/index.html"
        super().do_GET()
    def log_message(self,*args):pass

def download_json(page,label,path):
    with page.expect_download() as event:page.get_by_role("button",name=label,exact=True).click()
    event.value.save_as(path)
    data=json.loads(path.read_text(encoding="utf-8"))
    digest=hashlib.sha256(json.dumps({k:v for k,v in data.items() if k!="sha256"},sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    assert digest==data["sha256"],"Portable JSON hash does not match"
    return data

def create_generic(page):
    page.get_by_role("button",name="Crear primer proyecto").wait_for(timeout=15000)
    page.get_by_role("button",name="Crear primer proyecto").click()
    dialog=page.get_by_role("dialog")
    dialog.get_by_label("Nombre del proyecto").fill("Cartera genérica DEMO")
    assert dialog.get_by_label("Plantilla documental inicial").input_value()=="technical_delivery"
    assert dialog.get_by_label(CHECK).count()==0
    dialog.get_by_role("button",name="Crear proyecto",exact=True).click()
    page.get_by_role("heading",name="Cartera genérica DEMO").wait_for()
    page.get_by_role("region",name="Registro de documentos y láminas").get_by_text("Pendiente de recibir",exact=True).wait_for()

def create_retail(page):
    page.get_by_role("button",name="Volver a cartera").click()
    page.get_by_role("button",name="Nuevo proyecto",exact=True).click()
    dialog=page.get_by_role("dialog")
    dialog.get_by_label("Nombre del proyecto").fill("Local DEMO inicial")
    dialog.get_by_label("Código del proyecto").fill("RET-DEMO-01")
    template=dialog.get_by_label("Plantilla documental inicial")
    template.select_option(ROUTE)
    submit=dialog.get_by_role("button",name="Crear proyecto",exact=True)
    assert submit.is_disabled()
    dialog.get_by_text("Esta es una plantilla documental orientativa",exact=False).wait_for()
    dialog.get_by_label("Profesional que confirmó el alcance o trámite").fill("Arquitecta DEMO")
    dialog.get_by_label("Referencia y fundamento de confirmación").fill("Referencia DEMO: alcance 5.1.2(1), revisión 2026-12-29")
    actor=dialog.get_by_label("Nombre declarado de quien registra")
    actor.fill("Coordinador DEMO")
    assert submit.is_disabled()
    confirmation=dialog.get_by_role("checkbox",name=CHECK)
    confirmation.focus();page.keyboard.press("Space")
    assert confirmation.is_checked() and submit.is_enabled()
    # Editing project identity or declared registrar invalidates this draft confirmation.
    dialog.get_by_label("Nombre del proyecto").fill("Local DEMO confirmado")
    assert not confirmation.is_checked() and submit.is_disabled()
    confirmation.check();assert submit.is_enabled()
    dialog.get_by_label("Código del proyecto").fill("RET-DEMO-02")
    assert not confirmation.is_checked() and submit.is_disabled()
    confirmation.check();actor.fill("Registrador DEMO")
    assert not confirmation.is_checked() and submit.is_disabled()
    confirmation.check();assert submit.is_enabled()
    submit.click()
    page.get_by_role("heading",name="Local DEMO confirmado").wait_for()
    statement=page.get_by_text("Alcance/ruta declarada al crear:",exact=False)
    assert "Arquitecta DEMO" in statement.inner_text() and "Registrador DEMO" in statement.inner_text()
    assert "No autentica ni certifica cumplimiento" in statement.inner_text()
    page.get_by_role("region",name="Planos del proyecto",exact=True).get_by_text("Pendiente de recibir",exact=True).wait_for()
    page.get_by_role("region",name="Planos y constancias de instalaciones",exact=True).get_by_text("Aplicabilidad por confirmar",exact=True).wait_for()

def assert_retail(dossier):
    assert dossier["project"]["template"]==ROUTE
    creation=dossier["history"][0]
    assert creation["actor"]=="Registrador DEMO"
    assert creation["details"]["data"]["name"]=="Local DEMO confirmado"
    assert creation["details"]["data"]["code"]=="RET-DEMO-02"
    assert creation["details"]["data"]["routeConfirmation"]=={"confirmed":True,"professional":"Arquitecta DEMO","reference":"Referencia DEMO: alcance 5.1.2(1), revisión 2026-12-29"}
    assert "routeConfirmation" not in dossier["project"]
    assert len(dossier["items"])==9 and len({r["id"] for r in dossier["items"]})==9
    assert all(r["status"]=="missing" and not r["evidence"] and r["review"] is None and r["submission"] is None and r["applicabilityDecision"] is None for r in dossier["items"])
    assert sum(r["applicability"]=="conditional" for r in dossier["items"])==4

def run():
    assert (BUILD/"index.html").is_file(),"Build frontend first: npm run build"
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(BUILD)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f"http://127.0.0.1:{server.server_port}/proyectos"
    try:
        with sync_playwright() as p,tempfile.TemporaryDirectory() as td:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts)
            page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(base)
            create_generic(page)
            create_retail(page)
            dossier_path=Path(td)/"retail-dossier.json"
            original=download_json(page,"Exportar proyecto JSON",dossier_path)
            assert original["schema"]=="project-dossier/v1"
            assert_retail(original["dossier"])
            page.reload()
            page.get_by_role("heading",name="Local DEMO confirmado").wait_for()
            assert page.get_by_text("Alcance/ruta declarada al crear:",exact=False).count()==1
            # History preserves the original identity even after permitted project edits.
            page.get_by_label("Tu nombre declarado").fill("Registrador DEMO")
            page.get_by_role("button",name="Editar proyecto",exact=True).click()
            dialog=page.get_by_role("dialog")
            assert dialog.get_by_label("Plantilla documental inicial").is_disabled()
            dialog.get_by_label("Nombre del proyecto").fill("Local DEMO editado")
            dialog.get_by_label("Código del proyecto").fill("RET-DEMO-03")
            dialog.get_by_label("Motivo de edición del proyecto").fill("Corrección sintética de etiqueta")
            dialog.get_by_role("button",name="Guardar proyecto",exact=True).click()
            page.get_by_role("heading",name="Local DEMO editado").wait_for()
            historical=page.get_by_text("Alcance/ruta declarada al crear:",exact=False)
            assert "Local DEMO confirmado" in historical.inner_text() and "RET-DEMO-02" in historical.inner_text()
            assert "El nombre/código cambió desde la declaración inicial" in historical.inner_text()
            modified_path=Path(td)/"retail-edited.json"
            modified=download_json(page,"Exportar proyecto JSON",modified_path)
            assert_retail(modified["dossier"])
            assert modified["dossier"]["history"][0]==original["dossier"]["history"][0]
            assert modified["dossier"]["history"][-1]["type"]=="project_edited"
            # Clean independent browser context verifies portable import and exact replay.
            imported=browser.new_page(viewport={"width":1200,"height":900},accept_downloads=True)
            imported.on("pageerror",lambda e:errors.append(str(e)));imported.goto(base)
            imported.get_by_role("button",name="Crear primer proyecto").wait_for(timeout=15000)
            imported.get_by_label("Importar proyecto o cartera").set_input_files(str(modified_path))
            confirmation=imported.get_by_role("dialog")
            confirmation.get_by_role("button",name="Confirmar",exact=True).click()
            imported.get_by_role("heading",name="Local DEMO editado").wait_for()
            imported.get_by_text("El nombre/código cambió desde la declaración inicial",exact=False).wait_for()
            replay=download_json(imported,"Exportar proyecto JSON",Path(td)/"retail-replayed.json")
            assert replay==modified,"Exact v1 import/export replay differs"
            # Generic project remains intact alongside the retail one in the original portfolio.
            page.get_by_role("button",name="Volver a cartera").click()
            page.get_by_role("heading",name="Cartera de proyectos").wait_for()
            portfolio=download_json(page,"Exportar cartera JSON",Path(td)/"portfolio.json")
            assert portfolio["schema"]=="project-workspace/v1"
            assert len(portfolio["workspace"]["projects"])==2
            generic=next(x for x in portfolio["workspace"]["projects"] if x["project"]["template"]=="technical_delivery")
            assert "routeConfirmation" not in generic["history"][0]["details"]["data"]
            assert all(r["status"]=="missing" for r in generic["items"])
            # Same portfolio accepted in a third clean context, preserving legacy and retail records.
            restored=browser.new_page(viewport={"width":1200,"height":900},accept_downloads=True)
            restored.on("pageerror",lambda e:errors.append(str(e)));restored.goto(base)
            restored.get_by_role("button",name="Crear primer proyecto").wait_for(timeout=15000)
            restored.get_by_label("Importar proyecto o cartera").set_input_files(str(Path(td)/"portfolio.json"))
            restored.get_by_role("dialog").get_by_role("button",name="Confirmar",exact=True).click()
            restored.get_by_role("region",name="Local DEMO editado",exact=True).wait_for()
            restored.get_by_role("region",name="Cartera genérica DEMO",exact=True).wait_for()
            replay_portfolio=download_json(restored,"Exportar cartera JSON",Path(td)/"portfolio-replayed.json")
            assert replay_portfolio["workspace"]==portfolio["workspace"]
            assert not errors,errors
            browser.close()
            print("PASS: generic + exempt retail creation, explicit route confirmation/reset, 9 pending rows/4 conditional, historical project identity, edited JSON hash and exact independent v1 dossier/portfolio replay, no page errors")
    finally:
        server.shutdown();thread.join(timeout=5)

if __name__=="__main__":run()
