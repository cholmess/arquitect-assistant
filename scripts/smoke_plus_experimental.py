"""Actual opt-in SPA + main ASGI API on direct loopback. No external traffic."""
import hashlib
import io
import zipfile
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
from smoke_exact_response import ExactResponseCapture

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/"frontend/build"
V1="arquitect-assistant:project-workspace:v1"
V2="arquitect-assistant:project-workspace:v2"
EVALUATE="/api/v1/plus-feasibility/evaluate"
LAYOUT="/api/v1/plus-feasibility/retail-layout"
CONCEPT="/api/v1/plus-feasibility/retail-concept-export"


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
    capture=ExactResponseCapture(app,EVALUATE,LAYOUT,CONCEPT,max_bytes=2*1024*1024)
    server=uvicorn.Server(uvicorn.Config(capture,log_level="error",proxy_headers=False,access_log=False))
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
            # The fixed historical illustration is independent of candidate
            # state, actual JPEG decode and attribution, no external asset query.
            assert page.get_by_role("img",name="Vista aérea histórica de la plaza pública y su entorno urbano, Santiago, 22 de octubre de 2023.").count()==0
            with page.expect_response(lambda r:r.url.endswith("/examples/oam-historical-preview/plaza-preview.jpg")) as aerial:
                page.get_by_role("button",name="Ver referencia histórica local").click()
            image=page.get_by_role("img",name="Vista aérea histórica de la plaza pública y su entorno urbano, Santiago, 22 de octubre de 2023.")
            image.wait_for();page.wait_for_function("document.querySelector('img[alt^=Vista]').naturalWidth===960")
            assert hashlib.sha256(aerial.value.body()).hexdigest()=="d6a8c50490440017439c795d296ee3a64e7e4d5f80930a06b9f5559c9907c66e"
            assert "cookie" not in aerial.value.request.all_headers() and "referer" not in aerial.value.request.all_headers()
            page.get_by_role("button",name="Ocultar referencia histórica").click();assert image.count()==0
            # Authorized local operator shortlist import. No real listing is
            # implied by this synthetic test fixture; no API call on load/apply.
            selector=page.get_by_label("Seleccionar lista CSV propia")
            assert selector.is_disabled()
            with page.expect_download() as template:page.get_by_role("link",name="Descargar plantilla CSV vacía").click()
            csv_header=Path(template.value.path()).read_bytes()
            assert csv_header.startswith(b"id,label,commune,latitude,longitude,")
            csv_raw=csv_header+b"BRIEF1,Prueba autorizada,Santiago,-33.425,-70.61,800,unknown,unknown,,operator_declared,Fixture ficticio de prueba sin oferta real,2026-12-29\n"
            page.get_by_role("checkbox",name="Tengo autorización para leer el CSV seleccionado").check()
            selector.set_input_files({"name":"lista-autorizada.csv","mimeType":"text/csv","buffer":csv_raw})
            page.get_by_role("button",name="Previsualizar CSV local").click()
            page.get_by_text("Prueba autorizada",exact=True).wait_for()
            assert page.get_by_text(hashlib.sha256(csv_raw).hexdigest(),exact=False).count()==1 and len(requests)==1
            page.get_by_role("button",name="Reemplazar candidatos con estas filas declaradas").click()
            assert page.get_by_label("Nombre sitio 1").input_value()=="Prueba autorizada" and len(requests)==1
            assert selector.is_disabled()
            page.get_by_role("button",name="Comparar candidatos declarados").click()
            page.get_by_text("Resultado en el orden original (sin ranking)").wait_for()
            page.get_by_role("button",name="Evaluar escenario de este sitio").click()
            assert page.get_by_label("Nombre del escenario").input_value()=="Prueba autorizada"
            page.get_by_role("heading",name="Referencia del candidato elegido · comparación manual").wait_for()
            assert page.get_by_text("800 m²",exact=True).count()==1
            page.get_by_role("button",name="Retirar filas importadas y sus resultados").click()
            assert page.get_by_label("Nombre del escenario").input_value()=="" and len(requests)==2
            assert page.get_by_role("heading",name="Referencia del candidato elegido · comparación manual").count()==0
            # Synthetic shortlist: explicit compare, then copy only declared site (not invented dimensions/price).
            page.get_by_role("button",name="Cargar 3 ejemplos sintéticos (reemplaza la selección)").click()
            page.get_by_role("button",name="Cargar ejemplo ficticio").click()
            assert page.get_by_label("Ancho del rectángulo supuesto (m)").input_value()!="";assert len(requests)==2
            page.get_by_role("button",name="Comparar candidatos declarados").click()
            page.get_by_text("Resultado en el orden original (sin ranking)").wait_for()
            assert page.get_by_role("button",name="Evaluar escenario de este sitio").count()==2
            page.get_by_role("button",name="Evaluar escenario de este sitio").first.click()
            assert page.get_by_label("Nombre del escenario").input_value()=="Terreno ficticio A"
            assert page.get_by_label("Ancho del rectángulo supuesto (m)").input_value()==""
            assert page.get_by_label("Costo terreno supuesto (CLP total) · 1").input_value()==""
            assert page.get_by_text("950 m²",exact=True).count()==1
            page.get_by_label("Ancho del rectángulo supuesto (m)").fill("20")
            page.get_by_label("Fondo del rectángulo supuesto (m)").fill("30")
            assert page.get_by_text("600 m²",exact=True).count()==1
            assert page.get_by_role("button",name="Consultar referencia de Metro").is_disabled()
            # Explicit declared coordinate reference, no auto request or current-access claim.
            page.get_by_label("Origen de los datos").select_option("operator_declared")
            page.get_by_label("Latitud (opcional)").fill("-33.425")
            page.get_by_label("Longitud (opcional)").fill("-70.61")
            assert len(requests)==3
            page.get_by_role("button",name="Consultar referencia de Metro").click()
            region=page.get_by_role("region",name="Referencia territorial verificada contra la muestra")
            region.get_by_text("Pedro de Valdivia",exact=True).wait_for()
            assert region.get_by_text("Los Leones",exact=True).count()==1
            page.get_by_label("Latitud (opcional)").fill("-33.5")
            assert region.count()==0
            page.get_by_role("button",name="Consultar referencia de Metro").click()
            page.get_by_text("Fuera de la muestra · sin referencias",exact=True).wait_for()
            assert len(requests)==5
            # Explicit multi-site snapshot comparison, no automatic additions/ranking.
            comparison=page.get_by_role("region",name="Comparación de escenarios congelados")
            assert comparison.get_by_text("0 de 6 alternativas.",exact=False).count()==1
            page.get_by_role("button",name="Cargar ejemplo ficticio").click()
            with page.expect_response(lambda r:r.url.endswith(EVALUATE) and r.request.method=="POST") as frozen_response:
                page.get_by_role("button",name="Evaluar supuestos declarados").click()
            frozen_raw=capture.take(EVALUATE,frozen_response.value)
            assert hashlib.sha256(frozen_raw).hexdigest()==frozen_response.value.headers["x-plus-report-sha256"]
            page.get_by_role("region",name="Resultado del escenario").wait_for()
            comparison.get_by_label("Alternativa del informe actual").select_option("0")
            comparison.get_by_role("button",name="Agregar alternativa congelada").click()
            comparison.get_by_text("1 de 6 alternativas.",exact=False).wait_for()
            page.get_by_label("Nombre del escenario").fill("Segundo ejemplo de comparación ficticio")
            with page.expect_response(lambda r:r.url.endswith(EVALUATE) and r.request.method=="POST") as frozen_response:
                page.get_by_role("button",name="Evaluar supuestos declarados").click()
            frozen_raw=capture.take(EVALUATE,frozen_response.value)
            assert hashlib.sha256(frozen_raw).hexdigest()==frozen_response.value.headers["x-plus-report-sha256"]
            page.get_by_role("region",name="Resultado del escenario").wait_for()
            comparison.get_by_label("Alternativa del informe actual").select_option("1")
            comparison.get_by_role("button",name="Agregar alternativa congelada").click()
            comparison.get_by_text("2 de 6 alternativas.",exact=False).wait_for()
            comparison.get_by_text("Segundo ejemplo de comparación ficticio",exact=True).wait_for()
            assert comparison.get_by_role("table").count()==1 and comparison.get_by_text("Strip center ficticio",exact=True).count()==1
            assert len(requests)==7
            with page.expect_download() as dl:comparison.get_by_role("button",name="Descargar resumen de comparación JSON").click()
            summary=json.loads(Path(dl.value.path()).read_bytes())
            assert summary["schema"]=="edivetra-plus-frozen-comparison-summary/v1" and summary["professional_approval"] is False
            assert len(summary["rows"])==2 and [e["rowIndex"] for e in summary["rows"]]==[0,1]
            assert all(e["sourceStatus"]=="synthetic" and len(e["rawSha"])==64 and "bytes" not in e for e in summary["rows"])
            # Global navbar must not silently discard an exact report or frozen alternatives.
            current=page.get_by_role("region",name="Resultado del escenario")
            with page.expect_download() as before_dl:current.get_by_role("button",name="Descargar informe JSON exacto").click()
            before_report=Path(before_dl.value.path()).read_bytes()
            assert before_report==frozen_raw
            before_storage=page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])
            dialogs=[]
            def cancel_exit(d):dialogs.append(d.message);d.dismiss()
            page.once("dialog",cancel_exit)
            page.get_by_role("link",name="Cartera",exact=True).press("Enter")
            assert dialogs and "sólo existen en memoria" in dialogs[-1]
            assert page.url.endswith("/plus") and comparison.get_by_text("2 de 6 alternativas.",exact=False).count()==1
            with page.expect_download() as after_dl:current.get_by_role("button",name="Descargar informe JSON exacto").click()
            assert Path(after_dl.value.path()).read_bytes()==before_report
            assert page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])==before_storage
            def accept_exit(d):dialogs.append(d.message);d.accept()
            page.once("dialog",accept_exit)
            page.get_by_role("link",name="Cartera",exact=True).click()
            page.wait_for_url("**/proyectos")
            assert len(dialogs)==2 and page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])==before_storage
            page.get_by_role("link",name="Plus experimental").click()
            page.get_by_label("Nombre del escenario").wait_for()
            assert page.get_by_label("Nombre del escenario").input_value()=="" and comparison.get_by_text("0 de 6 alternativas.",exact=False).count()==1
            assert current.count()==0 and len(requests)==7
            # Fictitious scenario on actual Python evaluator, exact download, manual project only.
            def evaluate_project(name=None):
                page.get_by_role("button",name="Cargar ejemplo ficticio").click()
                if name:page.get_by_label("Nombre del escenario").fill(name)
                with page.expect_response(lambda r:r.url.endswith(EVALUATE) and r.request.method=="POST") as event:
                    page.get_by_role("button",name="Evaluar supuestos declarados").click()
                response=event.value;raw=capture.take(EVALUATE,response);report=json.loads(raw);digest=hashlib.sha256(raw).hexdigest()
                assert response.status==200 and digest==response.headers["x-plus-report-sha256"]
                assert report["status"]=="scenario_ready" and report["professional_approval"] is False
                result=page.get_by_role("region",name="Resultado del escenario")
                result.get_by_role("img",name="Rectángulos conceptuales de terreno, retiros y huella, sin georreferenciación").wait_for()
                result.get_by_role("img",name="Volumen rectangular conceptual de 2 pisos y 8 metros de altura").wait_for()
                program=page.get_by_role("region",name="Programa rectangular retail experimental")
                program.get_by_role("button",name="Cargar programa ficticio de ejemplo").click()
                with page.expect_response(lambda r:r.url.endswith(LAYOUT) and r.request.method=="POST") as layout_event:
                    program.get_by_role("button",name="Evaluar programa declarado").click()
                layout_response=layout_event.value
                layout_raw=capture.take(LAYOUT,layout_response);layout=json.loads(layout_raw)
                assert hashlib.sha256(layout_raw).hexdigest()==layout_response.headers["x-plus-report-sha256"]
                assert layout_response.status==200 and layout["layout"]["status"]=="layout_ready"
                assert layout["source_status"]=="synthetic" and layout["parent_scenario_sha256"]==digest
                assert layout["parent_scenario_verified"] is False and layout["source_verified"] is False
                view=program.get_by_role("region",name="Resultado del programa conceptual")
                view.get_by_role("img",name="Esquema rectangular: 4 recintos idénticos, una banda peatonal, y un rectángulo de estacionamiento declarado; no diseño arquitectónico").wait_for()
                with page.expect_download() as ld:view.get_by_role("button",name="Descargar informe conceptual JSON exacto").click()
                assert Path(ld.value.path()).read_bytes()==layout_raw
                native=view.get_by_role("region",name="Exportación conceptual editable")
                assert native.get_by_role("button",name="Descargar ZIP conceptual exacto").count()==0
                with page.expect_response(lambda r:r.url.endswith(CONCEPT) and r.request.method=="POST") as zip_event:
                    native.get_by_role("button",name="Generar ZIP del esquema vigente").click()
                zip_response=zip_event.value;archive=capture.take(CONCEPT,zip_response)
                assert zip_response.status==200
                assert hashlib.sha256(archive).hexdigest()==zip_response.headers["x-plus-report-sha256"]
                with page.expect_download() as native_dl:native.get_by_role("button",name="Descargar ZIP conceptual exacto").click(timeout=15000)
                assert Path(native_dl.value.path()).read_bytes()==archive
                with zipfile.ZipFile(io.BytesIO(archive)) as package:
                    assert sorted(package.namelist())==["manifest.json","retail-concept.dxf","retail-concept.pdf"]
                    manifest=json.loads(package.read("manifest.json"))
                    assert manifest["source_status"]=="synthetic" and manifest["parent_scenario_sha256"]==digest
                    assert manifest["professional_approval"] is False and manifest["submission_performed"] is False
                    import ezdxf,fitz
                    dxf=ezdxf.read(io.StringIO(package.read("retail-concept.dxf").decode()))
                    assert dxf.units==6 and len(list(dxf.modelspace().query("LWPOLYLINE")))==manifest["counts"]["rectangles"]
                    labels=[e.dxf.text for e in dxf.modelspace().query("TEXT")]
                    assert any("SINTETICO / NO TERRENO REAL" in label for label in labels)
                    with fitz.open(stream=package.read("retail-concept.pdf"),filetype="pdf") as pdf:
                        assert all("NO CONSTRUCTIVO" in pg.get_text() and "NO TERRENO REAL" in pg.get_text() for pg in pdf)
                assert result.get_by_role("button",name="Preparar proyecto").is_disabled()
                with page.expect_download() as dl:result.get_by_role("button",name="Descargar informe JSON exacto").click()
                assert Path(dl.value.path()).read_bytes()==raw
                reference=page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])
                assert result.get_by_role("button",name="Preparar proyecto").is_disabled()
                result.get_by_role("checkbox",name="Confirmo que guardé el JSON exacto y entiendo que al salir se perderán los datos y comparaciones en memoria.").check()
                result.get_by_role("button",name="Preparar proyecto").click()
                banner=page.get_by_role("region",name="Borrador experimental Plus")
                banner.wait_for()
                assert page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])==reference
                banner.get_by_role("button",name="Abrir formulario de nuevo proyecto Plus").click()
                dialog=page.get_by_role("dialog")
                assert dialog.get_by_label("Nombre del proyecto").input_value()==report["site"]["label"]
                assert dialog.get_by_label("Plantilla documental inicial").input_value()=="prospect_feasibility"
                assert page.evaluate("([a,b])=>[localStorage.getItem(a),localStorage.getItem(b)]",[V1,V2])==reference
                dialog.get_by_role("button",name="Crear proyecto",exact=True).click()
                page.get_by_role("heading",name=report["site"]["label"],exact=True).wait_for()
                page.get_by_role("region",name="Informe de factibilidad experimental · por revisar").wait_for()
                with page.expect_download() as dl:page.get_by_role("button",name="Exportar proyecto JSON",exact=True).click()
                export=json.loads(Path(dl.value.path()).read_bytes())["dossier"]
                assert export["project"]["template"]=="prospect_feasibility" and len(export["items"])==5
                item=next(i for i in export["items"] if i["id"]=="prospect_report")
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
            assert len(requests)==13 and not external and not errors,(requests,external,errors)
            page.set_viewport_size({"width":390,"height":844})
            page.get_by_role("link",name="Plus experimental").click()
            page.get_by_role("heading",name="Hipótesis de terreno y viabilidad inicial").wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            browser.close()
            print("PASS real Plus main API + browser: context/candidate/transit, two exact reports and explicit retail layouts, frozen comparison, editable conceptual ZIPs and manual v1/v2 missing-only projects, no cookies/referrer/external requests; mobile.")
    finally:
        server.should_exit=True;worker.join(10);sock.close()
        assert not worker.is_alive()


if __name__=="__main__":run()
