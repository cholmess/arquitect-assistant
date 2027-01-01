"""Local Chromium smoke for workspace lifecycle, real SHA and workflow keyboard use."""
import functools
import hashlib
import http.server
import json
import os
import tempfile
import threading
import zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright

BUILD=Path(__file__).resolve().parents[1]/"frontend"/"build"
WORKSPACE=os.environ.get("WORKSPACE_PATH","/proyectos")
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?",1)[0] in (WORKSPACE,"/caso-entrega","/cierre-cambios","/"):
            self.path="/index.html"
        super().do_GET()
    def log_message(self,*args):pass

def run():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(BUILD)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as p,tempfile.TemporaryDirectory() as td:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            page.goto(base+WORKSPACE)
            page.get_by_role("button",name="Crear primer proyecto").wait_for(timeout=15000)
            page.get_by_role("button",name="Crear primer proyecto").focus();page.keyboard.press("Enter")
            dialog=page.get_by_role("dialog")
            dialog.get_by_label("Nombre del proyecto").fill("Proyecto piloto")
            dialog.get_by_label("Código del proyecto").fill("DEMO-01")
            dialog.get_by_label("Responsable del proyecto").fill("Ana")
            dialog.get_by_role("button",name="Crear proyecto",exact=True).click()
            page.get_by_role("heading",name="Proyecto piloto").wait_for()
            page.get_by_label("Tu nombre declarado").fill("Ana")
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            item.get_by_role("button",name="Editar requisito").click()
            dialog=page.get_by_role("dialog")
            dialog.get_by_label("Responsable del requisito").fill("Ana")
            dialog.get_by_label("Rol / función").fill("Coordinadora")
            dialog.get_by_label("Revisión esperada").fill("A")
            dialog.get_by_label("Fecha objetivo del requisito").fill("2027-02-15")
            dialog.get_by_label("Motivo de edición").fill("Asignación de prueba")
            dialog.get_by_role("button",name="Guardar requisito").click()
            f=Path(td)/"registro.csv";f.write_bytes(b"abc")
            item.get_by_label("Adjuntar evidencia Registro de documentos y láminas").set_input_files(str(f))
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for(timeout=10000)
            item.get_by_role("button",name="Registrar estado").click()
            dialog=page.get_by_role("dialog")
            dialog.get_by_label("Nota o justificación").fill("Revisé identidad de documento de prueba")
            dialog.get_by_role("button",name="Confirmar registro").click()
            item.get_by_text("Revisado documentalmente",exact=True).wait_for()
            # Views are derived from the same current checklist evidence.
            page.get_by_role("button",name="Tablero, calendario e informes").click()
            page.get_by_text("Seguimiento documental del proyecto",exact=True).wait_for()
            page.get_by_label("Fecha de corte").fill("2027-02-01")
            with page.expect_download() as report_dl:
                page.get_by_role("button",name="Descargar informe HTML imprimible").click()
            report_text=Path(report_dl.value.path()).read_text()
            assert "Proyecto piloto" in report_text and hashlib.sha256(b"abc").hexdigest() in report_text
            page.get_by_role("tab",name="Kanban").click()
            page.get_by_text("Registro de documentos y láminas",exact=True).wait_for()
            page.get_by_role("tab",name="Calendario").click()
            page.get_by_text("Calendario de hitos y entregables",exact=True).wait_for()
            page.get_by_role("combobox",name="Mostrar calendario").click()
            page.get_by_role("option",name="Todos con fecha").click()
            page.get_by_role("button",name="2027-02-15 · 1 evento").click()
            page.get_by_text("Agenda del 2027-02-15",exact=True).wait_for()
            page.get_by_role("button",name="Checklist y evidencias").click()
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            with page.expect_download() as event:page.get_by_role("button",name="Exportar proyecto JSON").click()
            out=Path(td)/"dossier.json";event.value.save_as(out);envelope=json.loads(out.read_text())
            digest=hashlib.sha256(json.dumps({k:v for k,v in envelope.items() if k!="sha256"},sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
            assert digest==envelope["sha256"]
            saved=next(i for i in envelope["dossier"]["items"] if i["id"]=="register")
            assert saved["evidence"][0]["sha256"]==hashlib.sha256(b"abc").hexdigest()
            assert saved["review"]["revision"]=="A" and saved["status"]=="reviewed"
            page.reload()
            item=page.get_by_role("region",name="Registro de documentos y láminas")
            item.get_by_text("Revisado documentalmente",exact=True).wait_for()
            page.get_by_label("Tu nombre declarado").fill("Ana")
            item.get_by_role("button",name="Editar requisito").click()
            dialog=page.get_by_role("dialog");dialog.get_by_label("Revisión esperada").fill("B")
            dialog.get_by_label("Motivo de edición").fill("Revisión más reciente")
            dialog.get_by_role("button",name="Guardar requisito").click()
            item.get_by_text("Pendiente de recibir",exact=True).wait_for()
            page.get_by_role("button",name="Volver a cartera").click()
            page.get_by_role("heading",name="Cartera de proyectos").wait_for()
            page.get_by_text("Informe de la cartera",exact=True).click()
            with page.expect_download() as portfolio_dl:
                page.get_by_role("button",name="Descargar informe HTML imprimible").click()
            portfolio_text=Path(portfolio_dl.value.path()).read_text()
            assert "Proyecto piloto" in portfolio_text and "Portafolio" in portfolio_text
            assert page.get_by_role("region",name="Proyecto piloto").count()==1
            if os.environ.get("WORKSPACE_SCREENSHOT"):page.screenshot(path=os.environ["WORKSPACE_SCREENSHOT"],full_page=True)
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.get_by_role("region",name="Proyecto piloto").get_by_role("button",name="Abrir proyecto").click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if os.environ.get("WORKSPACE_MOBILE_SCREENSHOT"):page.screenshot(path=os.environ["WORKSPACE_MOBILE_SCREENSHOT"],full_page=True)
            page.get_by_role("button",name="Tablero, calendario e informes").click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.get_by_role("tab",name="Kanban").click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.get_by_role("tab",name="Calendario").click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.goto(base+"/caso-entrega")
            page.get_by_role("heading",name="De un cambio a una entrega revisable").wait_for()
            full=page.get_by_role("radio",name="Cambio y expediente de revisión",exact=False)
            full.focus();page.keyboard.press("ArrowRight")
            assert page.get_by_role("radio",name="Solo evidencia IFC",exact=False).is_checked()
            page.keyboard.press("ArrowLeft");assert full.is_checked()
            check=page.get_by_role("checkbox",name="Tengo el ZIP de cierre documental")
            check.focus();page.keyboard.press("Space");assert check.is_checked()
            page.get_by_text("1 de 3 entregables marcados como preparados (declaración personal)",exact=True).wait_for()
            demo=page.get_by_role("button",name="Abrir archivos e instrucciones del ejemplo")
            demo.focus();page.keyboard.press("Enter")
            packet=page.get_by_role("link",name="Descargar paquete completo del ejemplo");packet.wait_for();packet.focus()
            with page.expect_download() as event:page.keyboard.press("Enter")
            bundle=Path(td)/"pilot.zip";event.value.save_as(bundle)
            with zipfile.ZipFile(bundle) as z:
                names={Path(n).name for n in z.namelist()}
                assert {"closure-config.json","local017-equipos.xlsx","local017-eett.docx","local017-boq.csv","local-017-planos.pdf","local-017-planos.dxf","sheet-register.csv","sheet-bindings.csv","change-sheet-mapping.csv"}<=names
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if os.environ.get("RELEASE_CASE_MOBILE_SCREENSHOT"):page.screenshot(path=os.environ["RELEASE_CASE_MOBILE_SCREENSHOT"],full_page=True)
            # Actual project dispatch, a dedicated partial IFC return guide and navigation
            # cancellation for an unsent manual Cierre draft. No source bytes saved.
            page.goto(base+WORKSPACE)
            dispatcher=page.get_by_role("region",name="Elegir trabajo para este proyecto")
            dispatcher.or_(page.get_by_role("region",name="Proyecto piloto").get_by_role("button",name="Abrir proyecto")).first.wait_for()
            if not dispatcher.is_visible():
                page.get_by_role("region",name="Proyecto piloto").get_by_role("button",name="Abrir proyecto").click()
            dispatcher.get_by_text("Herramientas para este proyecto",exact=True).click()
            dispatcher.wait_for()
            native=dispatcher.get_by_role("button",name="Ver operador IFC parcial y archivos de retorno")
            native.focus();native.press("Enter")
            guide=dispatcher.get_by_role("region",name="Operador dedicado de IFC parcial editable")
            guide.wait_for()
            assert "Proyecto piloto · DEMO-01" in guide.inner_text()
            assert "python -I -B scripts/large_selected_ifc_portal.py --enable-large-selected-local-portal --confirm-dedicated-trusted-linux --port 8766" in guide.inner_text()
            for artifact in ("inventory.json", "declaration.json", "recipe.json", "plan.json", "partial-selected-draft.zip", "receipt.json"):
                assert artifact in guide.inner_text()
            assert "docs/LOCAL_OPERATOR_ADMIN_PREFLIGHT.md" in guide.inner_text()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            guide.get_by_role("button",name="Volver a requisitos y evidencias de este proyecto").click()
            assert page.get_by_role("heading",name="Requisitos y evidencias").evaluate("el=>document.activeElement===el")
            dispatcher.get_by_role("link",name="Ir a cierre de cambios literales").click()
            page.get_by_role("heading",name="Cierra un cambio en todos sus registros").wait_for()
            before=page.evaluate("JSON.stringify(localStorage)")
            fields={"ID de equipo 1":"EQ-04","Campo 1":"catalogo","Valor anterior 1":"VIEJO","Valor aprobado 1":"NUEVO","Unidad 1":"literal"}
            for label,value in fields.items():page.get_by_label(label,exact=True).fill(value)
            page.get_by_text("Borrador manual no enviado:",exact=False).wait_for()
            cartera=page.get_by_role("link",name="Cartera",exact=True)
            dialogs=[]
            def cancel_dialog(d):
                dialogs.append(d.message);d.dismiss()
            page.once("dialog",cancel_dialog)
            cartera.press("Enter")
            assert dialogs and "se perderán los campos" in dialogs[0]
            assert page.url.endswith("/cierre-cambios")
            for label,value in fields.items():assert page.get_by_label(label,exact=True).input_value()==value
            assert page.evaluate("JSON.stringify(localStorage)")==before
            def accept_dialog(d):dialogs.append(d.message);d.accept()
            page.once("dialog",accept_dialog)
            cartera.click()
            page.wait_for_url("**/proyectos")
            assert len(dialogs)==2
            dispatcher.or_(page.get_by_role("region",name="Proyecto piloto").get_by_role("button",name="Abrir proyecto")).first.wait_for()
            if not dispatcher.is_visible():
                page.get_by_role("region",name="Proyecto piloto").get_by_role("button",name="Abrir proyecto").click()
            dispatcher.get_by_text("Herramientas para este proyecto",exact=True).click()
            dispatcher.get_by_role("link",name="Ir a cierre de cambios literales").click()
            page.get_by_role("heading",name="Cierra un cambio en todos sus registros").wait_for()
            for label in fields:assert page.get_by_label(label,exact=True).input_value()==""
            assert page.get_by_text("Borrador manual no enviado:",exact=False).count()==0
            assert page.evaluate("JSON.stringify(localStorage)")==before
            print("PASS: project dispatcher, exact partial operator launcher and returned artifacts, mobile focus, cancel/accept unsent Cierre navigation without storage",flush=True)
            # Separate clean context: disabling local persistence retains the
            # previous stored copy; deletion must describe memory-only scope.
            privacy=browser.new_page(viewport={"width":1440,"height":1000})
            privacy.goto(base+WORKSPACE)
            privacy.get_by_role("button",name="Crear primer proyecto").click()
            dialog=privacy.get_by_role("dialog");dialog.get_by_label("Nombre del proyecto").fill("Proyecto ficticio privado")
            dialog.get_by_role("button",name="Crear proyecto",exact=True).click()
            privacy.get_by_role("heading",name="Proyecto ficticio privado").wait_for()
            saved_raw=privacy.evaluate("JSON.stringify(localStorage)")
            privacy.get_by_role("checkbox",name="Guardar metadatos en este navegador").click()
            privacy.get_by_role("dialog").get_by_role("button",name="Confirmar",exact=True).click()
            privacy.get_by_text("la copia previa guardada no se elimina",exact=False).wait_for()
            privacy.get_by_role("button",name="Eliminar",exact=True).click()
            dialog=privacy.get_by_role("dialog")
            dialog.get_by_text("solo de esta vista en memoria; no modifica la copia guardada previa",exact=False).wait_for()
            dialog.get_by_label("Escribe el nombre exacto para eliminar").fill("Proyecto ficticio privado")
            dialog.get_by_role("button",name="Eliminar solo de esta vista",exact=True).click()
            privacy.get_by_text("Aún no hay proyectos",exact=True).wait_for()
            assert privacy.evaluate("JSON.stringify(localStorage)")==saved_raw
            privacy.reload();privacy.get_by_role("heading",name="Proyecto ficticio privado").wait_for()
            assert privacy.evaluate("JSON.stringify(localStorage)")==saved_raw
            privacy.get_by_role("button",name="Eliminar",exact=True).click()
            dialog=privacy.get_by_role("dialog");dialog.get_by_label("Escribe el nombre exacto para eliminar").fill("Proyecto ficticio privado")
            # Deliberately fail only this synthetic local write; neither old
            # copy nor visible project may change or claim deletion succeeded.
            privacy.evaluate("""()=>{const original=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){throw new Error('synthetic storage failure')}}""")
            dialog.get_by_role("button",name="Eliminar de cartera local",exact=True).click()
            dialog.get_by_text("No se guardó el cambio: la copia local cambió o no pudo guardarse",exact=False).wait_for()
            assert privacy.evaluate("JSON.stringify(localStorage)")==saved_raw
            assert privacy.get_by_text("Aún no hay proyectos",exact=True).count()==0
            dialog.get_by_role("button",name="Cancelar").click()
            privacy.get_by_role("heading",name="Proyecto ficticio privado").wait_for()
            privacy.close()
            print("PASS: memory-only delete discloses exact retained copy, strict persisted failure retains visible and stored project",flush=True)
            browser.close();print("PASS: project lifecycle, exact byte SHA, portable digest, report/portfolio exports, Kanban/calendar, local reload, stale revision, mobile, keyboard, real pilot ZIP")
    finally:
        server.shutdown();thread.join(timeout=5)
if __name__=="__main__":run()
