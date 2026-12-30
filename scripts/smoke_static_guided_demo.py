"""Offline static browser demo: exact synthetic witnesses, no network API."""
import functools,hashlib,http.server,json,os,threading,zipfile,io
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/"frontend/public/demo"
def digest(b):return hashlib.sha256(b).hexdigest()
def ident(b):return {"bytes":len(b),"sha256":digest(b)}
def load(path):return json.loads(path.read_bytes())
def verify_assets():
    from static_patio_loop_exhibit import verify_static as verify_loop
    assert sum(p.stat().st_size for p in STATIC.rglob("*") if p.is_file())<2*1024*1024
    loop=verify_loop();assert loop["synthetic"] and len(loop["transitions"])==2 and loop["advanced_BC_review"]["historical_B_exact_members"]==2 and loop["BC_declared_receipt_link"]["receipt_only"]
    from static_patio_review_exhibit import verify_static as verify_review
    assert verify_review()["historical_bytes_are_current_source"] is False
    from static_patio_revision_exhibit import verify_static as verify_revision
    assert verify_revision()["retained_prior_native_artifacts"]==0
    from static_patio_exhibit import verify_static
    assert verify_static()["counts"]=={"verified_sheets":3,"verified_artifacts":6,"source_tagged_segments":336,"verified_literal_tag_labels":12}
    d=STATIC/"assets/documentary";n=STATIC/"assets/native"
    # Fixed reviewed synthetic manifests, not an arbitrary self-resealed package.
    assert digest((d/"manifest.json").read_bytes())=="4c24d9e54c013c2b4164a8ee666d598ef67c13b964356c39db1f60ca401a3b5b"
    assert digest((n/"manifest.json").read_bytes())=="220ed45b2f8ee118eaeadcd4860ef30c362291efc9e131f1dea136a8ef61b65a"
    assert digest((d/"proyecto-recibido.json").read_bytes())=="6611b0ac85f158c00d7350605b72f3f2426a435c6bc741ebedc2f943b157652d"
    assert (d/"source-lumen.zip").read_bytes()==(ROOT/"frontend/public/examples/office-from-scratch/lumen-prueba-oficina.zip").read_bytes()
    md=load(d/"manifest.json");mn=load(n/"manifest.json")
    assert md["precomputed"] and md["synthetic"] and not md["live_processing"]
    for folder,records in ((d,md["artifacts"]),(n,mn["files"])):
        for name,expected in records.items():assert ident((folder/name).read_bytes())==expected,(name,expected)
    assert md["counts"]["role_checks"]==3 and md["counts"]["metadata_matched_links"]==2 and md["counts"]["drawing_content_reviewed"]==0
    assert md["blocked_status"]=="blocked_manual_review_required" and not md["manual_observation"]["automated_detection"]
    with zipfile.ZipFile(d/"paquete-revision-documental.zip") as z:assert z.read("expediente-cambio.json")== (d/"expediente-cambio.json").read_bytes()
    assert mn["counts"]=={"selected":2,"emitted":1,"selected_omitted":1,"unselected":1,"segments":8}
    assert mn["omission_reason"]=="outside_declared_cut_or_band"
    p=load(d/"proyecto-recibido.json");project=p["dossier"]
    i=next(i for i in project["items"] if i["id"]=="change_dossier")
    assert i["status"]=="received" and i["applicabilityDecision"] is None and not i["review"] and not i["submission"]
    assert i["evidence"][0]["sha256"]==digest((d/"expediente-cambio.json").read_bytes())
    assert all(i["status"] not in ("reviewed","submitted") for i in project["items"])
    # Verify portable envelope against canonical JSON and actual v1 replay.
    from app.core.server_workspace import canonical_json
    assert digest(canonical_json({k:v for k,v in p.items() if k!="sha256"}))==p["sha256"]
    from app.core.workspace_snapshot_schema import dossier_at_history
    assert dossier_at_history(project,len(project["history"]))==project

class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def run():
    from playwright.sync_api import sync_playwright
    verify_assets()
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=STATIC))
    t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    base=f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as p:
            opts={"headless":True}
            if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=p.chromium.launch(**opts)
            for width,height in ((1440,900),(390,844),(320,800)):
                page=browser.new_page(viewport={"width":width,"height":height},accept_downloads=True)
                seen=[];errors=[];page.on("request",lambda r:seen.append((r.method,r.url)));page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(base+"/");page.get_by_role("heading",name="Una decisión. Tres registros actualizados.").wait_for()
                assert page.locator("input,form,script").count()==0
                assert page.get_by_text("DEMO ESTÁTICA · DATOS FICTICIOS",exact=True).is_visible()
                assert page.get_by_text("Borradores DXF/PDF de geometría ya definida en el IFC, generados y comparados sin modificar los originales.",exact=True).is_visible()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                assert page.evaluate("Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0)")
                assert page.evaluate("Object.keys(localStorage).length+Object.keys(sessionStorage).length")==0
                for link in page.locator("a[href]").all():
                    href=link.get_attribute("href")
                    if href.startswith("#"):assert page.locator(href).count()==1,href
                    else:assert (STATIC/href).is_file(),href
                # Keyboard navigation to stages, download actual bytes.
                hero_image=page.locator(".hero-proof img")
                assert hero_image.is_visible() and hero_image.evaluate("i=>i.complete&&i.naturalWidth===720&&i.naturalHeight===360")
                assert hero_image.bounding_box()["y"]<height,"Actual body excerpt below initial viewport"
                loop_heading=page.get_by_role("heading",name="Patio Norte A → B → C: cambio documental repetido")
                assert loop_heading.is_visible() and loop_heading.bounding_box()["y"]<height+200,"Promoted A/B/C still buried"
                assert page.locator("#patio-loop .loop-technical").get_attribute("open") is None
                action=page.get_by_role("link",name="Ver A → B → C")
                action.focus();action.press("Enter");assert page.url.endswith("#patio-loop")
                action=page.get_by_role("link",name="Otros ejemplos")
                action.focus();action.press("Enter");assert page.url.endswith("#cambio")
                for label,filename in (("Paquete exacto ZIP","assets/documentary/paquete-revision-documental.zip"),("Borrador ZIP exacto","assets/native/partial-selected-draft.zip"),("DXF editable","assets/native/P-A01.dxf"),("Exportación exacta del proyecto ficticio","assets/documentary/proyecto-recibido.json")):
                    with page.expect_download() as dl:page.get_by_role("link",name=label,exact=True).click()
                    assert Path(dl.value.path()).read_bytes()==(STATIC/filename).read_bytes()
                patio=page.locator("#patio details");assert patio.get_attribute("open") is None
                assert not page.locator("#patio figure").first.is_visible()
                summary=patio.locator("summary");summary.focus();summary.press("Enter")
                assert patio.get_attribute("open") is not None
                assert page.locator("#patio figure img").count()==3
                for picture in page.locator("#patio figure img").all():
                    assert picture.evaluate("i=>i.complete&&i.naturalWidth===1667&&i.naturalHeight===1179")
                    assert picture.is_visible()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                for label,filename in (("Patio Norte · ZIP nativo exacto","native-demo.zip"),("Patio Norte · recibo exacto","native-demo-receipt.json"),("Patio Norte · procedencia y hashes","manifest.json")):
                    with page.expect_download() as dl:page.get_by_role("link",name=label,exact=True).click()
                    assert Path(dl.value.path()).read_bytes()==(STATIC/"assets/patio"/filename).read_bytes()
                summary.focus();summary.press("Enter");assert patio.get_attribute("open") is None
                revision=page.locator("#patio-revision details");assert revision.get_attribute("open") is None
                rv_summary=revision.locator("summary");rv_summary.focus();rv_summary.press("Enter")
                assert revision.get_attribute("open") is not None
                assert page.locator("#patio-revision .patio-revision-images img").count()==2 and page.locator("#patio-revision .patio-revision-images img").evaluate_all("xs=>xs.every(i=>i.complete&&i.naturalWidth===1429&&i.naturalHeight===1011)")
                assert page.get_by_text("0 bytes de artefactos históricos conservados como actuales",exact=False).is_visible()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                for label,filename in (("Patio A/B · registro exacto de comparación","revision-register.json"),("Patio B · archivo nuevo","current/native-demo.zip"),("Patio A/B · manifiesto y procedencia","revision-exhibit.json")):
                    with page.expect_download() as dl:page.get_by_role("link",name=label,exact=True).click()
                    assert Path(dl.value.path()).read_bytes()==(STATIC/"assets/patio-revision"/filename).read_bytes()
                assert page.get_by_role("heading",name="Conservar referencia histórica sin convertirla en vigente").is_visible()
                # Fresh context: Chromium can throttle more than ten downloads
                # in a single page even on deliberate clicks; keep actual
                # byte-exact assertions rather than bypass its download UI.
                review_page=browser.new_page(viewport={"width":width,"height":height},accept_downloads=True)
                review_page.on("request",lambda r:seen.append((r.method,r.url)))
                review_page.on("pageerror",lambda e:errors.append(str(e)))
                review_page.goto(base+"/")
                review_page.locator("#patio-revision summary").press("Enter")
                for label,filename in (("Patio A/B · ZIP de revisión por origen","review.zip"),("Recibo de revisión exacto","review-receipt.json"),("Manifiesto de origen exacto","review-manifest.json")):
                    with review_page.expect_download() as dl:review_page.get_by_role("link",name=label,exact=True).click()
                    assert Path(dl.value.path()).read_bytes()==(STATIC/"assets/patio-review"/filename).read_bytes()
                assert review_page.get_by_role("heading",name="Patio Norte A → B → C: cambio documental repetido").is_visible()
                assert review_page.locator("#patio-loop img").count()==3
                technical=review_page.locator("#patio-loop .loop-technical");assert technical.get_attribute("open") is None
                assert not review_page.get_by_role("link",name="Patio A/B/C · manifiesto exacto y procedencia").is_visible()
                technical.locator("summary").focus();technical.locator("summary").press("Enter");assert technical.get_attribute("open") is not None
                assert review_page.locator("#patio-loop img").evaluate_all("xs=>xs.every(i=>i.complete&&i.naturalWidth===720&&i.naturalHeight===360)")
                assert review_page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                for label,filename in (("Patio A/B/C · manifiesto exacto y procedencia","manifest.json"),("B/C · tres copias y evidencia","BC/literal-verified.zip"),("B/C · comparación exacta","BC/comparison.json"),("B/C · ZIP de revisión por origen","BC-review/review.zip"),("Testigo de consistencia declarada exacto","BC/declared-link-witness.json")):
                    with review_page.expect_download() as dl:review_page.get_by_role("link",name=label,exact=True).click()
                    assert Path(dl.value.path()).read_bytes()==(STATIC/"assets/patio-loop"/filename).read_bytes()
                assert review_page.evaluate("Object.keys(localStorage).length+Object.keys(sessionStorage).length")==0
                review_page.close()
                rv_summary.focus();rv_summary.press("Enter");assert revision.get_attribute("open") is None
                assert page.get_by_text("Recibido · sin revisar",exact=True).count()==1
                assert not errors and all(method=="GET" and url.startswith(base+"/") and "/api/" not in url for method,url in seen),seen
                assert page.evaluate("Object.keys(localStorage).length+Object.keys(sessionStorage).length")==0
                if os.environ.get("STATIC_DEMO_SCREENSHOTS"):
                    page.goto(base+"/");page.screenshot(path=f"/tmp/edivetra-static-{width}.png",full_page=True)
                page.close()
            browser.close()
        print("PASS: static synthetic evidence hashes, Patio exact three-sheet, A/B revision and A/B/C loop plus advanced review, actual v1 received-only replay, desktop/mobile keyboard navigation, byte-exact downloads, no requests outside static origin, no storage")
    finally:server.shutdown();t.join(timeout=5)
if __name__=="__main__":run()
