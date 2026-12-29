"""Actual browser opt-in OCR; loopback production build, synthetic fields only.

Mount PdfChangeFieldProof at /verificacion-campos-pdf and PDF change proof API,
build frontend then run CHROMIUM_PATH=/path/to/chromium python scripts/smoke_pdf_field_ocr.py.
"""
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import time

import fitz
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
from smoke_exact_response import ExactResponseCapture
from smoke_pdf_change_fields import (BUILD,ROUTE,NAME,app,closure_data,add_box,
    verify_download,release_closure)


def synthetic():
    with fitz.open() as d:
        p=d.new_page(width=400,height=300)
        p.insert_text((38,174),'GR-200',fontsize=11)
        p=d.new_page(width=400,height=300)
        font=Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
        assert font.is_file(),'Install open-license DejaVu Sans fixture font'
        p.insert_font(fontname='dv',fontfile=str(font))
        p.insert_text((38,174),'GR-200',fontsize=11,fontname='dv')
        return d.tobytes()


def spoofed():
    with fitz.open() as d:
        p=d.new_page(width=400,height=300)
        p.insert_text((38,174),'GR-100',fontsize=11)
        pixels=p.get_pixmap().samples
        ref=d.get_new_xref();d.update_object(ref,'<<>>')
        d.update_stream(ref,b'''/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Demo def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
1 beginbfchar
<31> <0032>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end''')
        d.xref_set_key(p.get_fonts()[0][0],'ToUnicode',f'{ref} 0 R')
        raw=d.tobytes()
    with fitz.open(stream=raw,filetype='pdf') as d:
        assert d[0].get_text().strip()=='GR-200' and d[0].get_pixmap().samples==pixels
    return raw


def ocr(page,capture,base,native,expected):
    button=page.get_by_role('button',name='Corroborar cajas mediante OCR local')
    assert button.is_disabled()
    for i in range(len(expected)):page.get_by_role('checkbox',name=re.compile(r'^Caja OCR '+str(i+1)+':')).check()
    assert button.is_disabled()
    page.get_by_role('checkbox',name='Autorizo esta lectura OCR local opcional de las cajas elegidas').check()
    with page.expect_response(lambda r:r.url.endswith('/change-fields/ocr-corroborate') and r.request.method=='POST',timeout=120000) as resp:
        button.click()
    r=resp.value;assert r.ok
    raw=capture.take('/api/v1/issue-gate/change-fields/ocr-corroborate',r);data=json.loads(raw)
    assert [x['status'] for x in data['fields']]==expected,data
    assert data['source_bindings']['native_proof_sha256']==native['proof_sha256']
    assert data['native_proof_status']==native['status'] and not data['native_policy_overridden']
    assert not data['professional_approval'] and not data['whole_drawing_content_verified']
    assert data['ocr_evidence_sha256']==release_closure.digest({k:v for k,v in data.items() if k!='ocr_evidence_sha256'})
    page.get_by_text('Evidencia OCR separada.',exact=False).wait_for(timeout=30000)
    with page.expect_download() as d:
        page.get_by_role('button',name='Descargar evidencia OCR JSON exacta').click()
    path=base/'ocr.json';d.value.save_as(path)
    assert path.read_bytes()==raw
    return data


def run():
    assert (BUILD/'index.html').is_file()
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='ocr-smoke-static')
    app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='ocr-smoke-examples')
    @app.get(ROUTE)
    def frontend():return FileResponse(BUILD/'index.html')
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    capture=ExactResponseCapture(app,'/api/v1/issue-gate/change-fields/verify','/api/v1/issue-gate/change-fields/ocr-corroborate')
    server=uvicorn.Server(uvicorn.Config(capture,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
            base=Path(tmp);archive,receipt=closure_data()
            closure=base/'closure.zip';closure.write_bytes(archive)
            pdf=synthetic();source=base/NAME;source.write_bytes(pdf)
            bad=spoofed();other=base/'reprint';other.mkdir();reprint=other/NAME;reprint.write_bytes(bad)
            options={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options);page=browser.new_page(viewport={'width':1440,'height':1100})
            page.goto(f'http://127.0.0.1:{port}{ROUTE}')
            page.get_by_label('ZIP de cierre para campos PDF').set_input_files(str(closure))
            page.get_by_role('button',name='Releer cierre y obtener cambios autorizados').click()
            page.get_by_text('Recibo exacto SHA-256: '+receipt,exact=True).wait_for(timeout=30000)
            page.get_by_label('PDF reimpresos para verificación de campos').set_input_files(str(source))
            page.get_by_role('combobox',name=re.compile('^Cambio aprobado para la caja')).click()
            page.get_by_role('option',name='FX-LAV-01 · modelo').click()
            add_box(page,1);add_box(page,2)
            n=verify_download(page,capture,base/'native.json','pdf_fields_review_required',['new_value_observed','visibility_unverified'],receipt,release_closure.sha(pdf))
            data=ocr(page,capture,base,n,['native_new_ocr_corroborated','ocr_matches_expected_new_native_review_required'])
            assert all(f['ocr']['text']=='GR-200' for f in data['fields'])
            # Selection change discards OCR evidence, not native proof.
            page.get_by_role('checkbox',name=re.compile(r'^Caja OCR 2:')).uncheck()
            assert page.get_by_role('button',name='Descargar evidencia OCR JSON exacta').count()==0
            assert page.get_by_role('button',name='Descargar evidencia JSON exacta').count()==1
            print('PASS: clean exact OCR; embedded font manual; explicit authorization and exact JSON; changed selection invalidates OCR only')
            # Same filename, different bytes: remove both native and OCR evidence.
            page.get_by_label('PDF reimpresos para verificación de campos').set_input_files(str(reprint))
            assert page.get_by_role('button',name='Corroborar cajas mediante OCR local').count()==0
            assert page.get_by_role('button',name='Descargar evidencia JSON exacta').count()==0
            add_box(page,1)
            n=verify_download(page,capture,base/'spoof-native.json','pdf_fields_review_required',['visibility_unverified'],receipt,release_closure.sha(bad))
            data=ocr(page,capture,base,n,['native_ocr_disagreement_review_required'])
            assert data['fields'][0]['native_observed_text']=='GR-200' and data['fields'][0]['ocr']['text']=='GR-100'
            page.get_by_text('Discrepancia entre texto nativo y píxeles',exact=True).wait_for()
            # Real API rejects stale binding, independently of UI invalidation.
            req={'schema':'pdf-field-ocr-corroboration/v1','opt_in_local_ocr':True,'language':'eng',
                 'native_proof_sha256':n['proof_sha256'],'binding_sha256s':['0'*64],
                 'native_request':{'schema':'pdf-change-fields/v1','closure_receipt_sha256':receipt,
                 'bindings':[{k:v for k,v in n['fields'][0]['binding'].items() if k!='binding_sha256'}]}}
            # Replay exact browser native request fields, not enriched output fields.
            req['native_request']['bindings']=[{k:v for k,v in req['native_request']['bindings'][0].items()
                if k in ('canonical_id','field','pdf_file','pdf_sha256','page','box','prefix','unit_suffix')}]
            response=page.request.post(f'http://127.0.0.1:{port}/api/v1/issue-gate/change-fields/ocr-corroborate',multipart={
                'closure':{'name':'closure.zip','mimeType':'application/zip','buffer':archive},
                'files':{'name':NAME,'mimeType':'application/pdf','buffer':bad},'corroboration':json.dumps(req)})
            assert response.status==422 and 'no pertenecen' in response.text(),response.text()
            print('PASS: reprint invalidation; ToUnicode conflict displayed; stale binding rejected by real API')
            browser.close()
    finally:server.should_exit=True;thread.join(timeout=5)


if __name__=='__main__':run()
