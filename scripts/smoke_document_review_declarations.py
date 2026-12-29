"""Actual archive-only human declaration UI and adversarial response checks."""
import json,os,socket,threading,time
import uvicorn
from playwright.sync_api import sync_playwright
from smoke_release_session import app,sha
from smoke_exact_response import ControlledResponse
from app.core import release_review_package as package,release_ledger as ledger,document_review_declarations as core
from tests.test_release_review_package import inputs

def run():
    blobs,_=inputs();raw=package.build(*blobs)
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    template_control=ControlledResponse(app,'/api/v1/release-ledger/document-review-template')
    build_control=ControlledResponse(template_control,'/api/v1/release-ledger/document-review-build')
    server=uvicorn.Server(uvicorn.Config(build_control,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True);page.set_default_timeout(20000)
            page.goto(f'http://127.0.0.1:{port}/expediente-cambio')
            page.get_by_text("Trabajar con un paquete de revisión archivado (opcional)",exact=True).click()
            def choose(data):page.get_by_label('ZIP para declaraciones humanas').set_input_files({'name':'same.zip','mimeType':'application/zip','buffer':data})
            def prepare():page.get_by_role('button',name='Preparar declaraciones por lámina').click()
            def fill():
                page.get_by_label('Responsable declarado A101',exact=True).fill('Synthetic reviewer')
                page.get_by_label('Fecha declarada A101',exact=True).fill('2026-12-29')
                page.get_by_role('combobox',name='Decisión declarada A101').click();page.get_by_role('option',name='Corrección requerida').click()
                page.get_by_label('Nota de revisión A101',exact=True).fill('Synthetic correction requested')
                page.get_by_label('Referencia concreta de evidencia A101',exact=True).fill('Notebook row 1')
                page.get_by_role('checkbox',name='A101 · a.pdf · página 1',exact=False).check()
            def build():page.get_by_role('button',name='Comprobar declaraciones recibidas').click()
            dl=page.get_by_role('button',name='Descargar recibo de declaraciones (no aprobado)')
            choose(raw);prepare();fill();build();dl.wait_for()
            with page.expect_download() as d:dl.click()
            receipt_bytes=d.value.path().read_bytes();proof=json.loads(receipt_bytes);ledger.checked_hash(proof,'receipt_sha256')
            with page.expect_download() as submitted:page.get_by_role('button',name='Descargar declaraciones originales exactas').click()
            raw_decl=submitted.value.path().read_bytes();assert sha(raw_decl)==proof['declaration_file_sha256']
            assert core.archive_build(raw,raw_decl)==proof and receipt_bytes==core.canonical(proof)
            assert proof['counts']=={'correction_required':1} and proof['baseline']['review_archive']['archive_sha256']==sha(raw)
            assert not proof['professional_approval'] and not proof['project_review_status_changed'] and not proof['gate_original_source_bytes_reread']
            page.get_by_label('Nota de revisión A101',exact=True).fill('Changed note');assert dl.count()==0
            # A semantically equal but noncanonical reply cannot be returned
            # as a byte-exact reproducible receipt.
            page.get_by_label("Nota de revisión A101",exact=True).fill("Synthetic correction requested")
            page.route("**/api/v1/release-ledger/document-review-build",lambda r:r.fulfill(status=200,content_type="application/json",body=json.dumps(proof,ensure_ascii=False,indent=2)))
            build();page.get_by_text("Respuesta no coincide con el archivo y declaraciones exactas.",exact=True).wait_for();assert dl.count()==0
            page.unroute("**/api/v1/release-ledger/document-review-build")
            page.get_by_label("Nota de revisión A101",exact=True).fill("Changed note")
            # Coherent rehash with a promoted status remains unacceptable.
            forged=json.loads(json.dumps(proof));forged['professional_approval']=True;forged.pop('receipt_sha256');forged['receipt_sha256']=ledger.digest(forged)
            page.route('**/api/v1/release-ledger/document-review-build',lambda r:r.fulfill(status=200,json=forged));build()
            page.get_by_text('Respuesta no coincide con el archivo y declaraciones exactas.',exact=True).wait_for();assert dl.count()==0
            page.unroute('**/api/v1/release-ledger/document-review-build')
            # A fully rehashed outer manifest can still contradict the retained
            # ledger's source bindings. A matching forged template must not
            # turn it into an editable human declaration.
            import io,zipfile
            with zipfile.ZipFile(io.BytesIO(raw)) as z:parts={n:z.read(n) for n in z.namelist()}
            register=package.INPUT_MEMBERS[2];parts[register]+=b"\n"
            manifest=json.loads(parts[package.MANIFEST_NAME]);manifest.pop("package_manifest_sha256")
            for record in manifest["members"]:
                if record["name"]==register:record.update(bytes=len(parts[register]),sha256=sha(parts[register]))
            manifest["package_manifest_sha256"]=ledger.digest(manifest);parts[package.MANIFEST_NAME]=core.canonical(manifest)
            out=io.BytesIO()
            with zipfile.ZipFile(out,"w") as z:
                for n,b in parts.items():
                    info=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));info.external_attr=0o100644<<16;z.writestr(info,b)
            altered=out.getvalue()
            false_template=core.archive_template(raw)
            false_template["baseline"]["review_archive"]={"archive_sha256":sha(altered),"archive_bytes":len(altered),"package_manifest_sha256":manifest["package_manifest_sha256"]}
            frozen=("sheet_id","revision","discipline","source_locators","affected_changes")
            for row in false_template["rows"]:row["row_id"]=ledger.digest({"baseline":false_template["baseline"],"sheet":{k:row[k] for k in frozen}})
            page.route("**/api/v1/release-ledger/document-review-template",lambda r:r.fulfill(status=200,json=false_template))
            choose(altered);prepare()
            page.get_by_text("El inventario, las huellas o la declaración del paquete no coinciden con los archivos exactos de sesión.",exact=True).wait_for()
            assert page.get_by_label("Responsable declarado A101",exact=True).count()==0 and dl.count()==0
            page.unroute("**/api/v1/release-ledger/document-review-template")
            # The actual worker also rejects this package, not merely the UI.
            choose(altered);prepare()
            page.get_by_text("El registro actual no es el mismo que verificó el control de entrega. Repite el control.",exact=True).wait_for()
            # Editing a row during a real build invalidates that response and
            # does not expose either the old declaration or the old receipt.
            choose(raw);prepare();fill()
            ticket=build_control.arm(hold=True)
            try:
                with page.expect_response(lambda r:r.url.endswith("/document-review-build")) as held:
                    build()
                assert held.value.status==200 and ticket.exact()==receipt_bytes
                page.get_by_label("Nota de revisión A101",exact=True).fill("New independent note")
            finally:ticket.release.set()
            page.wait_for_timeout(500);assert dl.count()==0
            assert page.get_by_role("button",name="Descargar declaraciones originales exactas").count()==0
            choose(raw+b'x');assert page.get_by_label('Responsable declarado A101',exact=True).count()==0;prepare();page.get_by_text('Directorio ZIP no admitido.',exact=True).wait_for();assert dl.count()==0
            # Delayed template for previous same-name file cannot attach.
            ticket=template_control.arm(hold=True)
            try:
                with page.expect_response(lambda r:r.url.endswith("/document-review-template")) as held:
                    choose(raw);prepare()
                assert held.value.status==200 and json.loads(ticket.exact())==core.archive_template(raw)
                choose(raw+b'x')
            finally:ticket.release.set()
            page.wait_for_timeout(500);assert page.get_by_label('Responsable declarado A101',exact=True).count()==0 and dl.count()==0
            assert page.evaluate('Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0')
            browser.close()
        print('PASS: real archived declarations UI, exact receipt, explicit correction, forged approval refused, same-name/changed notes invalidation, no storage')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
