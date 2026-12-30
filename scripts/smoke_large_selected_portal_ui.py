"""Real Chromium, one synthetic oversized IFC, explicit guided block template, exact partial ZIP."""
import copy
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import tempfile
import time
import zipfile

from playwright.sync_api import sync_playwright
import uvicorn

ROOT=Path(__file__).resolve().parents[1]


def neutral_template():
    import ezdxf
    d=ezdxf.new("R2018");d.units=4
    p=d.layouts.new("A3");p.page_setup(size=(420,297),units="mm")
    b=d.blocks.new("OFFICE")
    b.add_lwpolyline([(0,0),(140,0),(140,45),(0,45)],close=True)
    b.add_text("DOCUMENT",height=2,dxfattribs={"insert":(3,38)})
    for tag,pt in [("ID",(3,27)),("REV",(3,18)),("SCALE",(60,18)),("PURPOSE",(3,7))]:
        b.add_attdef(tag,insert=pt,height=2,text="OLD")
    ins=p.add_blockref("OFFICE",(260,5));ins.add_auto_attribs({tag:"OLD" for tag in ("ID","REV","SCALE","PURPOSE")})
    s=io.StringIO();d.write(s);return s.getvalue().encode(d.output_encoding)


def run_bulk_pages(browser,base,token,fixture,template):
    """Small actual authored synthetic inventory, >2 pages. Never generate."""
    import ifcopenshell,ifcopenshell.api
    raw,floor,wall,gear,high,upstairs=fixture()
    model=ifcopenshell.file.from_string(raw.decode())
    # Add explicit unique contained occurrences without representations. The
    # existing semantics allow selection with omission; no invented geometry.
    extras=[ifcopenshell.api.run("root.create_entity",model,ifc_class="IfcWall",name="Synthetic occurrence %03d"%i) for i in range(104)]
    ifcopenshell.api.run("spatial.assign_container",model,products=extras,relating_structure=model.by_id(floor["step_id"]))
    raw=model.to_string().encode()
    context=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True)
    calls=[];external=[];errors=[]
    def guard(route):
        if not route.request.url.startswith(base+"/"):external.append(route.request.url);route.abort()
        else:route.continue_()
    context.route("**/*",guard)
    page=context.new_page()
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:calls.append(r.url.removeprefix(base)) if r.method=="POST" else None)
    page.goto(base+"/#"+token)
    page.get_by_text("Sesión local de selección parcial habilitada.",exact=True).wait_for()
    page.locator("#permission").check()
    def choose_source(data):
        page.locator("#source").set_input_files({"name":"Synthetic-pages.ifc","mimeType":"application/octet-stream","buffer":data})
    choose_source(raw)
    page.locator("#template").set_input_files({"name":"paper.dxf","mimeType":"application/octet-stream","buffer":template})
    page.locator("#inventory-read").click();page.locator("#selection").wait_for(timeout=90000)
    assert calls==["/inventory","/template-inventory"]
    page.locator("#storey").select_option(str(floor["step_id"]))
    add=page.locator("#bulk-add-page");remove=page.locator("#bulk-remove-page")
    def shown():return {int(x) for x in page.locator("#occurrences input[data-step]").evaluate_all("xs=>xs.map(x=>x.dataset.step)")}
    def checked():return {int(x) for x in page.locator("#occurrences input[data-step]:checked").evaluate_all("xs=>xs.map(x=>x.dataset.step)")}
    def selected():return {int(line.split(" · ")[0][1:]) for line in page.locator("#selected-rows").text_content().splitlines() if line}
    first=shown();assert len(first)==50 and not selected() and remove.is_disabled()
    page.locator("#occurrences input").first.check()
    manual=selected();assert len(manual)==1 and checked()==manual
    assert "49 no seleccionadas" in add.inner_text() and "1 seleccionadas" in remove.inner_text()
    add.press("Enter");assert selected()==first and checked()==first and add.is_disabled()
    assert "50 seleccionadas" in remove.inner_text()
    # A second page is initially entirely unselected; one bulk action is local.
    page.locator("#next-page").press("Enter");second=shown()
    assert len(second)==50 and not (second&first) and not checked() and selected()==first
    add.click();assert selected()==first|second and checked()==second
    page.locator("#next-page").click();third=shown();assert len(third)==7 and not checked()
    add.click();assert selected()==first|second|third and len(selected())==107
    # Remove this page only, and another page only; invisible selections remain.
    remove.press("Space");assert selected()==first|second and not checked()
    page.locator("#prev-page").click();remove.click();assert selected()==first and not checked()
    # Filter exact current class, then partial page add/remove with outside IDs.
    page.locator("#filter").fill("IfcSanitaryTerminal");only=shown()
    assert only=={gear["step_id"]} and selected()==first
    if gear["step_id"] in first:remove.click();assert selected()==first-only
    else:add.click();assert selected()==first|only
    retained=selected()
    # A changed filter that has not been rendered must not apply the old scope.
    page.locator("#filter").evaluate("el=>{el.value='IfcWall'}")
    old_button=add if not checked() else remove
    old_button.click()
    assert selected()==retained and "La página o selección mostrada cambió" in page.locator("#error").inner_text()
    assert len(shown())==50
    # Changed DOM row identity likewise cannot be acted on by stale display.
    current=selected()
    page.locator("#occurrences input").first.evaluate("(el)=>{el.dataset.step='999999'}")
    (remove if checked() else add).click()
    assert selected()==current and "La página o selección mostrada cambió" in page.locator("#error").inner_text()
    # Explicit level change resets all, no previous page/role transferred.
    page.locator("#storey").select_option(str(model.by_id(upstairs["step_id"]).ContainedInStructure[0].RelatingStructure.id()))
    assert not selected()
    page.locator("#storey").select_option(str(floor["step_id"]))
    assert not selected() and not checked()
    # Select exact represented wall + high item via manual/filter, prepare
    # a genuine read-only plan, then bulk remove one selected filtered row.
    page.locator("#filter").fill(wall["guid"]);page.locator("#bulk-add-page").click()
    page.locator("#filter").fill(high["guid"]);page.locator("#bulk-add-page").click()
    assert selected()=={wall["step_id"],high["step_id"]}
    for id,value in {"view-id":"AR","role":"selected-bulk-test","plane":"1.2","bottom":"0","top":"3","frame":"Synthetic SI no transform",
        "recipe-id":"SELECTED-BULK","project-code":"P01","project-title":"Synthetic page selection","office":"Synthetic","level":"Ground",
        "sheet-id":"P-A01","title":"Selected wall cut","revision":"R1","date":"2000-01-01","prepared-by":"Synthetic",
        "reserved-0":"255","reserved-1":"2","reserved-2":"405","reserved-3":"55","viewport-0":"15","viewport-1":"65","viewport-2":"405","viewport-3":"250"}.items():page.locator("#"+id).fill(value)
    for id,value in {"palette":"arquitectura","mode":"section","paper":"A3","scale":"50","insert":"0"}.items():page.locator("#"+id).select_option(value)
    for tag,role in {"ID":"sheet_id","REV":"revision","SCALE":"scale","PURPOSE":"purpose"}.items():page.locator(f'select[data-tag="{tag}"]').select_option(role)
    page.locator("#mapping input[data-handle]").first.check()
    for id in ["frame-confirm","partial","neutral","mm","reserved"]:page.locator("#"+id).check()
    page.locator("#template-preview").click()
    page.locator("#preview-section").wait_for(timeout=90000)
    page.locator("#preview-confirm").check();page.locator("#prepare").click()
    page.locator("#plan-section").wait_for(timeout=150000)
    plan=json.loads(page.locator("#plan-json").text_content())
    assert plan["status"]=="ready_for_exact_selected_native_confirmation"
    assert plan["geometry_proof"]["counts"]["selected"]==2 and plan["professional_approval"] is False
    assert page.locator("#execute").is_disabled()
    # No mutation from merely filtering to another visible page; new explicit
    # selection action revokes preview, plan, consent and output authority.
    page.locator("#filter").fill(wall["guid"]);assert page.locator("#plan-section").is_visible()
    old_calls=list(calls);remove.click();assert selected()=={high["step_id"]}
    assert page.locator("#plan-section").is_hidden() and page.locator("#preview-section").is_hidden() and page.locator("#execute").is_disabled()
    assert not page.locator("#confirm").is_checked() and calls==old_calls
    # Same-name replacement revokes permission and prior exact scope.
    choose_source(raw+b" ");assert not page.locator("#permission").is_checked() and page.locator("#selection").is_hidden()
    assert add.is_disabled() and remove.is_disabled() and not selected()
    page.locator("#permission").check();page.locator("#inventory-read").click();page.locator("#selection").wait_for(timeout=90000)
    page.locator("#storey").select_option(str(floor["step_id"]));assert not selected() and not checked()
    assert "/execute" not in calls and "/verify" not in calls and not external and not errors,(calls,external,errors)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert page.evaluate("Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0")
    context.close()
    print("Selected explicit page bulk: actual 107 eligible rows, page/filter and outside retention, stale display, keyboard, read-only actual plan invalidation, replacement permission, no generation PASS",flush=True)


def run(bulk_only=False):
    # During isolated integration only this points at the independent backend
    # candidate; committed integration runs the same checkout by default.
    backend=Path(os.environ.get("LARGE_SELECTED_BACKEND",ROOT/"backend"))
    sys.path[:0]=[str(backend),str(ROOT/"backend/tests")]
    from test_declared_ifc_views import fixture
    from app import local_large_selected_portal as portal
    from app.core import large_selected_ifc_native as native
    portal.ASSETS=ROOT/"backend/app/local_large_selected_portal_assets"
    raw,floor,wall,gear,high,upstairs=fixture();raw+=b" "*(17*1024**2);template=neutral_template()
    token=secrets.token_urlsafe(32);sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen(128)
    port=sock.getsockname()[1];base=f"http://127.0.0.1:{port}"
    app=portal.create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    server=uvicorn.Server(uvicorn.Config(app,log_level="error",proxy_headers=False,access_log=False))
    worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);worker.start()
    local_files=tempfile.TemporaryDirectory(prefix="selected-native-ui-")
    source=Path(local_files.name)/"Source selections.ifc";source.write_bytes(raw)
    replacement=Path(local_files.name)/"replacement";replacement.mkdir()
    replacement=replacement/source.name
    with replacement.open("wb") as f:f.write(raw);f.write(b" ")
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as pw:
            options={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):options["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**options)
            run_bulk_pages(browser,base,token,fixture,template)
            if bulk_only:
                browser.close();return
            context=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True)
            calls=[];external=[];errors=[]
            def guard(route):
                if not route.request.url.startswith(base+"/"):external.append(route.request.url);route.abort()
                else:route.continue_()
            context.route("**/*",guard);page=context.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:calls.append(r.url.removeprefix(base)) if r.method=="POST" else None)
            page.goto(base+"/#"+token);page.get_by_text("Sesión local de selección parcial habilitada.",exact=True).wait_for()
            assert page.url==base+"/" and calls==[]
            assert page.locator("#source").is_disabled();page.locator("#permission").check()
            page.locator("#source").set_input_files(str(source))
            page.locator("#template").set_input_files({"name":"paper.dxf","mimeType":"application/octet-stream","buffer":template})
            assert calls==[]
            page.locator("#inventory-read").click();page.locator("#selection").wait_for(timeout=90000)
            assert calls==["/inventory","/template-inventory"] and page.locator("#inventory-summary").inner_text().find(hashlib.sha256(raw).hexdigest())>=0
            page.locator("#storey").select_option(str(floor["step_id"]))
            assert page.locator("#occurrences input:checked").count()==0
            page.locator("#filter").fill(wall["guid"]);assert page.locator("#occurrences input").count()==1
            page.locator(f'#occurrences input[data-step="{wall["step_id"]}"]').check();page.locator("#filter").fill("")
            page.locator(f'#occurrences input[data-step="{high["step_id"]}"]').check()
            assert "2 seleccionadas" in page.locator("#selection-count").inner_text()
            for id,value in {"view-id":"AR","role":"selected-authored","plane":"1.2","bottom":"0","top":"3","frame":"Synthetic SI no transform",
                "recipe-id":"SELECTED-SMOKE","project-code":"P01","project-title":"Synthetic selection","office":"Synthetic","level":"Ground",
                "sheet-id":"P-A01","title":"Selected wall cut","revision":"R1","date":"2000-01-01","prepared-by":"Synthetic",
                "reserved-0":"255","reserved-1":"2","reserved-2":"405","reserved-3":"55","viewport-0":"15","viewport-1":"65","viewport-2":"405","viewport-3":"250"}.items():page.locator("#"+id).fill(value)
            for id,value in {"palette":"arquitectura","mode":"section","paper":"A3","scale":"50","insert":"0"}.items():page.locator("#"+id).select_option(value)
            for tag,role in {"ID":"sheet_id","REV":"revision","SCALE":"scale","PURPOSE":"purpose"}.items():page.locator(f'select[data-tag="{tag}"]').select_option(role)
            page.locator("#mapping input[data-handle]").first.check()
            for id in ["frame-confirm","partial","neutral","mm","reserved"]:page.locator("#"+id).check()
            def wait_result(id,seconds):
                end=time.monotonic()+seconds
                while time.monotonic()<end:
                    if page.locator(id).is_visible() or page.locator("#error").text_content():return
                    page.wait_for_timeout(100)
                raise AssertionError("Timed out: "+id+"; "+page.locator("#operation").text_content())
            page.locator("#template-preview").click()
            wait_result("#preview-section",90)
            assert page.locator("#preview-section").is_visible(),page.locator("#error").inner_text()
            assert calls[-1]=="/template-preview" and page.locator("#prepare").is_disabled()
            page.locator("#preview-confirm").check();page.locator("#prepare").click()
            wait_result("#plan-section",150)
            assert page.locator("#plan-section").is_visible(),page.locator("#error").inner_text()
            plan_raw=page.locator("#plan-json").text_content().encode();plan=json.loads(plan_raw)
            assert plan["geometry_proof"]["counts"]["selected"]==2 and plan["geometry_proof"]["counts"]["selected_omitted"]==1 and plan["geometry_proof"]["counts"]["unselected"]==2
            assert plan["status"]=="ready_for_exact_selected_native_confirmation" and page.locator("#execute").is_disabled()
            # Display-only viewport math against exact native plan (not a
            # readability oracle and not alternate scale auto-selection).
            vp=page.get_by_role("region",name="Ocupación geométrica de viewport");vp.wait_for()
            sh=plan["sheets"][0];x0,y0,x1,y1=sh["extent_m"];u0,v0,u1,v1=sh["native_component"]["viewport_rect_mm"]
            w,h=x1-x0,y1-y0;vw,vh=u1-u0,v1-v0;n=plan["scale"]
            pw,ph=w*1000/n,h*1000/n;xp,yp=pw/vw*100,ph/vh*100
            def number(text):return float(text.strip().replace(".","").replace(",",".").replace("%",""))
            def pair(id,sep="×"):return [number(x) for x in page.locator(id).inner_text().split(" · ")[0].split(sep)]
            for id,expected in [("#vp-extent",[w,h]),("#vp-viewport",[vw,vh]),("#vp-paper",[pw,ph]),("#vp-axes",[xp,yp])]:
                actual=pair(id,"/" if id=="#vp-axes" else "×")
                assert all(abs(a-b)<=0.000001 for a,b in zip(actual,expected)),(id,actual,expected)
            assert abs(number(page.locator("#vp-area").inner_text().split(" (")[0])-xp*yp/100)<=.000001
            expected_scales=[s for s in (20,25,50,75,100,150,200,250,500) if s!=n and w*1000/s<=vw-1 and h*1000/s<=vh-1]
            vp.get_by_text("Otras escalas admitidas que cabrían matemáticamente",exact=True).click()
            entries=page.locator("#vp-alternatives li").all_inner_texts()
            assert [int(entry.split(" · ")[0].split(":")[1]) for entry in entries if entry.startswith("1:")]==expected_scales
            for entry,s in zip(entries,expected_scales):
                dims=[number(x) for x in entry.split(" · ")[1].removesuffix(" mm").split("×")]
                assert all(abs(a-b)<=.000001 for a,b in zip(dims,[w*1000/s,h*1000/s]))
            assert ("Atención:" in page.locator("#vp-attention").inner_text())==(xp<25 and yp<25)
            assert page.locator("#scale").input_value()==str(n) and page.locator("#confirm").is_checked() is False
            assert page.locator("#download-zip").is_hidden() and page.locator("#download-occurrence-register").is_disabled() and calls[-1]=="/plan"
            page.locator("#confirm").check();page.locator("#execute").click()
            wait_result("#result-section",180)
            assert page.locator("#result-section").is_visible(),page.locator("#error").inner_text()
            downloaded={}
            for key in ["inventory","declaration","recipe","plan","zip","receipt"]:
                with page.expect_download() as event:page.locator("#download-"+key).click()
                downloaded[key]=Path(event.value.path()).read_bytes()
            assert downloaded["plan"]==plan_raw and calls[-1]=="/execute"
            receipt=json.loads(downloaded["receipt"]);assert receipt["archive"]["sha256"]==hashlib.sha256(downloaded["zip"]).hexdigest() and receipt["professional_approval"] is False
            # Actual separate CSV from the verified result, no new POST and
            # only selected emitted/omitted identities, never the unselected set.
            before_calls=list(calls);register_button=page.locator("#download-occurrence-register")
            with page.expect_download() as event:register_button.click()
            assert event.value.suggested_filename=="selected-occurrences-documentary-register.csv"
            register=Path(event.value.path()).read_bytes();rows=list(csv.DictReader(io.StringIO(register.decode("utf-8"),newline="")))
            selected_rows=plan["geometry_proof"]["selected"];assert len(rows)==len(selected_rows)==2 and calls==before_calls and register.endswith(b"\r\n")
            for row,exact in zip(rows,selected_rows):
                assert row["source_step_id"]==str(exact["step_id"]) and row["source_guid"]==exact["guid"] and row["ifc_class"]==exact["type"] and row["membership"]==exact["membership"]
                assert row["source_sha256"]==hashlib.sha256(raw).hexdigest() and row["result"]==exact["result"] and row["emitted_line_count"]==str(exact["segment_count"])
                assert row["omission_reason"]==(exact["reason"] if exact["result"]=="omitted" else "") and row["endpoint_multiset_sha256"]==exact.get("endpoint_multiset_sha256","")
                assert row["plan_raw_sha256"]==hashlib.sha256(downloaded["plan"]).hexdigest() and row["receipt_raw_sha256"]==hashlib.sha256(downloaded["receipt"]).hexdigest() and row["archive_sha256"]==receipt["archive"]["sha256"]
                assert row["partial_scope"]==native.PARTIAL_SCOPE and row["professional_approval"]=="false" and row["sheet_id"]=="P-A01"
            assert sum(int(x["emitted_line_count"]) for x in rows)==receipt["counts"]["source_tagged_segments"]==8
            with zipfile.ZipFile(io.BytesIO(downloaded["zip"])) as z:
                import ezdxf,fitz
                dxf=ezdxf.read(io.StringIO(z.read("views/AR/P-A01.dxf").decode()))
                assert len(dxf.modelspace())==8
                assert {e.dxf.tag:e.dxf.text for e in dxf.layouts.get("LAMINA").query("INSERT")[0].attribs}["PURPOSE"]==native.PARTIAL_SCOPE
                with fitz.open(stream=z.read("views/AR/P-A01.pdf"),filetype="pdf") as pdf:assert native.PARTIAL_SCOPE in pdf[0].get_text()
            # Adversarial response-only probes using the actual verified plan.
            # The positive request and downloaded bytes above remain real.
            forged=copy.deepcopy(plan)
            g=forged["geometry_proof"];g["unselected"].pop();g["counts"]["unselected"]-=1
            g["proof_sha256"]=native.work.sha(native.work.canonical({k:v for k,v in g.items() if k!="proof_sha256"}))
            forged["geometry_proof_raw"]=native.work.ident(native.work.canonical(g))
            forged["confirmation_sha256"]=native.work.sha(native.work.canonical({k:v for k,v in forged.items() if k!="confirmation_sha256"}))
            # Explicitly changed response after a valid original request: no
            # plan, no generation, no download merely because hashes re-sealed.
            page.route(base+"/plan",lambda route:route.fulfill(status=200,content_type="application/json",body=native.work.canonical(forged)))
            page.locator("#prepare").click();wait_result("#plan-section",15)
            assert page.locator("#plan-section").is_hidden() and page.locator("#viewport-diagnostic").is_hidden() and page.locator("#execute").is_disabled() and page.locator("#result-section").is_hidden()
            page.unroute(base+"/plan")
            # Failure-only machine categories are rendered from a fixed
            # browser allowlist, never arbitrary response detail or source IDs.
            for response,expected in [
                ({"detail":"PRIVATE-SOURCE-ID","reason_code":"wall_timeout","stage":"selected_geometry"},"wall_timeout"),
                ({"detail":"PRIVATE-SOURCE-ID","reason_code":"signal_exit","stage":"portal_coordinator"},"no se conoce la causa subyacente"),
                ({"detail":"PRIVATE-SOURCE-ID","reason_code":"memory_error","stage":"portal_coordinator"},"Operación local no verificable."),
                ({"detail":"PRIVATE-SOURCE-ID","reason_code":"unknown-secret","stage":"selected_geometry"},"Operación local no verificable."),
            ]:
                page.route(base+"/plan",lambda route,_request=None,response=response:route.fulfill(status=422,content_type="application/json",body=native.work.canonical(response)))
                page.locator("#prepare").click();wait_result("#plan-section",15)
                message=page.locator("#error").inner_text()
                assert expected in message and "PRIVATE-SOURCE-ID" not in message and "unknown-secret" not in message
                assert page.locator("#plan-section").is_hidden() and page.locator("#execute").is_disabled()
                page.unroute(base+"/plan")
            # Exact plan limitations cannot be replaced by a coherent rehash,
            # and the binary transport requires the expected response media type.
            false_scope=copy.deepcopy(plan)
            false_scope["limitations"]=["Whole level verified and professionally approved"]
            false_scope["confirmation_sha256"]=native.work.sha(native.work.canonical({k:v for k,v in false_scope.items() if k!="confirmation_sha256"}))
            for media,body in [("application/json",native.work.canonical(false_scope)),("text/plain",downloaded["plan"])]:
                page.route(base+"/plan",lambda route,_request=None,media=media,body=body:route.fulfill(status=200,content_type=media,body=body))
                page.locator("#prepare").click();wait_result("#plan-section",15)
                assert page.locator("#plan-section").is_hidden() and page.locator("#execute").is_disabled()
                page.unroute(base+"/plan")
            page.route(base+"/plan",lambda route:route.fulfill(status=200,content_type="application/json",body=downloaded["plan"]))
            page.locator("#prepare").click();wait_result("#plan-section",15)
            assert page.locator("#plan-section").is_visible(),page.locator("#error").inner_text()
            page.unroute(base+"/plan")
            bad_receipt=copy.deepcopy(receipt);bad_receipt["professional_approval"]=True
            bad_receipt["receipt_sha256"]=native.work.sha(native.work.canonical({k:v for k,v in bad_receipt.items() if k!="receipt_sha256"}))
            rr=native.work.canonical(bad_receipt);frame=len(rr).to_bytes(4,"big")+rr+downloaded["zip"]
            page.route(base+"/execute",lambda route:route.fulfill(status=200,content_type="application/octet-stream",body=frame))
            page.locator("#confirm").check();page.locator("#execute").click();wait_result("#result-section",15)
            assert page.locator("#result-section").is_hidden() and page.locator("#download-zip").is_hidden()
            page.unroute(base+"/execute")
            # Fully reseal ZIP, manifest and receipt after altering actual
            # source-tagged DXF or substituting a superficially valid PDF.
            def resealed(name,modified):
                with zipfile.ZipFile(io.BytesIO(downloaded["zip"])) as z:parts={k:z.read(k) for k in z.namelist()}
                m=json.loads(parts["manifest.json"]);r=copy.deepcopy(receipt);h=hashlib.sha256(modified).hexdigest()
                parts[name]=modified;m["sheets"][0]["files"][name]=h;r["sheet"]["files"][name]=h
                if name.endswith(".dxf"):m["sheets"][0]["native_titleblock"]["output_sha256"]=h
                parts["manifest.json"]=native.work.canonical(m);r["manifest_sha256"]=hashlib.sha256(parts["manifest.json"]).hexdigest()
                out=io.BytesIO()
                with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
                    for k,b in parts.items():z.writestr(k,b)
                archive=out.getvalue();r["archive"]=native.work.ident(archive)
                r["receipt_sha256"]=native.work.sha(native.work.canonical({k:v for k,v in r.items() if k!="receipt_sha256"}))
                rr=native.work.canonical(r);return len(rr).to_bytes(4,"big")+rr+archive
            dxfname="views/AR/P-A01.dxf";pdfname="views/AR/P-A01.pdf"
            with zipfile.ZipFile(io.BytesIO(downloaded["zip"])) as z:
                original_dxf=z.read(dxfname)
            altered=original_dxf.replace(native.PARTIAL_SCOPE.encode(),b"WHOLE LEVEL",1);assert altered!=original_dxf
            changed_step=original_dxf.replace(b"1071\n"+str(wall["step_id"]).encode()+b"\n",b"1071\n2147483647\n",1);assert changed_step!=original_dxf
            fake_pdf=b"%PDF-1.7\nxref\nstartxref\n9\n%%EOF\n"
            for name,modified in [(dxfname,altered),(dxfname,changed_step),(pdfname,fake_pdf)]:
                frame=resealed(name,modified)
                page.route(base+"/execute",lambda route,_request=None,frame=frame:route.fulfill(status=200,content_type="application/octet-stream",body=frame))
                page.locator("#confirm").check();page.locator("#execute").click();wait_result("#result-section",15)
                assert page.locator("#result-section").is_hidden() and page.locator("#download-zip").is_hidden()
                page.unroute(base+"/execute")
            # Alternate-scale exploration is read-only until the operator
            # explicitly changes the field. That edit revokes the exact plan
            # and sample consent, never chooses an alternate automatically.
            prior_calls=list(calls)
            page.locator("#scale").select_option("250" if n!=250 else "50")
            assert page.locator("#viewport-diagnostic").is_hidden() and page.locator("#plan-section").is_hidden() and page.locator("#preview-section").is_hidden() and page.locator("#execute").is_disabled() and calls==prior_calls
            # Explicit current source edit revokes all output and permissions
            # cannot authorize a replacement implicitly.
            assert page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth+1")
            page.locator("#source").set_input_files(str(replacement))
            assert page.locator("#result-section").is_hidden() and register_button.is_disabled() and page.locator("#execute").is_disabled() and not page.locator("#permission").is_checked() and page.locator("#inventory-read").is_disabled() and calls[-1]=="/execute"
            page.locator("#forget").click();assert page.locator("#source").is_disabled() and page.locator("#selection").is_hidden() and register_button.is_disabled()
            page.locator("#permission").check()
            page.evaluate("()=>window.dispatchEvent(new Event('pagehide'))")
            assert not page.locator("#permission").is_checked() and page.locator("#source").is_disabled() and page.locator("#result-section").is_hidden()
            assert not external and not errors,(external,errors)
            browser.close()
            assert native.verify("Source selections.ifc",raw,downloaded["inventory"],downloaded["declaration"],template,downloaded["recipe"],downloaded["plan"],plan["confirmation_sha256"],downloaded["zip"])==downloaded["receipt"]
        print("Selected-only local guided browser + actual >16MiB source + exact selected CSV + independent native replay PASS")
    finally:
        server.should_exit=True;worker.join(timeout=10);sock.close();local_files.cleanup()


if __name__=="__main__":run(bulk_only="--bulk-only" in sys.argv)
