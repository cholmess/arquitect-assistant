"""Actual ordinary and mixed-labelled native receipts -> explicit received-only project evidence.

Synthetic source/derived bytes exist only in this local test process/browser.
The exact ASGI response is an independent oracle, not a CDP re-encoded JSON
representation. No source, archive or plan is uploaded to the receipt API.
"""
import json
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
    first,second=actual_receipts()
    imported=json.loads((ROOT/"frontend/src/components/__fixtures__/imported-order-delta-receipt.json").read_text())["raw"].encode()
    controlled=ControlledResponse(app,API,max_bytes=128*1024)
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
                return d,result
            def actual_report(raw,result):
                proof=json.loads(raw)
                is_imported=proof["schema"]=="imported-draft-order-delta-receipt/v1"
                assert result["kind"]==("imported_order_native_delta" if is_imported else "native_drawing_draft") and result["file_sha256"]==sha(raw) and result["bytes"]==len(raw)
                assert result["embedded_digest"]=={"field":"receipt_sha256","sha256":proof["receipt_sha256"]}
                assert result["receipt_integrity"]=="self_digest_and_declared_structure_consistent"
                assert all(result[k] is False for k in ("professional_approval","authorship_authenticated","current_project_revision_verified","source_artifact_bytes_reread"))
                assert result["declared_status"]==("changed_native_documentary_review_required" if is_imported else "received_documentary_review_required")
            def show(d,raw=None):
                d.get_by_text("Hash y estructura coherentes",exact=True).wait_for(timeout=20000)
                if raw==imported:
                    d.get_by_text("Delta nativo de orden importada declarado; revisión documental pendiente · no autenticado, no aprobado",exact=True).wait_for()
                    d.get_by_text("no contiene una revisión del proyecto",exact=False).wait_for()
                else:
                    d.get_by_text(STATUS,exact=True).wait_for()
                    d.get_by_text("No se recibieron ni releyeron IFC",exact=False).wait_for()

            pid=create(page,"Synthetic native project A",initial=True)
            revise(page,"R1")
            for raw,name in ((first,"ordinary-received.json"),(second,"mixed-label-received.json"),(imported,"imported-delta-received.json")):
                before=stored();old=record(before,pid)
                d,result=inspect_raw(page,raw,name);actual_report(raw,result);show(d,raw)
                assert stored()==before  # no hidden attachment/status mutation
                if raw==imported:
                    expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
                    acknowledgement=d.get_by_role("checkbox",name="Declaro que este recibo corresponde al proyecto, requisito y revisión elegidos")
                    expect(acknowledgement).not_to_be_checked();acknowledgement.check()
                    expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_enabled()
                d.get_by_role("button",name="Adjuntar como recibido").click()
                page.get_by_role("region",name=REQUIREMENT).get_by_text("Recibido · sin revisar",exact=True).wait_for()
                region=page.get_by_role("region",name=REQUIREMENT)
                hint=region.get_by_text("Recibo de delta nativo recibido · revisión humana pendiente" if raw==imported else "Recibo de borrador nativo recibido · revisión humana pendiente",exact=True)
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
                assert "literal_tag_label_evidence" not in json.dumps(after) and "native_pdf_emission" not in json.dumps(after) and "imported-draft-order-delta-receipt/v1" not in json.dumps(after)

            # A receipt can be coherently resealed by anybody; contradictions
            # and fabricated approval still must fail before attachment.
            baseline=stored()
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
            def mutate(body,headers):
                report=json.loads(body);actual_report(second,report)
                report["metrics"][-1]["value"]+=1
                return json.dumps(report,ensure_ascii=False).encode(),headers
            ticket=controlled.arm(mutate)
            d,_=inspect_raw(page,second,"wrong-summary.json")
            actual_report(second,json.loads(ticket.exact()))
            d.get_by_text("La respuesta no coincide con el recibo exacto de borrador nativo seleccionado.",exact=True).wait_for(timeout=20000)
            expect(d.get_by_role("button",name="Adjuntar como recibido")).to_be_disabled()
            d.get_by_role("button",name="Cancelar").click()
            assert stored()==baseline

            # Switch to R2 first, so the same original receipt has not yet
            # been attached in this revision. Another real tab changes R2
            # to R3 after a successful inspection. The old dialog may retain the declared
            # report for reading but may not append against its stale basis.
            revise(page,"R2");baseline=stored()
            expect(page.get_by_text("Recibo de borrador nativo recibido · revisión humana pendiente",exact=True)).to_have_count(0)
            assert record(baseline,pid)["revision"]=="R2"
            d,result=inspect_raw(page,imported,"stale-revision.json");actual_report(imported,result);show(d,imported)
            acknowledgement=d.get_by_role("checkbox",name="Declaro que este recibo corresponde al proyecto, requisito y revisión elegidos")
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
            d,result=inspect_raw(page,first,"stale-project.json");actual_report(first,result);show(d)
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
        print("PASS: actual ordinary + mixed-labelled + imported-delta native receipts, exact raw/ASGI digest, explicit received-only metadata, forged approval/substitute and stale revision/project blocked")
    finally:
        server.should_exit=True;thread.join(timeout=5)


if __name__=="__main__":run()
