import asyncio
import io
import json
import threading
from pathlib import Path

import fitz
import httpx
import pytest

from app.api import upload
from app.core import cip_execution as cip
from app.core.pdf_processor import PDFProcessor
from app.core.ifc_runtime import IFCWorkerError
from main import app

EXTRACT='/api/v1/upload/certificate'
VALIDATE='/api/v1/upload/validate-format'
PARAMS={'floors':'3','zone_type':'residencial','min_dwelling_area':'40'}


def document(valid=True):
    with fitz.open() as doc:
        page=doc.new_page()
        text='CERTIFICADO DE INFORMACIONES PREVIAS\nMunicipalidad\nRol: 123-45\nComuna: Santiago\nSuperficie terreno: 500 m2\nAltura máxima: 17 m' if valid else 'Documento no CIP'
        page.insert_text((40,80),text,fontsize=13)
        return doc.tobytes()


@pytest.mark.asyncio
async def test_actual_cip_pdf_worker_preserves_legacy_results():
    blob=document()
    expected=PDFProcessor().process_file(blob,'plan.pdf').model_dump()
    assert expected['rol']=='123-45' and expected['superficie_terreno']==500
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        files={'file':('plan.PDF',blob,'application/pdf')}
        validated=await client.post(VALIDATE,files=files)
        assert validated.status_code==200 and validated.json()=={'valid':True,'message':'Formato válido','preview_data':expected}
        response=await client.post(EXTRACT,files=files,data=PARAMS)
        assert response.status_code==200,response.text
        result=response.json()
        assert result['certificate_data']==expected and result['success']
        assert result['parameters']=={'floors':3,'zone_type':'residencial','min_dwelling_area':40.0}
        assert result['processing_time']>=0
        invalid={'file':('other.pdf',document(False),'application/pdf')}
        assert (await client.post(VALIDATE,files=invalid)).json()=={'valid':False,'message':'No parece ser un Certificado de Informaciones Previas','preview_data':{}}
        bad=await client.post(EXTRACT,files=invalid,data=PARAMS)
        assert bad.status_code==400 and 'no parece ser' in bad.json()['detail']
        corrupt=await client.post(VALIDATE,files={'file':('bad.pdf',b'invalid','application/pdf')})
        assert corrupt.status_code==200 and not corrupt.json()['valid'] and 'Error procesando PDF' in corrupt.json()['message']


@pytest.mark.asyncio
@pytest.mark.parametrize('endpoint',[EXTRACT,VALIDATE])
async def test_cip_processing_is_off_event_loop(endpoint,monkeypatch):
    entered=threading.Event();release=threading.Event()
    def slow(action,blob,extension):
        entered.set()
        assert release.wait(3),'event loop was blocked by document processor'
        return {'certificate_data':{}} if action=='extract' else {'valid':False,'preview_data':{}}
    monkeypatch.setattr(upload,'execute',slow)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        task=asyncio.create_task(client.post(endpoint,files={'file':('file.pdf',b'synthetic')},data=PARAMS if endpoint==EXTRACT else None))
        try:
            for _ in range(50):
                if entered.is_set():break
                await asyncio.sleep(.01)
            assert entered.is_set()
            health=await asyncio.wait_for(client.get('/health'),.5)
            assert health.status_code==200 and not task.done()
        finally:
            release.set()
            result=await task
        assert result.status_code==200


@pytest.mark.asyncio
@pytest.mark.parametrize('endpoint',[EXTRACT,VALIDATE])
async def test_cip_busy_is_explicit_429_and_does_not_leak(endpoint):
    assert cip._GATE.acquire(False)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            response=await client.post(endpoint,files={'file':('file.pdf',document())},data=PARAMS if endpoint==EXTRACT else None)
            assert response.status_code==429 and response.headers['retry-after']=='5'
    finally:
        cip._GATE.release()
    assert cip._GATE.acquire(False)
    cip._GATE.release()


def test_cip_worker_timeout_cleans_ocr_temporary_files_and_releases_gate(monkeypatch):
    paths=[]
    monkeypatch.setenv('SECRET_TOKEN','private-marker')
    def timeout(command,payload,wall,max_output,*,env):
        path=Path(env['TMPDIR']);paths.append(path)
        assert path.is_dir() and 'SECRET_TOKEN' not in env and 'private-marker' not in repr(env)
        (path/'tess_synthetic.tmp').write_bytes(b'synthetic customer data')
        assert wall==45 and max_output==16*1024*1024
        raise IFCWorkerError('wall time exceeded')
    monkeypatch.setattr(cip,'_capture_worker',timeout)
    with pytest.raises(ValueError,match='excedió límites'):
        cip.execute('extract',b'model','.pdf')
    assert paths and not paths[0].exists()
    monkeypatch.setattr(cip,'_capture_worker',lambda *args,**kwargs:json.dumps({'valid':False,'preview_data':{}}).encode())
    assert cip.execute('validate',b'model','.pdf')=={'valid':False,'preview_data':{}}


def test_ocr_output_equivalence_if_spanish_language_available():
    import pytesseract
    from PIL import Image,ImageDraw,ImageFont
    if 'spa' not in pytesseract.get_languages(config=''):
        pytest.skip('Spanish Tesseract language package not installed')
    image=Image.new('RGB',(1000,350),'white')
    draw=ImageDraw.Draw(image)
    font_path='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    if not Path(font_path).exists():pytest.skip('No deterministic test font installed')
    font=ImageFont.truetype(font_path,30)
    draw.multiline_text((20,20),'CERTIFICADO DE INFORMACIONES PREVIAS\nMunicipalidad\nRol: 123-45\nSuperficie terreno: 500 m2',fill='black',font=font,spacing=8)
    out=io.BytesIO();image.save(out,format='PNG');blob=out.getvalue()
    processor=PDFProcessor();text=processor.extract_text_from_image(blob);valid=processor.validate_certificate_format(text)
    assert cip.execute('validate',blob,'.png')=={'valid':valid,'preview_data':processor.extract_certificate_data(text).model_dump() if valid else {}}
