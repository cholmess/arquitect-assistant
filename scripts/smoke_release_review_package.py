"""Actual synthetic session, one exact review handoff, stale response refused."""
from studio_menu import open_tool
import csv,io,json,os,socket,threading,time,zipfile
import uvicorn
from playwright.sync_api import sync_playwright
from smoke_release_session import app,DEMO,sha,ExactResponseCapture
from smoke_exact_response import ControlledResponse
from app.core import release_review_package as package,release_ledger as ledger

def run():
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,"/api/v1/issue-gate/verify","/api/v1/release-closure/export","/api/v1/release-ledger/build","/api/v1/release-ledger/review-package")
    controlled=ControlledResponse(capture,"/api/v1/release-ledger/review-package")
    server=uvicorn.Server(uvicorn.Config(controlled,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts)
            page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
            downloads=[];pickers=[];posts=[]
            page.on("download",lambda event:downloads.append(event))
            page.on("filechooser",lambda event:pickers.append(event))
            page.on("response",lambda r:posts.append((r.url,r.status)) if "/api/v1/" in r.url and r.request.method=="POST" else None)
            def click(label,role="button"):page.get_by_role(role,name=label,exact=True).click()
            page.goto(f"http://127.0.0.1:{port}/caso-entrega")
            click("Iniciar ejemplo con archivos en memoria")
            page.get_by_text("10 archivos sintéticos verificados por SHA-256.",exact=False).wait_for(timeout=15000)
            click("Abrir cierre de cambios","link");click("Cargar fuentes del ejemplo de esta sesión")
            click("Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada).","checkbox")
            click("Verificar dependencias");page.get_by_text("3 cambios propuestos",exact=True).wait_for(timeout=20000)
            click("Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta.","checkbox")
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-closure/export")) as e:click("Usar ZIP verificado en expediente (sin descargar)")
            assert e.value.status==200;closure=capture.take("/api/v1/release-closure/export",e.value)
            page.get_by_text("ZIP exacto conservado en esta sesión.",exact=False).wait_for(timeout=15000)
            click("Siguiente: control de entrega","link");click("Cargar planos, registro y viñeta del ejemplo de esta sesión")
            with page.expect_response(lambda r:r.url.endswith("/api/v1/issue-gate/verify")) as e:click("Verificar coherencia de código y revisión")
            assert e.value.status==200;gate=capture.take("/api/v1/issue-gate/verify",e.value)
            click("Usar control y registro exactos en expediente")
            click("Siguiente: expediente de cambio","link")
            assert page.get_by_role("button",name="Descargar paquete de revisión de esta sesión").count()==0
            optional=page.locator("details").filter(has=page.get_by_text("Trabajar con un paquete de revisión archivado (opcional)",exact=True))
            summary=optional.locator("summary")
            primary=page.get_by_role("button",name="Usar archivos de esta sesión (reemplaza selección)",exact=True)
            assert not optional.evaluate("(el)=>el.open")
            assert not page.get_by_role("button",name="Reproducir paquete archivado").is_visible()
            assert primary.bounding_box()["y"] < summary.bounding_box()["y"]
            page.set_viewport_size({"width":390,"height":844})
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_function("window.scrollY===0")
            first=primary.bounding_box()
            assert first["y"]>=0 and first["y"]+first["height"]<=824, first
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            page.set_viewport_size({"width":1440,"height":1000})
            click("Usar archivos de esta sesión (reemplaza selección)");click("Usar y conservar mapeo sintético de esta sesión")
            page.get_by_text("Mapeo exacto conservado en esta sesión;",exact=False).wait_for(timeout=10000)
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-ledger/build")) as e:click("Preparar y conservar expediente exacto en sesión")
            assert e.value.status==200
            output=json.loads(capture.take("/api/v1/release-ledger/build",e.value));manifest=output["manifest"]
            page.get_by_text("Recibo original conservado solo en la memoria de esta sesión.",exact=False).wait_for(timeout=10000)
            assert len(posts)==4 and not downloads and not pickers
            # Revisit without selecting any local files; one explicit package download.
            open_tool(page,'Flujo de entrega')
            page.get_by_text("3 de 3 recibos exactos conservados en esta sesión",exact=True).wait_for()
            click("Abrir expediente","link")
            with page.expect_response(lambda r:r.url.endswith("/api/v1/release-ledger/review-package")) as event,page.expect_download() as dl:
                click("Descargar paquete de revisión de esta sesión")
            assert event.value.status==200 and len(downloads)==1 and not pickers
            raw=dl.value.path().read_bytes()
            assert raw==capture.take("/api/v1/release-ledger/review-package",event.value)
            assert event.value.headers["x-review-package-sha256"]==sha(raw)
            ledger_bytes=output["manifest_json"].encode()
            expected=[closure,gate,(DEMO/"sheet-register.csv").read_bytes(),(DEMO/"change-sheet-mapping.csv").read_bytes(),ledger_bytes]
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                assert tuple(z.namelist())==package.ALL_MEMBERS
                assert [z.read(n) for n in package.INPUT_MEMBERS]==expected
                check=b"\xef\xbb\xbf"+output["checklist_csv"].encode()
                assert z.read(package.CHECKLIST_NAME)==check
                receipt=json.loads(z.read(package.MANIFEST_NAME));ledger.checked_hash(receipt,"package_manifest_sha256")
                assert receipt["ledger_manifest_sha256"]==manifest["manifest_sha256"]
                assert receipt["members"]==[{"name":n,"bytes":len(z.read(n)),"sha256":sha(z.read(n))} for n in package.ALL_MEMBERS[:-1]]
                assert not receipt["professional_approval"] and not receipt["submission_performed"] and not receipt["gate_source_artifact_bytes_rechecked"]
                assert all(not row["human_decision"] and row["drawing_content_status"]=="not_reviewed" for row in csv.DictReader(io.StringIO(check.decode("utf-8-sig"))))
            assert page.evaluate("Object.keys(localStorage).length===0 && Object.keys(sessionStorage).length===0")
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            assert not optional.evaluate("(el)=>el.open")
            assert page.get_by_role("button",name="Descargar paquete de revisión de esta sesión").bounding_box()["y"] < summary.bounding_box()["y"]
            assert primary.bounding_box()["y"] < summary.bounding_box()["y"]
            # A transport checksum echoed by the server is not a member
            # proof. Intercept an actual package response and construct two
            # internally rehashed synthetic alternatives with the exact
            # retained ledger still present. One substitutes a raw register;
            # the other inserts an unauthorized human decision in checklist.
            def poisoned_response(actual,headers,kind):
                assert actual==raw
                with zipfile.ZipFile(io.BytesIO(actual)) as original:
                    parts={n:original.read(n) for n in original.namelist()}
                if kind=="source":
                    parts["registro-laminas.csv"]+=b"\n% synthetic unexpected source byte change"
                else:
                    rows=list(csv.DictReader(io.StringIO(parts[package.CHECKLIST_NAME].decode("utf-8-sig"))))
                    rows[0]["human_decision"]="SYNTHETIC FALSE APPROVAL"
                    f=io.StringIO(newline="");writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
                    writer.writeheader();writer.writerows(rows)
                    parts[package.CHECKLIST_NAME]=b"\xef\xbb\xbf"+f.getvalue().encode("utf-8")
                m=json.loads(parts[package.MANIFEST_NAME]);m["members"]=[{"name":n,"bytes":len(parts[n]),"sha256":sha(parts[n])} for n in package.ALL_MEMBERS[:-1]]
                m.pop("package_manifest_sha256");m["package_manifest_sha256"]=ledger.digest(m)
                parts[package.MANIFEST_NAME]=json.dumps(m,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
                buf=io.BytesIO()
                with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_STORED,allowZip64=False) as z:
                    for n in package.ALL_MEMBERS:
                        info=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));info.external_attr=0o100644<<16
                        z.writestr(info,parts[n])
                changed=buf.getvalue()
                headers[b"x-review-package-sha256"]=sha(changed).encode()
                return changed,headers
            for kind in ("source","decision"):
                ticket=controlled.arm(lambda actual,headers,kind=kind:poisoned_response(actual,headers,kind))
                with page.expect_response(lambda r:r.url.endswith("/api/v1/release-ledger/review-package")) as poisoned:
                    click("Descargar paquete de revisión de esta sesión")
                assert ticket.exact()==raw
                assert capture.take("/api/v1/release-ledger/review-package",poisoned.value)==raw
                page.get_by_text("El inventario, las huellas o la declaración del paquete no coinciden",exact=False).wait_for(timeout=15000)
                assert len(downloads)==1
            # Hold a genuine successful response on the server, clear the
            # transient scope, then send the exact original bytes.
            ticket=controlled.arm(hold=True)
            try:
                with page.expect_response(lambda r:r.url.endswith("/api/v1/release-ledger/review-package")) as delayed:
                    click("Descargar paquete de revisión de esta sesión")
                assert delayed.value.status==200 and ticket.exact()==raw
                assert capture.take("/api/v1/release-ledger/review-package",delayed.value)==raw
                click("Cerrar sesión y borrar archivos")
                page.get_by_text("Sin sesión de entrega.",exact=False).wait_for(timeout=10000)
            finally:ticket.release.set()
            page.wait_for_timeout(1000)
            assert len(downloads)==1 and page.get_by_role("button",name="Descargar paquete de revisión de esta sesión").count()==0
            assert page.evaluate("Object.keys(localStorage).length===0 && Object.keys(sessionStorage).length===0")
            browser.close()
            print(json.dumps({"synthetic":True,"one_explicit_download":True,"exact_raw_inputs":5,"exact_generated_csv":True,"members":7,
                  "package_sha256":sha(raw),"ledger_sha256":sha(ledger_bytes),"human_drawing_review_pending":True,
                  "no_approval_or_submission":True,"rehashed_source_substitute_refused":True,"rehashed_human_decision_refused":True,"session_clear_rejects_actual_delayed_response":True,"storage_keys":0},indent=2))
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
