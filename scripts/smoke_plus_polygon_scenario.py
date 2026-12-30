"""Actual optional polygon UI + loopback Python evaluator, no outside traffic."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
import uvicorn

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/"frontend/build"


def run():
    assert (BUILD/"index.html").is_file(), "Build the integrated opt-in Plus SPA first."
    os.environ["ARCHITECT_PLUS_ENABLED"]="true"
    sys.path.insert(0,str(ROOT/"backend"))
    from main import app
    from app.core.plus_feasibility import polygon_scenario_raw
    app.add_api_route("/plus",lambda:FileResponse(BUILD/"index.html"),methods=["GET"],include_in_schema=False)
    app.mount("/",StaticFiles(directory=BUILD),name="smoke-plus-polygon")
    sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen(128);base=f"http://127.0.0.1:{sock.getsockname()[1]}"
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
            browser=p.chromium.launch(**opts);context=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True)
            requests=[];external=[];errors=[]
            def guard(route):
                if not route.request.url.startswith(base+"/"):external.append(route.request.url);route.abort()
                else:route.continue_()
            context.route("**/*",guard);page=context.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda req:requests.append((req.url,req.post_data,req.all_headers())) if "/api/v1/plus-feasibility/" in req.url else None)
            page.goto(base+"/plus");panel=page.get_by_role("region",name="Escenario poligonal experimental");panel.wait_for(timeout=15000)
            assert requests==[];storage=page.evaluate("()=>JSON.stringify(localStorage)")
            panel.get_by_text("Opcional · hipótesis poligonal local experimental",exact=True).click()
            assert panel.get_by_label("Nombre del escenario poligonal").input_value()==""
            panel.get_by_role("button",name="Cargar ejemplo poligonal ficticio").click();assert requests==[]
            evaluate=panel.get_by_role("button",name="Evaluar polígonos y supuestos declarados")
            result=panel.get_by_role("region",name="Resultado poligonal verificado")
            def verify(ready,expected_count):
                evaluate.click();result.wait_for(timeout=20000)
                assert len(requests)==expected_count and requests[-1][0].endswith("/polygon-scenario")
                request=requests[-1][1].encode();assert "cookie" not in requests[-1][2] and "referer" not in requests[-1][2]
                actual=polygon_scenario_raw(request);body=json.loads(actual)
                assert body["status"]==("scenario_ready" if ready else "scenario_blocked")
                assert body["request_sha256"]==hashlib.sha256(request).hexdigest()
                label="Polígonos locales declarados: parcela y huella con encaje geométrico conceptual" if ready else "Polígonos locales declarados: parcela y propuesta no aceptada"
                svg=result.get_by_role("img",name=label);svg.wait_for();assert svg.locator("polygon").count()==2
                assert result.get_by_role("button",name="Preparar proyecto").count()==0
                with page.expect_download() as dl:result.get_by_role("button",name="Descargar informe poligonal JSON exacto").click()
                assert Path(dl.value.path()).read_bytes()==actual
                assert page.evaluate("()=>JSON.stringify(localStorage)")==storage
                return body
            first=verify(True,1)
            assert first["geometry"]["gross_floor_area_m2"]==1224
            assert first["geometry"]["polygons"]["accepted_footprint"]==first["geometry"]["polygons"]["proposed_footprint"]
            panel.get_by_label("Vértices de huella propuesta (X,Y locales en m)").fill("8,8\n42,26\n42,8\n8,26")
            assert result.count()==0;evaluate.click()
            panel.get_by_text("Polígono con área nula, vértices repetidos o cierre duplicado.",exact=True).wait_for()
            assert len(requests)==1
            panel.get_by_role("button",name="Cargar ejemplo poligonal ficticio").click()
            panel.get_by_label("Retiro uniforme declarado (m)").fill("10")
            blocked=verify(False,2);assert blocked["geometry"]["polygons"]["accepted_footprint"] is None and blocked["economics"]["status"]=="blocked"
            panel.get_by_label("Origen de datos poligonales").select_option("operator_declared")
            assert result.count()==0 and panel.get_by_label("Nombre del escenario poligonal").input_value()=="" and panel.get_by_label("Vértices de parcela (X,Y locales en m)").input_value()==""
            assert len(requests)==2 and page.evaluate("()=>JSON.stringify(localStorage)")==storage
            assert panel.evaluate("r=>r.scrollWidth<=r.clientWidth+1") and not external and not errors,(external,errors)
            browser.close()
        print("PASS: actual optional Plus polygon SVG + raw canonical download, invalid polygon and blocked proposal, source reset, mobile, no external/storage")
    finally:server.should_exit=True;worker.join(timeout=10);sock.close()


if __name__=="__main__":run()
