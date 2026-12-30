"""Actual Chromium coverage for project-scoped session dependency graph."""
import functools, hashlib, http.server, json, os, tempfile, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/","/proyectos"): self.path="/index.html"
        super().do_GET()
    def log_message(self,*args): pass

def run():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(ROOT/"frontend"/"build")))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    try:
        with sync_playwright() as p,tempfile.TemporaryDirectory() as temp:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"): opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            page.goto(f"http://127.0.0.1:{server.server_port}/proyectos")
            def create(name,first=False):
                page.get_by_role("button",name="Crear primer proyecto" if first else "Nuevo proyecto").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Nombre del proyecto").fill(name)
                dialog.get_by_role("button",name="Crear proyecto",exact=True).click()
                page.get_by_role("heading",name=name,exact=True).wait_for()
            create("Proyecto dependencias A",True)
            page.get_by_label("Tu nombre declarado").fill("Ana")
            a="Alcance y requisitos de encargo";b="Registro de documentos y láminas"
            for name,data in [(a,b"alcance-A"),(b,b"registro-A")]:
                item=page.get_by_role("region",name=name)
                item.get_by_role("button",name="Editar requisito").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Responsable del requisito").fill("Ana")
                dialog.get_by_label("Revisión esperada").fill("A");dialog.get_by_label("Motivo de edición").fill("Asignación documental")
                dialog.get_by_role("button",name="Guardar requisito").click()
                item.get_by_label("Adjuntar evidencia "+name).set_input_files({"name":"evidencia.txt","mimeType":"text/plain","buffer":data})
                item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
                item.get_by_role("button",name="Registrar estado").click()
                dialog=page.get_by_role("dialog");dialog.get_by_label("Nota o justificación").fill("Revisado documentalmente")
                dialog.get_by_role("button",name="Confirmar registro").click()
                item.get_by_text("Revisado documentalmente",exact=True).wait_for()
            page.get_by_role("button",name="Dependencias",exact=True).click()
            page.get_by_text("Preparación vigente: 0/0 documentos vinculados",exact=True).wait_for()
            def select(label,option):
                page.get_by_role("combobox",name=label).click()
                page.get_by_role("option",name=option,exact=True).click()
            select("Entregable dependiente",b+" · register");select("Prerrequisito",a+" · scope")
            page.get_by_label("Nombre declarado",exact=True).fill("Ana")
            page.get_by_label("Justificación de la acción").fill("El registro depende del alcance")
            page.get_by_role("button",name="Agregar dependencia").click()
            page.get_by_text("Preparación vigente: 1/2 documentos vinculados",exact=True).wait_for()
            page.get_by_role("button",name="Confirmar dependencias vigentes de "+b).click()
            page.get_by_text("Preparación vigente: 2/2 documentos vinculados",exact=True).wait_for()
            graph=Path(temp)/"dependencias.json"
            with page.expect_download() as event: page.get_by_role("button",name="Exportar grafo JSON").click()
            event.value.save_as(graph)
            envelope=json.loads(graph.read_text())
            digest=hashlib.sha256(json.dumps(envelope["graph"],sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
            assert digest==envelope["sha256"] and len(envelope["graph"]["edges"])==1 and len(envelope["graph"]["confirmations"])==1
            # Switch tabs and projects; graph retained in session but independent across projects.
            page.get_by_role("button",name="Volver a cartera").click()
            create("Proyecto dependencias B")
            page.get_by_role("button",name="Dependencias",exact=True).click()
            page.get_by_text("Preparación vigente: 0/0 documentos vinculados",exact=True).wait_for()
            page.get_by_role("button",name="Volver a cartera").click()
            page.get_by_role("region",name="Proyecto dependencias A").get_by_role("button",name="Abrir proyecto").click()
            page.get_by_role("button",name="Dependencias",exact=True).click()
            page.get_by_text("Preparación vigente: 2/2 documentos vinculados",exact=True).wait_for()
            # A browser reload does NOT retain the graph. Exported graph imports exactly.
            page.reload();page.get_by_role("button",name="Dependencias",exact=True).click()
            page.get_by_text("Preparación vigente: 0/0 documentos vinculados",exact=True).wait_for()
            page.get_by_label("Importar grafo JSON",exact=True).set_input_files(str(graph))
            page.get_by_text("Preparación vigente: 2/2 documentos vinculados",exact=True).wait_for()
            # Actual new source bytes on prerequisite invalidate its review and downstream readiness.
            page.get_by_role("button",name="Checklist y evidencias").click()
            page.get_by_label("Tu nombre declarado").fill("Ana")
            item=page.get_by_role("region",name=a)
            item.get_by_label("Adjuntar evidencia "+a).set_input_files({"name":"alcance-nuevo.txt","mimeType":"text/plain","buffer":b"nuevo alcance"})
            item.get_by_text("Recibido · sin revisar",exact=True).wait_for()
            page.get_by_role("region",name=b).get_by_text("Revisado documentalmente",exact=True).wait_for()
            page.get_by_role("button",name="Dependencias",exact=True).click()
            page.get_by_text("Preparación vigente: 0/2 documentos vinculados",exact=True).wait_for()
            page.get_by_text("Confirmación histórica / desactualizada",exact=False).wait_for()
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if os.environ.get("DEPENDENCIES_SCREENSHOT"): page.screenshot(path=os.environ["DEPENDENCIES_SCREENSHOT"],full_page=True)
            # Export actual dossier and confirm graph not stored or embedded; typed deletion + reimport same ID prunes it.
            page.get_by_role("button",name="Checklist y evidencias").click()
            dossier=Path(temp)/"project.json"
            with page.expect_download() as event:page.get_by_role("button",name="Exportar proyecto JSON").click()
            event.value.save_as(dossier)
            saved=json.loads(dossier.read_text())["dossier"]
            assert "dependencies" not in saved and "graph" not in saved
            assert next(i for i in saved["items"] if i["id"]=="register")["status"]=="reviewed"
            assert all("dossier-dependencies/v1" not in v for v in page.evaluate("Object.values(localStorage)"))
            page.get_by_role("button",name="Eliminar",exact=True).click()
            dialog=page.get_by_role("dialog");dialog.get_by_label("Escribe el nombre exacto para eliminar").fill("Proyecto dependencias A")
            dialog.get_by_role("button",name="Eliminar de cartera local").click()
            page.get_by_role("heading",name="Cartera de proyectos").wait_for()
            page.get_by_label("Importar proyecto o cartera").set_input_files(str(dossier))
            page.get_by_role("dialog").get_by_role("button",name="Confirmar",exact=True).click()
            page.get_by_role("button",name="Dependencias",exact=True).click()
            page.get_by_text("Preparación vigente: 0/0 documentos vinculados",exact=True).wait_for()
            browser.close()
            print("PASS: actual dependency graph, exact JSON, project scope/session, reload/import, new evidence revokes downstream without checklist mutation, mobile, deletion/reimport prunes session")
    finally: server.shutdown();worker.join(timeout=5)

if __name__=="__main__":run()
