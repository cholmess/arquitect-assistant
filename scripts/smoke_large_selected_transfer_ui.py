"""Actual local browser candidate-only transfer on synthetic IFC revisions."""
import copy
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright
import uvicorn

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
import ifcopenshell
import ifcopenshell.api
from app import local_large_selected_portal as portal
from app.core import large_selected_ifc_views as views
from app.core import large_selected_ifc_native as native
from app.core import large_selected_ifc_selection_transfer as transfer
from test_declared_ifc_views import fixture
from test_large_selected_ifc_views import choice
from test_large_selected_ifc_selection_transfer import renumber, _authored_hierarchy
from smoke_large_selected_portal_ui import neutral_template


def run():
    # Real authored continuity with source-local STEP renumber, one class
    # change and one absent GUID; all records are synthetic.
    raw,floor,wall,gear,high,upstairs=fixture()
    old=views.inventory("prior.ifc",raw);dec=views.work.canonical(choice(json.loads(old),floor,[wall,gear,high]))
    m=ifcopenshell.file.from_string(raw.decode());m.remove(m.by_id(high["step_id"]))
    ifcopenshell.api.run("root.reassign_class",m,product=m.by_id(gear["step_id"]),ifc_class="IfcFurniture")
    updated=renumber(m.to_string().encode())+b" "*(17*1024**2)
    current_floor={"step_id":floor["step_id"]+1000,"guid":floor["guid"]}
    # Separate duplicate GUID and authored membership change exercise.
    rawb,fb,wb,gb,hb,ub=fixture();mb=ifcopenshell.file.from_string(rawb.decode())
    space=ifcopenshell.api.run("root.create_entity",mb,ifc_class="IfcSpace")
    ifcopenshell.api.run("aggregate.assign_object",mb,products=[space],relating_object=mb.by_id(fb["step_id"]))
    ifcopenshell.api.run("spatial.assign_container",mb,products=[mb.by_id(gb["step_id"])],relating_structure=space)
    oldb=views.inventory("prior-b.ifc",mb.to_string().encode())
    dcb=choice(json.loads(oldb),fb,[wb,gb]);dcb["view"]["selected_occurrences"][1]["membership"]=views.MEMBERSHIP[1]
    decb=views.work.canonical(dcb)
    mb.by_id(hb["step_id"]).GlobalId=wb["guid"]
    ifcopenshell.api.run("spatial.assign_container",mb,products=[mb.by_id(gb["step_id"])],relating_structure=mb.by_id(fb["step_id"]))
    updatedb=mb.to_string().encode()
    # Exact same occurrence/storey GUIDs, distinct authored hierarchy IDs.
    mc,oldc,decc,fc,*_=_authored_hierarchy()
    for hop in next(x for x in json.loads(oldc)["storeys"] if x["guid"]==fc["guid"])["terminal_storey_guard"]["aggregation_chain"]:
        for k in ("parent","aggregation_relationship"):
            mc.by_id(hop[k]["step_id"]).GlobalId=ifcopenshell.guid.new()
    updatedc=mc.to_string().encode()
    template=neutral_template();token=secrets.token_urlsafe(32)
    sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen(128);port=sock.getsockname()[1];base=f"http://127.0.0.1:{port}"
    app=portal.create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    server=uvicorn.Server(uvicorn.Config(app,log_level="error",proxy_headers=False,access_log=False))
    worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);worker.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with tempfile.TemporaryDirectory() as td,sync_playwright() as pw:
            d=Path(td);cur=d/"current.ifc";curb=d/"current-b.ifc";paper=d/"paper.dxf";pa=d/"prior_inventory.json";pd=d/"prior_declaration.json";pab=d/"prior_inventory_b.json";pdb=d/"prior_declaration_b.json"
            for p,b in [(cur,updated),(curb,updatedb),(paper,template),(pa,old),(pd,dec),(pab,oldb),(pdb,decb)]:p.write_bytes(b)
            curc=d/"current-c.ifc";pac=d/"prior_inventory_c.json";pdc=d/"prior_declaration_c.json"
            for p,b in [(curc,updatedc),(pac,oldc),(pdc,decc)]:p.write_bytes(b)
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**opts);context=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True)
            posts=[];transfer_sizes=[];external=[];errors=[]
            def guard(route):
                if not route.request.url.startswith(base+"/"):external.append(route.request.url);route.abort()
                else:route.continue_()
            context.route("**/*",guard);page=context.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
            def record(r):
                if r.method=="POST":
                    posts.append(r.url.removeprefix(base))
                    if r.url.endswith("/selection-transfer"):transfer_sizes.append(len(r.post_data_buffer or b""))
            page.on("request",record);page.goto(base+"/#"+token)
            def wait_result(id,timeout=120):
                end=time.monotonic()+timeout
                while time.monotonic()<end:
                    if page.locator(id).is_visible() or page.locator("#error").text_content():return
                    page.wait_for_timeout(100)
                raise AssertionError("timeout "+id+" "+page.locator("#operation").text_content())
            def load(source,st):
                page.locator("#permission").check();page.locator("#source").set_input_files(source);page.locator("#template").set_input_files(paper)
                page.locator("#inventory-read").click();wait_result("#selection")
                assert page.locator("#selection").is_visible(),page.locator("#error").inner_text()
                page.locator("#storey").select_option(str(st["step_id"]))
                if not page.locator("#transfer-permission").is_visible():page.locator("#transfer-panel > summary").click()
                assert page.locator("#transfer-inventory").is_disabled() and page.locator("#transfer-declaration").is_disabled()
            def select_records(a,b):
                if not page.locator("#transfer-permission").is_checked():page.locator("#transfer-permission").check()
                page.locator("#transfer-inventory").set_input_files(a)
                if not page.locator("#transfer-permission").is_checked():page.locator("#transfer-permission").check()
                page.locator("#transfer-declaration").set_input_files(b)
                if not page.locator("#transfer-permission").is_checked():page.locator("#transfer-permission").check()
                assert page.locator("#transfer-run").is_disabled()
            def query(expect=True):
                page.locator("#transfer-confirm").check();page.locator("#transfer-run").click();wait_result("#transfer-result",40)
                assert page.locator("#transfer-result").is_visible()==expect,page.locator("#error").inner_text()
                return json.loads(page.locator("#transfer-json").text_content()) if expect else None
            load(cur,current_floor);before=list(posts);select_records(pa,pd);assert posts==before
            report=query();assert posts[-1]=="/selection-transfer" and transfer_sizes[-1]<100000
            assert report["counts"]=={"candidate_requires_individual_review":1,"class_changed":1,"guid_not_observed":1}
            assert all(report[k] is False for k in ("selection_created","geometry_compared","original_sources_reread","professional_approval"))
            assert page.locator("#occurrences input:checked").count()==0 and "0 seleccionadas" in page.locator("#selection-count").inner_text()
            candidate=page.locator(f'#transfer-rows input[data-current-step="{wall["step_id"]+1000}"]')
            assert candidate.count()==1 and not candidate.is_checked()
            candidate.check();assert page.locator("#occurrences input:checked").count()==0 and page.locator("#transfer-apply").is_enabled()
            before=list(posts);page.locator("#transfer-apply").click()
            assert posts==before and page.locator("#transfer-result").is_hidden() and page.locator(f'#occurrences input[data-step="{wall["step_id"]+1000}"]').is_checked()
            assert page.locator("#role").input_value()=="" and page.locator("#frame").input_value()=="" and page.locator("#plane").input_value()=="" and page.locator("#scale").input_value()=="" and page.locator("#plan-section").is_hidden()
            # A fresh candidate lookup does not precheck a previously
            # declared occurrence. Form edits hide candidate UI but retain
            # the operator's already explicit current selection.
            query();assert page.locator(f'#transfer-rows input[data-current-step="{wall["step_id"]+1000}"]').is_disabled()
            assert not page.locator(f'#transfer-rows input[data-current-step="{wall["step_id"]+1000}"]').is_checked()
            page.locator("#role").fill("fresh-cut");assert page.locator("#transfer-result").is_hidden() and page.locator(f'#occurrences input[data-step="{wall["step_id"]+1000}"]').is_checked()
            # Genuine current candidate transfer did not copy the declaration;
            # explicitly enter all fresh plan decisions and bind to the current
            # IFC. No native generation without a separate exact confirmation.
            for id,value in {"view-id":"NEW","role":"fresh-cut","plane":"1.2","bottom":"0","top":"3","frame":"Current SI frame declared",
                "recipe-id":"CURRENT-ONLY","project-code":"P2","project-title":"Current synthetic","office":"Synthetic","level":"Current floor",
                "sheet-id":"NEW01","title":"Current selected cut","revision":"R2","date":"2000-01-01","prepared-by":"Synthetic",
                "reserved-0":"255","reserved-1":"2","reserved-2":"405","reserved-3":"55","viewport-0":"15","viewport-1":"65","viewport-2":"405","viewport-3":"250"}.items():page.locator("#"+id).fill(value)
            for id,value in {"palette":"arquitectura","mode":"section","paper":"A3","scale":"75","insert":"0"}.items():page.locator("#"+id).select_option(value)
            for tag,role in {"ID":"sheet_id","REV":"revision","SCALE":"scale","PURPOSE":"purpose"}.items():page.locator(f'select[data-tag="{tag}"]').select_option(role)
            page.locator("#mapping input[data-handle]").first.check()
            for id in ["frame-confirm","partial","neutral","mm","reserved"]:page.locator("#"+id).check()
            page.locator("#template-preview").click();wait_result("#preview-section");assert page.locator("#preview-section").is_visible(),page.locator("#error").inner_text()
            page.locator("#preview-confirm").check();page.locator("#prepare").click();wait_result("#plan-section",150)
            assert page.locator("#plan-section").is_visible(),page.locator("#error").inner_text()
            plan=json.loads(page.locator("#plan-json").text_content());proof=plan["geometry_proof"]
            assert plan["source"]["sha256"]==hashlib.sha256(updated).hexdigest() and proof["view"]["selected_occurrences"]==[{**wall,"step_id":wall["step_id"]+1000,"membership":"unique_direct_storey"}]
            assert proof["view"]["view_id"]=="NEW" and proof["view"]["declared_role"]=="fresh-cut" and plan["scale"]==75 and page.locator("#execute").is_disabled() and "/execute" not in posts
            # Rehashed false candidate response for an actual request must
            # fail independent row reconstruction, without changing an
            # already manually declared current selection.
            forged=copy.deepcopy(report);row=next(r for r in forged["rows"] if r["current_candidate"] is not None);row["current_candidate"]["step_id"]+=1
            forged["report_sha256"]=views.proposal_id({k:v for k,v in forged.items() if k!="report_sha256"})
            page.route(base+"/selection-transfer",lambda route:route.fulfill(status=200,content_type="application/json",body=views.work.canonical(forged)))
            query(False);page.unroute(base+"/selection-transfer")
            assert page.locator(f'#occurrences input[data-step="{wall["step_id"]+1000}"]').is_checked() and page.locator("#transfer-apply").is_disabled()
            # Coherently resealed *prior* records with contradictory
            # aggregation relationship parent in an unrelated level are not
            # accepted as candidate input, even when the prior declaration
            # binds the new inventory digest. Browser preflight refuses it.
            contradiction=json.loads(old)
            other=next(x for x in contradiction["storeys"] if x["guid"]!=floor["guid"])
            other["terminal_storey_guard"]["aggregation_chain"][0]["parent"]={"step_id":999999,"guid":"0"*22,"type":"IfcBuilding"}
            contradiction["inventory_sha256"]=views.proposal_id({k:v for k,v in contradiction.items() if k!="inventory_sha256"})
            altered_dec=json.loads(dec);altered_dec["inventory_sha256"]=contradiction["inventory_sha256"]
            alt_i=d/"altered_inventory.json";alt_d=d/"altered_declaration.json"
            alt_i.write_bytes(views.work.canonical(contradiction));alt_d.write_bytes(views.work.canonical(altered_dec))
            select_records(alt_i,alt_d);before=list(posts);query(False)
            assert posts==before and page.locator("#transfer-apply").is_disabled()
            select_records(pa,pd)
            # Actual newly chosen storey is not silently treated as same.
            page.locator("#storey").select_option(str(next(s["step_id"] for s in json.loads(page.locator("#inventory-json").text_content())["storeys"] if s["guid"]!=floor["guid"])))
            assert page.locator("#transfer-result").is_hidden() and "0 seleccionadas" in page.locator("#selection-count").inner_text()
            other=query();assert other["counts"]=={"chosen_storey_guid_differs":3} and page.locator("#transfer-rows input").count()==0
            # Actual duplicate GUID and changed space membership: no candidates.
            page.locator("#forget").click();load(curb,fb);select_records(pab,pdb);bad=query()
            assert bad["counts"]=={"ambiguous_guid":1,"authored_membership_scope_changed":1} and page.locator("#transfer-rows input").count()==0 and page.locator("#transfer-apply").is_disabled()
            # Held prior File read invalidated by permission withdrawal.
            page.evaluate("""()=>{const original=File.prototype.arrayBuffer;window.releasePriorRead=null;File.prototype.arrayBuffer=function(){if(this.name==='prior_inventory_b.json')return new Promise(resolve=>{window.releasePriorRead=()=>original.call(this).then(resolve)});return original.call(this)}}""")
            page.locator("#transfer-confirm").check();page.locator("#transfer-run").click()
            end=time.monotonic()+10
            while time.monotonic()<end and not page.evaluate("()=>typeof window.releasePriorRead==='function'"):page.wait_for_timeout(50)
            assert page.evaluate("()=>typeof window.releasePriorRead==='function'")
            before=list(posts);page.locator("#transfer-permission").uncheck();page.evaluate("()=>{window.releasePriorRead();delete File.prototype.arrayBuffer}")
            page.wait_for_timeout(300);assert posts==before and page.locator("#transfer-result").is_hidden() and page.locator("#transfer-apply").is_disabled()
            page.locator("#forget").click();load(curc,fc);select_records(pac,pdc)
            abstained=query();witness=abstained["storey_ancestry_abstention"]
            assert abstained["schema"]==transfer.REPORT and abstained["counts"]=={"authored_storey_ancestry_changed":2}
            assert [hop["parent"]["type"] for hop in witness["prior_chain"]]==["IfcBuilding","IfcSite","IfcProject"]
            assert witness["differences"][0]["categories"]==["aggregation_relationship_guid_changed","parent_guid_changed"]
            assert page.locator("#transfer-rows input").count()==0 and page.locator("#transfer-apply").is_disabled()
            assert page.locator("#transfer-ancestry").is_visible()
            visible=page.locator("#transfer-ancestry-differences").inner_text()
            assert "Cambió el GUID de la relación de agregación" in visible and "Cambió el GUID del padre escrito" in visible
            assert witness["prior_chain"][0]["parent"]["guid"] in visible and witness["current_chain"][0]["parent"]["guid"] in visible
            # Coherent forged/resealed explanatory data is not accepted just
            # because all row statuses and report digest still match.
            for variant in ("wrong_parent","wrong_categories","wrong_step","missing_witness","legacy_v1"):
                forged=copy.deepcopy(abstained)
                if variant=="wrong_parent":forged["storey_ancestry_abstention"]["current_chain"][0]["parent"]["guid"]="0"*22
                elif variant=="wrong_categories":forged["storey_ancestry_abstention"]["differences"][0]["categories"]=["parent_guid_changed"]
                elif variant=="wrong_step":forged["storey_ancestry_abstention"]["prior_chain"][0]["child"]["step_id"]+=1
                elif variant=="missing_witness":forged["storey_ancestry_abstention"]=None
                else:
                    forged["schema"]="large-selected-ifc-selection-transfer-worklist/v1";del forged["storey_ancestry_abstention"]
                forged["report_sha256"]=views.proposal_id({k:v for k,v in forged.items() if k!="report_sha256"})
                page.route(base+"/selection-transfer",lambda route:route.fulfill(status=200,content_type="application/json",body=views.work.canonical(forged)))
                query(False);page.unroute(base+"/selection-transfer")
                assert page.locator("#transfer-apply").is_disabled() and "0 seleccionadas" in page.locator("#selection-count").inner_text()
                assert page.locator("#transfer-ancestry").is_hidden() and page.locator("#transfer-ancestry-differences").inner_text()==""
            assert page.evaluate("()=>localStorage.length===0") and page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth+1")
            assert not external and not errors,(external,errors)
            browser.close()
        print("PASS: real synthetic STEP-renumber/class/missing and duplicate/space transfer; explicit individual selection, fresh current-source plan only, forged/stale reject, actual hierarchy abstention + 5 resealed witness/legacy refusals, no auto execute/storage")
    finally:
        server.should_exit=True;worker.join(timeout=10);sock.close()


if __name__=="__main__":run()
