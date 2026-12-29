"""Exact public synthetic cold-test bundle; no configuration or solution assets."""
import csv
import hashlib
import io
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RELATIVE="examples/office-from-scratch/lumen-prueba-oficina.zip"
STATIC_ZIP=ROOT/"frontend/public"/RELATIVE
ZIP_SHA256="2acc87464697d3f633689c0e4f1666777b9fd8227de1280d30ebbe0651d4dc54"
MEMBERS={
 "LEEME-PRUEBA.txt":(1704,"08aecefe8091026657a5d00480008503847d06ec08027889f1fe88408ec1b4c1"),
 "cotizacion-lumen.csv":(200,"45e846c5fa86cd4cdd44cec01b5b942ab35a29d1a9b1d834e0ca9438809b65db"),
 "cuadro-lumen.xlsx":(5100,"dc1b41af1ff35679099972a2383204f98662d803219ed29db1e840de1e64b7bf"),
 "decision-documental.txt":(1204,"29d0d7524e41e1a926c73a1b76d4b84eedd855a7b820b7c061ae0b96c2c2e626"),
 "especificacion-lumen.docx":(36966,"1eed602a2191b73612124023b9d1c2ae9243eaf3bc14b8aeb89bf270705541ce"),
 "laminas-lumen.dxf":(19712,"2d2eeee29bd2ea754b235fc9bd7c122345465cae80b245ef79576a063206ecce"),
 "laminas-lumen.pdf":(2842,"8baee1d41fa4789f33b8c5eecb8356b4797e6ce286814a4dc8fe135d6f52b30e"),
 "registro-emision.csv":(365,"effae6bfba62389bc5db9f7fd84a6b9b914c8b50e17d5a6894f4a6848160896f"),
}

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def deterministic_zip(files):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED,allowZip64=False) as archive:
        for name in sorted(files):
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            info.create_system=3;info.external_attr=0o100644<<16;info.compress_type=zipfile.ZIP_STORED
            archive.writestr(info,files[name])
    return out.getvalue()

def verify(raw):
    assert len(raw)==69033 and sha(raw)==ZIP_SHA256
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        assert archive.namelist()==list(MEMBERS) and archive.testzip() is None
        files={name:archive.read(name) for name in MEMBERS}
    assert {name:(len(blob),sha(blob)) for name,blob in files.items()}==MEMBERS
    assert deterministic_zip(files)==raw
    # The declared register pins the original fictional drawings, not a
    # prepared association between page, layout and change.
    rows=list(csv.DictReader(io.StringIO(files["registro-emision.csv"].decode())))
    assert len(rows)==2 and all(
        row["pdf_sha256"]==sha(files["laminas-lumen.pdf"]) and row["dxf_sha256"]==sha(files["laminas-lumen.dxf"])
        for row in rows)
    assert set(rows[0])=={"sheet_id","discipline","sheet_revision","pdf_sha256","dxf_sha256"}
    assert "FICTICIA" in files["decision-documental.txt"].decode()
    return files

def browser_download(browser, base):
    """A separate empty context, no contamination of the timed demo flow."""
    context=browser.new_context(viewport={"width":390,"height":844},accept_downloads=True)
    try:
        page=context.new_page();posts=[]
        page.on("request",lambda r:posts.append(r.url) if r.method=="POST" else None)
        page.goto(base+"/caso-entrega")
        link=page.get_by_role("link",name="Descargar prueba de oficina desde cero (ZIP)",exact=True)
        link.wait_for()
        assert link.get_attribute("href")=="/"+RELATIVE
        primary=page.get_by_role("button",name="Iniciar ejemplo con archivos en memoria")
        main,cold=primary.bounding_box(),link.bounding_box()
        assert main["y"]<cold["y"] and cold["y"]+cold["height"]<=824,(main,cold)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        with page.expect_download() as event:link.click()
        raw=Path(event.value.path()).read_bytes()
        assert event.value.suggested_filename=="lumen-prueba-oficina.zip"
        assert raw==STATIC_ZIP.read_bytes();verify(raw)
        assert not posts
        assert page.evaluate("Object.keys(localStorage).length===0 && Object.keys(sessionStorage).length===0")
        assert primary.is_visible()
        # A separate optional download during an active synthetic session
        # does not clear the pinned current example or start another one.
        primary.click()
        pinned=page.get_by_text("10 archivos sintéticos verificados por SHA-256.",exact=False)
        pinned.wait_for(timeout=15000)
        assert link.count()==1
        with page.expect_download() as active_download:link.click()
        assert Path(active_download.value.path()).read_bytes()==raw
        assert pinned.is_visible() and not posts
        assert page.evaluate("Object.keys(localStorage).length===0 && Object.keys(sessionStorage).length===0")
    finally:context.close()

if __name__=="__main__":
    verify(STATIC_ZIP.read_bytes());print("PASS: exact eight synthetic originals, deterministic ZIP")
