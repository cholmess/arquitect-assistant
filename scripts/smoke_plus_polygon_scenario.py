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
            raster=panel.get_by_role("region",name="Contexto de imagen local autorizada · polígono")
            assert raster.count()==0
            # Explicitly declared *test* geometry, not an actual site. Separate
            # from the synthetic example, with all source and inputs entered.
            for label,value in {"Uso previsto":"strip_center","Disponibilidad declarada":"unknown",
                                "Estado declarado de uso / normativa":"unknown"}.items():
                panel.get_by_label(label).select_option(value)
            for label,value in {
                "Nombre del escenario poligonal":"Polígono declarado de prueba",
                "Origen y vigencia de los datos":"Datos ficticios declarados únicamente para probar el flujo local, sin predio real",
                "Vértices de parcela (X,Y locales en m)":"0,0\n60,0\n60,45\n35,45\n35,35\n0,35",
                "Vértices de huella propuesta (X,Y locales en m)":"8,8\n42,8\n42,26\n8,26",
                "Retiro uniforme declarado (m)":"5","Cobertura máxima supuesta (%)":"55",
                "Factor bruto máximo (veces)":"1.1","Pisos declarados":"2","Altura por piso (m)":"4","Altura máxima supuesta (m)":"9",
                "Nombre alternativa poligonal 1":"Alternativa de prueba",
                "Superficie arrendable / bruta (%) · poligonal 1":"75","Ocupación supuesta (%) · poligonal 1":"80",
                "Renta supuesta (CLP/m² arrendable/mes) · poligonal 1":"12000",
                "Costo terreno supuesto (CLP total) · poligonal 1":"450000000",
                "Costo directo de obra (CLP/m² bruto) · poligonal 1":"780000",
                "Costos indirectos / obra directa (%) · poligonal 1":"12",
                "Contingencia / obra + indirectos (%) · poligonal 1":"8",
                "Gastos operativos / renta efectiva (%) · poligonal 1":"18",
            }.items():panel.get_by_label(label).fill(value)
            declared=verify(True,3);assert declared["site"]["source_status"]=="operator_declared"
            raster.wait_for();assert raster.get_by_label("Seleccionar una imagen autorizada").count()==0
            raster.get_by_role("checkbox").check()
            raster.get_by_label("Seleccionar una imagen autorizada").set_input_files(ROOT/"frontend/src/components/__fixtures__/plus-raster-synthetic.png")
            raster.get_by_role("button",name="Leer imagen autorizada localmente").click()
            raster.get_by_role("img",name="Imagen local autorizada, sin ubicación comprobada").wait_for()
            for i,row in enumerate(((20,20,0,0),(170,20,60,0),(20,107.5,0,35)),1):
                for label,value in zip(("X píxel","Y píxel","X local (m)","Y local (m)"),row):
                    raster.get_by_label(f"{label} · control {i}").fill(str(value))
            raster.get_by_label("Tolerancia explícita del tercer control (px)").fill("1")
            raster.get_by_role("button",name="Comprobar registro manual").click()
            overlay=raster.get_by_role("img",name="Superposición conceptual aproximada, no georreferenciada");overlay.wait_for()
            assert overlay.locator("polygon").count()==2
            for i,k in enumerate(("parcel","accepted_footprint")):
                expected=[[20+2.5*x,20+2.5*y] for x,y in declared["geometry"]["polygons"][k]]
                actual=[[float(x) for x in pt.split(",")] for pt in overlay.locator("polygon").nth(i).get_attribute("points").split()]
                assert actual==expected
            # Third control put into the concave excluded notch, despite matching pixels.
            raster.get_by_label("X local (m) · control 3").fill("10")
            raster.get_by_label("Y local (m) · control 3").fill("40")
            raster.get_by_label("X píxel · control 3").fill("45")
            raster.get_by_label("Y píxel · control 3").fill("120")
            raster.get_by_role("button",name="Comprobar registro manual").click()
            assert overlay.count()==0
            raster.get_by_role("button",name="Retirar permiso y eliminar imagen").click()
            assert raster.get_by_role("img").count()==0 and raster.get_by_label("Seleccionar una imagen autorizada").count()==0
            panel.get_by_label("Nombre del escenario poligonal").fill("Cambio explícito")
            assert raster.count()==0 and len(requests)==3 and page.evaluate("()=>JSON.stringify(localStorage)")==storage
            assert panel.evaluate("r=>r.scrollWidth<=r.clientWidth+1") and not external and not errors,(external,errors)
            browser.close()
        print("PASS: actual optional Plus polygon SVG + raw canonical download, invalid polygon and blocked proposal, source reset, authorized local polygon raster with exact vertices and concavity refusal, mobile, no external/storage")
    finally:server.should_exit=True;worker.join(timeout=10);sock.close()


if __name__=="__main__":run()
