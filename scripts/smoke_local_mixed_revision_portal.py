"""Actual small original synthetic revisions; no-code explicit pairs, report only."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright,expect
from smoke_exact_response import ControlledResponse,ExactResponseCapture
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
from app.local_work_order_portal import create_app
from app.local_mixed_revision_portal import ROUTE
from app.core import mixed_revision_transport as transport,drawing_production_work_order as work
from test_mixed_plan_revision import bundle,labelled,revise

def run():
    args,ids,_=labelled(False);a=bundle(args);b=revise(a,ids,shift_gear=True,tag=True);sides={"prior":a,"current":b}
    token=secrets.token_urlsafe(32);sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];base=f"http://127.0.0.1:{port}"
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    mixed=ControlledResponse(app,"/mixed-drawing-plan");control=ControlledResponse(mixed,ROUTE);capture=ExactResponseCapture(control,ROUTE)
    server=uvicorn.Server(uvicorn.Config(capture,log_level="warning",proxy_headers=False,access_log=False));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as pw:
            opts={"headless":True}
            if os.getenv("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**opts);page=browser.new_page(viewport={"width":390,"height":844},accept_downloads=True);page.set_default_timeout(30000)
            posts=[];urls=[];errors=[];page.on("request",lambda r:(urls.append(r.url),posts.append(r.url) if r.method=="POST" else None));page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(base+"/#"+token);page.locator("#mixed-revision-panel > summary").click()
            def f(side,k,data=None):
                fixture=sides[side];return {"name":fixture[k+"_name"] if k in ("source","template") else k+".json","mimeType":"application/octet-stream","buffer":fixture[k] if data is None else data}
            for s in sides:
                for k in transport.KEYS:page.locator("#mr-"+s+"-"+k).set_input_files(f(s,k))
            panel=page.locator("#mr-pairs");expect(panel.locator("select")).to_have_count(2)
            go=page.locator("#mr-compare");frame=page.locator("#mr-frame");dl=page.locator("#mr-download")
            assert panel.locator("select").evaluate_all("xs=>xs.every(x=>!x.value)") and not posts
            frame.check();expect(go).to_be_disabled()
            def choose():
                panel.locator('select[data-prior="A"]').select_option("A")
                panel.locator('select[data-prior="E"]').select_option("E")
                frame.check();expect(go).to_be_enabled()
            panel.locator('select[data-prior="A"]').select_option("E");panel.locator('select[data-prior="E"]').select_option("E")
            expect(go).to_be_disabled();assert not posts
            choose()
            with page.expect_response(lambda r:r.url.endswith(ROUTE),timeout=30000) as event:go.click()
            raw=capture.take(ROUTE,event.value);r=json.loads(raw)
            expect(page.locator("#mr-result")).to_be_visible();expect(dl).to_be_enabled()
            assert r["counts"]["comparable_selected_scope_pairs"]==2 and all(r[k] is False for k in transport.FLAGS)
            assert any(x["status"]=="changed_observed_selected_endpoints" for v in r["view_pairs"] for x in v["selected_rows"])
            assert page.locator("#mr-report-sha").text_content().endswith(transport.op.native.sha(raw))
            with page.expect_download() as download:dl.click()
            assert Path(download.value.path()).read_bytes()==raw
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth") and len(posts)==1
            # Cached actual worker-produced success, no repeated kernel
            # work. A fully resealed transport must still conserve exact
            # pinned derivable unit facts and placement witness structure.
            def unit_hash(x):
                for row in x['view_pairs']:
                    for side in ('prior_scope','current_scope'):row[side]['unit_semantics_sha256']='f'*64
            def chain_identity(x):
                x['view_pairs'][0]['prior_scope']['storey_placement_witness']['chain'][0]['local_placement_step_id']='NOT-STEP'
            def witness_digest(x):x['prior']['storey_placement_witness_sha256']='f'*64
            def witness_missing(x):x['prior']['storey_placement_witness_sha256']=None
            def selected_status(x):
                row=next(v for v in x['view_pairs'] if v['selected_rows'])
                row['selected_rows'][0]['status']='changed_observed_selected_endpoints' if row['selected_rows'][0]['status']!='changed_observed_selected_endpoints' else 'same_observed_selected_endpoints'
            fake={'raw':raw}
            def spoof(route):route.fulfill(status=200,content_type='application/json',body=fake['raw'])
            page.route('**'+ROUTE,spoof)
            for attack in (unit_hash,chain_identity,witness_digest,witness_missing,selected_status):
                x=json.loads(raw);attack(x);x['report_sha256']=transport.op.native.proposal_id({k:v for k,v in x.items() if k!='report_sha256'})
                fake['raw']=work.canonical(x);go.click();expect(page.locator('#mr-operation')).to_be_empty(timeout=30000)
                expect(page.locator('#mr-error')).not_to_be_empty();expect(dl).to_be_disabled();expect(page.locator('#mr-result')).to_be_hidden()
            page.unroute('**'+ROUTE,spoof)
            before=len(posts)
            # Rehashed wrong source/report must fail despite actual backend 200.
            def mutate(actual,headers):
                x=json.loads(actual);x["current"]["source"]["sha256"]="f"*64
                x["report_sha256"]=transport.op.native.proposal_id({k:v for k,v in x.items() if k!="report_sha256"})
                return work.canonical(x),headers
            ticket=control.arm(mutate)
            go.click();original=ticket.exact();assert json.loads(original)["current"]["source"]["sha256"]==work.ident(b["source"])["sha256"]
            expect(page.locator("#mr-error")).not_to_be_empty();expect(dl).to_be_disabled();assert len(posts)==before+1
            # Same filename, changed raw data invalidates all pairs/report,
            # refuses stale plan/source and cannot trigger another API call.
            page.locator("#mr-current-source").set_input_files(f("current","source",b["source"]+b"\n"))
            expect(page.locator("#mr-error")).not_to_be_empty();expect(go).to_be_disabled();expect(panel.locator("select")).to_have_count(0)
            assert not frame.is_checked() and len(posts)==before+1
            page.locator("#mr-current-source").set_input_files(f("current","source"));expect(panel.locator("select")).to_have_count(2)
            choose()
            # Another portal mode in progress blocks comparison; release leaves
            # the original explicit pair/consent unchanged.
            page.locator("#mixed-panel > summary").click()
            for k in ("recipe","inventory","declaration","source","template"):page.locator("#mixed-"+k).set_input_files(f("prior",k))
            mp=page.locator("#mixed-prepare");expect(mp).to_be_enabled()
            mt=mixed.arm(hold=True)
            try:
                mp.click();mt.exact();expect(go).to_be_disabled()
            finally:mt.release.set()
            expect(go).to_be_enabled()
            # Cancellation after real successful worker but before body arrives
            # must not create a downloadable result. Server admission cleanup
            # during actual worker cancellation is separately tested with PIDs.
            ct=control.arm(hold=True)
            try:
                go.click();ct.exact();expect(page.locator("#mr-cancel")).to_be_enabled();page.locator("#mr-cancel").click()
                expect(dl).to_be_disabled();expect(page.locator("#mr-result")).to_be_hidden()
            finally:ct.release.set()
            expect(go).to_be_enabled()
            assert all(u.startswith(base+"/") for u in urls) and not errors
            assert page.evaluate("localStorage.length===0&&sessionStorage.length===0")
            assert all(("/mixed-plan-revision" in p or "/mixed-drawing-plan" in p) and "execute" not in p for p in posts)
            browser.close()
        print("PASS: explicit 12-file two-plan comparison, no auto pairs/approval/reissue, exact report download; forged report/stale same-name input/duplicate pairs/external busy/cancel refused")
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
