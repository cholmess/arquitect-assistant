"""Actual archived synthetic package replay without a current session."""
import json,os,socket,threading,time,tempfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright
from smoke_release_session import app,sha
from smoke_exact_response import ControlledResponse
from app.core import release_review_package as package,release_ledger as ledger
from tests.test_release_review_package import inputs

def run():
    blobs,_=inputs();raw=package.build(*blobs)
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    controlled=ControlledResponse(app,"/api/v1/release-ledger/review-archive-replay")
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
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True,viewport={"width":390,"height":844})
            downloads=[];page.on("download",lambda event:downloads.append(event))
            page.goto(f"http://127.0.0.1:{port}/expediente-cambio")
            summary=page.locator("summary").filter(has_text="Trabajar con un paquete de revisión archivado (opcional)")
            optional=summary.locator("..")
            replay_button=page.get_by_role("button",name="Reproducir paquete archivado")
            assert not optional.evaluate("(el)=>el.open") and not replay_button.is_visible()
            summary.focus();summary.press("Space")
            assert optional.evaluate("(el)=>el.open") and replay_button.is_visible()
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            def choose(data):page.get_by_label("ZIP de revisión archivado").set_input_files({"name":"revision.zip","mimeType":"application/zip","buffer":data})
            choose(raw)
            summary.focus();summary.press("Enter")
            assert not optional.evaluate("(el)=>el.open") and not replay_button.is_visible()
            summary.press("Space")
            assert optional.evaluate("(el)=>el.open") and replay_button.is_enabled()
            original_response=controlled.arm()
            replay_button.click()
            page.get_by_text("Paquete reproducido: revisión humana pendiente",exact=True).wait_for(timeout=20000)
            with page.expect_download() as d:page.get_by_role("button",name="Descargar constancia JSON de replay (no aprobado)").click()
            downloaded=d.value.path().read_bytes();assert downloaded==original_response.exact()
            proof=json.loads(downloaded);ledger.checked_hash(proof,"replay_sha256")
            assert proof["archive_sha256"]==sha(raw) and len(proof["members"])==7 and not proof["professional_approval"]
            choose(raw+b"x");page.get_by_role("button",name="Reproducir paquete archivado").click()
            page.get_by_text("Directorio ZIP no admitido.",exact=True).wait_for()
            assert page.get_by_role("button",name="Descargar constancia JSON de replay (no aprobado)").count()==0
            # Complete self-rehash is not an exact local member binding.
            from app.core.release_review_archive import replay
            blocked_source=(*blobs[:3],blobs[3].replace(b"A101,B",b"A101,A"))
            blocked_ledger=ledger.build(*blocked_source)
            blocked=package.build(*blocked_source,blocked_ledger["manifest_json"].encode())
            proof=replay(blocked)
            assert proof["status"]=="review_archive_reproduced_blocked"
            # Genuine blocked response must retain blocked state.
            choose(blocked);page.get_by_role("button",name="Reproducir paquete archivado").click()
            page.get_by_text("Paquete reproducido: sigue bloqueado",exact=True).wait_for(timeout=20000)
            for kind in ("status","member","counts","manifest","extra"):
                forged=json.loads(json.dumps(proof))
                if kind=="status":forged["status"]="review_archive_reproduced_pending"
                elif kind=="member":forged["members"][0]["sha256"]="f"*64
                elif kind=="counts":forged["counts"]["blockers"]=0
                elif kind=="manifest":forged["package_manifest_sha256"]="f"*64
                else:forged["unverified_claim"]="a human approved this"
                forged.pop("replay_sha256");forged["replay_sha256"]=ledger.digest(forged)
                def replace(actual,headers,forged=forged):
                    assert json.loads(actual)==proof
                    return json.dumps(forged,ensure_ascii=False).encode(),headers
                ticket=controlled.arm(replace)
                choose(blocked);page.get_by_role("button",name="Reproducir paquete archivado").click()
                page.get_by_text("Respuesta no coincide con el paquete exacto y alcance esperado.",exact=True).wait_for(timeout=20000)
                assert json.loads(ticket.exact())==proof
                assert page.get_by_role("button",name="Descargar constancia JSON de replay (no aprobado)").count()==0
            ticket=controlled.arm(hold=True)
            try:
                with page.expect_response(lambda r:r.url.endswith("/api/v1/release-ledger/review-archive-replay")) as held:
                    choose(raw);page.get_by_role("button",name="Reproducir paquete archivado").click()
                assert held.value.status==200 and ticket.exact()==downloaded
                choose(raw+b"x")
            finally:ticket.release.set()
            page.wait_for_timeout(500)
            assert len(downloads)==1 and page.get_by_role("button",name="Descargar constancia JSON de replay (no aprobado)").count()==0
            assert page.evaluate("Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0")
            browser.close()
        print("PASS: actual archived ZIP replay, exact proof, corrupted ZIP refused, same-name stale response rejected, no session/storage")
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
