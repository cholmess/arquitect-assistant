"""Actual opt-in SPA + main ASGI API on direct loopback. No external traffic."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time

from playwright.sync_api import sync_playwright
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/"frontend/build"
V1="arquitect-assistant:project-workspace:v1"
V2="arquitect-assistant:project-workspace:v2"


def run():
    assert (BUILD/"index.html").is_file()
    os.environ["ARCHITECT_PLUS_ENABLED"]="true"
    sys.path.insert(0,str(ROOT/"backend"))
    from main import app
    for path in ("/plus","/proyectos","/caso-entrega"):
        app.add_api_route(path,lambda:FileResponse(BUILD/"index.html"),methods=["GET"],include_in_schema=False)
    app.mount("/",StaticFiles(directory=BUILD),name="smoke-spa")
    sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen(128)
    base=f"http://127.0.0.1:{sock.getsockname()[1]}"
    server=uvicorn.Server(uvicorn.Config(app,log_level="error",proxy_headers=False,access_log=False))
    worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);worker.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts)
            context=browser.new_context(viewport={"width":1280,"height":900},accept_downloads=True)
            context.add_cookies([{"url":base,"name":"unrelated_local_cookie","value":"must_not_be_sent_to_plus"}])
            external=[];requests=[];errors=[]
            def guard(route):
                if not route.request.url.startswith(base+"/"):
                    external.append(route.request.url);route.abort()
                else:route.continue_()
            context.route("**/*",guard)
            page=context.new_page()
            page.on("pageerror",lambda e:errors.append(str(e)))
            def record(req):
                if "/api/v1/plus-feasibility/" in req.url:
                    requests.append((req.url,req.all_headers(),req.post_data))
            page.on("request",record)
            page.goto(base+"/plus")
            page.get_by_role("heading",name="Hipótesis de terreno y viabilidad inicial").wait_for(timeout=15000)
            assert requests==[]
            # Real public aggregate comes only from explicit click, not from the site or ranking.
            page.get_by_role("button",name="Ver contexto público INE").click()
            page.get_by_text("Santiago: 438.856 residentes censados (2024)",exact=True).wait_for()
            assert len(requests)==1 and requests[-1][0].endswith("/context")
            # Synthetic shortlist: explicit compare, then copy only declared site (not invented dimensions/price).
            page.get_by_role("button",name="Cargar 3 ejemplos sintéticos (reemplaza la selección)").click()
            page.get_by_role("button",name="Cargar ejemplo ficticio").click()
            assert page.get_by_label("Ancho del rectángulo supuesto (m)").input_value()!="";assert len(requests)==1
            page.get_by_role("button",name="Comparar candidatos declarados").click()
            page.get_by_text("Resultado en el orden original (sin ranking)").wait_for()
            assert page.get_by_role("button",name="Evaluar escenario de este sitio").count()==2
            page.get_by_role("button",name="Evaluar escenario de este sitio").first.click()
            assert page.get_by_label("Nombre del escenario").input_value()=="Terreno ficticio A"
            assert page.get_by_label("Ancho del rectángulo supuesto (m)").input_value()==""
            assert page.get_by_label("Costo terreno supuesto (CLP total) · 1").input_value()==""
            assert page.get_by_role("button",name="Consultar referencia de Metro").is_disabled()
            # Explicit declared coordinate reference, no auto request or current-access claim.
            page.get_by_label("Origen de los datos").select_option("operator_declared")
            page.get_by_label("Latitud (opcional)").fill("-33.425")
            page.get_by_label("Longitud (opcional)").fill("-70.61")
            assert len(requests)==2
            page.get_by_role("button",name="Consultar referencia de Metro").click()
            region=page.get_by_role("region",name="Referencia territorial verificada contra la muestra")
            region.get_by_text("Pedro de Valdivia",exact=True).wait_for()
            assert region.get_by_text("Los Leones",exact=True).count()==1
            page.get_by_label("Latitud (opcional)").fill("-33.5")
            assert region.count()==0
            page.get_by_role("button",name="Consultar referencia de Metro").click()
            page.get_by_text("Fuera de la muestra · sin referencias",exact=True).wait_for()
            assert len(requests)==4
            # Fictitious scenario on actual Python evaluator, exact download, manual project only.
            def evaluate_project(name=None):
                page.get_by_role("button",name="Cargar ejemplo ficticio").click()
                if name:page.get_by_label("Nombre del escenario").fill(name)
                with page.expect_response(lambda r:r.url.endswith("/api/v1/plus-feasibility/evaluate")) as event:
                    page.get_by_role("button",name="Evaluar supuestos declarados").click()
                response=event.value;raw=response.body();report=json.loads(raw);digest=hashlib.sha256(raw).hexdigest()
                assert response.status==200 and digest==response.headers["x-plus-report-sha256"]
                assert report["status"]=="scenario_ready" and report["professional_approval"] is False
                result=page.get_by_role("region",name="Resultado del escenario")
                result.get_by_role("img",name="Rectángulos conceptuales de terreno, retiros y huella, sin georreferenciación").wait_for()
                result.get_by_role("img",name="Volumen rectangular conceptual de 2 pisos y 8 metros de altura").wait_for()
                with page.expect_download() as dl:result.get_by_role("button",name="Descargar informe JSON exacto").click()
                assert Path(dl.value.path()).read_bytes()==raw
                reference=page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])
                result.get_by_role("button",name="Preparar proyecto").click()
                banner=page.get_by_role("region",name="Borrador experimental Plus")
                banner.wait_for()
                assert page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])==reference
                banner.get_by_role("button",name="Abrir formulario de nuevo proyecto Plus").click()
                dialog=page.get_by_role("dialog")
                assert dialog.get_by_label("Nombre del proyecto").input_value()==report["site"]["label"]
                assert page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])==reference
                dialog.get_by_role("button",name="Crear proyecto",exact=True).click()
                page.get_by_role("heading",name=report["site"]["label"],exact=True).wait_for()
                page.get_by_role("region",name="Informe de factibilidad experimental · por revisar").wait_for()
                with page.expect_download() as dl:page.get_by_role("button",name="Exportar proyecto JSON",exact=True).click()
                export=json.loads(Path(dl.value.path()).read_bytes())["dossier"]
                item=next(i for i in export["items"] if i["title"]=="Informe de factibilidad experimental · por revisar")
                assert item["status"]=="missing" and item["evidence"]==[] and item["review"] is None and item["submission"] is None
                assert digest in item["description"] and "Ejemplo ficticio" in item["description"] and all(i["status"]=="missing" for i in export["items"])
                assert not page.get_by_role("region",name="Borrador experimental Plus").count()
                return digest
            first=evaluate_project()
            # Real UI migration then a second Plus project via durable local workspace.
            legacy=page.evaluate("(k)=>localStorage.getItem(k)",V1)
            assert legacy and page.evaluate("(k)=>localStorage.getItem(k)",V2) is None
            page.get_by_role("button",name="Activar cartera v2 local").click()
            dialog=page.get_by_role("dialog")
            dialog.get_by_label("Nombre declarado para migración").fill("Operador ficticio")
            dialog.get_by_role("button",name="Preparar migración y respaldo").click()
            with page.expect_download() as event:dialog.get_by_role("button",name="Descargar respaldo completo v1 y sesión").click()
            assert Path(event.value.path()).stat().st_size>0
            dialog.get_by_role("checkbox",name="Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.").check()
            dialog.get_by_role("button",name="Activar v2 sin modificar v1").click()
            page.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for(timeout=15000)
            page.get_by_role("link",name="Plus experimental").click()
            second=evaluate_project("Segundo escenario ficticio")
            assert first!=second and page.evaluate("(k)=>localStorage.getItem(k)",V1)==legacy
            v2=json.loads(page.evaluate("(k)=>localStorage.getItem(k)",V2))
            assert len(v2["workspace"]["projects"])==2
            assert all("cookie" not in h and "referer" not in h for _,h,_ in requests),requests
            assert len(requests)==6 and not external and not errors,(requests,external,errors)
            page.set_viewport_size({"width":390,"height":844})
            page.get_by_role("link",name="Plus experimental").click()
            page.get_by_role("heading",name="Hipótesis de terreno y viabilidad inicial").wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            browser.close()
            print("PASS real Plus main API + browser: context/candidate/transit, two exact reports and manual v1/v2 missing-only projects, no cookies/referrer/external requests; mobile.")
    finally:
        server.should_exit=True;worker.join(10);sock.close()
        assert not worker.is_alive()


if __name__=="__main__":run()
