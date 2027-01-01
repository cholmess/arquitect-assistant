"""Real ReleaseClosure + session provider + profile panel + bounded native APIs.
Three synthetic retail repeats, no inference or human time-saving benchmark.
"""
from studio_menu import open_tool
import json,os,socket,sys,tempfile,threading,time
from pathlib import Path
import uvicorn
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
from app.core import release_closure as closure,release_ledger as ledger
from test_office_mapping_profile import release
from smoke_office_mapping_profile import get_download,LABELS

CLOSURE_LABELS={"schedule":"Cuadro de equipos / artefactos","boq":"Presupuesto / cubicación","spec_register":"Registro de especificaciones","native_dxf":"Atributos de equipo DXF"}
APPROVE="Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada)."
CONFIRM="Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta."

def setup(root):
    from main import app
    from fastapi.responses import FileResponse
    frontend=ROOT/"frontend/build"
    app.mount("/static",StaticFiles(directory=frontend/"static"),name="profile-smoke-static")
    app.mount("/examples",StaticFiles(directory=frontend/"examples"),name="profile-smoke-examples")
    @app.get("/proyectos")
    @app.get("/caso-entrega")
    @app.get("/cierre-cambios")
    def spa():return FileResponse(frontend/"index.html")
    return app

def populate_contract(page,c):
    ch=c["changes"][0]
    for label,value in (("Responsable que autorizó el cambio",c["approved_by"]),("Referencia de aprobación",c["approval_ref"]),("ID de equipo 1",ch["id"]),("Campo 1",ch["field"]),("Valor anterior 1",ch["old"]),("Valor aprobado 1",ch["new"]),("Unidad 1",ch["unit"])):
        page.get_by_label(label,exact=True).fill(value)
    for role in ch["required_roles"]:page.get_by_role("checkbox",name=CLOSURE_LABELS[role],exact=True).check()

def approval(page):
    assert page.get_by_role("button",name="Verificar dependencias").is_disabled()
    page.get_by_role("checkbox",name=APPROVE).check()
    page.get_by_role("button",name="Verificar dependencias").click()
    page.get_by_text("4 cambios propuestos",exact=True).wait_for(timeout=30000)
    assert page.get_by_role("button",name="Descargar copias verificadas y evidencia").is_disabled()
    page.get_by_role("checkbox",name=CONFIRM).check()

def initial_close(page,root):
    files,c,m,_=release("INITIAL","MODEL-A","MODEL-B")
    page.get_by_role("button",name="Crear primer proyecto").click()
    d=page.get_by_role("dialog");d.get_by_label("Nombre del proyecto").fill("Retail synthetic repeat")
    d.get_by_role("button",name="Crear proyecto",exact=True).click()
    page.get_by_role("button",name="Iniciar sesión de entrega de este proyecto").click()
    open_tool(page,'Flujo de entrega')
    page.get_by_role("link",name="Abrir cierre de cambios").click()
    page.get_by_text("Importar contrato y mapeos JSON",exact=True).click()
    page.get_by_label("JSON de contrato y mapeos").fill(json.dumps({"contract":c,"mappings":m}))
    page.get_by_role("button",name="Importar configuración").click()
    for name,b in files:
        p=root/name;p.write_bytes(b)
        page.get_by_label("Archivo "+CLOSURE_LABELS[m[name]["role"]],exact=True).set_input_files(str(p))
    approval(page)
    page.get_by_role("button",name="Usar ZIP verificado en expediente (sin descargar)").click()
    page.get_by_text("ZIP exacto conservado en esta sesión.",exact=False).wait_for(timeout=30000)
    page.get_by_role("button",name="Abrir perfil reutilizable de oficina").click()
    page.get_by_role("button",name="Usar ZIP de cierre de esta sesión").click()
    page.get_by_role("button",name="Verificar cierre y proponer perfil").click()
    page.get_by_text("Perfil candidato de 4 roles",exact=False).wait_for(timeout=30000)
    raw,p=get_download(page,"Descargar sólo perfil portable")
    assert p["profile_sha256"]==closure.digest({k:v for k,v in p.items() if k!="profile_sha256"})
    assert b"INITIAL" not in raw and b"PRIVATE_APPROVER" not in raw
    portable=root/"profile.json";portable.write_bytes(raw);return portable

def choose_profile(page,source,root,files,selection):
    page.get_by_label("Perfil portable JSON").set_input_files(str(source))
    for n,b in files:(root/n).write_bytes(b)
    for role,s in selection.items():
        page.get_by_label("Nueva fuente "+LABELS[role]).set_input_files(str(root/s["file"]))
        page.get_by_label("Alias nuevos "+LABELS[role],exact=True).fill("\n".join(k+"\t"+v for k,v in s["aliases"].items()))
        page.get_by_role("checkbox",name="Confirmo archivo y alias nuevos: "+LABELS[role]).check()
    page.get_by_role("button",name="Reverificar esquema y proponer mapeos").click()

def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);app=setup(root);sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,log_level="warning"));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        try:
            with sync_playwright() as p:
                opts={"headless":True}
                if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
                browser=p.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                page.goto(f"http://127.0.0.1:{port}/proyectos");portable=initial_close(page,root)
                for i in range(1,4):
                    if i>1:page.get_by_role("button",name="Abrir perfil reutilizable de oficina").click()
                    files,c,m,s=release(f"STORE-{i}","MODEL-C","MODEL-D")
                    choose_profile(page,portable,root,files,s)
                    page.get_by_text("Esquema exacto verificado en 4 nuevas fuentes",exact=False).wait_for(timeout=30000)
                    _,proof=get_download(page,"Descargar evidencia exacta de propuesta")
                    assert proof["mapping_proposal_sha256"]==closure.digest({k:v for k,v in proof.items() if k!="mapping_proposal_sha256"})
                    page.get_by_role("button",name="Reutilizar estos mapeos en cierre actual").click()
                    page.get_by_text("Mapeos entregados al cierre actual.",exact=False).wait_for(timeout=30000)
                    page.get_by_role("button",name="Cerrar y continuar con el contrato").click()
                    page.get_by_text("Mapeos y fuentes nuevos incorporados",exact=False).wait_for()
                    assert page.get_by_label("Responsable que autorizó el cambio",exact=True).input_value()=="" and page.get_by_label("Referencia de aprobación",exact=True).input_value()==""
                    assert not page.get_by_role("checkbox",name=APPROVE).is_checked()
                    assert page.get_by_label("ID de equipo 1").input_value()=="" and page.get_by_label("Valor aprobado 1").input_value()==""
                    for role in CLOSURE_LABELS:assert not page.get_by_role("checkbox",name=CLOSURE_LABELS[role],exact=True).is_checked()
                    assert page.get_by_text("ZIP de cierre · pendiente",exact=True).count()==1
                    assert page.get_by_role("button",name="Descargar copias verificadas y evidencia").count()==0
                    populate_contract(page,c)
                    # No manual mapping/locator controls touched; exact old/new contract freshly authored.
                    assert page.get_by_label("Hoja XLSX · "+CLOSURE_LABELS["schedule"]).input_value()=="Equipos"
                    assert page.get_by_label("Tag ATTRIB valor model").input_value()=="MODEL"
                    approval(page)
                    with page.expect_download(timeout=30000) as info:page.get_by_role("button",name="Descargar copias verificadas y evidencia").click()
                    output=Path(info.value.path()).read_bytes()
                    receipt,v=ledger.closure_contents(output)
                    assert receipt["mappings"]==m and receipt["contract"]==c and len(v["coverage"])==4 and not v["blockers"] and not v["proposals"]
                    assert proof["effort_proxy"]=={"required_role_selections":4,"reused_field_bindings":4,"reused_locator_bindings":11,"new_alias_declarations":3}
                    page.get_by_role("button",name="Usar ZIP verificado en expediente (sin descargar)").click()
                    page.get_by_text("ZIP exacto conservado en esta sesión.",exact=False).wait_for(timeout=30000)
                # Replace same-named profile-bound source with schema drift; no stale approved preview.
                csv_name=s["boq"]["file"];p=root/csv_name;p.write_bytes(p.read_bytes().replace(b"Modelo",b"Modelo distinto"))
                page.get_by_label("Archivo "+CLOSURE_LABELS["boq"],exact=True).set_input_files(str(p))
                page.get_by_text("Mapeo posterior modificado",exact=False).wait_for()
                assert page.get_by_label("Columna ID · "+CLOSURE_LABELS["boq"]).input_value()==""
                assert not page.get_by_role("checkbox",name=APPROVE).is_checked()
                assert page.get_by_role("button",name="Verificar dependencias").is_disabled()
                assert page.get_by_role("button",name="Descargar copias verificadas y evidencia").count()==0
                assert page.get_by_text("ZIP de cierre · pendiente",exact=True).count()==1
                # Drift blocked by exact profile, no callback available.
                page.get_by_role("button",name="Abrir perfil reutilizable de oficina").click()
                drifted=[(n,p.read_bytes() if n==csv_name else b) for n,b in files]
                choose_profile(page,portable,root,drifted,s)
                page.get_by_text("Propuesta bloqueada; no hay mapeo parcial.").wait_for(timeout=30000)
                assert page.get_by_role("button",name="Reutilizar estos mapeos en cierre actual").count()==0
                browser.close()
                print("PASS: actual ReleaseClosure + session ZIP, three new contracts and 12 independently checked native cells, 4 field/11 locator bindings reused per repeat; old approval/session receipt revoked, same-name source drift clears mapping and blocks profile.")
        finally:server.should_exit=True;thread.join(timeout=8)
if __name__=="__main__":run()
