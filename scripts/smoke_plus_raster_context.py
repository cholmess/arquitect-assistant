"""Actual optional Plus raster workflow, local synthetic pixels only, no external I/O."""
import hashlib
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
FIXTURES=ROOT/"frontend/src/components/__fixtures__"


def run():
    assert (BUILD/"index.html").is_file(), "Build the opt-in Plus SPA first."
    os.environ["ARCHITECT_PLUS_ENABLED"]="true"
    sys.path.insert(0,str(ROOT/"backend"))
    from main import app
    app.add_api_route("/plus",lambda:FileResponse(BUILD/"index.html"),methods=["GET"],include_in_schema=False)
    app.mount("/",StaticFiles(directory=BUILD),name="smoke-plus-raster")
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
            context=browser.new_context(viewport={"width":390,"height":844})
            external=[];requests=[];errors=[]
            def guard(route):
                if not route.request.url.startswith(base+"/"):
                    external.append(route.request.url);route.abort()
                else:route.continue_()
            context.route("**/*",guard)
            page=context.new_page()
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda req:requests.append(req.url) if "/api/v1/plus-feasibility/" in req.url else None)
            page.goto(base+"/plus")
            page.get_by_role("heading",name="Hipótesis de terreno y viabilidad inicial").wait_for()
            region=page.get_by_role("region",name="Contexto de imagen local autorizada")
            assert region.count()==0
            # Explicit operator-declared *test* data, not a real property.
            form=page.locator("#plus-site-form")
            form.get_by_label("Origen de los datos").select_option("operator_declared")
            for label,value in {
                "Nombre del escenario":"Raster de prueba ficticio",
                "Origen y vigencia de los datos":"Datos sintéticos únicamente para prueba del flujo declarado, sin terreno real",
            }.items():form.get_by_label(label).fill(value)
            for label,value in {"Uso previsto":"strip_center","Disponibilidad declarada":"unknown","Estado declarado de uso / normativa":"unknown"}.items():
                form.get_by_label(label).select_option(value)
            for label,value in {
                "Ancho del rectángulo supuesto (m)":"40","Fondo del rectángulo supuesto (m)":"50",
                "Retiro izquierdo supuesto (m)":"5","Retiro derecho supuesto (m)":"5",
                "Retiro frontal supuesto (m)":"5","Retiro posterior supuesto (m)":"5",
                "Cobertura máxima supuesta (%)":"50","Factor máx. superficie bruta / terreno (veces)":"1",
                "Pisos supuestos":"1","Altura por piso (m)":"4","Altura máxima supuesta (m)":"8",
                "Nombre alternativa 1":"Alternativa de prueba",
                "Superficie arrendable / bruta (%) · 1":"85","Ocupación supuesta (%) · 1":"80",
                "Renta supuesta (CLP/m² arrendable/mes) · 1":"15000",
                "Costo terreno supuesto (CLP total) · 1":"100000000",
                "Costo directo de obra (CLP/m² bruto) · 1":"700000",
                "Costos indirectos / obra directa (%) · 1":"10","Contingencia / obra + indirectos (%) · 1":"10",
                "Gastos operativos / renta efectiva (%) · 1":"15",
            }.items():form.get_by_label(label).fill(value)
            page.get_by_role("button",name="Evaluar supuestos declarados").click()
            region.wait_for(timeout=15000)
            assert len(requests)==1 and requests[0].endswith("/evaluate")
            # Track real reads/decodes, not only a visible success message.
            page.evaluate("""()=>{window.rasterReads=0;window.rasterDecodes=0;const read=FileReader.prototype.readAsArrayBuffer,blobRead=Blob.prototype.arrayBuffer,decode=window.createImageBitmap;
                FileReader.prototype.readAsArrayBuffer=function(...args){if(args[0] instanceof File)window.rasterReads++;return read.apply(this,args)};
                Blob.prototype.arrayBuffer=function(...args){if(this instanceof File)window.rasterReads++;return blobRead.apply(this,args)};
                window.createImageBitmap=function(...args){window.rasterDecodes++;return decode.apply(this,args)}}""")
            ls=page.evaluate("()=>JSON.stringify(localStorage)")
            file_input=region.get_by_label("Seleccionar una imagen autorizada")
            assert file_input.count()==0
            consent=region.get_by_role("checkbox");consent.check()
            file_input.set_input_files(FIXTURES/"plus-raster-synthetic.png")
            assert page.evaluate("()=>[window.rasterReads,window.rasterDecodes]")==[0,0]
            region.get_by_role("button",name="Leer imagen autorizada localmente").click()
            canvas=region.get_by_role("img",name="Imagen local autorizada, sin ubicación comprobada")
            canvas.wait_for()
            assert page.evaluate("()=>[window.rasterReads,window.rasterDecodes]")==[1,1]
            assert canvas.evaluate("c=>[c.width,c.height,c.getContext('2d').getImageData(0,0,1,1).data[3]]")==[200,240,255]
            assert region.get_by_text(hashlib.sha256((FIXTURES/"plus-raster-synthetic.png").read_bytes()).hexdigest(),exact=False).count()==1
            overlay=region.get_by_role("img",name="Superposición conceptual aproximada, no georreferenciada")
            assert overlay.count()==0
            # Pixel picking is optional; keyboard entry remains available.
            region.get_by_role("button",name="Marcar píxel del control 1").click()
            canvas.scroll_into_view_if_needed()
            box=canvas.bounding_box()
            canvas.click(position={"x":box["width"]*.1,"y":box["height"]/12})
            assert abs(float(region.get_by_label("X píxel · control 1").input_value())-20)<2
            for i,row in enumerate(((20,20,0,0),(180,20,40,0),(20,220,0,50)),1):
                for label,value in zip(("X píxel","Y píxel","X local (m)","Y local (m)"),row):
                    region.get_by_label(f"{label} · control {i}").fill(str(value))
            region.get_by_label("Tolerancia explícita del tercer control (px)").fill("1")
            region.get_by_role("button",name="Comprobar registro manual").click();overlay.wait_for()
            assert overlay.locator("polygon").count()==2
            assert overlay.locator("polygon").first.get_attribute("points")=="20,20 180,20 180,220 20,220"
            assert region.evaluate("r=>r.scrollWidth<=r.clientWidth+1"),"Mobile panel overflow"
            region.get_by_label("Y píxel · control 3").fill("205");assert overlay.count()==0
            region.get_by_role("button",name="Comprobar registro manual").click()
            region.get_by_text("tercer control excede",exact=False).wait_for();assert overlay.count()==0
            region.get_by_role("button",name="Retirar permiso y eliminar imagen").click()
            assert not consent.is_checked() and canvas.count()==0 and file_input.count()==0
            consent.check();file_input.set_input_files(FIXTURES/"plus-raster-synthetic.jpg")
            region.get_by_role("button",name="Leer imagen autorizada localmente").click();canvas.wait_for()
            assert page.evaluate("()=>[window.rasterReads,window.rasterDecodes]")==[2,2]
            page.get_by_label("Nombre del escenario").fill("Cambio de escenario")
            assert region.count()==0
            assert page.evaluate("()=>JSON.stringify(localStorage)")==ls
            assert len(requests)==1 and not external and not errors,(requests,external,errors)
            browser.close()
        print("Plus raster: actual PNG/JPEG decode, explicit permission, three controls, stale and withdrawal, mobile, no I/O PASS")
    finally:
        server.should_exit=True;worker.join(timeout=10);sock.close()


if __name__=="__main__":run()
