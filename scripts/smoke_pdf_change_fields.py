"""Real browser smoke of the standalone native PDF field proof panel.

Mount PdfChangeFieldProof at /verificacion-campos-pdf (or set PDF_FIELD_ROUTE),
then npm run build in frontend. Synthetic retail demo assets only, loopback.
Run: CHROMIUM_PATH=/path/to/chromium python scripts/smoke_pdf_change_fields.py
"""
import io
import json
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import threading
import time

import fitz
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from main import app
from smoke_exact_response import ExactResponseCapture
from app.core import release_closure,release_ledger

BUILD=ROOT/'frontend'/'build'
DEMO=ROOT/'frontend'/'public'/'examples'/'retail-mep-pilot'
ROUTE=os.environ.get('PDF_FIELD_ROUTE','/verificacion-campos-pdf')
NAME='local-017-planos.pdf'
BOX=[.075,155/300,.475,182/300]


def closure_data():
    c=json.loads((DEMO/'closure-config.json').read_bytes())
    files=[(n,(DEMO/n).read_bytes()) for n in c['mappings']]
    r=release_closure.preview(files,c['contract'],c['mappings'])
    assert not r['blockers']
    out=release_closure.export(files,c['contract'],c['mappings'],{'preview_sha256':r['preview_sha256'],
                                    'approved_proposal_ids':[p['proposal_id'] for p in r['proposals']]})
    receipt,_=release_ledger.closure_contents(out)
    return out,receipt['receipt_sha256']


def clean_synthetic():
    # Separate fixture: do not alter bundled drawings/register hashes.
    with fitz.open() as doc:
        for text in ('FX-LAV-01 GR-100','FX-LAV-01 GR-200'):
            page=doc.new_page(width=400,height=300)
            page.insert_text((38,174),text,fontsize=11)
        return doc.tobytes()


def reprint_synthetic(raw):
    """Change the known synthetic fixture callout, not user content."""
    with fitz.open(stream=raw,filetype='pdf') as doc:
        matches=[]
        for xref in doc[0].get_contents():
            stream=doc.xref_stream(xref)
            if b'47522d313030' in stream:
                doc.update_stream(xref,stream.replace(b'47522d313030',b'47522d323030'))
                matches.append(xref)
        assert len(matches)==1
        result=doc.tobytes(garbage=4,deflate=True)
    with fitz.open(stream=result,filetype='pdf') as doc:
        assert all('FX-LAV-01 GR-200' in page.get_text() for page in doc)
    return result


def add_box(page,page_number,*,clicks=False):
    page.get_by_label('Página PDF de campo').fill(str(page_number))
    page.get_by_role('button',name='Ver página de reimpresión').click()
    image=page.get_by_alt_text('Vista de página PDF para seleccionar campo')
    image.wait_for(timeout=30000)
    if clicks:
        image.scroll_into_view_if_needed()
        bounds=image.bounding_box();assert bounds and bounds['width']>100
        image.click(position={'x':BOX[0]*bounds['width'],'y':BOX[1]*bounds['height']})
        image.click(position={'x':BOX[2]*bounds['width'],'y':BOX[3]*bounds['height']})
    else:page.get_by_label('Caja de campo PDF [x0,y0,x1,y1]').fill(json.dumps(BOX))
    page.get_by_role('button',name='Añadir caja vinculada').click()


def verify_download(page,capture,outpath,expected_status,expected_values,receipt_sha,source_sha):
    with page.expect_response(lambda res:res.url.endswith('/change-fields/verify') and res.request.method=='POST',timeout=120000) as request:
        page.get_by_role('button',name='Verificar campos PDF vinculados').click()
    response=request.value
    assert response.status==200
    raw=capture.take('/api/v1/issue-gate/change-fields/verify',response);report=json.loads(raw)
    assert report['status']==expected_status
    assert [r['status'] for r in report['fields']]==expected_values
    assert report['source_bindings']['closure_receipt_sha256']==receipt_sha
    assert all(r['actual_pdf_sha256']==source_sha for r in report['fields'])
    assert not report['professional_approval'] and not report['whole_drawing_content_verified']
    assert report['proof_sha256']==release_closure.digest({k:v for k,v in report.items() if k!='proof_sha256'})
    page.get_by_role('button',name='Descargar evidencia JSON exacta').wait_for(timeout=30000)
    with page.expect_download() as d:
        page.get_by_role('button',name='Descargar evidencia JSON exacta').click()
    d.value.save_as(outpath)
    assert outpath.read_bytes()==raw
    return report


def run():
    assert (BUILD/'index.html').is_file(),'Build frontend first.'
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='pdf-field-smoke-static')
    app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='pdf-field-smoke-examples')
    @app.get(ROUTE)
    def frontend():
        return FileResponse(BUILD/'index.html')
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/issue-gate/change-fields/verify')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
            base=Path(tmp);archive,receipt=closure_data()
            closure_path=base/'closure.zip';closure_path.write_bytes(archive)
            original=(DEMO/NAME).read_bytes();old=clean_synthetic();new=reprint_synthetic(old)
            bundled_path=base/'bundled';bundled_path.mkdir();bundled_path=bundled_path/NAME;bundled_path.write_bytes(original)
            old_path=base/NAME;old_path.write_bytes(old)
            new_dir=base/'reprint';new_dir.mkdir();new_path=new_dir/NAME;new_path.write_bytes(new)
            options={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options);page=browser.new_page(viewport={'width':1440,'height':1100})
            page.goto(f'http://127.0.0.1:{port}{ROUTE}')
            page.get_by_label('ZIP de cierre para campos PDF').set_input_files(str(closure_path))
            page.get_by_role('button',name='Releer cierre y obtener cambios autorizados').click()
            page.get_by_text('Recibo exacto SHA-256: '+receipt,exact=True).wait_for(timeout=30000)
            page.get_by_label('PDF reimpresos para verificación de campos').set_input_files(str(bundled_path))
            page.get_by_role('combobox',name=re.compile('^Cambio aprobado para la caja')).click()
            page.get_by_role('option',name='FX-LAV-01 · modelo').click()
            page.get_by_label('Prefijo literal opcional').fill('FX-LAV-01')
            add_box(page,1,clicks=True);add_box(page,2)
            r=verify_download(page,capture,base/'bundled-proof.json','pdf_fields_review_required',['visibility_unverified','visibility_unverified'],receipt,release_closure.sha(original))
            assert all(row['evidence']['detail']=='background_stroke_unverified' for row in r['fields'])
            page.get_by_label('PDF reimpresos para verificación de campos').set_input_files(str(old_path))
            assert page.get_by_role('button',name='Verificar campos PDF vinculados').is_disabled()
            add_box(page,1);add_box(page,2)
            r=verify_download(page,capture,base/'old-proof.json','pdf_fields_review_required',['old_value_observed','new_value_observed'],receipt,release_closure.sha(old))
            page.get_by_text('Valor anterior pendiente',exact=True).wait_for()
            page.get_by_text('Valor nuevo observado',exact=True).wait_for()
            assert r['counts']['old_value_observed']==1
            print('PASS: bundled crossing lines abstain; clean independent fixture old/new, exact JSON')
            # Same filename with different bytes must clear bindings and report.
            page.get_by_label('PDF reimpresos para verificación de campos').set_input_files(str(new_path))
            assert page.get_by_role('button',name='Descargar evidencia JSON exacta').count()==0
            assert page.get_by_role('button',name='Verificar campos PDF vinculados').is_disabled()
            add_box(page,1);add_box(page,2)
            r=verify_download(page,capture,base/'new-proof.json','declared_pdf_fields_current',['new_value_observed','new_value_observed'],receipt,release_closure.sha(new))
            assert r['counts']['new_value_observed']==2 and not r['professional_approval']
            print('PASS: synthetic reprint new source SHA clears stale bindings; both exact native fields current, no approval')
            browser.close()
    finally:
        server.should_exit=True;thread.join(timeout=5)


if __name__=='__main__':run()
