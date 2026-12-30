"""Actual opt-in local browser readiness: exact body/readback, stale and forged reports."""
import copy,hashlib,io,json,os,re,secrets,socket,sys,threading,time
from pathlib import Path
import uvicorn
from openpyxl import Workbook
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"backend"))
from app.local_work_order_portal import create_app
from app.core import documentary_work_order as op,office_source_readiness as readiness

def run():
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f"http://127.0.0.1:{port}"
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port);captures=[]
    async def capture(scope,receive,send):
        if scope.get("path")!="/source-readiness":return await app(scope,receive,send)
        req=[];resp=[]
        async def read():
            m=await receive()
            if m.get("type")=="http.request":req.append(m.get("body",b""))
            return m
        async def write(m):
            if m["type"]=="http.response.body":
                resp.append(m.get("body",b""))
                if not m.get("more_body"):captures.append((dict(scope["headers"]),b"".join(req),b"".join(resp)))
            await send(m)
        await app(scope,read,write)
    server=uvicorn.Server(uvicorn.Config(capture,proxy_headers=False,access_log=False,log_level="warning",lifespan="off"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        wb=Workbook();s=wb.active;s.append(["ID","PRIVATE-HEADER"]);s.append(["PRIVATE-ROW","=1+2"]);f=io.BytesIO();wb.save(f)
        files={"clean.csv":b"ID;PRIVATE-HEADER\nPRIVATE-ROW;1\n","formula.xlsx":f.getvalue(),"unknown.dxf":b"bad-dxf","index.html":b"<script>PRIVATE-HTML</script>"}
        with sync_playwright() as p:
            opts={"headless":True}
            if os.getenv("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True,viewport={"width":390,"height":844});page.set_default_timeout(30000)
            urls=[];errors=[];page.on("request",lambda r:urls.append(r.url));page.on("pageerror",lambda e:errors.append(str(e)))
            page.add_init_script("""window.fileReads=[];const ar=File.prototype.arrayBuffer;File.prototype.arrayBuffer=function(){window.fileReads.push(this.name);return ar.call(this)};""")
            page.goto(base+"/#"+token);page.locator("#readiness-panel > summary").click()
            def add(name,purpose,permission,locator=None,blob=None):
                page.locator("#readiness-add").click();row=page.locator("#readiness-inputs > fieldset").last
                row.locator('[data-key=name]').fill(name);row.locator('[data-key=role]').fill("declared-role");row.locator('[data-key=purpose]').select_option(purpose)
                file=row.locator('[data-key=file]');assert file.is_disabled()
                if permission:row.locator('[data-key=permission]').check();assert file.is_enabled()
                if locator:
                    row.locator('[data-key=useLocator]').check()
                    for k,v in locator.items():
                        field=row.locator(f'[data-key={k}]')
                        if k=="delimiter":field.select_option(v)
                        else:field.fill(str(v))
                if blob is not None:file.set_input_files({"name":name,"mimeType":"application/octet-stream","buffer":blob})
                return row
            first=add("clean.csv","native_register",True,{"delimiter":";"},files["clean.csv"])
            add("formula.xlsx","native_register",True,{"worksheet":"Sheet","header_row":1},files["formula.xlsx"])
            add("unknown.dxf","native_register",True,None,files["unknown.dxf"])
            add("index.html","other",True,None,files["index.html"])
            denied=add("denied.csv","native_register",True,None,b"PRIVATE-DENIED");denied.locator('[data-key=permission]').uncheck();assert denied.locator('[data-key=file]').is_disabled()
            assert denied.locator('[data-key=file]').evaluate("x=>x.files.length")==0
            add("missing.pdf","pdf_issue",True)
            def execute():
                page.locator("#readiness-run").click();page.locator("#readiness-result:visible").or_(page.locator("#readiness-error").filter(has_text=re.compile(r".+"))).wait_for();assert page.locator("#readiness-result").is_visible(),page.locator("#readiness-error").text_content()
                with page.expect_download() as d:page.locator("#readiness-download").click()
                return d.value.path().read_bytes()
            result=execute();h,body,response=captures[-1]
            ml,pl=int(h[b"x-readiness-manifest-length"]),int(h[b"x-readiness-pins-length"]);raw,pins=body[:ml],body[ml:ml+pl]
            assert b"PRIVATE-DENIED" not in body and set(page.evaluate("window.fileReads"))==set(files)
            assert response==result==readiness.browser_report(raw,pins,files,op)
            r=json.loads(result);assert r["declared_sources"]==6 and r["exact_source_hashes_observed"]==4 and r["status_counts"]=={"observed_shape_mapping_pending":1,"manual_or_author_export_review":2,"unsupported_format":1,"permission_pending":1,"missing_source":1}
            for value in (b"PRIVATE-HEADER",b"PRIVATE-ROW",b"PRIVATE-HTML",b"PRIVATE-DENIED"):assert value not in result
            assert not page.locator("#plan-section").is_visible() and page.locator("#prepare").is_disabled()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            # Same-name fresh bytes invalidate downloadable report before new request.
            files["clean.csv"]=files["clean.csv"].replace(b";1",b";2")
            page.locator("#readiness-inputs > fieldset").first.locator('[data-key=file]').set_input_files({"name":"clean.csv","mimeType":"application/octet-stream","buffer":files["clean.csv"]})
            assert not page.locator("#readiness-result").is_visible() and page.locator("#readiness-download").is_disabled()
            fresh=execute();assert fresh!=result
            h,body,response=captures[-1];ml,pl=int(h[b"x-readiness-manifest-length"]),int(h[b"x-readiness-pins-length"])
            assert fresh==response==readiness.browser_report(body[:ml],body[ml:ml+pl],files,op)
            # Rehashed coherent-looking response variants: no leaked worker content or promotion.
            valid=json.loads(fresh)
            def rehash(x):x.pop("report_sha256",None);x["report_sha256"]=op.digest(x);return op.canonical(x)
            changed=[]
            for modifier in (lambda x:x["sources"][0].update(next_action="PRIVATE-ROW"),lambda x:x["sources"][0]["counts"].update(private_cell=1),
                             lambda x:x["sources"][0]["issue_codes"].append("PRIVATE-HEADER"),lambda x:x["sources"][0]["identity"].update(sha256="0"*64),
                             lambda x:x.update(professional_approval=True),lambda x:x["sources"][1]["counts"].update(formula_cells="PRIVATE")):
                bad=copy.deepcopy(valid);modifier(bad);changed.append(rehash(bad))
            # Coherent self-hashed but impossible format/count combinations.
            for modifier in (lambda x:x["sources"][0].update(counts={}),
                             lambda x:x["sources"][0]["counts"].update(header_width=0),
                             lambda x:x["sources"][1]["counts"].update(hidden_worksheets=8,worksheets=1),
                             lambda x:x["sources"][1].update(counts={"worksheets":0,"formula_cells":0,"merged_ranges":0,"hidden_worksheets":0,"hidden_rows":0}),
                             lambda x:x["sources"][0]["issue_codes"].append("unsupported_dxf_native")):
                bad=copy.deepcopy(valid);modifier(bad);changed.append(rehash(bad))
            changed.append(fresh.replace(b'"schema":',b'"schema":"office-source-readiness-report/v1","schema":',1))
            for bad in changed:
                page.route(base+"/source-readiness",lambda route,request,raw=bad:route.fulfill(status=200,content_type="application/json",body=raw))
                page.locator("#readiness-run").click();page.locator("#readiness-error").filter(has_text=re.compile(r".+")).wait_for()
                assert not page.locator("#readiness-result").is_visible() and page.locator("#readiness-download").is_disabled()
                page.unroute(base+"/source-readiness")
            first=page.locator("#readiness-inputs > fieldset").first
            # An unchanged source declaration can select a new same-name file,
            # but changing source/role/purpose revokes the permission and file.
            first.locator('[data-key=role]').fill("new-role")
            assert not first.locator('[data-key=permission]').is_checked()
            assert first.locator('[data-key=file]').is_disabled() and first.locator('[data-key=file]').evaluate("x=>x.files.length")==0
            assert page.locator("#readiness-download").is_disabled()
            first.locator('[data-key=permission]').check()
            first.locator('[data-key=file]').set_input_files({"name":"clean.csv","mimeType":"application/octet-stream","buffer":files["clean.csv"]})
            # Invalid locator must be refused before any File read or network request.
            second=page.locator("#readiness-inputs > fieldset").nth(1)
            second.locator('[data-key=header_row]').fill("5001")
            before_reads=page.evaluate("window.fileReads.length");before_requests=len(captures)
            page.locator("#readiness-run").click();page.locator("#readiness-error").filter(has_text=re.compile(r".+")).wait_for()
            assert page.evaluate("window.fileReads.length")==before_reads and len(captures)==before_requests
            second.locator('[data-key=header_row]').fill("1")
            # Real authorized CSV without delimiter has no parsed row counts.
            first.locator('[data-key=useLocator]').uncheck()
            pending=json.loads(execute());assert pending["sources"][0]["status"]=="locator_pending"
            assert pending["sources"][0]["counts"]=={} and pending["sources"][0]["issue_codes"]==["choose_delimiter"]
            first.locator('[data-key=useLocator]').check();first.locator('[data-key=delimiter]').select_option(";")
            # Revocation during an already-authorized async file read aborts
            # the entire request before any data are uploaded.
            page.evaluate("""() => {const ar=File.prototype.arrayBuffer;window.readHeld=false;File.prototype.arrayBuffer=function(){if(this.name==='clean.csv'){window.readHeld=true;return new Promise(resolve=>{window.releaseHeld=()=>resolve(ar.call(this))});}return ar.call(this);};}""")
            before_requests=len(captures)
            page.locator("#readiness-run").click();page.wait_for_function("window.readHeld===true")
            first.locator('[data-key=permission]').uncheck();page.evaluate("window.releaseHeld()")
            page.wait_for_timeout(250)
            assert len(captures)==before_requests and not page.locator("#readiness-result").is_visible()
            assert page.locator("#readiness-download").is_disabled()
            # Actual legitimate additional native shapes exercise the stricter
            # per-format response checks, not just the hostile responses.
            from docx import Document
            import ezdxf
            from generate_mixed_native_training import make_ifc,make_template
            doc=Document();table=doc.add_table(rows=2,cols=2)
            for row,vals in zip(table.rows,[["ID","VALUE"],["DEMO","1"]]):
                for cell,value in zip(row.cells,vals):cell.text=value
            stream=io.BytesIO();doc.save(stream)
            register=ezdxf.new("R2018");register.units=4;block=register.blocks.new("DEMO")
            block.add_attdef("ID",insert=(0,0),height=2);block.add_attdef("VALUE",insert=(0,5),height=2)
            register.modelspace().add_blockref("DEMO",(0,0)).add_auto_attribs({"ID":"DEMO","VALUE":"1"})
            dxf=io.StringIO();register.write(dxf)
            add("spec.docx","native_register",True,{"table_index":1,"header_row":1},stream.getvalue())
            add("register.dxf","native_register",True,{"layout":"Model","block":"DEMO"},dxf.getvalue().encode(register.output_encoding))
            add("paper.dxf","paper_template",True,None,make_template()[0])
            add("small.ifc","ifc_model",True,None,make_ifc()[0])
            positive=json.loads(execute());by_name={r["name"]:r for r in positive["sources"]}
            assert by_name["spec.docx"]["status"]==by_name["register.dxf"]["status"]=="observed_shape_mapping_pending"
            assert by_name["paper.dxf"]["status"]=="observed_template_selection_pending"
            assert by_name["small.ifc"]["status"]=="observed_ifc_scope_pending"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not errors,errors
            assert all(u.startswith(base+"/") and token not in u for u in urls)
            assert page.evaluate("Object.keys(localStorage).length===0&&Object.keys(sessionStorage).length===0")
            browser.close()
        print("PASS: actual local 6-source census; exact independent CLI-core byte readback; permission-revoked bytes never read or sent; same-name stale cleared; 12 forged or duplicate/private response variants rejected; changed declaration revokes permission; invalid locator never read; in-flight revoke never uploaded; valid DOCX/DXF/IFC/paper observed; mobile no horizontal overflow, no external network/storage.")
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=="__main__":run()
