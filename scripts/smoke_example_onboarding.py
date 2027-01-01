"""Actual browser fetch/hash of the pinned local synthetic portfolio sample."""
import functools
import hashlib
import http.server
import os
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/"frontend"/"build"
ASSETS=ROOT/"frontend"/"public"/"examples"/"retail-mep-pilot"
KEY="arquitect-assistant:project-workspace:v1"

class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?",1)[0] in ("/proyectos","/"):self.path="/index.html"
        super().do_GET()
    def log_message(self,*args):pass

def run():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(BUILD)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    url=f"http://127.0.0.1:{server.server_port}/proyectos"
    try:
        with sync_playwright() as p:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts)
            page=browser.new_page(viewport={"width":1440,"height":1000})
            fetched=[]
            page.on("request",lambda r:fetched.append(r.url) if "/examples/retail-mep-pilot/" in r.url else None)
            page.goto(url)
            page.get_by_role("button",name="Crear proyecto de ejemplo").wait_for()
            assert not fetched
            page.get_by_role("checkbox",name="Adjuntar también los seis archivos sintéticos incluidos (hash de bytes)").check()
            page.get_by_role("button",name="Crear proyecto de ejemplo").click()
            page.get_by_role("heading",name="DEMO · Local 017 retail MEP (sintético)").wait_for(timeout=15000)
            w=page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
            assert len(w["projects"])==1
            d=w["projects"][0];e=[v for item in d["items"] for v in item["evidence"]]
            assert len(e)==6 and len(fetched)==6
            for v in e:
                assert v["sha256"]==hashlib.sha256((ASSETS/v["name"]).read_bytes()).hexdigest()
                assert set(v)=={"name","sha256","bytes","mime","revision","at"}
            assert all(i["status"] in ("received","missing") and i["review"] is None and i["submission"] is None for i in d["items"])
            page.reload()
            page.get_by_role("heading",name="DEMO · Local 017 retail MEP (sintético)").wait_for()
            page.get_by_role("button",name="Volver a cartera").click()
            page.get_by_role("region",name="DEMO · Local 017 retail MEP (sintético)").wait_for()
            assert page.get_by_role("button",name="Crear proyecto de ejemplo").count()==0
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if os.environ.get("ONBOARD_SCREENSHOT"):page.screenshot(path=os.environ["ONBOARD_SCREENSHOT"],full_page=True)
            bad=browser.new_page()
            original=(ASSETS/"local017-eett.docx").read_bytes()
            altered=bytes([original[0]^1])+original[1:]
            bad.route("**/local017-eett.docx",lambda route:route.fulfill(status=200,body=altered,content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"))
            bad.goto(url)
            bad.get_by_role("checkbox",name="Adjuntar también los seis archivos sintéticos incluidos (hash de bytes)").check()
            bad.get_by_role("button",name="Crear proyecto de ejemplo").click()
            bad.get_by_text("Hash inesperado del ejemplo local017-eett.docx. No se adjuntó evidencia.",exact=True).wait_for(timeout=15000)
            assert bad.evaluate(f"localStorage.getItem('{KEY}')") is None
            assert bad.get_by_text("Aún no hay proyectos",exact=True).count()==1
            browser.close();print("PASS: six real local asset fetches pinned SHA, received-only metadata, reload/duplicate guard, corruption atomic failure, mobile")
    finally:
        server.shutdown();thread.join(timeout=5)
if __name__=="__main__":run()
