"""Actual cold-start two-change foodservice closure, no imported config."""
from collections import Counter
import asyncio
import json,os,socket,sys,tempfile,threading,time
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from main import app
from smoke_exact_response import ExactResponseCapture,advisory_review_bytes
from demo_foodservice_substitution import generate_inputs,check_copies
BUILD=ROOT/"frontend"/"build"
app.mount("/static",StaticFiles(directory=BUILD/"static"),name="guided-static")
@app.get("/cierre-cambios")
def frontend():return FileResponse(BUILD/"index.html")

hold_next=threading.Event();response_ready=threading.Event();release_response=threading.Event();delayed_status=[]

ROLE_ROWS=[
    ("Cuadro de equipos / artefactos","consultant-equipment.xlsx","Schedule mark","Listed model",["SC-N14","SC-N22"]),
    ("Presupuesto / cubicación","dealer-quote-export.csv","Vendor position","Offer model",["Q-OLD-7","Q-OLD-9"]),
    ("Registro de especificaciones","specifier-table.docx","Spec label","Specified token",["SP-REF-M","SP-REF-N"]),
]
def exercise(browser,url,d,mode,capture):
    page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
    page.set_default_timeout(20000)
    actions=[];requests=[];phase="contract";candidate_reports={}
    page.on("response",lambda r:requests.append({"route":r.url.split("/api/v1/")[-1],"status":r.status}) if "/api/v1/" in r.url and r.request.method=="POST" else None)
    def click(label,scope=None,role="button"):
        actions.append((phase,"click",label));(scope or page).get_by_role(role,name=label,exact=True).click()
    def fill(label,value,scope=None):
        actions.append((phase,"entry",label));(scope or page).get_by_label(label,exact=True).fill(value)
    def select(label,option,scope=None,short=False):
        if short:
            group=(scope or page).get_by_role("radiogroup",name=label,exact=True)
            click(option,scope=group,role="radio")
        else:
            actions.append((phase,"click",label));(scope or page).get_by_role("combobox",name=label).click();click(option,role="option")
    def pick(role,n):
        actions.append((phase,"file_picker",n))
        with page.expect_file_chooser() as ev: page.get_by_label("Archivo "+role,exact=True).locator("..").click()
        ev.value.set_files(str(d/n))
    page.goto(url)
    fill("Responsable que autorizó el cambio","RESPONSIBLE-SYNTHETIC-ACTOR")
    fill("Referencia de aprobación","SYNTH-CHANGE-ONLY-FOR-TEST")
    for i,(key,old,new) in enumerate([("SYNTH-FS-A","DEMO-MINT-ONE","DEMO-MINT-TWO"),("SYNTH-FS-B","DEMO-SAND-ONE","DEMO-SAND-TWO")],1):
        if i==2:click("Añadir cambio")
        for label,v in [("ID de equipo",key),("Campo","model_token"),("Valor anterior",old),("Valor aprobado",new),("Unidad","text")]:fill(f"{label} {i}",v)
    if mode=="candidate":click("Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).",role="checkbox")
    phase="mapping"
    for role,name,header,vid,ids in ROLE_ROWS:
        pick(role,name)
        if mode in ("guided","guided-common"):
            click("Elegir encabezados o tags observados · "+role);dialog=page.get_by_role("dialog")
            if name.endswith(".xlsx"):
                select("Hoja observada de guía","Equipment · 5 filas",dialog,short=True)
                fill("Fila literal de encabezados de guía","2",dialog)
            elif name.endswith(".docx"):
                select("Tabla directa observada de guía","Tabla 1 · 4 filas",dialog,short=True)
                fill("Fila literal de encabezados de guía","1",dialog)
            else:select("Separador de guía CSV","Punto y coma (;)",dialog,short=True)
            click("Leer etiquetas y elegir campos",dialog)
            page.get_by_role("radiogroup",name="Columna ID · "+role,exact=True).wait_for()
            select("Columna ID · "+role,header,short=True)
            select("Columna valor model_token · "+role,vid,short=True)
            if mode=="guided":fill("Unidad fija model_token · "+role,"text")
            for identity,local in zip(["SYNTH-FS-A","SYNTH-FS-B"],ids):fill("Alias local "+identity+" · "+role,local)
        elif mode=="candidate":
            if name.endswith(".xlsx"):
                fill("Hoja XLSX · "+role,"Equipment");fill("Fila de encabezados · "+role,"2")
            if name.endswith(".csv"):select("Separador · "+role,"Punto y coma (;)")
            for identity,local in zip(["SYNTH-FS-A","SYNTH-FS-B"],ids):fill("Alias local "+identity+" · "+role,local)
        else:
            if name.endswith(".xlsx"):
                fill("Hoja XLSX · "+role,"Equipment");fill("Fila de encabezados · "+role,"2")
            if name.endswith(".csv"):select("Separador · "+role,"Punto y coma (;)")
            fill("Columna ID · "+role,header);fill("Columna valor model_token · "+role,vid);fill("Unidad fija model_token · "+role,"text")
            click("Editar alias JSON avanzado · "+role)
            fill("Alias JSON · "+role,json.dumps(dict(zip(["SYNTH-FS-A","SYNTH-FS-B"],ids))))
    if mode in ("guided-common","candidate"):click("Confirmar y aplicar unidad «text» a 3 roles · model_token")
    if mode=="candidate":
        for role,_,_,_,_ in ROLE_ROWS:
            with page.expect_response(lambda r:r.url.endswith("/api/v1/office-format-triage/mapping-candidates")) as response:
                click("Buscar candidato literal · "+role)
            assert response.value.status==200
            candidate_reports[role]=json.loads(capture.take('/api/v1/office-format-triage/mapping-candidates',response.value))
            page.get_by_role("button",name="Confirmar y copiar candidato · "+role).wait_for()
            click("Confirmar y copiar candidato · "+role)
    phase="approval"
    if mode!="candidate":click("Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).",role="checkbox")
    with page.expect_response(lambda r:r.url.endswith("/api/v1/release-closure/preview")) as ev:click("Verificar dependencias")
    assert ev.value.status==200;review=json.loads(advisory_review_bytes(capture.take('/api/v1/release-closure/preview',ev.value)))
    assert len(review["proposals"])==5 and not review["blockers"],review
    page.get_by_text("5 cambios propuestos",exact=True).wait_for()
    click("Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.",role="checkbox")
    with page.expect_download() as download:click("Descargar copias verificadas y evidencia")
    target=d.parent/f"{mode}.zip";download.value.save_as(target);check_copies(target.read_bytes())
    result={"mode":mode,"actions_by_phase":{p:dict(Counter(kind for stage,kind,label in actions if stage==p)) for p in ("contract","mapping","approval")},
            "total_actions":len(actions),"requests":requests,"proposals":len(review["proposals"]),"coverage":len(review["coverage"]),
            "contract_sha256":review["contract_sha256"],"preview_sha256":review["preview_sha256"],"source_mappings":{k:v["mapping_sha256"] for k,v in review["sources"].items()}}
    if mode=="guided":
        # Existing deterministic closure must block a duplicate alias even
        # after a prior successful preview/export; never carry confirmation.
        role=ROLE_ROWS[1][0]
        page.get_by_label("Alias local SYNTH-FS-A · "+role,exact=True).fill("Q-OLD-9")
        page.get_by_text("Alias no válido o colisión",exact=False).wait_for()
        with page.expect_response(lambda r:r.url.endswith("/api/v1/release-closure/preview")) as collision:
            page.get_by_role("button",name="Verificar dependencias",exact=True).click()
        assert collision.value.status==200
        bad=json.loads(advisory_review_bytes(capture.take('/api/v1/release-closure/preview',collision.value)))
        assert bad["blockers"] and any(x.get("reason")=="alias_collision" for x in bad["blockers"]),bad
        assert page.get_by_role("button",name="Descargar copias verificadas y evidencia",exact=True).is_disabled()
        result["duplicate_alias_blocked"]=True
        # Explicit same-name replacement invalidates observed labels and mapping.
        other=d.parent/"replacement";other.mkdir()
        (other/ROLE_ROWS[1][1]).write_text("ID;Changed header\nA;X\n")
        page.get_by_label("Archivo "+role,exact=True).set_input_files(str(other/ROLE_ROWS[1][1]))
        page.get_by_label("Columna ID · "+role,exact=True).wait_for()
        assert page.get_by_label("Columna ID · "+role,exact=True).input_value()==""
        assert page.get_by_role("button",name="Verificar dependencias").is_disabled()
        assert page.get_by_label("Alias local SYNTH-FS-A · "+role,exact=True).input_value()==""
        result["same_name_source_replacement_invalidated"]=True
    if mode=="candidate":
        role,name,*_=ROLE_ROWS[1]
        # A copied candidate binds declared unit scope. Editing the unit
        # clears copied ID/value labels before any further preview.
        unit=page.get_by_label("Unidad fija model_token · "+role,exact=True)
        unit.fill("mm")
        assert page.get_by_label("Columna ID · "+role,exact=True).input_value()==""
        assert page.get_by_label("Columna valor model_token · "+role,exact=True).input_value()==""
        assert page.get_by_role("button",name="Verificar dependencias",exact=True).is_disabled()
        unit.fill("text")
        # A coherently forged suggestion for a plausible real header cannot
        # establish equivalence. Explicit manual copy is possible, but the
        # ordinary preview re-reads exact native sources and blocks it.
        from app.core.release_closure import digest
        def wrong_candidate(route):
            report=json.loads(json.dumps(candidate_reports[role]));report["candidate"]["fields"]["model_token"]["value_column"]="Quote note"
            report.pop("report_sha256");report["report_sha256"]=digest(report);route.fulfill(status=200,json=report)
        path="**/api/v1/office-format-triage/mapping-candidates"
        page.route(path,wrong_candidate)
        page.get_by_role("button",name="Buscar candidato literal · "+role).click()
        copy=page.get_by_role("button",name="Confirmar y copiar candidato · "+role);copy.wait_for()
        assert page.get_by_label("Columna ID · "+role,exact=True).input_value()==""
        copy.click();assert page.get_by_label("Columna valor model_token · "+role,exact=True).input_value()=="Quote note"
        with page.expect_response(lambda r:r.url.endswith("/api/v1/release-closure/preview")) as bad_response:
            page.get_by_role("button",name="Verificar dependencias",exact=True).click()
        bad=json.loads(advisory_review_bytes(capture.take('/api/v1/release-closure/preview',bad_response.value)))
        assert bad["blockers"] and any(x.get("reason")=="conflicting_value" for x in bad["blockers"])
        assert page.get_by_role("button",name="Descargar copias verificadas y evidencia",exact=True).is_disabled()
        page.unroute(path)
        unit.fill("mm");unit.fill("text")
        page.get_by_role("button",name="Buscar candidato literal · "+role).click();copy.wait_for();copy.click()
        assert page.get_by_label("Columna valor model_token · "+role,exact=True).input_value()=="Offer model"
        result["changed_unit_candidate_invalidated"]=True
        result["coherent_forged_candidate_blocked_by_ordinary_preview"]=True
        page.get_by_label("Archivo "+role,exact=True).set_input_files({"name":name,"mimeType":"text/csv","buffer":b"ID;Other\nA;X\n"})
        assert page.get_by_label("Columna ID · "+role,exact=True).input_value()==""
        assert page.get_by_role("button",name="Verificar dependencias",exact=True).is_disabled()
        assert page.get_by_role("button",name="Confirmar y copiar candidato · "+role).count()==0
        result["same_name_candidate_mapping_invalidated"]=True
        # Real delayed response after an alias edit must not copy old suggestions.
        page.get_by_label("Archivo "+role,exact=True).set_input_files(str(d/name))
        page.get_by_role("combobox",name="Separador · "+role).click();page.get_by_role("option",name="Punto y coma (;)").click()
        page.get_by_label("Unidad fija model_token · "+role,exact=True).fill("text")
        page.get_by_label("Alias local SYNTH-FS-A · "+role,exact=True).fill("Q-OLD-7")
        page.get_by_label("Alias local SYNTH-FS-B · "+role,exact=True).fill("Q-OLD-9")
        hold_next.set()
        page.get_by_role("button",name="Buscar candidato literal · "+role).click()
        try:
            assert response_ready.wait(30) and delayed_status==[200],"Actual candidate response not produced"
            page.get_by_label("Alias local SYNTH-FS-A · "+role,exact=True).fill("Q-CHANGED")
        finally:release_response.set()
        page.wait_for_timeout(500)
        assert page.get_by_role("button",name="Confirmar y copiar candidato · "+role).count()==0
        result["delayed_alias_candidate_invalidated"]=True

    page.close();return result

def run():
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/release-closure/preview','/api/v1/office-format-triage/mapping-candidates')
    async def delayed_app(scope,receive,send):
        if scope['type']!='http' or scope.get('path')!='/api/v1/office-format-triage/mapping-candidates' or not hold_next.is_set():
            return await capture(scope,receive,send)
        hold_next.clear()
        async def delay_final(message):
            if message['type']=='http.response.start':delayed_status.append(message['status'])
            elif message['type']=='http.response.body' and not message.get('more_body',False):
                response_ready.set();assert await asyncio.to_thread(release_response.wait,30)
            await send(message)
        await capture(scope,receive,delay_final)
    server=uvicorn.Server(uvicorn.Config(delayed_app,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
            d=Path(tmp)/"inputs";generate_inputs(d)
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts)
            result=[exercise(browser,f"http://127.0.0.1:{port}/cierre-cambios",d,mode,capture) for mode in ("manual","guided","guided-common","candidate")]
            assert result[0]["contract_sha256"]==result[1]["contract_sha256"]
            assert result[0]["preview_sha256"]==result[1]["preview_sha256"]
            assert result[0]["source_mappings"]==result[1]["source_mappings"]
            assert result[2]["contract_sha256"]==result[1]["contract_sha256"]
            assert result[2]["preview_sha256"]==result[1]["preview_sha256"] and result[2]["source_mappings"]==result[1]["source_mappings"]
            assert result[2]["total_actions"]==result[1]["total_actions"]-2
            assert result[3]["contract_sha256"]==result[1]["contract_sha256"] and result[3]["preview_sha256"]==result[1]["preview_sha256"] and result[3]["source_mappings"]==result[1]["source_mappings"]
            print(json.dumps({"synthetic_only":True,"same_exact_contract_and_preview":True,"results":result},indent=2))
            browser.close()
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
