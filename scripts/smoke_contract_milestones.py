"""Live Chromium proof through actual portfolio checklist and milestone tabs."""
import functools,hashlib,http.server,json,os,tempfile,threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]


def run():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        class Handler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                if self.path in ("/","/proyectos"): self.path="/index.html"
                super().do_GET()
            def log_message(self,*args):pass
        server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(ROOT/"frontend"/"build")))
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            with sync_playwright() as p:
                options={"headless":True}
                if os.environ.get("CHROMIUM_PATH"):options["executable_path"]=os.environ["CHROMIUM_PATH"]
                browser=p.chromium.launch(**options);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                page.goto(f"http://127.0.0.1:{server.server_port}/proyectos")
                page.get_by_role("button",name="Crear primer proyecto").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Nombre del proyecto").fill("Tienda demo")
                dialog.get_by_label("Responsable del proyecto").fill("PM");dialog.get_by_role("button",name="Crear proyecto",exact=True).click()
                page.get_by_label("Tu nombre declarado").fill("PM")
                item=page.get_by_role("region",name="Registro de documentos y láminas")
                item.get_by_role("button",name="Editar requisito").click()
                dialog=page.get_by_role("dialog")
                dialog.get_by_label("Responsable del requisito").fill("PM");dialog.get_by_label("Revisión esperada").fill("A")
                dialog.get_by_label("Motivo de edición").fill("Asignación");dialog.get_by_role("button",name="Guardar requisito").click()
                reg=root/"registro.csv";reg.write_text("documento,revision\nregistro,A\n")
                item.get_by_label("Adjuntar evidencia Registro de documentos y láminas").set_input_files(str(reg))
                item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
                item.get_by_role("button",name="Registrar estado").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Nota o justificación").fill("Revisión documental");dialog.get_by_role("button",name="Confirmar registro").click()
                item.get_by_text("Revisado documentalmente",exact=True).wait_for()
                item.get_by_role("button",name="Registrar estado").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Referencia/comprobante de presentación").fill("Transmittal A");dialog.get_by_role("button",name="Confirmar registro").click()
                item.get_by_text("Presentado · declarado",exact=True).wait_for()
                page.get_by_role("button",name="Hitos contractuales").click()
                def fill(label,value):page.get_by_label(label,exact=True).fill(value)
                def select(label,choice):page.get_by_role("combobox",name=label).click();page.get_by_role("option",name=choice,exact=True).click()
                def declare():
                    page.get_by_role("checkbox",name="Declaro esta etapa y su referencia sobre los entregables/versiones vigentes; no es verificación de aceptación por el mandante.").check()
                    page.get_by_role("button",name="Registrar declaración del hito").click()
                fill("Nombre del hito","Hito contractual 1");fill("Fecha contractual declarada","2026-12-30");fill("Referencia contractual explícita","Contrato demo");fill("Responsable que define el hito","PM");fill("Justificación del alcance del hito","Registro exigido")
                page.get_by_role("checkbox",name="Registro de documentos y láminas · A · PM").check()
                page.get_by_role("button",name="Crear hito con alcance y versiones").click()
                page.get_by_text("Hito contractual 1 · detalle",exact=True).wait_for(timeout=10000)
                fill("Responsable que declara","PM");fill("Nota de declaración del hito","Preparado");declare()
                page.get_by_text("#1 · Registro de preparación documental",exact=False).wait_for(timeout=10000)
                select("Etapa del hito","Presentación del hito");fill("Nota de declaración del hito","Envío");fill("Fecha declarada de presentación o respuesta","2026-12-29")
                fill("Mandante / destinatario declarado","Mandante");fill("Referencia de transmittal o acta","Transmittal 1");declare()
                page.get_by_text("#2 · Presentación del hito",exact=False).wait_for(timeout=10000)
                select("Etapa del hito","Decisión externa declarada");fill("Nota de declaración del hito","Respuesta recibida");fill("Fecha declarada de presentación o respuesta","2026-12-30")
                fill("Mandante / destinatario declarado","Mandante");fill("Referencia de transmittal o acta","Acta 1");select("Resultado externo declarado","Aceptado según recibo declarado")
                receipt=root/"acta-demo.txt";receipt.write_text("Recibo sintético para prueba documental.")
                page.get_by_label("Archivo de recibo de hito").set_input_files(str(receipt))
                expected=hashlib.sha256(receipt.read_bytes()).hexdigest()
                page.get_by_text("SHA recibo: "+expected,exact=True).wait_for(timeout=10000);declare()
                page.get_by_text("Aceptación externa declarada vigente",exact=True).wait_for(timeout=10000)
                with page.expect_download() as downloaded:page.get_by_role("button",name="Exportar registro de hitos JSON").click()
                envelope=json.loads(Path(downloaded.value.path()).read_text())
                m=envelope["register"]["milestones"][0];assert len(m["events"])==3 and m["events"][2]["receipt"]["sha256"]==expected
                assert m["events"][2]["receipt"]["source"]=="file_hashed_in_browser" and m["events"][2]["decision"]=="accepted"
                with page.expect_download() as downloaded:page.get_by_role("button",name="Descargar informe de hitos HTML imprimible").click()
                assert "No acredita aceptación externa" in Path(downloaded.value.path()).read_text()
                page.get_by_role("button",name="Checklist y evidencias").click()
                item=page.get_by_role("region",name="Registro de documentos y láminas")
                item.get_by_role("button",name="Editar requisito").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Revisión esperada").fill("B")
                dialog.get_by_label("Motivo de edición").fill("Nueva revisión");dialog.get_by_role("button",name="Guardar requisito").click()
                page.get_by_role("button",name="Hitos contractuales").click()
                page.get_by_text("Referencias anteriores desactualizadas:",exact=False).wait_for(timeout=10000)
                assert page.get_by_text("Aceptación externa declarada vigente",exact=True).count()==0
                assert page.get_by_text("#3 · Decisión externa declarada",exact=False).count()==1
                browser.close()
                print("PASS: contractual milestone, explicit selected item/version, readiness, submission, browser-hashed receipt, declared external decision, JSON/HTML, revision staleness and preserved history")
        finally:server.shutdown();worker.join(timeout=5)


if __name__=="__main__":run()
