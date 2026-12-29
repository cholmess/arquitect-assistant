"""Actual Chromium smoke: opt-in v2 local migration, durable journal/CAS and rollback."""
import functools, hashlib, http.server, json, os, tempfile, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
V1="arquitect-assistant:project-workspace:v1"
V2="arquitect-assistant:project-workspace:v2"
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/","/proyectos"): self.path="/index.html"
        super().do_GET()
    def log_message(self,*args): pass

def run():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(ROOT/"frontend"/"build")))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    base=f"http://127.0.0.1:{server.server_port}/proyectos"
    try:
        with sync_playwright() as p,tempfile.TemporaryDirectory() as td:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts)
            context=browser.new_context(viewport={"width":1440,"height":1000},accept_downloads=True)
            page=context.new_page();page.goto(base)
            page.get_by_role("button",name="Crear primer proyecto").click()
            dialog=page.get_by_role("dialog");dialog.get_by_label("Nombre del proyecto").fill("Piloto durable")
            dialog.get_by_role("button",name="Crear proyecto",exact=True).click()
            page.get_by_label("Tu nombre declarado").fill("Ana")
            a="Alcance y requisitos de encargo";b="Registro de documentos y láminas"
            def reviewed(name,data):
                item=page.get_by_role("region",name=name);item.get_by_role("button",name="Editar requisito").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Responsable del requisito").fill("Ana");dialog.get_by_label("Revisión esperada").fill("A");dialog.get_by_label("Motivo de edición").fill("Asignación")
                dialog.get_by_role("button",name="Guardar requisito").click()
                item.get_by_label("Adjuntar evidencia "+name).set_input_files({"name":"evidencia.txt","mimeType":"text/plain","buffer":data})
                item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
                item.get_by_role("button",name="Registrar estado").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Nota o justificación").fill("Cotejado");dialog.get_by_role("button",name="Confirmar registro").click()
                item.get_by_text("Revisado documentalmente",exact=True).wait_for()
            reviewed(a,b"alcance");reviewed(b,b"registro")
            page.get_by_role("button",name="Dependencias",exact=True).click()
            page.get_by_text("Preparación vigente: 0/0 documentos vinculados",exact=True).wait_for()
            def select(label,option):
                page.get_by_role("combobox",name=label).click();page.get_by_role("option",name=option,exact=True).click()
            def graph_actor():
                page.get_by_label("Nombre declarado",exact=True).fill("Ana");page.get_by_label("Justificación de la acción").fill("Cotejo de dependencias")
            select("Entregable dependiente",b+" · register");select("Prerrequisito",a+" · scope");graph_actor()
            page.get_by_role("button",name="Agregar dependencia").click();page.get_by_text("Preparación vigente: 1/2 documentos vinculados",exact=True).wait_for()
            page.get_by_role("button",name="Confirmar dependencias vigentes de "+b).click();page.get_by_text("Preparación vigente: 2/2 documentos vinculados",exact=True).wait_for()
            # Create a legacy session milestone with a unique actual history witness.
            page.get_by_role("button",name="Hitos contractuales").click()
            def fill(label,value):page.get_by_label(label,exact=True).fill(value)
            def declare():
                page.get_by_role("checkbox",name="Declaro esta etapa y su referencia sobre los entregables/versiones vigentes; no es verificación de aceptación por el mandante.").check()
                page.get_by_role("button",name="Registrar declaración del hito").click()
            fill("Nombre del hito","Hito durable");fill("Fecha contractual declarada","2027-03-01");fill("Referencia contractual explícita","Contrato demo");fill("Responsable que define el hito","Ana");fill("Justificación del alcance del hito","Exigido")
            page.get_by_role("checkbox",name=b+" · A · Ana").check();page.get_by_role("button",name="Crear hito con alcance y versiones").click()
            page.get_by_text("Hito durable · detalle",exact=True).wait_for();fill("Responsable que declara","Ana");fill("Nota de declaración del hito","Preparación");declare()
            page.get_by_text("#1 · Registro de preparación documental",exact=False).wait_for()
            legacy_raw=page.evaluate("(k)=>localStorage.getItem(k)",V1)
            assert page.evaluate("(k)=>localStorage.getItem(k)",V2) is None and page.evaluate("!!navigator.locks")
            page.get_by_role("button",name="Activar cartera v2 local").click()
            dialog=page.get_by_role("dialog");dialog.get_by_label("Nombre declarado para migración").fill("Ana")
            dialog.get_by_role("button",name="Preparar migración y respaldo").click()
            dialog.get_by_text("1 proyectos y 1 registros de extensión preparados.",exact=True).wait_for(timeout=15000)
            with page.expect_download() as event:dialog.get_by_role("button",name="Descargar respaldo completo v1 y sesión").click()
            backup=json.loads(Path(event.value.path()).read_text());assert len(backup["graphs"])==1 and len(backup["milestones"])==1 and backup["base"]["workspace"]==json.loads(legacy_raw)
            dialog.get_by_role("checkbox",name="Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.").check()
            dialog.get_by_role("button",name="Activar v2 sin modificar v1").click()
            page.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for(timeout=15000)
            assert page.evaluate("(k)=>localStorage.getItem(k)",V1)==legacy_raw
            page.get_by_role("button",name="Dependencias",exact=True).click();page.get_by_text("Preparación vigente: 1/2 documentos vinculados",exact=True).wait_for()
            graph_actor();page.get_by_role("button",name="Confirmar dependencias vigentes de "+b).click();page.get_by_text("Preparación vigente: 2/2 documentos vinculados",exact=True).wait_for()
            page.get_by_role("button",name="Hitos contractuales").click()
            page.get_by_text("Preparación registrada vigente: sí",exact=False).wait_for()
            # Submit actual checklist item in v2, then record milestone submission and decision.
            page.get_by_role("button",name="Checklist y evidencias").click();page.get_by_label("Tu nombre declarado").fill("Ana")
            item=page.get_by_role("region",name=b);item.get_by_role("button",name="Registrar estado").click()
            dialog=page.get_by_role("dialog");dialog.get_by_label("Referencia/comprobante de presentación").fill("Ingreso");dialog.get_by_role("button",name="Confirmar registro").click()
            item.get_by_text("Presentado · declarado",exact=True).wait_for()
            page.get_by_role("button",name="Hitos contractuales").click()
            page.get_by_role("button",name="Ver hito").click();select("Etapa del hito","Presentación del hito")
            fill("Responsable que declara","Ana");fill("Nota de declaración del hito","Envío");fill("Fecha declarada de presentación o respuesta","2026-12-29");fill("Mandante / destinatario declarado","Mandante");fill("Referencia de transmittal o acta","Ingreso");declare()
            page.get_by_text("#2 · Presentación del hito",exact=False).wait_for(timeout=15000)
            select("Etapa del hito","Decisión externa declarada");fill("Nota de declaración del hito","Recepción");fill("Fecha declarada de presentación o respuesta","2026-12-30");fill("Mandante / destinatario declarado","Mandante");fill("Referencia de transmittal o acta","Acta");select("Resultado externo declarado","Aceptado según recibo declarado");fill("O SHA-256 de recibo declarado","b"*64);declare()
            page.get_by_text("Aceptación externa declarada vigente",exact=True).wait_for(timeout=15000)
            page.reload();page.get_by_role("button",name="Hitos contractuales").click();page.get_by_text("Aceptación externa declarada vigente",exact=True).wait_for(timeout=15000)
            # Two actual tabs: v2 storage event makes stale tab read-only.
            stale=context.new_page();stale.goto(base);stale.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
            page.get_by_role("button",name="Checklist y evidencias").click();page.get_by_label("Tu nombre declarado").fill("Ana")
            item=page.get_by_role("region",name=a);item.get_by_label("Adjuntar evidencia "+a).set_input_files({"name":"nuevo.txt","mimeType":"text/plain","buffer":b"alcance cambiado"})
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for();stale.get_by_text("Conflicto: sólo lectura",exact=True).wait_for()
            assert stale.get_by_role("button",name="Nuevo proyecto").is_disabled()
            page.get_by_role("button",name="Dependencias",exact=True).click();page.get_by_text("Preparación vigente: 0/2 documentos vinculados",exact=True).wait_for()
            page.set_viewport_size({"width":390,"height":844});assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            with page.expect_download() as event:page.get_by_role("button",name="Exportar cartera v2 JSON").click()
            raw=Path(event.value.path()).read_text();envelope=json.loads(raw);body={k:v for k,v in envelope.items() if k!="sha256"}
            assert hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()==envelope["sha256"]
            assert len(body["extensions"][0]["events"])>=5 and page.evaluate("(k)=>localStorage.getItem(k)",V1)==legacy_raw
            page.get_by_role("button",name="Exportar base v1 (rollback)").click()
            with page.expect_download() as event:page.get_by_role("button",name="Descargar base v1 sin extensiones").click()
            assert json.loads(Path(event.value.path()).read_text())["workspace"]==body["workspace"]
            # Legacy v1 writes from another browser tab surface warning but never merge.
            stale.evaluate("([k,raw])=>localStorage.setItem(k,raw+' ')",[V1,legacy_raw]);page.get_by_text("Otra pestaña cambió la copia histórica v1.",exact=False).wait_for()
            # Typed deletion prunes extension atomically.
            page.get_by_role("button",name="Eliminar",exact=True).click();dialog=page.get_by_role("dialog");dialog.get_by_label("Escribe el nombre exacto para eliminar").fill("Piloto durable");dialog.get_by_role("button",name="Eliminar definitivamente").click()
            page.get_by_role("heading",name="Cartera de proyectos").wait_for()
            saved=json.loads(page.evaluate("(k)=>localStorage.getItem(k)",V2));assert saved["workspace"]["projects"]==[] and saved["extensions"]==[]
            # Bad stored v2 is blocked, never auto-fallback to a valid v1.
            broken=browser.new_context();bp=broken.new_page();bp.goto(base)
            bp.evaluate("([v1,v2,raw])=>{localStorage.setItem(v1,raw);localStorage.setItem(v2,'malformed')}",[V1,V2,legacy_raw]);bp.reload()
            bp.get_by_text("Cartera v2 bloqueada",exact=True).wait_for();assert bp.evaluate("(k)=>localStorage.getItem(k)",V1)==legacy_raw
            browser.close()
            print("PASS: explicit v2 migration/backup, retained exact v1, durable graph and milestone stages/reload, actual cross-tab stale CAS, old-v1 warning, evidence staleness, mobile, rollback export, typed deletion, corrupt v2 fail-closed")
    finally:server.shutdown();worker.join(timeout=5)

if __name__=="__main__":run()
