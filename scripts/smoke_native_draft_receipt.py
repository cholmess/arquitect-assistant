"""Actual native and historical/current receipts -> explicit received-only project evidence.

Synthetic source/derived bytes exist only in this local test process/browser.
The exact ASGI response is an independent oracle, not a CDP re-encoded JSON
representation. No source, archive or plan is uploaded to the receipt API.
"""
import json
from email import policy
from email.parser import BytesParser
import os
from pathlib import Path
import socket
import sys
import threading
import time

import uvicorn
from playwright.sync_api import expect, sync_playwright
from smoke_receipt_inspector import app
from smoke_exact_response import ControlledResponse, ExactResponseCapture

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend/tests"))
from app.core import drawing_production_work_order as ordinary, declared_ifc_native as mixed
from app.core.cad_revision import proposal_id, sha
from test_drawing_production_work_order import scenario
from test_declared_ifc_literal_tags import labelled

KEY="arquitect-assistant:project-workspace:v1"
API="/api/v1/receipt-inspect/inspect"
REQUIREMENT="Registro de documentos y láminas"
STATUS="Borrador nativo declarado; revisión documental pendiente · no autenticado, no aprobado"
HISTORICAL_STATUS="Revisión histórica/actual declarada; revisión documental pendiente · no autenticado, no aprobado"
DESTINATION="Declaro que este recibo corresponde al proyecto, requisito y revisión elegidos"
HISTORICAL_SCHEMA="mixed-native-historical-current-review-receipt/v1"


class ReceiptOnlyRequest:
    """Observe actual ASGI request bytes; never substitute or replay a request."""
    def __init__(self, app):
        self.app=app
        self.observed=[]

    async def __call__(self, scope, receive, send):
        if scope.get("path")!=API or scope.get("method")!="POST":
            return await self.app(scope,receive,send)
        body=bytearray()
        async def observe():
            message=await receive()
            if message["type"]=="http.request":
                body.extend(message.get("body",b""))
                assert len(body)<=256*1024
                if not message.get("more_body",False):
                    headers=dict(scope["headers"])
                    content_type=headers[b"content-type"]
                    multipart=BytesParser(policy=policy.default).parsebytes(b"Content-Type: "+content_type+b"\r\nMIME-Version: 1.0\r\n\r\n"+body)
                    assert multipart.is_multipart()
                    parts=list(multipart.iter_parts())
                    assert len(parts)==1 and parts[0].get_content_disposition()=="form-data"
                    assert parts[0].get_param("name",header="content-disposition")=="file"
                    assert parts[0].get_content_type()=="application/json"
                    self.observed.append((parts[0].get_filename(),parts[0].get_payload(decode=True)))
            return message
        await self.app(scope,observe,send)

    def take(self,name,raw):
        assert self.observed==[(name,raw)], "Actual multipart must contain exactly the selected receipt JSON, not originals or ZIPs"
        self.observed.clear()



def actual_receipts():
    order,files=scenario();raw=ordinary.canonical(order);p=ordinary.plan(raw,files)
    _,first=ordinary.execute_with_receipt(raw,files,p,json.loads(p)["confirmation_sha256"])
    args=labelled()[0];p=mixed.plan(*args)
    _,second=mixed.execute_with_receipt(*args,p,json.loads(p)["confirmation_sha256"])
    a,b=map(json.loads,(first,second))
    assert a["schema"]==ordinary.RECEIPT and b["schema"]==mixed.TAG_RECEIPT
    assert a["source_plan_reproduced"] is True and b["source_plan_reproduced"] is True
    assert b["counts"]["verified_literal_tag_labels"]==1
    assert a["professional_approval"] is False and b["professional_approval"] is False
    return first,second


def run():
    historical_only="--historical-only" in sys.argv
    first,second=(None,None) if historical_only else actual_receipts()
    imported=json.loads((ROOT/"frontend/src/components/__fixtures__/imported-order-delta-receipt.json").read_text())["raw"].encode()
    fixture=json.loads((ROOT/"frontend/src/components/__fixtures__/mixed-historical-current-review-receipt.json").read_text())
    historical=fixture["raw"].encode()
    assert json.loads(historical)["schema"]==HISTORICAL_SCHEMA
    assert sha(historical)=="80bce755c8bdc649bf4f249e0355c4e837d8329b7fa4cfe976b18b8f42f7c55b"
    receipt_only=ReceiptOnlyRequest(app)
    controlled=ControlledResponse(receipt_only,API,max_bytes=128*1024)
    capture=ExactResponseCapture(controlled,API,max_bytes=128*1024)
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(capture,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        url=f"http://127.0.0.1:{port}/proyectos"
        with sync_playwright() as pw:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**opts)
            context=browser.new_context(viewport={"width":1440,"height":1000})
            page=context.new_page();page.goto(url)

            def stored(tab=page):
                return tab.evaluate("(k)=>JSON.parse(localStorage.getItem(k))",KEY)
            def project(w,pid):
                return next(x for x in w["projects"] if x["project"]["id"]==pid)
            def record(w,pid):
                return next(x for x in project(w,pid)["items"] if x["id"]=="register")
            def create(tab,name,initial=False):
                if not initial:tab.get_by_role("button",name="Volver a cartera").click()
                tab.get_by_role("button",name="Crear primer proyecto" if initial else "Nuevo proyecto",exact=True).click()
                d=tab.get_by_role("dialog");d.get_by_label("Nombre del proyecto").fill(name)
                d.get_by_role("button",name="Crear proyecto",exact=True).click()
                tab.get_by_role("region",name=REQUIREMENT).wait_for(timeout=15000)
                return stored(tab)["selectedId"]
            def revise(tab,revision):
                tab.get_by_role("region",name=REQUIREMENT).get_by_role("button",name="Editar requisito").click()
                d=tab.get_by_role("dialog");d.get_by_label("Revisión esperada").fill(revision)
                d.get_by_label("Motivo de edición").fill("Cambio explícito de revisión sintética")
                d.get_by_role("button",name="Guardar requisito").click()
                tab.get_by_role("dialog").wait_for(state="hidden")
            def inspect_raw(tab,raw,name,status=200):
                tab.get_by_role("region",name=REQUIREMENT).get_by_role("button",name="Inspeccionar recibo JSON").click()
                d=tab.get_by_role("dialog")
                d.get_by_label("Recibo JSON para inspección").set_input_files({"name":name,"mimeType":"application/json","buffer":raw})
                with tab.expect_response(lambda r:r.url.endswith(API),timeout=30000) as response:
                    d.get_by_role("button",name="Inspeccionar JSON").click()
                result=json.loads(capture.take(API,response.value,expected_status=status))
                receipt_only.take(name,raw)
                return d,result
            def actual_report(raw,result):
                proof=json.loads(raw)
                is_imported=proof["schema"]=="imported-draft-order-delta-receipt/v1"
                is_historical=proof["schema"]==HISTORICAL_SCHEMA
                assert result["kind"]==("mixed_historical_current_review" if is_historical else "imported_order_native_delta" if is_imported else "native_drawing_draft") and result["file_sha256"]==sha(raw) and result["bytes"]==len(raw)
                assert result["embedded_digest"]=={"field":"receipt_sha256","sha256":proof["receipt_sha256"]}
                assert result["receipt_integrity"]=="self_digest_and_declared_structure_consistent"
                assert all(result[k] is False for k in ("professional_approval","authorship_authenticated","current_project_revision_verified","source_artifact_bytes_reread"))
                assert result["declared_status"]==("historical_current_documentary_review_reproduced" if is_historical else "changed_native_documentary_review_required" if is_imported else "received_documentary_review_required")
                if is_historical:
                    assert result==fixture["inspection"]
                    assert [m["value"] for m in result["metrics"]]==[3,1,2,6]
                    assert sum(m["origin"]=="HISTORICAL" for m in proof["members"])==4
                    assert sum(m["origin"]=="CURRENT" for m in proof["members"])==2
                    assert all(proof[k] is False for k in ("historical_bytes_are_current_source","current_issue","native_reissue_supported","submission_performed","professional_approval"))
            def show(d,raw=None):
                d.get_by_text("Hash y estructura coherentes",exact=True).wait_for(timeout=20000)
                if raw==historical:
                    d.get_by_text(HISTORICAL_STATUS,exact=True).wait_for()
                    d.get_by_text("Los miembros HISTORICAL no equivalen a bytes actuales.",exact=False).wait_for()
                    d.get_by_text("No se verifica su correspondencia con el proyecto o revisión elegidos.",exact=False).wait_for()
                    expect(d.get_by_text("Pares HISTORICAL declarados",exact=True)).to_be_visible()
                elif raw==imported:
                    d.get_by_text("Delta nativo de orden importada declarado; revisión documental pendiente · no autenticado, no aprobado",exact=True).wait_for()
                    d.get_by_text("no contiene una revisión del proyecto",exact=False).wait_for()
                else:
                    d.get_by_text(STATUS,exact=True).wait_for()
                    d.get_by_text("No se recibieron ni releyeron IFC",exact=False).wait_for()

            pid=create(page,"Synthetic native project A",initial=True)
            revise(page,"R1")
            cases=[(historical,"historical-current-received.json")]
            if not historical_only:cases[:0]=[(first,"ordinary-received.json"),(second,"mixed-label-received.json"),(imported,"imported-delta-received.json")]
            for raw,name in cases:
                before=stored();old=record(before,pid)
                d,result=inspect_raw(page,raw,name);actual_report(raw,result);show(d,raw)
                assert stored()==before  # no hidden attachment/status mutation
                if raw in (imported,historical):
                    expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
                    acknowledgement=d.get_by_role("checkbox",name=DESTINATION)
                    expect(acknowledgement).not_to_be_checked();acknowledgement.check()
                    expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_enabled()
                    if raw==historical:
                        assert stored()==before
                        expect(d.get_by_text("Proyecto: Synthetic native project A",exact=False)).to_be_visible()
                        expect(d.get_by_text("Revisión elegida: R1",exact=False)).to_be_visible()
                        # Reinspect exact same selected bytes: the destination
                        # declaration is not inherited across inspection epochs.
                        with page.expect_response(lambda r:r.url.endswith(API),timeout=30000) as response:
                            d.get_by_role("button",name="Inspeccionar JSON").click()
                        actual_report(raw,json.loads(capture.take(API,response.value)))
                        receipt_only.take(name,raw);show(d,raw)
                        expect(acknowledgement).not_to_be_checked()
                        expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
                        acknowledgement.check();assert stored()==before
                        # Same name, different bytes also revokes inspection
                        # and the declaration before any second upload.
                        selected=d.get_by_label("Recibo JSON para inspección")
                        selected.set_input_files({"name":name,"mimeType":"application/json","buffer":raw+b"\n"})
                        expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
                        expect(acknowledgement).to_have_count(0)
                        assert stored()==before and not receipt_only.observed
                        selected.set_input_files({"name":name,"mimeType":"application/json","buffer":raw})
                        with page.expect_response(lambda r:r.url.endswith(API),timeout=30000) as response:
                            d.get_by_role("button",name="Inspeccionar JSON").click()
                        actual_report(raw,json.loads(capture.take(API,response.value)))
                        receipt_only.take(name,raw);show(d,raw)
                        expect(acknowledgement).not_to_be_checked()
                        expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
                        acknowledgement.check()
                d.get_by_role("button",name="Adjuntar como recibido").click()
                page.get_by_role("region",name=REQUIREMENT).get_by_text("Recibido · sin revisar",exact=True).wait_for()
                region=page.get_by_role("region",name=REQUIREMENT)
                hint=region.get_by_text("Recibo de revisión histórica/actual recibido · revisión humana pendiente" if raw==historical else "Recibo de delta nativo recibido · revisión humana pendiente" if raw==imported else "Recibo de borrador nativo recibido · revisión humana pendiente",exact=True)
                expect(hint).to_be_visible(timeout=15000)
                expect(region.get_by_text("Comprueba en CAD/PDF los borradores",exact=False)).to_be_visible()
                expect(region).to_be_focused(timeout=15000)
                after=stored();current=record(after,pid)
                assert after["selectedId"]==pid and current["revision"]=="R1"
                assert current["status"]=="received" and current["review"] is None and current["submission"] is None
                assert len(current["evidence"])==len(old["evidence"])+1
                meta=current["evidence"][-1]
                assert set(meta)=={"name","sha256","bytes","mime","revision","at"}
                assert {k:meta[k] for k in ("name","sha256","bytes","revision")}=={
                    "name":name,"sha256":sha(raw),"bytes":len(raw),"revision":"R1"}
                tail=project(after,pid)["history"][-1]
                assert tail["type"]=="evidence_attached" and tail["details"]["data"]["evidence"]==meta and tail["itemId"]=="register"
                assert len(project(after,pid)["history"])==len(project(before,pid)["history"])+1
                assert HISTORICAL_SCHEMA not in json.dumps(after) and "origin_bundles" not in json.dumps(after)
                assert "literal_tag_label_evidence" not in json.dumps(after) and "native_pdf_emission" not in json.dumps(after) and "imported-draft-order-delta-receipt/v1" not in json.dumps(after)

            # A receipt can be coherently resealed by anybody; contradictions
            # and fabricated approval still must fail before attachment.
            baseline=stored()
            historical_forged=json.loads(historical);historical_forged["historical_bytes_are_current_source"]=True
            historical_forged["receipt_sha256"]=proposal_id({k:v for k,v in historical_forged.items() if k!="receipt_sha256"})
            d,_=inspect_raw(page,ordinary.canonical(historical_forged),"historical-forged.json",422)
            d.get_by_text("Recibo de revisión histórica/actual:",exact=False).wait_for(timeout=20000)
            expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
            d.get_by_role("button",name="Cancelar").click();assert stored()==baseline
            if not historical_only:
                imported_forged=json.loads(imported);imported_forged["prior_sheet_bytes_verified"]=True
                imported_forged["receipt_sha256"]=proposal_id({k:v for k,v in imported_forged.items() if k!="receipt_sha256"})
                d,_=inspect_raw(page,ordinary.canonical(imported_forged),"imported-forged.json",422)
                d.get_by_text("Recibo de delta importado:",exact=False).wait_for(timeout=20000)
                expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled();d.get_by_role("button",name="Cancelar").click();assert stored()==baseline
                forged=json.loads(second);forged["professional_approval"]=True
                forged["receipt_sha256"]=proposal_id({k:v for k,v in forged.items() if k!="receipt_sha256"})
                d,_=inspect_raw(page,ordinary.canonical(forged),"forged.json",422)
                d.get_by_text("Recibo nativo:",exact=False).wait_for(timeout=20000)
                expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
                d.get_by_role("button",name="Cancelar").click()
                assert stored()==baseline
            # Actual worker success, but a response substituted at the final
            # transport boundary with identical file SHA must not be trusted.
            substitute_cases=[(historical,"La respuesta no coincide con el recibo exacto de revisión histórica/actual seleccionado.")]
            if not historical_only:substitute_cases.append((second,"La respuesta no coincide con el recibo exacto de borrador nativo seleccionado."))
            for raw,message in substitute_cases:
                def mutate(body,headers):
                    report=json.loads(body);actual_report(raw,report)
                    report["metrics"][-1]["value"]+=1
                    return json.dumps(report,ensure_ascii=False).encode(),headers
                ticket=controlled.arm(mutate)
                d,_=inspect_raw(page,raw,"wrong-summary.json")
                actual_report(raw,json.loads(ticket.exact()))
                d.get_by_text(message,exact=True).wait_for(timeout=20000)
                expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
                d.get_by_role("button",name="Cancelar").click()
                assert stored()==baseline

            # Switch to R2 first, so the same original receipt has not yet
            # been attached in this revision. Another real tab changes R2
            # to R3 after a successful inspection. The old dialog may retain the declared
            # report for reading but may not append against its stale basis.
            revise(page,"R2");baseline=stored()
            expect(page.get_by_text("Recibo de borrador nativo recibido · revisión humana pendiente",exact=True)).to_have_count(0)
            expect(page.get_by_text("Recibo de revisión histórica/actual recibido · revisión humana pendiente",exact=True)).to_have_count(0)
            assert record(baseline,pid)["revision"]=="R2"
            d,result=inspect_raw(page,historical,"stale-revision.json");actual_report(historical,result);show(d,historical)
            acknowledgement=d.get_by_role("checkbox",name=DESTINATION)
            expect(acknowledgement).not_to_be_checked();expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
            expect(d.get_by_text("Revisión elegida: R2",exact=False)).to_be_visible();acknowledgement.check()
            expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_enabled()
            peer=context.new_page();peer.goto(url)
            peer.get_by_role("region",name=REQUIREMENT).wait_for(timeout=15000)
            revise(peer,"R3")
            expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled(timeout=20000)
            changed=stored(peer);new=record(changed,pid)
            assert new["revision"]=="R3" and new["evidence"]==record(baseline,pid)["evidence"]
            assert new["status"]=="missing" and new["review"] is None and new["submission"] is None
            assert len(project(changed,pid)["history"])==len(project(baseline,pid)["history"])+1
            assert stored()==changed
            peer.close();page.reload()

            # Explicit project selection changed in a second tab, not a
            # simulated storage injection. No receipt may migrate to the
            # newly selected project or append to the stale old project.
            page.get_by_role("region",name=REQUIREMENT).wait_for(timeout=15000)
            d,result=inspect_raw(page,historical,"stale-project.json");actual_report(historical,result);show(d,historical)
            acknowledgement=d.get_by_role("checkbox",name=DESTINATION)
            expect(acknowledgement).not_to_be_checked();acknowledgement.check()
            expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_enabled()
            peer=context.new_page();peer.goto(url)
            other=create(peer,"Synthetic native project B")
            assert other!=pid
            expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled(timeout=20000)
            final=stored(peer)
            assert final["selectedId"]==other and record(final,pid)==record(changed,pid)
            assert record(final,other)["status"]=="missing" and not record(final,other)["evidence"]
            assert len(project(final,pid)["history"])==len(project(changed,pid)["history"])
            assert not any(x["type"]=="evidence_attached" for x in project(final,other)["history"])
            assert stored()==final
            context.close();browser.close()
        print("PASS: actual native receipt workflow (historical/current included), exact single receipt-only ASGI uploads and digest, declaration reset, received-only metadata, forged origin/substitute and stale revision/project blocked")
    finally:
        server.should_exit=True;thread.join(timeout=5)


def run_v2_cas():
    """Actual V2 UI, exact receipt API, real Web Lock wait and competing CAS."""
    v1="arquitect-assistant:project-workspace:v1"
    v2="arquitect-assistant:project-workspace:v2"
    lock="arquitect-assistant:workspace-v2:exclusive"
    raw=json.loads((ROOT/"frontend/src/components/__fixtures__/mixed-historical-current-review-receipt.json").read_text())["raw"].encode()
    assert sha(raw)=="80bce755c8bdc649bf4f249e0355c4e837d8329b7fa4cfe976b18b8f42f7c55b"
    observer=ReceiptOnlyRequest(app)
    capture=ExactResponseCapture(observer,API,max_bytes=128*1024)
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(capture,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as pw:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**opts)
            context=browser.new_context(viewport={"width":1440,"height":1000},accept_downloads=True)
            url=f"http://127.0.0.1:{port}/proyectos"
            page=context.new_page();page.goto(url)
            page.get_by_role("button",name="Crear primer proyecto").click()
            d=page.get_by_role("dialog");d.get_by_label("Nombre del proyecto").fill("Fictional V2 receipt QA")
            d.get_by_role("button",name="Crear proyecto",exact=True).click()
            page.get_by_label("Tu nombre declarado").fill("QA synthetic")

            def revise(tab,revision,wait=True):
                tab.get_by_role("region",name=REQUIREMENT).get_by_role("button",name="Editar requisito").click()
                dialog=tab.get_by_role("dialog")
                dialog.get_by_label("Revisión esperada").fill(revision)
                dialog.get_by_label("Motivo de edición").fill("Synthetic QA revision")
                dialog.get_by_role("button",name="Guardar requisito").click()
                if wait:dialog.wait_for(state="hidden",timeout=20000)

            revise(page,"C")
            legacy=page.evaluate("(k)=>localStorage.getItem(k)",v1)
            page.get_by_role("button",name="Activar cartera v2 local").click()
            d=page.get_by_role("dialog");d.get_by_label("Nombre declarado para migración").fill("QA synthetic")
            d.get_by_role("button",name="Preparar migración y respaldo").click()
            d.get_by_text("1 proyectos y 0 registros de extensión preparados.",exact=True).wait_for(timeout=20000)
            with page.expect_download():d.get_by_role("button",name="Descargar respaldo completo v1 y sesión").click()
            d.get_by_role("checkbox",name="Conservo el respaldo y elijo activar v2; entiendo que no se modifica la copia v1.").check()
            d.get_by_role("button",name="Activar v2 sin modificar v1").click()
            page.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for(timeout=20000)
            page.get_by_label("Tu nombre declarado").fill("QA synthetic")

            def stored():return page.evaluate("(k)=>localStorage.getItem(k)",v2)
            def project(value):return json.loads(value)["workspace"]["projects"][0]
            def record(value):return next(x for x in project(value)["items"] if x["id"]=="register")
            def inspect(tab):
                tab.get_by_role("region",name=REQUIREMENT).get_by_role("button",name="Inspeccionar recibo JSON").click()
                dialog=tab.get_by_role("dialog")
                dialog.get_by_label("Recibo JSON para inspección").set_input_files({"name":"historical-receipt.json","mimeType":"application/json","buffer":raw})
                with tab.expect_response(lambda r:r.url.endswith(API),timeout=30000) as event:
                    dialog.get_by_role("button",name="Inspeccionar JSON").click()
                body=json.loads(capture.take(API,event.value,expected_status=200))
                assert body["file_sha256"]==sha(raw) and body["kind"]=="mixed_historical_current_review"
                observer.take("historical-receipt.json",raw)
                dialog.get_by_text("Hash y estructura coherentes",exact=True).wait_for()
                dialog.get_by_role("checkbox",name=DESTINATION).check()
                expect(dialog.get_by_role("button",name="Adjuntar como recibido")).to_be_enabled()
                return dialog
            def hold():
                holder=context.new_page();holder.goto(url)
                holder.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
                holder.evaluate("(name)=>{window.qaHeld=false;navigator.locks.request(name,async()=>{window.qaHeld=true;await new Promise(r=>window.qaRelease=r);});}",lock)
                holder.wait_for_function("window.qaHeld===true")
                return holder
            def pending(count):
                page.wait_for_function("([name,n])=>navigator.locks.query().then(x=>x.pending.filter(l=>l.name===name).length===n)",arg=[lock,count],timeout=20000)
            def attach_pending(dialog,count):
                dialog.get_by_role("button",name="Adjuntar como recibido").click()
                page.get_by_label("Guardando cartera v2").wait_for(timeout=20000)
                pending(count)
                ack=dialog.get_by_role("checkbox",name=DESTINATION)
                expect(ack).to_be_checked()
                expect(ack).to_be_disabled()
                expect(dialog.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()

            before=stored();assert before and not record(before)["evidence"]
            d=inspect(page);holder=hold()
            attach_pending(d,1);assert stored()==before
            holder.evaluate("window.qaRelease()")
            d.wait_for(state="hidden",timeout=20000)
            page.get_by_label("Guardando cartera v2").wait_for(state="hidden",timeout=20000)
            after=stored();result=record(after)
            assert after!=before and result["status"]=="received" and result["review"] is None and result["submission"] is None
            assert len(result["evidence"])==1
            assert {k:result["evidence"][0][k] for k in ("name","sha256","bytes","revision")}=={"name":"historical-receipt.json","sha256":sha(raw),"bytes":len(raw),"revision":"C"}
            assert len(project(after)["history"])==len(project(before)["history"])+1
            assert project(after)["history"][-1]["type"]=="evidence_attached"
            assert page.evaluate("(k)=>localStorage.getItem(k)",v1)==legacy
            holder.close()

            # Queue another real tab's revision edit first behind the held
            # lock; then queue selected receipt attachment on this stale
            # snapshot. The peer wins CAS; the receipt must not commit.
            revise(page,"D");baseline=stored()
            peer=context.new_page();peer.goto(url)
            peer.get_by_text("Guardado local v2 · no servidor",exact=True).wait_for()
            peer.get_by_label("Tu nombre declarado").fill("QA competing tab")
            d=inspect(page);holder=hold()
            revise(peer,"E",wait=False)
            peer.get_by_label("Guardando cartera v2").wait_for(timeout=20000);pending(1)
            attach_pending(d,2);assert stored()==baseline
            holder.evaluate("window.qaRelease()")
            peer.get_by_role("dialog").wait_for(state="hidden",timeout=20000)
            page.get_by_label("Guardando cartera v2").wait_for(state="hidden",timeout=20000)
            page.get_by_text("Conflicto: sólo lectura",exact=True).wait_for(timeout=20000)
            expect(d).to_be_visible()
            expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
            final=stored()
            assert final==peer.evaluate("(k)=>localStorage.getItem(k)",v2) and final!=baseline
            assert record(final)["revision"]=="E" and record(final)["evidence"]==record(baseline)["evidence"]
            assert len(project(final)["history"])==len(project(baseline)["history"])+1
            assert project(final)["history"][-1]["type"]!="evidence_attached"
            assert page.evaluate("(k)=>localStorage.getItem(k)",v1)==legacy
            context.close();browser.close()
        print("PASS: actual V2 typed receipt exact metadata, explicit destination retained while own real Web Lock waits; competing real tab wins CAS and stale receipt appends nothing; legacy V1 exact unchanged")
    finally:
        server.should_exit=True;thread.join(timeout=5)


if __name__=="__main__":
    if "--v2-cas-only" in sys.argv:run_v2_cas()
    else:run()
