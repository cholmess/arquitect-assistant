"""Actual browser, exact native worker, no writes. Optional licensed CTR originals."""
import hashlib,json,os,socket,sys,tempfile,threading,time
from pathlib import Path
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
from app.core import release_closure as closure
from smoke_office_mapping_profile import get_download
from test_office_literal_register import workbook
from benchmark_office_literal_register import PIN

OPEN="Opcional: crear un CSV literal separado"
CONFIRM="Confirmo sólo estos intervalos, columnas, etiquetas e ID para un CSV derivado; no es una aprobación técnica."

def inspect(page,source):
    page.get_by_label("Fuente para triage de formato").set_input_files(str(source))
    page.get_by_role("button",name="Inventariar fuente sin modificarla").click()
    page.get_by_text("Estructura observada",exact=True).wait_for(timeout=30000)
    page.get_by_text(OPEN,exact=True).click()

def choose(page,format,scope,ranges,cols):
    if format=="xlsx":
        page.get_by_label("Hoja exacta para CSV literal").click()
        page.get_by_role("option",name=scope,exact=True).click()
    else:
        page.get_by_label("Separador de la fuente CSV literal").click()
        page.get_by_role("option",name="Coma",exact=True).click()
    page.get_by_label("Intervalos exactos de filas para CSV literal").fill(ranges)
    for i,(column,label) in enumerate(cols,1):
        if i>2:page.get_by_role("button",name="Añadir columna literal").click()
        page.get_by_label("Columna fuente literal "+str(i),exact=True).fill(column)
        page.get_by_label("Etiqueta de salida literal "+str(i),exact=True).fill(label)
    assert page.get_by_role("button",name="Derivar CSV literal separado",exact=False).is_disabled()
    page.get_by_role("checkbox",name=CONFIRM).check()

def derived(page,n,source):
    page.get_by_role("button",name=f"Derivar CSV literal separado ({n} filas)").click()
    page.get_by_text(f"{n} filas y ",exact=False).wait_for(timeout=30000)
    with page.expect_download(timeout=20000) as info:page.get_by_role("button",name="Descargar sólo CSV derivado").click()
    raw=Path(info.value.path()).read_bytes()
    _,r=get_download(page,"Descargar procedencia por celda (sin valores duplicados)")
    assert closure.sha(raw)==r["derived_csv_sha256"] and closure.sha(source.read_bytes())==r["source_sha256"]
    assert r["report_sha256"]==closure.digest({k:v for k,v in r.items() if k!="report_sha256"}) and r["selected_rows"]==n and r["source_modified"] is False and r["derived_register_approved"] is False
    return raw,r

def run(real=None):
    with tempfile.TemporaryDirectory() as tmp:
        from main import app
        p=Path(tmp);frontend=ROOT/"frontend/build"
        app.mount("/static",StaticFiles(directory=frontend/"static"),name="literal-smoke-static")
        app.mount("/examples",StaticFiles(directory=frontend/"examples"),name="literal-smoke-examples")
        @app.get("/cierre-cambios")
        def spa():return FileResponse(frontend/"index.html")
        sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,log_level="warning"));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        try:
            with sync_playwright() as pw:
                opts={"headless":True}
                if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
                browser=pw.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                page.goto(f"http://127.0.0.1:{port}/cierre-cambios")
                page.get_by_role("button",name="Abrir perfil reutilizable de oficina").click()
                page.get_by_role("button",name="Opcional: triage de una fuente antes de mapear").click()
                sample=p/"source.xlsx";sample.write_bytes(workbook())
                inspect(page,sample);choose(page,"xlsx","Tabla","3-4",[("A","Equipo"),("B","Valor literal"),("C","Unidad")])
                raw,r=derived(page,2,sample);assert raw==b"Equipo,Valor literal,Unidad\nEQ-1,2,m\nEQ-2,3.5,m\n"
                # Same name, different source. No prior confirmation, selection or result.
                page.get_by_label("Fuente para triage de formato").set_input_files({"name":sample.name,"mimeType":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","buffer":workbook("formula")})
                assert page.get_by_role("button",name="Descargar sólo CSV derivado").count()==0
                page.get_by_role("button",name="Inventariar fuente sin modificarla").click();page.get_by_text("Estructura observada").wait_for(timeout=30000);page.get_by_text(OPEN,exact=True).click()
                assert not page.get_by_role("checkbox",name=CONFIRM).is_checked() and page.get_by_label("Intervalos exactos de filas para CSV literal").input_value()==""
                choose(page,"xlsx","Tabla","3-4",[("A","Equipo"),("B","Valor literal")])
                page.get_by_role("button",name="Derivar CSV literal separado (2 filas)").click()
                page.get_by_text("Celda seleccionada no es literal escalar seguro",exact=False).wait_for(timeout=30000)
                assert page.get_by_role("button",name="Descargar sólo CSV derivado").count()==0
                if real:
                    for name,(sha,_) in PIN.items():assert hashlib.sha256((real/name).read_bytes()).hexdigest()==sha
                    source=real/"footing.xlsx";inspect(page,source);choose(page,"xlsx","footing_schedule","4-15",[("A","MARK"),("B","W literal"),("C","L literal"),("D","D literal")])
                    raw,r=derived(page,12,source);assert r["selected_cells"]==48 and r["inventory"]["formula_cells_outside_selection"]==41
                    copies=[]
                    for name in ("doors-before.csv","doors-markup.csv"):
                        source=real/name;inspect(page,source)
                        choose(page,"csv",",","2-64",[("A","Door Numbers"),("B","HwSet#")])
                        page.get_by_role("button",name="Derivar CSV literal separado (63 filas)").click()
                        page.get_by_text("ID literal no token o duplicado en fila seleccionada 49",exact=False).wait_for(timeout=30000)
                        assert page.get_by_role("button",name="Descargar sólo CSV derivado").count()==0
                        page.get_by_label("Intervalos exactos de filas para CSV literal").fill("2-48,50-64")
                        assert not page.get_by_role("checkbox",name=CONFIRM).is_checked()
                        page.get_by_role("checkbox",name=CONFIRM).check()
                        raw,r=derived(page,62,source);assert r["selected_cells"]==124
                        copies.append(raw)
                    assert copies[0]==copies[1]
                browser.close()
                print("PASS: exact scope confirmation, verified derivative/source/selection/report SHA and per-cell coordinates, same-name source replacement clears, forbidden formula blocked; "+("actual CTR 48+124+124 literal cells, hardware pair unchanged and row49 blocked" if real else "synthetic only"))
        finally:server.should_exit=True;thread.join(timeout=8)
if __name__=="__main__":run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
