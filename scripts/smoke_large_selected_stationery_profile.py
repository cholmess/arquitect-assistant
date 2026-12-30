"""Actual two-source repeat of local selected native draft with neutral profile only."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import threading
import time
import zipfile

from playwright.sync_api import sync_playwright
import uvicorn

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
from smoke_large_selected_portal_ui import neutral_template
from test_declared_ifc_views import fixture
from app import local_large_selected_portal as portal
from app.core import large_selected_ifc_native as native
from app.core import drawing_order_composer as ordinary


def run():
    template=neutral_template()
    raw1,floor1,wall1,_,high1,_=fixture();raw2,floor2,wall2,_,high2,_=fixture()
    raw1+=b" "*(17*1024**2);raw2+=b" "*(17*1024**2)
    assert wall1["guid"]!=wall2["guid"] and hashlib.sha256(raw1).digest()!=hashlib.sha256(raw2).digest()
    changed=template+b"\n"
    token=secrets.token_urlsafe(32);sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen(128)
    port=sock.getsockname()[1];base=f"http://127.0.0.1:{port}"
    app=portal.create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    server=uvicorn.Server(uvicorn.Config(app,log_level="error",proxy_headers=False,access_log=False))
    worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);worker.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with tempfile.TemporaryDirectory() as td, sync_playwright() as pw:
            d=Path(td);a=d/"first.ifc";b=d/"second.ifc";t=d/"paper.dxf";t2=d/"same-paper-renamed.dxf";bad=d/"other-paper.dxf"
            a.write_bytes(raw1);b.write_bytes(raw2);t.write_bytes(template);t2.write_bytes(template);bad.write_bytes(changed)
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**opts);context=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True)
            requests=[];external=[];errors=[]
            def guard(route):
                if not route.request.url.startswith(base+"/"):external.append(route.request.url);route.abort()
                else:route.continue_()
            context.route("**/*",guard);page=context.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:requests.append(r.url.removeprefix(base)) if r.method=="POST" else None)
            page.goto(base+"/#"+token)
            def wait_result(id,timeout=150):
                end=time.monotonic()+timeout
                while time.monotonic()<end:
                    if page.locator(id).is_visible() or page.locator("#error").text_content():return
                    page.wait_for_timeout(100)
                raise AssertionError("timeout "+id+" "+page.locator("#operation").text_content())
            def load(source,paper):
                if not page.locator("#permission").is_checked():page.locator("#permission").check()
                page.locator("#source").set_input_files(source);page.locator("#template").set_input_files(paper)
                if not page.locator("#permission").is_checked():page.locator("#permission").check()
                page.locator("#inventory-read").click();wait_result("#selection")
                assert page.locator("#selection").is_visible(),page.locator("#error").inner_text()
            def project(floor,wall,high,no):
                page.locator("#storey").select_option(str(floor["step_id"]))
                for occ in (wall,high):page.locator(f'#occurrences input[data-step="{occ["step_id"]}"]').check()
                for id,value in {"view-id":"AR","role":"selected-authored","plane":"1.2","bottom":"0","top":"3","frame":f"Synthetic SI project {no} no transform",
                    "recipe-id":f"SELECTED-{no}","project-code":f"P{no}","project-title":f"Synthetic project {no}","office":f"Synthetic office {no}","level":"Ground",
                    "sheet-id":f"P{no}-A01","title":f"Selected wall {no}","revision":f"R{no}","date":"2000-01-01","prepared-by":f"Synthetic operator {no}"}.items():page.locator("#"+id).fill(value)
                for id,value in {"palette":"arquitectura","mode":"section","paper":"A3","scale":"50" if no==1 else "100"}.items():page.locator("#"+id).select_option(value)
                page.locator("#frame-confirm").check()
            def consent():
                for id in ["partial","neutral","mm","reserved"]:page.locator("#"+id).check()
            def output(source,raw,paper,no):
                consent();page.locator("#template-preview").click();wait_result("#preview-section")
                assert page.locator("#preview-section").is_visible(),page.locator("#error").inner_text()
                assert page.locator("#prepare").is_disabled()
                page.locator("#preview-confirm").check();page.locator("#prepare").click();wait_result("#plan-section")
                assert page.locator("#plan-section").is_visible(),page.locator("#error").inner_text()
                assert page.locator("#execute").is_disabled()
                page.locator("#confirm").check();page.locator("#execute").click();wait_result("#result-section",180)
                assert page.locator("#result-section").is_visible(),page.locator("#error").inner_text()
                outs={}
                for key in ["inventory","declaration","recipe","plan","zip","receipt"]:
                    with page.expect_download() as event:page.locator("#download-"+key).click()
                    outs[key]=Path(event.value.path()).read_bytes()
                plan=json.loads(outs["plan"]);rec=json.loads(outs["receipt"]);recipe=json.loads(outs["recipe"])
                assert plan["source"]["sha256"]==hashlib.sha256(raw).hexdigest() and recipe["sheet_profile"]["project_code"]==f"P{no}" and plan["scale"]==(50 if no==1 else 100)
                assert plan["native_titleblock"]["request"]["source_sha256"]==hashlib.sha256(template).hexdigest()
                assert plan["geometry_proof"]["counts"]["selected"]==2 and plan["geometry_proof"]["counts"]["selected_omitted"]==1
                assert rec["professional_approval"] is False and rec["source_plan_reproduced"] is True
                assert native.verify(source.name,raw,outs["inventory"],outs["declaration"],template,outs["recipe"],outs["plan"],plan["confirmation_sha256"],outs["zip"])==outs["receipt"]
                with zipfile.ZipFile(io.BytesIO(outs["zip"])) as z:
                    import fitz
                    with fitz.open(stream=z.read(f"views/AR/P{no}-A01.pdf"),filetype="pdf") as pdf:assert native.PARTIAL_SCOPE in pdf[0].get_text() and f"P{no}-A01" in pdf[0].get_text()
                return outs
            def open_profile():page.locator("#stationery-profile-panel > summary").click()
            def select_profile(path):
                if not page.locator("#profile-permission").is_checked():page.locator("#profile-permission").check()
                page.locator("#profile-file").set_input_files(path)
                if not page.locator("#profile-permission").is_checked():page.locator("#profile-permission").check()
            def inspect_profile(path,ok):
                select_profile(path);before=list(requests);page.locator("#profile-inspect").click();wait_result("#profile-preview",15)
                assert requests==before
                assert page.locator("#profile-preview").is_visible()==ok,(ok,page.locator("#error").inner_text())
            # First source and current project: all mapping and regions manual.
            load(a,t);project(floor1,wall1,high1,1)
            page.locator("#insert").select_option("0")
            for tag,role in {"ID":"sheet_id","REV":"revision","SCALE":"scale","PURPOSE":"purpose"}.items():page.locator(f'select[data-tag="{tag}"]').select_option(role)
            page.locator("#mapping input[data-handle]").first.check()
            for id,value in {"reserved-0":"255","reserved-1":"2","reserved-2":"405","reserved-3":"55","viewport-0":"15","viewport-1":"65","viewport-2":"405","viewport-3":"250"}.items():page.locator("#"+id).fill(value)
            open_profile();before=list(requests)
            with page.expect_download() as event:page.locator("#profile-export").click()
            profile_raw=Path(event.value.path()).read_bytes();profile=json.loads(profile_raw);pf=d/"profile.json";pf.write_bytes(profile_raw)
            assert requests==before and set(profile)=={"schema","template_identity","mode","catalog_sha256","request","placement","profile_sha256"}
            assert profile["schema"]=="office-native-stationery-profile/v1" and profile["mode"]=="block"
            wrapper,blockers=ordinary.template_inventory("paper.dxf",template)
            assert blockers==[] and profile["catalog_sha256"]==native.work.sha(native.work.canonical({k:v for k,v in wrapper.items() if k!="identity"}))
            assert b"Synthetic project" not in profile_raw and b"first.ifc" not in profile_raw and b"P1-A01" not in profile_raw and b"confirmation_sha256" not in profile_raw and b'"value"' not in profile_raw
            one=output(a,raw1,t,1)
            page.locator("#forget").click()
            # A currently inventoried different original cannot use the profile.
            load(b,bad)
            if not page.locator("#profile-export").is_visible():open_profile()
            inspect_profile(pf,False)
            assert page.locator("#insert").input_value()=="" and page.locator("#profile-apply").is_disabled()
            page.locator("#forget").click()
            # Fresh original + same exact template bytes, renamed. No inherited
            # project data, permissions, roles, paper, scale or confirmation.
            load(b,t2)
            if not page.locator("#profile-export").is_visible():open_profile()
            assert page.locator("#project-title").input_value()=="" and page.locator("#scale").input_value()==""
            # Rehashed attempt to include a hidden value in a role mapping.
            hostile=copy.deepcopy(profile);hostile["request"]["fields"][0]["value"]="OLD PROJECT"
            hostile["profile_sha256"]=native.work.sha(native.work.canonical({k:v for k,v in hostile.items() if k!="profile_sha256"}))
            hp=d/"hostile.json";hp.write_bytes(native.work.canonical(hostile))
            inspect_profile(hp,False);assert page.locator("#profile-apply").is_disabled()
            # Existing ordinary profile's small scientific-notation number
            # must survive selected-form decimal display and exact re-export.
            tiny=copy.deepcopy(profile);tiny["placement"]["reserved_rect_mm"][0]=1e-7
            tiny["profile_sha256"]=native.work.sha(native.work.canonical({k:v for k,v in tiny.items() if k!="profile_sha256"}))
            tinyraw=native.work.canonical(tiny);tinyfile=d/"tiny.json";tinyfile.write_bytes(tinyraw)
            inspect_profile(tinyfile,True);page.locator("#profile-apply").click()
            page.get_by_text("Aplicadas sólo las vinculaciones y regiones neutras",exact=False).wait_for()
            assert page.locator("#reserved-0").input_value()=="0.0000001"
            with page.expect_download() as event:page.locator("#profile-export").click()
            assert Path(event.value.path()).read_bytes()==tinyraw
            # Withdraw and re-inventory to prove preview does not silently
            # adopt fields on a fresh source before explicit apply.
            page.locator("#forget").click();load(b,t2)
            if not page.locator("#profile-export").is_visible():open_profile()
            inspect_profile(pf,True)
            assert page.locator("#insert").input_value()=="" and page.locator("#reserved-0").input_value()=="" and page.locator("#scale").input_value()==""
            before=list(requests);page.locator("#profile-apply").click()
            page.get_by_text("Aplicadas sólo las vinculaciones y regiones neutras",exact=False).wait_for()
            assert requests==before and page.locator("#insert").input_value()=="0" and page.locator("#reserved-0").input_value()=="255"
            assert all(not page.locator("#"+id).is_checked() for id in ["neutral","mm","reserved","partial","frame-confirm","preview-confirm","confirm"])
            assert page.locator("#project-title").input_value()=="" and page.locator("#scale").input_value()=="" and page.locator("#paper").input_value()==""
            assert page.locator("#plan-section").is_hidden() and page.locator("#result-section").is_hidden()
            project(floor2,wall2,high2,2)
            two=output(b,raw2,t2,2)
            assert json.loads(one["recipe"])["native_template"]["name"]!=json.loads(two["recipe"])["native_template"]["name"]
            assert json.loads(one["declaration"])["view"]["selected_occurrences"][0]["guid"]!=json.loads(two["declaration"])["view"]["selected_occurrences"][0]["guid"]
            # Real held profile read: permission can be revoked even while
            # the File's read is pending; the stale bytes must not reappear.
            page.evaluate("""()=>{const original=File.prototype.arrayBuffer;window.releaseProfileRead=null;File.prototype.arrayBuffer=function(){if(this.name==='profile.json')return new Promise(resolve=>{window.releaseProfileRead=()=>original.call(this).then(resolve)});return original.call(this)}}""")
            select_profile(pf);page.locator("#profile-inspect").click()
            end=time.monotonic()+10
            while time.monotonic()<end and not page.evaluate("()=>typeof window.releaseProfileRead==='function'"):page.wait_for_timeout(50)
            assert page.evaluate("()=>typeof window.releaseProfileRead==='function'")
            page.locator("#profile-permission").uncheck();page.evaluate("()=>{window.releaseProfileRead();delete File.prototype.arrayBuffer}")
            # Restore the native inherited Blob.arrayBuffer method.
            page.wait_for_timeout(300)
            assert page.locator("#profile-preview").is_hidden() and page.locator("#profile-apply").is_disabled()
            # Profile inspection must not survive withdrawing original-file
            # permission or changing the source, even for same-name files.
            inspect_profile(pf,True);page.locator("#source").set_input_files(a)
            assert not page.locator("#permission").is_checked() and page.locator("#profile-preview").is_hidden() and page.locator("#profile-apply").is_disabled() and page.locator("#result-section").is_hidden()
            assert not external and not errors,(external,errors)
            assert page.evaluate("()=>localStorage.length===0")
            browser.close()
        print("PASS: two distinct actual >16 MiB native drafts; 14 neutral mapping/region decisions → 4 profile controls (permission, select, inspect, apply); no project/scale/consent reuse; wrong/template/tampered/stale blocked; independent verify both")
    finally:
        server.should_exit=True;worker.join(timeout=10);sock.close()


if __name__=="__main__":run()
