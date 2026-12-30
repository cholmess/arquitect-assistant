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
import tempfile

import uvicorn
from playwright.sync_api import sync_playwright,expect
from smoke_exact_response import ControlledResponse,ExactResponseCapture
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
from app.local_work_order_portal import create_app
from app.local_mixed_revision_portal import ROUTE
from app.core import mixed_revision_transport as transport,drawing_production_work_order as work
from test_mixed_plan_revision import bundle,labelled,revise

def run(pairing_only=False):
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
            def exact_pairing_download(report,declared):
                expected=work.canonical({"schema":"mixed-native-plan-pairing/v1","prior_plan":work.ident(sides["prior"]["plan"]),"current_plan":work.ident(sides["current"]["plan"]),"confirm_same_project_frame_no_transform":True,"view_pairs":declared})
                button=page.locator("#mr-download-pairing");expect(button).to_be_enabled()
                with page.expect_download() as event:button.click()
                saved=Path(event.value.path()).read_bytes()
                assert saved==expected and work.ident(saved)==report["pairing_raw"]
            if pairing_only:
                for side in ("prior","current"):
                    for k in transport.KEYS:page.locator("#mr-"+side+"-"+k).set_input_files(f(side,k))
                panel=page.locator("#mr-pairs");expect(panel.locator("select")).to_have_count(2)
                frame=page.locator("#mr-frame");go=page.locator("#mr-compare");pair_dl=page.locator("#mr-download-pairing")
                expect(pair_dl).to_be_disabled()
                for v in ("A","E"):panel.locator('select[data-prior="'+v+'"]').select_option(v)
                frame.check();expect(go).to_be_enabled()
                with page.expect_response(lambda r:r.url.endswith(ROUTE),timeout=30000) as ev:go.click()
                raw=capture.take(ROUTE,ev.value);report=json.loads(raw);expect(page.locator("#mr-result")).to_be_visible()
                exact_pairing_download(report,[{"prior_view_id":v,"current_view_id":v} for v in ("A","E")])
                guide=page.get_by_text("Opcional · preparar paquete de revisión histórica/actual por CLI local",exact=True);guide.click()
                expect(page.locator("#mr-review-handoff-status")).to_contain_text("Pares completos")
                assert len(posts)==1
                panel.locator('select[data-prior="A"]').select_option("");expect(pair_dl).to_be_disabled();expect(page.locator("#mr-review-handoff-status")).to_be_empty()
                with page.expect_response(lambda r:r.url.endswith(ROUTE),timeout=30000) as ev:go.click()
                raw=capture.take(ROUTE,ev.value);report=json.loads(raw);expect(page.locator("#mr-result")).to_be_visible()
                exact_pairing_download(report,[{"prior_view_id":"E","current_view_id":"E"}])
                expect(page.locator("#mr-review-handoff-status")).to_contain_text("Pares incompletos")
                frame.uncheck();expect(pair_dl).to_be_disabled()
                assert len(posts)==2 and all(x.endswith(ROUTE) for x in posts)
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0") and not errors and all(x.startswith(base+"/") for x in urls)
                browser.close();print("PASS exact verified complete/partial pairing raw downloads, CLI handoff scope, stale revocation, no new route/storage/generation",flush=True);return
            # Batch names for JSON roles are intentionally misleading and
            # selection order shuffled. Only exact raw plan pins may assign.
            def lot(side):
                names={'plan':'inventory-looking.json','inventory':'recipe-looking.json','recipe':'plan-looking.json','declaration':'other.json'}
                rows=[]
                for k in ('recipe','source','plan','template','declaration','inventory'):
                    item=f(side,k)
                    if k in names:item['name']=names[k]
                    rows.append(item)
                return rows
            def batch(side,key):return page.locator('#mr-'+side+'-batch-'+key)
            def open_batch(side):
                detail=batch(side,'files').locator('xpath=../..')
                if not detail.evaluate('e=>e.open'):detail.locator('summary').first.click()
            def select_batch(side,rows):
                open_batch(side);batch(side,'files').set_input_files(rows)
            def review_batch(side,accepted=True):
                batch(side,'review').click()
                if accepted:
                    expect(batch(side,'apply')).to_be_enabled(timeout=30000)
                    expect(batch(side,'status')).to_contain_text('Coinciden los seis archivos por huellas')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                else:
                    expect(batch(side,'status')).to_contain_text('No hay una asignación exacta completa')
                    expect(batch(side,'apply')).to_be_disabled()
                assert not posts or all(p.endswith(ROUTE) or '/mixed-drawing-plan' in p for p in posts)
            def apply_batch(side):
                batch(side,'apply').click();expect(batch(side,'status')).to_contain_text('Seis archivos aplicados')
                assigned=page.locator('#mr-'+side+'-assigned')
                for name in ('inventory-looking.json','recipe-looking.json','plan-looking.json','other.json'):expect(assigned).to_contain_text(name)
                assert page.locator('#mr-'+side+' input[type=file]').evaluate_all('xs=>xs.every(x=>!x.value)') and not page.locator('#mr-'+side+'-manual').evaluate('e=>e.open')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            # Count/name/aggregate bounds occur before reading any file.
            page.evaluate("()=>{const f=File.prototype.arrayBuffer;window.__batchReads=0;File.prototype.arrayBuffer=function(){window.__batchReads++;return f.call(this)}}")
            select_batch('prior',lot('prior')[:-1]);expect(batch('prior','status')).to_contain_text('falta 1 archivo');expect(batch('prior','review')).to_be_disabled()
            select_batch('prior',lot('prior')+[{'name':'extra.json','mimeType':'application/json','buffer':b'{}'}]);expect(batch('prior','status')).to_contain_text('archivo de más');expect(batch('prior','review')).to_be_disabled()
            badname=lot('prior');badname[0]['name']='unsupported.txt';select_batch('prior',badname);expect(batch('prior','status')).to_contain_text('fuera de límites');expect(batch('prior','review')).to_be_disabled()
            # A full-size sparse synthetic set has exactly 32 MiB of file
            # bytes, so framing cannot fit. No selected file is read.
            with tempfile.TemporaryDirectory() as td:
                paths=[]
                for name,size in [('large.ifc',16*1024*1024),('large.dxf',15*1024*1024),*[(str(i)+'.json',256*1024) for i in range(4)]]:
                    path=Path(td)/name
                    with path.open('wb') as file:file.truncate(size)
                    paths.append(str(path))
                select_batch('prior',paths);expect(batch('prior','status')).to_contain_text('32 MiB');expect(batch('prior','review')).to_be_disabled()
                assert page.evaluate('window.__batchReads')==0
            assert page.evaluate('window.__batchReads')==0 and not posts
            # Duplicate recipe replaces inventory: ambiguous/missing exact
            # roles; a changed same-name IFC never matches its plan pin.
            duplicate=lot('prior');duplicate[-1]={'name':'same-recipe.json','mimeType':'application/json','buffer':a['recipe']};select_batch('prior',duplicate);review_batch('prior',False)
            expect(batch('prior','proposal')).to_contain_text('Inventario JSON exacto: falta coincidencia exacta')
            expect(batch('prior','proposal')).to_contain_text('Receta JSON exacta: ambiguo')
            changed=lot('prior');changed[1]['buffer']=a['source']+b'\n';select_batch('prior',changed);review_batch('prior',False)
            expect(batch('prior','proposal')).to_contain_text('IFC original: falta coincidencia exacta')
            # Forged plan self-digest, and duplicate valid plan, refuse.
            forged=lot('prior');q=json.loads(a['plan']);q['confirmation_sha256']='f'*64;forged[2]['buffer']=work.canonical(q);select_batch('prior',forged);review_batch('prior',False);expect(batch('prior','proposal')).to_contain_text('Falta un plan JSON')
            two=lot('prior');two[-1]={'name':'second-plan.json','mimeType':'application/json','buffer':a['plan']};select_batch('prior',two);review_batch('prior',False);expect(batch('prior','proposal')).to_contain_text('Planes JSON exactos ambiguos')
            # Cancel a real File.arrayBuffer promise after its authorized
            # read returns but before the local review receives it.
            page.evaluate("()=>{const original=File.prototype.arrayBuffer;File.prototype.arrayBuffer=async function(){const raw=await original.call(this);if(window.__holdBatchRead){window.__holdBatchRead=false;await new Promise(resolve=>window.__releaseBatchRead=resolve);}return raw;}}")
            select_batch('prior',lot('prior'));page.evaluate("window.__holdBatchRead=true");batch('prior','review').click()
            for _ in range(200):
                if page.evaluate("Boolean(window.__releaseBatchRead)"):break
                page.wait_for_timeout(25)
            assert page.evaluate("Boolean(window.__releaseBatchRead)")
            batch('prior','discard').click();page.evaluate("window.__releaseBatchRead();window.__releaseBatchRead=null")
            expect(batch('prior','apply')).to_be_disabled();expect(batch('prior','proposal')).to_be_hidden();assert not posts
            # Preview is not apply. Cancel and manual selection invalidate
            # pending mapping and require a new explicit preview.
            select_batch('prior',lot('prior'));review_batch('prior');expect(page.locator('#mr-prior-assigned')).not_to_contain_text('inventory-looking.json')
            batch('prior','discard').click();expect(batch('prior','apply')).to_be_disabled();expect(page.locator('#mr-prior-assigned')).not_to_contain_text('inventory-looking.json')
            select_batch('prior',lot('prior'));review_batch('prior')
            page.locator('#mr-prior-source').set_input_files(f('prior','source',a['source']+b'\n'));expect(batch('prior','apply')).to_be_disabled();expect(page.locator('#mr-prior-assigned')).to_contain_text(a['source_name'])
            select_batch('prior',lot('prior'));review_batch('prior')
            # Explicitly discard a pending application while its actual file
            # read is held. The old manual assignment must survive, and the
            # stale callback cannot add the other five files on release.
            before_assignment=page.locator('#mr-prior-assigned li').all_text_contents()
            expect(page.locator('#mr-prior-assigned-title')).to_have_text('1/6 archivos asignados a este lado')
            page.evaluate("window.__holdBatchRead=true");batch('prior','apply').click()
            for _ in range(200):
                if page.evaluate("Boolean(window.__releaseBatchRead)"):break
                page.wait_for_timeout(25)
            assert page.evaluate("Boolean(window.__releaseBatchRead)")
            batch('prior','discard').click();page.evaluate("window.__releaseBatchRead();window.__releaseBatchRead=null")
            expect(batch('prior','apply')).to_be_disabled();expect(batch('current','files')).to_be_enabled()
            expect(page.locator('#mr-prior-assigned-title')).to_have_text('1/6 archivos asignados a este lado')
            assert page.locator('#mr-prior-assigned li').all_text_contents()==before_assignment and not posts
            select_batch('prior',lot('prior'));review_batch('prior')
            expect(page.locator('#mr-prior-assigned-title')).to_have_text('1/6 archivos asignados a este lado')
            assert page.locator('#mr-prior-assigned li').all_text_contents()==before_assignment
            # Blind operator clicked Apply then immediately picked the other
            # batch before recomputing hashes completed. Hold the actual
            # original file read; both pickers must visibly lock until commit
            # (or explicit discard), rather than silently losing intent.
            page.evaluate("window.__holdBatchRead=true");batch('prior','apply').click()
            for _ in range(200):
                if page.evaluate("Boolean(window.__releaseBatchRead)"):break
                page.wait_for_timeout(25)
            assert page.evaluate("Boolean(window.__releaseBatchRead)")
            expect(batch('prior','status')).to_contain_text('Espera a que aparezcan seis archivos asignados')
            for side in ('prior','current'):
                expect(batch(side,'files')).to_be_disabled()
                for k in transport.KEYS:expect(page.locator('#mr-'+side+'-'+k)).to_be_disabled()
            expect(batch('prior','discard')).to_be_enabled();expect(page.locator('#mr-compare')).to_be_disabled()
            assert not posts
            page.evaluate("window.__releaseBatchRead();window.__releaseBatchRead=null")
            expect(batch('prior','status')).to_contain_text('Seis archivos aplicados')
            expect(batch('current','files')).to_be_enabled()
            prior_assigned=page.locator('#mr-prior-assigned');prior_title=page.locator('#mr-prior-assigned-title')
            expect(prior_title).to_have_text('6/6 archivos asignados a este lado')
            prior_list=prior_assigned.locator('li').all_text_contents();assert len(prior_list)==6
            for name in ('inventory-looking.json','recipe-looking.json','plan-looking.json','other.json'):expect(prior_assigned).to_contain_text(name)
            assert page.locator('#mr-prior input[type=file]').evaluate_all('xs=>xs.every(x=>!x.value)') and not page.locator('#mr-prior-manual').evaluate('e=>e.open')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth') and not posts
            select_batch('current',lot('current'))
            expect(prior_title).to_have_text('6/6 archivos asignados a este lado')
            expect(batch('prior','status')).to_contain_text('6/6 archivos asignados conservados')
            assert prior_assigned.locator('li').all_text_contents()==prior_list
            review_batch('current');expect(page.locator('#mr-pairs select')).to_have_count(0);assert not posts
            expect(prior_title).to_have_text('6/6 archivos asignados a este lado')
            assert prior_assigned.locator('li').all_text_contents()==prior_list
            # Source and template exact filenames/bytes; JSON names order
            # irrelevant. The authoritative assigned list reflects roles.
            expect(batch('current','proposal')).to_contain_text('Plan JSON exacto: inventory-looking.json')
            expect(batch('current','proposal')).to_contain_text('Inventario JSON exacto: recipe-looking.json')
            apply_batch('current');assert not posts
            expect(prior_title).to_have_text('6/6 archivos asignados a este lado')
            expect(page.locator('#mr-current-assigned-title')).to_have_text('6/6 archivos asignados a este lado')
            assert prior_assigned.locator('li').all_text_contents()==prior_list
            current_list=page.locator('#mr-current-assigned li').all_text_contents();assert len(current_list)==6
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
            # Distinct actual A/B plans, not same-file placeholders.
            # Both independently selected sides must retain their original
            # raw bytes through opposite-side batch preview and apply.
            for side,fixture in sides.items():
                for k in ('inventory','declaration','recipe','plan'):assert r[side][k]==work.ident(fixture[k])
                for k in ('source','template'):assert r[side][k]=={'name':fixture[k+'_name'],**work.ident(fixture[k])}
                assert r[side]['exact_plan_reproduced'] is True
            assert r['prior']['source']['sha256']!=r['current']['source']['sha256']

            assert any(x["status"]=="changed_observed_selected_endpoints" for v in r["view_pairs"] for x in v["selected_rows"])
            assert page.locator("#mr-report-sha").text_content().endswith(transport.op.native.sha(raw))
            cards=page.locator('#mr-pair-results > details');expect(cards).to_have_count(2)
            for i,row in enumerate(r['view_pairs']):
                card=cards.nth(i);expect(card.locator('summary').first).to_contain_text('Vista '+row['prior_view_id']+' → '+row['current_view_id'])
                expect(card.locator('summary').first).to_contain_text('Comparación acotada')
                c=row['selected_status_counts']
                expect(card).to_contain_text('Extremos observados iguales: '+str(c.get('same_observed_selected_endpoints',0)))
                expect(card).to_contain_text('Extremos observados distintos: '+str(c.get('changed_observed_selected_endpoints',0)))
                expect(card).to_contain_text('Omitidas en ambos · mismo motivo: '+str(c.get('both_omitted_same_reason',0)))
                expect(card).to_contain_text('Sólo seleccionadas antes: '+str(c.get('prior_selection_only',0)))
            eq=cards.nth(1)
            expect(eq).to_contain_text('evidencia de Tag distinta: 1')
            expect(eq).to_contain_text('Mismo orden de pares de contexto declarados')
            expect(eq).to_contain_text('REV R2')
            eq.get_by_text('Ver diferencias de evidencia de Tag (1)',exact=True).click()
            expect(eq).to_contain_text('EQ-L01 → EQ-L02')
            eq.get_by_text('Ver campos de lámina distintos (2)',exact=True).click()
            expect(eq).to_contain_text('Revisión: R1 → R2')
            eq.locator('summary').first.press('Space');assert not eq.evaluate('e=>e.open')
            eq.locator('summary').first.press('Enter');assert eq.evaluate('e=>e.open')
            expect(page.locator('#mr-raw')).to_be_hidden();page.locator('#mr-raw-details > summary').press('Enter')
            expect(page.locator('#mr-raw')).to_be_visible();assert page.locator('#mr-raw').text_content().encode()==raw
            page.locator('#mr-raw-details > summary').press('Space')
            with page.expect_download() as download:dl.click()
            assert Path(download.value.path()).read_bytes()==raw
            exact_pairing_download(r,[{"prior_view_id":v,"current_view_id":v} for v in ("A","E")])
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth") and len(posts)==1
            # Editing a pair after a successful result clears all rendered
            # evidence, not just the outer result visibility.
            panel.locator('select[data-prior="A"]').select_option('')
            expect(page.locator('#mr-result')).to_be_hidden();expect(cards).to_have_count(0);expect(page.locator('#mr-raw')).to_be_empty();expect(dl).to_be_disabled();expect(page.locator('#mr-download-pairing')).to_be_disabled()
            choose()
            select_batch('current',lot('current'));review_batch('current')
            expect(page.locator('#mr-result')).to_be_hidden();expect(cards).to_have_count(0);expect(page.locator('#mr-raw')).to_be_empty();expect(dl).to_be_disabled();expect(panel.locator('select')).to_have_count(0);assert not frame.is_checked() and len(posts)==1
            expect(prior_title).to_have_text('6/6 archivos asignados a este lado')
            expect(batch('prior','status')).to_contain_text('6/6 archivos asignados conservados')
            assert prior_assigned.locator('li').all_text_contents()==prior_list
            assert page.locator('#mr-current-assigned li').all_text_contents()==current_list

            batch('current','discard').click();expect(panel.locator('select')).to_have_count(2);assert not frame.is_checked() and panel.locator('select').evaluate_all('xs=>xs.every(x=>!x.value)')
            choose()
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
                expect(page.locator('#mr-error')).not_to_be_empty();expect(dl).to_be_disabled();expect(page.locator('#mr-result')).to_be_hidden();expect(cards).to_have_count(0);expect(page.locator('#mr-raw')).to_be_empty()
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
            manual=page.locator('#mr-current-manual')
            if not manual.evaluate('e=>e.open'):manual.locator('summary').first.press('Enter')
            expect(page.locator('#mr-current-source')).to_be_visible()
            page.locator("#mr-current-source").set_input_files(f("current","source",b["source"]+b"\n"))
            expect(page.locator("#mr-error")).not_to_be_empty();expect(go).to_be_disabled();expect(panel.locator("select")).to_have_count(0)
            assert not frame.is_checked() and len(posts)==before+1
            page.locator("#mr-current-source").set_input_files(f("current","source"));expect(panel.locator("select")).to_have_count(2)
            choose()
            select_batch('current',lot('current'));review_batch('current')
            # Another portal mode in progress blocks comparison; release leaves
            # the original explicit pair/consent unchanged.
            page.locator("#mixed-panel > summary").click()
            for k in ("recipe","inventory","declaration","source","template"):page.locator("#mixed-"+k).set_input_files(f("prior",k))
            mp=page.locator("#mixed-prepare");expect(mp).to_be_enabled()
            mt=mixed.arm(hold=True)
            try:
                mp.click();mt.exact();expect(go).to_be_disabled()
                expect(batch('current','status')).to_contain_text('Otro modo se inició')
                expect(batch('current','apply')).to_be_disabled();expect(batch('current','proposal')).to_be_hidden()
                batch('current','discard').click();expect(panel.locator('select')).to_have_count(2)
                panel.locator('select[data-prior="A"]').select_option("A");panel.locator('select[data-prior="E"]').select_option("E");frame.check();expect(go).to_be_disabled()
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
            expect(cards).to_have_count(0);expect(page.locator('#mr-raw')).to_be_empty()
            # Genuine different explicitly declared frame, only E paired;
            # A remains unpaired in each side and context cannot be matched.
            sides['current']=revise(a,ids,scope=True)
            for k in transport.KEYS:page.locator('#mr-current-'+k).set_input_files(f('current',k))
            expect(panel.locator('select')).to_have_count(2)
            panel.locator('select[data-prior="E"]').select_option('E');frame.check();expect(go).to_be_enabled()
            bt=control.arm();go.click();blocked_raw=bt.exact();blocked=json.loads(blocked_raw)
            expect(page.locator('#mr-result')).to_be_visible();expect(cards).to_have_count(1);card=cards.first
            assert blocked['counts']=={'paired_views':1,'comparable_selected_scope_pairs':0,'scope_abstained_pairs':1,'unpaired_prior_views':1,'unpaired_current_views':1}
            assert blocked['view_pairs'][0]['scope_abstention_reasons']==['different_explicit_frame_declaration'] and not blocked['view_pairs'][0]['selected_rows']
            expect(card.locator('summary').first).to_contain_text('Abstención por alcance')
            expect(card).to_contain_text('Distinta declaración explícita del marco de proyecto')
            expect(card).to_contain_text('No se compararon extremos ni Tags por ocurrencia')
            expect(card).not_to_contain_text('Extremos observados iguales:')
            expect(card).to_contain_text('Emparejamiento del contexto incompleto')
            expect(page.locator('#mr-unpaired')).to_contain_text('anterior: A · vigente: A')
            expect(page.locator('#mr-result')).to_contain_text('«Adjuntar evidencia»')
            expect(page.locator('#mr-result')).to_contain_text('no es un recibo de borrador nativo')
            with page.expect_download() as download:dl.click()
            assert Path(download.value.path()).read_bytes()==blocked_raw and page.locator('#mr-raw').text_content().encode()==blocked_raw
            exact_pairing_download(blocked,[{"prior_view_id":"E","current_view_id":"E"}])
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert all(u.startswith(base+"/") for u in urls) and not errors
            assert page.evaluate("localStorage.length===0&&sessionStorage.length===0")
            assert all(("/mixed-plan-revision" in p or "/mixed-drawing-plan" in p) and "execute" not in p for p in posts)
            # Distinct current B handoff from a real manually prepared native
            # plan. The previously assigned prior A and current blocked B'
            # remain separate until explicit review/apply of the new lot.
            old_prior=page.locator('#mr-prior-assigned li').all_text_contents()
            old_current=page.locator('#mr-current-assigned li').all_text_contents()
            sides['current']=b
            for k in ("recipe","inventory","declaration","source","template"):page.locator("#mixed-"+k).set_input_files(f("current",k))
            expect(mp).to_be_enabled();mt=mixed.arm();mp.click();assert mt.exact()==b['plan']
            handoff=page.locator('#mixed-prepare-current-revision');expect(handoff).to_be_enabled()
            reads=page.evaluate('window.__batchReads');before_posts=list(posts);handoff.click()
            assert page.evaluate('window.__batchReads')==reads and posts==before_posts
            expect(batch('current','status')).to_contain_text('preparados en memoria')
            expect(batch('current','apply')).to_be_disabled();expect(go).to_be_disabled()
            expect(page.locator('#mr-result')).to_be_hidden();expect(frame).not_to_be_checked()
            assert page.locator('#mr-prior-assigned li').all_text_contents()==old_prior
            assert page.locator('#mr-current-assigned li').all_text_contents()==old_current
            review_batch('current');assert page.locator('#mr-current-assigned li').all_text_contents()==old_current
            for k in ('inventory','recipe','declaration','plan'):expect(batch('current','proposal')).to_contain_text(work.ident(b[k])['sha256'])
            batch('current','apply').click();expect(batch('current','status')).to_contain_text('Seis archivos aplicados')
            assert page.locator('#mr-prior-assigned li').all_text_contents()==old_prior and posts==before_posts
            expect(panel.locator('select')).to_have_count(2);expect(frame).not_to_be_checked()
            choose();ct=control.arm();go.click();actual=json.loads(ct.exact());expect(page.locator('#mr-result')).to_be_visible()
            assert actual['counts']['comparable_selected_scope_pairs']==2 and all(actual[k] is False for k in transport.FLAGS)
            for side,fixture in sides.items():
                for k in ('inventory','declaration','recipe','plan'):assert actual[side][k]==work.ident(fixture[k])
                for k in ('source','template'):assert actual[side][k]=={'name':fixture[k+'_name'],**work.ident(fixture[k])}
                assert actual[side]['exact_plan_reproduced'] is True
            assert len(posts)==len(before_posts)+1 and posts[-1].endswith(ROUTE)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0") and not errors
            browser.close()
        print("PASS: explicit two six-file batches by exact pins, held apply lock/explicit discard and retained opposite originals, pre-read cap/count/name, missing/duplicate/tampered/stale proposals and held local read cancellation, no auto compare; genuine comparable and abstained reports, exact download, forged report/other busy/cancel refused; manual replacement and distinct current-plan in-memory handoff retained")
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run(pairing_only="--pairing-only" in sys.argv)
